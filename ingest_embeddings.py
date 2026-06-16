"""
Ingestion script — reads processed_chunks.jsonl, generates embeddings via OpenAI,
and bulk-inserts into commentary_embeddings (pgvector).

Usage:
    python ingest_embeddings.py                                 # default input/output
    python ingest_embeddings.py --input processed_chunks.jsonl
    python ingest_embeddings.py --batch_size 500 --resume

Options:
    --input       Path to JSONL produced by extraction.py  (default: processed_chunks.jsonl)
    --batch_size  Rows per OpenAI embedding call           (default: 500, max: 2048)
    --resume      Skip rows already in DB (match_id+inning+over+ball must be unique)
"""

import json
import argparse
import os
import sys
import time
from pathlib import Path

import psycopg2
import psycopg2.extras
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / "ipl-mcp/.env")

DB = dict(
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", 5432)),
    dbname=os.getenv("DB_NAME", "ipl_db"),
    user=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD", "postgres"),
)

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
EMBED_MODEL    = "text-embedding-3-small"
EMBED_DIM      = 1536


# ── HELPERS ───────────────────────────────────────────────────────────────────

def get_embeddings(client: OpenAI, texts: list[str]) -> list[list[float]]:
    """Call OpenAI embeddings API; retry once on rate-limit."""
    for attempt in range(2):
        try:
            resp = client.embeddings.create(model=EMBED_MODEL, input=texts)
            return [item.embedding for item in resp.data]
        except Exception as exc:
            if attempt == 0 and "rate" in str(exc).lower():
                print("  rate-limited, waiting 10s …")
                time.sleep(10)
            else:
                raise


def already_ingested(conn) -> set[tuple]:
    """Return set of (match_id, inning, over, ball) already in the table."""
    with conn.cursor() as cur:
        cur.execute("SELECT match_id, inning, over, ball FROM commentary_embeddings")
        return set(cur.fetchall())


def insert_batch(conn, rows: list[dict], embeddings: list[list[float]]):
    records = []
    for row, emb in zip(rows, embeddings):
        vec_str = "[" + ",".join(map(str, emb)) + "]"
        records.append((
            row["match_id"],
            row.get("season"),
            row.get("match_stage"),
            row.get("inning"),
            row.get("over"),
            row.get("ball"),
            row.get("phase"),
            row.get("batting_team"),
            row.get("bowling_team"),
            row.get("bowler"),
            row.get("batsman"),
            row.get("is_four", False),
            row.get("is_six", False),
            row.get("is_wicket", False),
            row.get("is_wide", False),
            row.get("is_no_ball", False),
            row["text"],
            vec_str,
        ))

    with conn.cursor() as cur:
        psycopg2.extras.execute_values(
            cur,
            """
            INSERT INTO commentary_embeddings
                (match_id, season, match_stage, inning, over, ball, phase,
                 batting_team, bowling_team, bowler, batsman,
                 is_four, is_six, is_wicket, is_wide, is_no_ball,
                 text, embedding)
            VALUES %s
            ON CONFLICT DO NOTHING
            """,
            records,
            template="(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::vector)",
        )
    conn.commit()


# ── MAIN ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input",      default="processed_chunks.jsonl")
    parser.add_argument("--batch_size", type=int, default=500)
    parser.add_argument("--resume",     action="store_true", help="Skip rows already in DB")
    args = parser.parse_args()

    if not OPENAI_API_KEY:
        sys.exit("OPENAI_API_KEY not set — add it to ipl-mcp/.env")

    client = OpenAI(api_key=OPENAI_API_KEY)
    conn   = psycopg2.connect(**DB)

    ingested: set[tuple] = set()
    if args.resume:
        print("Loading already-ingested rows …")
        ingested = already_ingested(conn)
        print(f"  {len(ingested)} rows already in DB — will skip them")

    input_path = Path(args.input)
    if not input_path.exists():
        sys.exit(f"Input file not found: {input_path}")

    # Count total lines for progress display
    total_lines = sum(1 for _ in open(input_path))
    print(f"Total chunks in JSONL: {total_lines}")

    batch: list[dict] = []
    total_inserted = 0
    total_skipped  = 0
    batch_num      = 0

    def flush(batch):
        nonlocal total_inserted, batch_num
        texts = [r["text"] for r in batch]
        embs  = get_embeddings(client, texts)
        insert_batch(conn, batch, embs)
        total_inserted += len(batch)
        batch_num += 1
        if batch_num % 10 == 0:
            print(f"  inserted {total_inserted:,} / ~{total_lines:,}  (batch {batch_num})")

    with open(input_path) as f:
        for line in f:
            row = json.loads(line)

            if args.resume:
                key = (row.get("match_id"), row.get("inning"), row.get("over"), row.get("ball"))
                if key in ingested:
                    total_skipped += 1
                    continue

            batch.append(row)
            if len(batch) >= args.batch_size:
                flush(batch)
                batch.clear()

    if batch:
        flush(batch)

    conn.close()
    print(f"\nDone!")
    print(f"  inserted : {total_inserted:,}")
    print(f"  skipped  : {total_skipped:,}")


if __name__ == "__main__":
    main()
