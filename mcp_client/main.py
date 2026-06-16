from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager

import openai
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from langsmith import traceable
from langsmith.wrappers import wrap_openai
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from mcp_client.client import MCPSessionManager, call_mcp_tool, managed_mcp_session, mcp_tool_to_openai
from mcp_client.config import OPENAI_API_KEY
from mcp_client.db import close_pool, create_pool, create_session, load_history, save_message
from mcp_client.router import get_relevant_tools

logger = logging.getLogger(__name__)

_openai_client = wrap_openai(openai.AsyncOpenAI(api_key=OPENAI_API_KEY))


@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_pool()
    try:
        async with managed_mcp_session(app):
            yield
    finally:
        await close_pool()


app = FastAPI(title="IPL MCP Client", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str
    session_id: str
    top_k: int = 5
    model: str = "gpt-4o"


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/tools")
async def list_tools(request: Request):
    mcp: MCPSessionManager = request.app.state.mcp
    return {"tools": list(mcp.all_tools.keys())}


@app.post("/sessions")
async def create_session_endpoint():
    session_id = await create_session()
    return {"session_id": session_id}


@app.post("/chat")
async def chat(body: ChatRequest, request: Request):
    mcp: MCPSessionManager = request.app.state.mcp
    return EventSourceResponse(
        _event_generator(body, mcp, request),
        media_type="text/event-stream",
        sep="\n",
    )


@traceable(
    run_type="chain",
    name="ipl-chat",
    process_inputs=lambda i: {
        "message": i["body"].message,
        "session_id": i["body"].session_id,
        "model": i["body"].model,
    },
)
async def _event_generator(body: ChatRequest, mcp: MCPSessionManager, request: Request):
    try:
        await save_message(body.session_id, "user", body.message)
        history = await load_history(body.session_id)  # includes the new user message

        relevant_names = await asyncio.to_thread(get_relevant_tools, body.message, body.top_k)
        selected_tools = [
            mcp_tool_to_openai(mcp.all_tools[name])
            for name in relevant_names
            if name in mcp.all_tools
        ]

        messages: list[dict] = list(history)
        assistant_text_accumulator: list[str] = []

        while True:
            if await request.is_disconnected():
                return

            tool_calls_accumulator: dict[int, dict] = {}
            finish_reason: str | None = None

            stream = await _openai_client.chat.completions.create(
                model=body.model,
                messages=messages,
                tools=selected_tools or openai.NOT_GIVEN,
                stream=True,
            )

            async with stream as s:
                async for chunk in s:
                    if await request.is_disconnected():
                        return

                    if not chunk.choices:
                        continue

                    choice = chunk.choices[0]
                    finish_reason = choice.finish_reason
                    delta = choice.delta

                    if delta.content:
                        assistant_text_accumulator.append(delta.content)
                        yield {
                            "event": "text",
                            "data": json.dumps({"delta": delta.content}),
                        }

                    if delta.tool_calls:
                        for tc_chunk in delta.tool_calls:
                            idx = tc_chunk.index
                            if idx not in tool_calls_accumulator:
                                tool_calls_accumulator[idx] = {
                                    "id": None,
                                    "name": "",
                                    "args_str": "",
                                }
                            acc = tool_calls_accumulator[idx]
                            if tc_chunk.id:
                                acc["id"] = tc_chunk.id
                            if tc_chunk.function:
                                if tc_chunk.function.name:
                                    acc["name"] += tc_chunk.function.name
                                if tc_chunk.function.arguments:
                                    acc["args_str"] += tc_chunk.function.arguments

            if not tool_calls_accumulator:
                final_text = "".join(assistant_text_accumulator)
                if final_text:
                    await save_message(body.session_id, "assistant", final_text)
                yield {"event": "done", "data": json.dumps({"finish_reason": finish_reason})}
                return

            # Emit tool_call events and build assistant message
            assistant_tool_calls = []
            for idx in sorted(tool_calls_accumulator.keys()):
                tc = tool_calls_accumulator[idx]
                arguments = json.loads(tc["args_str"] or "{}")
                yield {
                    "event": "tool_call",
                    "data": json.dumps({
                        "id": tc["id"],
                        "name": tc["name"],
                        "arguments": arguments,
                    }),
                }
                assistant_tool_calls.append({
                    "id": tc["id"],
                    "type": "function",
                    "function": {"name": tc["name"], "arguments": tc["args_str"]},
                })

            messages.append({"role": "assistant", "tool_calls": assistant_tool_calls})

            # Execute all tool calls in parallel
            async def _execute(tc: dict) -> tuple[dict, dict]:
                arguments = json.loads(tc["args_str"] or "{}")
                content = await call_mcp_tool(mcp, tc["name"], arguments)
                sse_payload = {
                    "tool_call_id": tc["id"],
                    "name": tc["name"],
                    "content": content,
                }
                tool_msg = {
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": content,
                }
                return sse_payload, tool_msg

            results = await asyncio.gather(*[
                _execute(tc)
                for tc in tool_calls_accumulator.values()
            ])

            for sse_payload, tool_msg in results:
                yield {"event": "tool_result", "data": json.dumps(sse_payload)}
                messages.append(tool_msg)

    except Exception as exc:
        logger.exception("Error in chat stream")
        yield {"event": "error", "data": json.dumps({"message": str(exc)})}
