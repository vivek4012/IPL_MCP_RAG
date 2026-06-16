from __future__ import annotations

import asyncio
import logging
from contextlib import AsyncExitStack, asynccontextmanager

import mcp.types
from langsmith import traceable
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import McpError
from fastapi import FastAPI

from mcp_client.config import MCP_SERVER_URL
from mcp_client.router import init_tool_embeddings

logger = logging.getLogger(__name__)


def mcp_tool_to_openai(tool: mcp.types.Tool) -> dict:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.inputSchema,
        },
    }


def extract_content_text(content: list) -> str:
    return "\n".join(
        block.text
        for block in content
        if hasattr(block, "text") and block.text
    )


class MCPSessionManager:
    """Manages the MCP session with automatic reconnection on 'Session terminated'."""

    def __init__(self, server_url: str = MCP_SERVER_URL):
        self._server_url = server_url
        self._stack: AsyncExitStack | None = None
        self._lock = asyncio.Lock()
        self.session: ClientSession | None = None
        self.all_tools: dict[str, mcp.types.Tool] = {}

    async def _build_session(self) -> tuple[AsyncExitStack, ClientSession, dict[str, mcp.types.Tool]]:
        stack = AsyncExitStack()
        read, write, _ = await stack.enter_async_context(
            streamable_http_client(self._server_url)
        )
        session = await stack.enter_async_context(ClientSession(read, write))
        await session.initialize()

        tools_result = await session.list_tools()
        all_tools = {t.name: t for t in tools_result.tools}
        return stack, session, all_tools

    async def connect(self) -> None:
        async with self._lock:
            stack, session, all_tools = await self._build_session()
            self._stack = stack
            self.session = session
            self.all_tools = all_tools

            tool_dicts = [
                {"name": t.name, "description": t.description or ""}
                for t in all_tools.values()
            ]
            await asyncio.to_thread(init_tool_embeddings, tool_dicts)

    async def reconnect(self) -> None:
        async with self._lock:
            logger.warning("MCP session terminated — reconnecting to %s", self._server_url)
            if self._stack:
                try:
                    await self._stack.aclose()
                except Exception:
                    pass
            stack, session, all_tools = await self._build_session()
            self._stack = stack
            self.session = session
            self.all_tools = all_tools

    async def close(self) -> None:
        if self._stack:
            await self._stack.aclose()
            self._stack = None


@traceable(run_type="tool")
async def call_mcp_tool(manager: MCPSessionManager, name: str, arguments: dict) -> str:
    try:
        result = await manager.session.call_tool(name, arguments)
    except McpError as exc:
        if "terminated" in str(exc).lower():
            await manager.reconnect()
            result = await manager.session.call_tool(name, arguments)
        else:
            raise

    text = extract_content_text(result.content)
    if result.isError:
        return f"[Tool error: {text}]"
    return text


@asynccontextmanager
async def managed_mcp_session(app: FastAPI):
    manager = MCPSessionManager()
    await manager.connect()
    app.state.mcp = manager
    try:
        yield
    finally:
        await manager.close()
