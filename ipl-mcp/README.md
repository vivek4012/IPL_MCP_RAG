# IPL MCP Server

An MCP (Model Context Protocol) server that gives AI assistants deep access to IPL cricket data — historical stats, ball-by-ball records, semantic commentary search, and live web news.

Built with [FastMCP](https://github.com/jlowin/fastmcp), backed by a PostgreSQL database.

---

## What it does

Connect this server to any MCP-compatible client (Claude Desktop, Cursor, etc.) and ask natural language questions about the IPL:

- "How many runs has Virat Kohli scored in IPL history?"
- "Who won the 2023 IPL final?"
- "Show me the top wicket takers in IPL 2024"
- "What happened when Bumrah bowled the last over of the 2019 final?"
- "Is Rohit Sharma playing tomorrow?"

The server routes queries to the right tool — structured DB queries for stats, vector search for commentary moments, and Tavily web search for live news.

---

## Tools (22 total)

### Player

| Tool | Description | Parameters |
|------|-------------|------------|
| `get_player_batting_stats` | Career batting stats: runs, balls, average, strike rate, 50s, 100s | `player_name` |
| `get_player_bowling_stats` | Career bowling stats: wickets, economy, average, strike rate | `player_name` |
| `get_player_profile` | Batting/bowling style, keeper status | `player_name` |
| `get_top_run_scorers` | Top run scorers overall or by season | `season?`, `limit?` (default 10) |
| `get_top_wicket_takers` | Top wicket takers overall or by season | `season?`, `limit?` (default 10) |

### Match

| Tool | Description | Parameters |
|------|-------------|------------|
| `get_match_summary` | Full match details: teams, venue, result, player of match | `match_id` |
| `get_matches_by_season` | All matches in a season | `season` |
| `get_matches_between_teams` | All matches played between two teams | `team1`, `team2` |
| `get_match_scorecard` | Innings scorecard with batting details | `match_id` |
| `get_season_winners` | IPL champions across all years | — |
| `get_player_of_match_leaders` | Players with most Player of the Match awards | `limit?` (default 10) |

### Team

| Tool | Description | Parameters |
|------|-------------|------------|
| `get_team_win_loss` | Overall win/loss record | `team_name` |
| `get_team_season_record` | Win/loss for a team in a specific season | `team_name`, `season` |
| `get_team_top_batters` | Top run scorers for a team | `team_name`, `limit?` (default 5) |
| `get_team_top_bowlers` | Top wicket takers for a team | `team_name`, `limit?` (default 5) |
| `get_all_teams` | List all teams in the database | — |
| `get_head_to_head` | Head-to-head win record between two teams | `team1`, `team2` |

### Commentary Search

| Tool | Description | Parameters |
|------|-------------|------------|
| `search_commentary` | Semantic search over ball-by-ball commentary using vector embeddings | `query`, `season?`, `match_stage?`, `phase?`, `bowler?`, `batting_team?`, `bowling_team?`, `has_wicket?`, `has_six?`, `limit?` |

Uses OpenAI `text-embedding-3-small` to embed the query and finds the most semantically similar commentary moments via pgvector.

### Web Search

| Tool | Description | Parameters |
|------|-------------|------------|
| `search_web` | Live web search for current news via Tavily | `query`, `max_results?` (default 5) |

Use for: injuries, squad changes, points table, anything post-database.

### Fallback

| Tool | Description | Parameters |
|------|-------------|------------|
| `execute_query` | Run an arbitrary read-only SELECT against `ipl_db` | `sql` |

Safety: rejects any statement containing `INSERT`, `UPDATE`, `DELETE`, `DROP`, `TRUNCATE`, `ALTER`, `CREATE`, `GRANT`, or `REVOKE`.

---

## Setup

### 1. Prerequisites

- Python 3.11+
- PostgreSQL with the `ipl_db` database and `pgvector` extension
- OpenAI API key (for commentary embedding)
- Tavily API key (for web search)

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment

Create a `.env` file in the `ipl-mcp/` directory:

```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=ipl_db
DB_USER=postgres
DB_PASSWORD=postgres

OPENAI_API_KEY=sk-...
TAVILY_API_KEY=tvly-...
```

### 4. Run the server

```bash
python main.py
```

---

## Connect to Claude Desktop

Add this to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "ipl": {
      "command": "python",
      "args": ["/path/to/ipl-mcp/main.py"]
    }
  }
}
```

---

## Tech stack

| Layer | Choice |
|-------|--------|
| MCP framework | FastMCP |
| Database | PostgreSQL + psycopg2 |
| Vector search | pgvector |
| Embeddings | OpenAI `text-embedding-3-small` |
| Web search | Tavily |
