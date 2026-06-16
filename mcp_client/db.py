from __future__ import annotations

import asyncpg
from asyncpg import Pool

from mcp_client.config import DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD

_pool: Pool | None = None

_DDL = """
CREATE TABLE IF NOT EXISTS sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE IF NOT EXISTS messages (
    id BIGSERIAL PRIMARY KEY,
    session_id UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT now()
);
"""


async def create_pool() -> None:
    global _pool
    _pool = await asyncpg.create_pool(
        host=DB_HOST,
        port=DB_PORT,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        min_size=2,
        max_size=10,
    )
    async with _pool.acquire() as conn:
        await conn.execute(_DDL)


async def close_pool() -> None:
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


def get_pool() -> Pool:
    if _pool is None:
        raise RuntimeError("DB pool not initialised")
    return _pool


async def create_session() -> str:
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow("INSERT INTO sessions DEFAULT VALUES RETURNING id")
        return str(row["id"])


async def save_message(session_id: str, role: str, content: str) -> None:
    pool = get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO messages (session_id, role, content) VALUES ($1, $2, $3)",
            session_id,
            role,
            content,
        )


async def load_history(session_id: str) -> list[dict]:
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT role, content FROM messages WHERE session_id = $1 ORDER BY created_at ASC",
            session_id,
        )
        return [{"role": r["role"], "content": r["content"]} for r in rows]
