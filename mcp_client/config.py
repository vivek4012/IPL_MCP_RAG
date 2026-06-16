import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
MCP_SERVER_URL: str = os.getenv("MCP_SERVER_URL", "http://localhost:8001/mcp")

DB_HOST: str     = os.getenv("DB_HOST", "localhost")
DB_PORT: int     = int(os.getenv("DB_PORT", "5432"))
DB_NAME: str     = os.getenv("DB_NAME", "ipl_db")
DB_USER: str     = os.getenv("DB_USER", "postgres")
DB_PASSWORD: str = os.getenv("DB_PASSWORD", "postgres")
