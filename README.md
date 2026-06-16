# IPL Cricket AI

A full-stack AI chatbot for querying IPL cricket data using natural language. Ask about player stats, match results, ball-by-ball commentary moments, and live news — all through a single chat interface.

---

## Architecture

```
scrape/          ← data pipeline: scrape → extract → embed
ipl-mcp/               ← MCP server: 22 tools over PostgreSQL + pgvector
mcp_client/            ← FastAPI backend: OpenAI agent with tool routing
UI/                    ← Next.js chat frontend
```

The system is built around the **Model Context Protocol (MCP)**. The MCP server exposes structured tools; the client backend acts as an OpenAI-powered agent that selects and calls the right tools based on the user's query, then streams the answer back to the browser.

---

## Components

### 1. Data Pipeline (`scrape/`)

Scripts that build the database from scratch.

| Script | What it does |
|--------|-------------|
| `scrape.py` | Fetches ball-by-ball commentary JSON from the ESPN Cricinfo API for every IPL match by year |
| `extract_commentary.py` | Parses raw JSON into structured commentary rows |
| `embed_commentary.py` | Generates `text-embedding-3-small` embeddings for each ball and upserts them into PostgreSQL via pgvector |
| `audit.py` | Checks coverage and flags missing matches |

The pipeline produces a PostgreSQL database (`ipl_db`) with structured match/player/team tables and a `commentary_embeddings` table for semantic search.

---

### 2. MCP Server (`ipl-mcp/`)

A [FastMCP](https://github.com/jlowin/fastmcp) server that exposes 22 tools over HTTP (streamable-http transport on port 8001). Any MCP-compatible client (Claude Desktop, Cursor, or this project's own client) can connect to it.

#### Player tools

| Tool | Description | Parameters |
|------|-------------|------------|
| `get_player_batting_stats` | Career batting stats: runs, balls faced, average, strike rate, 50s, 100s | `player_name` |
| `get_player_bowling_stats` | Career bowling stats: wickets, economy, average, strike rate | `player_name` |
| `get_player_profile` | Batting/bowling style, wicketkeeper status | `player_name` |
| `get_top_run_scorers` | Top run scorers overall or filtered by season | `season?`, `limit?` (default 10) |
| `get_top_wicket_takers` | Top wicket takers overall or filtered by season | `season?`, `limit?` (default 10) |

#### Match tools

| Tool | Description | Parameters |
|------|-------------|------------|
| `get_match_summary` | Full match details: teams, venue, result, player of the match | `match_id` |
| `get_matches_by_season` | All matches played in a given season | `season` |
| `get_matches_between_teams` | Full head-to-head match list between two teams | `team1`, `team2` |
| `get_match_scorecard` | Innings scorecard with batting details for each player | `match_id` |
| `get_season_winners` | IPL champions across all seasons | — |
| `get_player_of_match_leaders` | Players with the most Player of the Match awards | `limit?` (default 10) |

#### Team tools

| Tool | Description | Parameters |
|------|-------------|------------|
| `get_team_win_loss` | Overall win/loss record for a team | `team_name` |
| `get_team_season_record` | Win/loss record for a team in a specific season | `team_name`, `season` |
| `get_team_top_batters` | Top run scorers for a team across all seasons | `team_name`, `limit?` (default 5) |
| `get_team_top_bowlers` | Top wicket takers for a team across all seasons | `team_name`, `limit?` (default 5) |
| `get_all_teams` | List all teams in the database | — |
| `get_head_to_head` | Win/loss record between two specific teams | `team1`, `team2` |

#### Commentary search

| Tool | Description | Parameters |
|------|-------------|------------|
| `search_commentary` | Semantic search over ball-by-ball commentary using pgvector. Embeds the query with `text-embedding-3-small` and finds the closest matching commentary moments. Supports rich filtering. | `query`, `season?`, `match_stage?`, `phase?`, `bowler?`, `batting_team?`, `bowling_team?`, `has_wicket?`, `has_six?`, `limit?` |

#### Web search

| Tool | Description | Parameters |
|------|-------------|------------|
| `search_web` | Live web search via Tavily for current news — squad updates, injuries, points table, anything not in the database | `query`, `max_results?` (default 5) |

#### Fallback

| Tool | Description | Parameters |
|------|-------------|------------|
| `execute_query` | Run an arbitrary read-only `SELECT` directly against `ipl_db` for ad-hoc queries. Rejects any statement containing `INSERT`, `UPDATE`, `DELETE`, `DROP`, `TRUNCATE`, `ALTER`, `CREATE`, `GRANT`, or `REVOKE`. | `sql` |

**Stack:** FastMCP · PostgreSQL + psycopg2 · pgvector · OpenAI embeddings · Tavily

---

### 3. MCP Client / Backend (`mcp_client/`)

A FastAPI server (port 8000) that sits between the chat UI and the MCP server. It manages the AI agent loop: routing the query to the right tools, calling them, and streaming the answer back to the browser.

#### API endpoints

| Endpoint | Description |
|----------|-------------|
| `POST /sessions` | Create a new chat session. Returns a `session_id` UUID used to track conversation history. |
| `POST /chat` | Send a message. Streams the response back as SSE events (`text`, `tool_call`, `tool_result`, `done`, `error`). |
| `GET /tools` | List all tools currently available from the MCP server. |
| `GET /health` | Health check. |

#### Agent loop (what happens on each `/chat` request)

1. **Save the user message** to PostgreSQL and load the full conversation history for the session.
2. **Semantic tool routing** — the query is embedded with `text-embedding-3-small` and compared via cosine similarity against pre-embedded descriptions of every MCP tool. The top-k most relevant tools are selected. `search_commentary`, `search_web`, and `execute_query` are always included regardless of score.
3. **OpenAI call** — conversation history + selected tools are sent to GPT-4o (streaming). Text tokens are forwarded to the browser as `text` SSE events in real time.
4. **Tool execution** — if the model decides to call tools, all calls in the same turn are dispatched to the MCP server **in parallel** via `asyncio.gather`. Each result is sent to the browser as a `tool_result` SSE event and appended to the message list.
5. **Loop** — the model's tool results are fed back into the next OpenAI call. This repeats until the model produces a final text response with no further tool calls, at which point a `done` event is sent and the assistant reply is persisted.

#### MCP session management

The client maintains a persistent MCP session (streamable-http) opened at startup. If the MCP server drops the session (e.g. restart), the `MCPSessionManager` automatically reconnects and retries the failed tool call transparently — the user never sees a broken pipe error.

At startup, all tool descriptions are fetched from the MCP server and embedded once, building the routing index used for every subsequent request.

#### Conversation persistence

Each session's messages are stored in two PostgreSQL tables (`sessions`, `messages`) managed by asyncpg with a connection pool. History is loaded on every request and sent as the full message context to OpenAI, giving the model memory across turns.

#### Observability

Every chat request and tool call is traced to LangSmith via `@traceable` decorators on `_event_generator` (the full agent loop) and `call_mcp_tool` (individual tool calls). The tool routing step is also traced separately as a `retriever` run, making it easy to inspect which tools were selected and why.

**Stack:** FastAPI · SSE · OpenAI GPT-4o · asyncpg · MCP Python SDK · LangSmith

---

### 4. Chat UI (`UI/`)

A minimal Next.js chat interface that streams responses from the backend.

- Creates a session on load, sends messages to `POST /chat`
- Parses SSE events (`text`, `tool_call`, `tool_result`, `done`, `error`) and renders streamed text in real time
- Dark-themed, single-page chat layout

---

## Setup

### Prerequisites

- Python 3.11+
- Node.js 18+
- PostgreSQL with `pgvector` extension and an `ipl_db` database
- API keys: OpenAI, Tavily, LangSmith (optional)

### 1. Database

```bash
psql -U postgres -c "CREATE DATABASE ipl_db;"
psql -U postgres -d ipl_db -f setup_vectors.sql
```

Then run the data pipeline (one-time):

```bash
cd scrape
python scrape.py          # fetch commentary JSON (~hours)
python extract_commentary.py
python embed_commentary.py
```

### 2. MCP Server

```bash
cd ipl-mcp
cp .env.example .env      # fill in DB creds + OPENAI_API_KEY + TAVILY_API_KEY
pip install -r requirements.txt
python main.py            # runs on :8001
```

### 3. MCP Client

```bash
cd mcp_client
cp .env.example .env      # fill in DB creds + OPENAI_API_KEY + LANGSMITH_API_KEY
pip install -r requirements.txt
uvicorn mcp_client.main:app --port 8000 --reload
```

### 4. UI

```bash
cd UI
npm install
npm run dev               # runs on :3000
```

Open [http://localhost:3000](http://localhost:3000) and ask anything about IPL cricket.

---

## Example questions

- "How many runs has Virat Kohli scored in IPL history?"
- "Show me the top wicket takers in IPL 2024"
- "What happened when Bumrah bowled the last over of the 2019 final?"
- "Head-to-head record between MI and CSK"
- "Is Rohit Sharma playing this week?" *(uses live web search)*

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| MCP framework | FastMCP |
| AI agent | OpenAI GPT-4o |
| Embeddings | OpenAI `text-embedding-3-small` |
| Database | PostgreSQL + psycopg2 / asyncpg |
| Vector search | pgvector |
| Web search | Tavily |
| Backend API | FastAPI + SSE |
| Frontend | Next.js |
| Observability | LangSmith |
