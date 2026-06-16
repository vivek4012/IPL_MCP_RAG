"""
Generate OpenAI text-embedding-3-small embeddings for commentary_embeddings rows
where embedding IS NULL, and write them back to Postgres.

Usage:
    OPENAI_API_KEY=sk-... python3 embed_commentary.py
"""

import os
import sys
import time

import psycopg2
import psycopg2.extras
from openai import OpenAI

DB = dict(host="localhost", port=5432, dbname="ipl_db", user="postgres", password="postgres")
MODEL = "text-embedding-3-small"
BATCH_SIZE = 100   # rows per API call (OpenAI max is 2048)


def fetch_pending(conn, limit: int = 10_000) -> list[tuple[int, str]]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, text FROM commentary_embeddings WHERE embedding IS NULL LIMIT %s",
            (limit,),
        )
        return cur.fetchall()


def update_embeddings(conn, rows: list[tuple[list[float], int]]):
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(
            cur,
            "UPDATE commentary_embeddings SET embedding = data.vec::vector FROM (VALUES %s) AS data(vec, id) WHERE commentary_embeddings.id = data.id",
            rows,
            template="(%s, %s)",
        )
    conn.commit()


def embed_batch(client: OpenAI, texts: list[str]) -> list[list[float]]:
    response = client.embeddings.create(input=texts, model=MODEL)
    return [item.embedding for item in sorted(response.data, key=lambda x: x.index)]


def main():
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        print("ERROR: set OPENAI_API_KEY environment variable", file=sys.stderr)
        sys.exit(1)

    client = OpenAI(api_key=api_key)
    conn = psycopg2.connect(**DB)

    total_done = 0

    while True:
        pending = fetch_pending(conn, limit=10_000)
        if not pending:
            break

        print(f"Fetched {len(pending)} pending rows (total done so far: {total_done})")

        for i in range(0, len(pending), BATCH_SIZE):
            batch = pending[i : i + BATCH_SIZE]
            ids = [r[0] for r in batch]
            texts = [r[1] for r in batch]

            try:
                vectors = embed_batch(client, texts)
            except Exception as e:
                print(f"  API error on batch {i//BATCH_SIZE}: {e} — retrying in 5s", file=sys.stderr)
                time.sleep(5)
                vectors = embed_batch(client, texts)

            # pgvector accepts a Python list as a vector literal via psycopg2
            update_rows = [(str(vec), rid) for vec, rid in zip(vectors, ids)]
            update_embeddings(conn, update_rows)

            total_done += len(batch)
            if (i // BATCH_SIZE) % 10 == 0:
                print(f"  batch {i//BATCH_SIZE+1}: {total_done} rows embedded")

    conn.close()
    print(f"\nDone. {total_done} embeddings written.")


if __name__ == "__main__":
    main()
