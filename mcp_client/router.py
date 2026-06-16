from __future__ import annotations

import openai
import numpy as np
from langsmith import traceable

from mcp_client.config import OPENAI_API_KEY

_client: openai.OpenAI | None = None
_tool_embeddings: dict[str, list[float]] = {}

ALWAYS_INCLUDE = {"search_commentary", "search_web", "execute_query"}


def _openai() -> openai.OpenAI:
    global _client
    if _client is None:
        _client = openai.OpenAI(api_key=OPENAI_API_KEY)
    return _client


def _embed_text(text: str) -> list[float]:
    resp = _openai().embeddings.create(
        model="text-embedding-3-small",
        input=text,
    )
    return resp.data[0].embedding


def cosine_similarity(vec1: list[float], vec2: list[float]) -> float:
    a = np.array(vec1)
    b = np.array(vec2)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def init_tool_embeddings(tools: list[dict]) -> None:
    """Embed all tool name+description pairs. Called once at startup via asyncio.to_thread."""
    global _tool_embeddings
    for tool in tools:
        name = tool["name"]
        text = f"{name}: {tool.get('description', '')}"
        _tool_embeddings[name] = _embed_text(text)


@traceable(run_type="retriever", name="tool-routing")
def get_relevant_tools(query: str, top_k: int = 5) -> list[str]:
    """Return top_k most relevant tool names for the query plus always-included tools."""
    if not _tool_embeddings:
        return list(ALWAYS_INCLUDE)

    query_vec = _embed_text(query)

    scores = {
        name: cosine_similarity(query_vec, vec)
        for name, vec in _tool_embeddings.items()
        if name not in ALWAYS_INCLUDE
    }

    top = sorted(scores, key=scores.get, reverse=True)[:top_k]
    top.extend(ALWAYS_INCLUDE)
    return list(set(top))
