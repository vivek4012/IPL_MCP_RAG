from fastmcp import FastMCP
from tools.player import (
    get_player_batting_stats,
    get_player_bowling_stats,
    get_player_profile,
    get_top_run_scorers,
    get_top_wicket_takers,
)
from tools.match import (
    get_match_summary,
    get_matches_by_season,
    get_matches_between_teams,
    get_match_scorecard,
    get_season_winners,
    get_player_of_match_leaders,
)
from tools.team import (
    get_team_win_loss,
    get_team_season_record,
    get_team_top_batters,
    get_team_top_bowlers,
    get_all_teams,
    get_head_to_head,
)
from tools.query import execute_query
from tools.commentary import search_commentary
from tools.search import search_web

mcp = FastMCP("IPL MCP Server")

# --- Player tools ---
mcp.tool()(get_player_batting_stats)
mcp.tool()(get_player_bowling_stats)
mcp.tool()(get_player_profile)
mcp.tool()(get_top_run_scorers)
mcp.tool()(get_top_wicket_takers)

# --- Match tools ---
mcp.tool()(get_match_summary)
mcp.tool()(get_matches_by_season)
mcp.tool()(get_matches_between_teams)
mcp.tool()(get_match_scorecard)
mcp.tool()(get_season_winners)
mcp.tool()(get_player_of_match_leaders)

# --- Team tools ---
mcp.tool()(get_team_win_loss)
mcp.tool()(get_team_season_record)
mcp.tool()(get_team_top_batters)
mcp.tool()(get_team_top_bowlers)
mcp.tool()(get_all_teams)
mcp.tool()(get_head_to_head)

# --- Commentary search ---
mcp.tool()(search_commentary)

# --- Web search (Tavily) ---
mcp.tool()(search_web)

# --- Fallback ---
mcp.tool()(execute_query)

if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="0.0.0.0", port=8001)
