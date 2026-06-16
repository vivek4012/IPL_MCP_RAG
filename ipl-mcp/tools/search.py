from tavily import TavilyClient

from config import TAVILY_API_KEY

_client: TavilyClient | None = None


def _tavily() -> TavilyClient:
    global _client
    if _client is None:
        _client = TavilyClient(api_key=TAVILY_API_KEY)
    return _client


def search_web(query: str, max_results: int = 5) -> dict:
    """
    Search the web for current IPL news and information.

    Use when user asks about:
    - current news, today's match, tomorrow's game
    - player injuries, team squad updates
    - points table, playoff scenarios
    - anything that happened recently or is happening now
    - anything your DB won't have (post 2025 data)

    Do NOT use for:
    - historical stats (use get_player_stats)
    - ball by ball data (use search_commentary)
    - head to head records (use get_head_to_head)

    Parameters:
        query: search query e.g. "Bumrah injury update IPL 2026"
        max_results: number of results default 5
    """
    response = _tavily().search(
        query=query,
        search_depth="basic",
        max_results=max_results,
        include_answer=True,
    )

    return {
        "answer": response.get("answer"),
        "results": [
            {
                "title": r["title"],
                "url": r["url"],
                "content": r["content"][:500],
            }
            for r in response.get("results", [])
        ],
    }
