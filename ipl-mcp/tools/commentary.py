from __future__ import annotations

from typing import Optional

import openai

from config import OPENAI_API_KEY
from db import get_connection

_client: openai.OpenAI | None = None


def _openai() -> openai.OpenAI:
    global _client
    if _client is None:
        _client = openai.OpenAI(api_key=OPENAI_API_KEY)
    return _client


def _embed(text: str) -> str:
    resp = _openai().embeddings.create(
        model="text-embedding-3-small",
        input=text,
    )
    vec = resp.data[0].embedding
    return "[" + ",".join(map(str, vec)) + "]"


def search_commentary(
    query: str,
    season: Optional[int] = None,
    match_stage: Optional[str] = None,
    phase: Optional[str] = None,
    bowler: Optional[str] = None,
    batting_team: Optional[str] = None,
    bowling_team: Optional[str] = None,
    has_wicket: Optional[bool] = None,
    has_six: Optional[bool] = None,
    limit: int = 10,
) -> list[dict]:
    """
    Search IPL commentary using semantic similarity.

    Use when user asks about:
    - specific moments, passages of play
    - how something felt or unfolded narratively
    - "describe", "explain", "what happened when"
    - boundary hitting, wicket moments

    Parameters:
        query: natural language description of what to find
        season: IPL year e.g. 2025
        match_stage: 'league', 'qualifier', 'final'
        phase: 'powerplay', 'middle', 'death'
        bowler: bowler name e.g. 'JJ Bumrah'
        batting_team: team name e.g. 'Mumbai Indians'
        bowling_team: team name e.g. 'Chennai Super Kings'
        has_wicket: True to find deliveries where a wicket fell
        has_six: True to find deliveries that went for six
        limit: number of results, default 10
    """
    vec_str = _embed(query)

    conditions: list[str] = []
    params: list = []

    if season is not None:
        conditions.append("season = %s")
        params.append(season)
    if match_stage:
        conditions.append("LOWER(match_stage) = LOWER(%s)")
        params.append(match_stage)
    if phase:
        conditions.append("LOWER(phase) = LOWER(%s)")
        params.append(phase)
    if bowler:
        conditions.append("bowler ILIKE %s")
        params.append(f"%{bowler}%")
    if batting_team:
        conditions.append("batting_team ILIKE %s")
        params.append(f"%{batting_team}%")
    if bowling_team:
        conditions.append("bowling_team ILIKE %s")
        params.append(f"%{bowling_team}%")
    if has_wicket is True:
        conditions.append("is_wicket = TRUE")
    if has_six is True:
        conditions.append("is_six = TRUE")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    sql = f"""
        SELECT
            match_id,
            season,
            match_stage,
            inning,
            over,
            ball,
            phase,
            batting_team,
            bowling_team,
            bowler,
            batsman,
            is_four,
            is_six,
            is_wicket,
            text,
            ROUND((1 - (embedding <=> %s::vector))::numeric, 4) AS similarity
        FROM commentary_embeddings
        {where}
        ORDER BY embedding <=> %s::vector
        LIMIT %s
    """

    # vec_str appears twice: once for similarity score in SELECT, once for ORDER BY
    full_params = [vec_str] + params + [vec_str, limit]

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, full_params)
                cols = [desc[0] for desc in cur.description]
                return [dict(zip(cols, row)) for row in cur.fetchall()]
    except Exception as exc:
        return [{"error": str(exc)}]
