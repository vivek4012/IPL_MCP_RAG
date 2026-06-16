"""
Extract ball-by-ball commentary from JSON files into commentary_embeddings table.
Groups deliveries by over and inserts one row per over (granularity='over').
Embeddings are NOT generated here — run a separate embedding step after.
"""

import json
import os
import sys
from collections import defaultdict

import psycopg2
import psycopg2.extras

DB = dict(host="localhost", port=5432, dbname="ipl_db", user="postgres", password="postgres")

COMMENTARY_DIR = os.path.join(os.path.dirname(__file__), "ipl_commentary")


def phase(over_number: int) -> str:
    if over_number <= 6:
        return "powerplay"
    if over_number <= 15:
        return "middle"
    return "death"


def load_match_meta(conn) -> dict:
    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute("SELECT match_id, match_stage, year FROM matches")
        return {row["match_id"]: row for row in cur.fetchall()}


def already_loaded(conn, match_id: int) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM commentary_embeddings WHERE match_id = %s LIMIT 1", (match_id,))
        return cur.fetchone() is not None


def process_file(path: str, match_meta: dict, conn) -> int:
    with open(path) as f:
        data = json.load(f)

    match_id = data.get("match_id")
    if match_id is None:
        return 0

    if match_id not in match_meta:
        # commentary for a match not in our matches table — skip
        return 0

    if already_loaded(conn, match_id):
        return 0

    meta = match_meta[match_id]
    season = meta["year"]
    match_stage = meta["match_stage"] or "League"

    innings_data = data.get("innings", {})
    if not isinstance(innings_data, dict):
        return 0

    rows = []

    for inning_key, balls in innings_data.items():
        inning_num = int(inning_key)
        if not isinstance(balls, list):
            continue

        # Group deliveries by over number
        overs: dict[int, list[dict]] = defaultdict(list)
        for ball in balls:
            if not ball.get("text") or not ball.get("over"):
                continue
            over_num = ball["over"].get("number")
            if over_num is None:
                continue
            overs[over_num].append(ball)

        for over_num in sorted(overs):
            over_balls = overs[over_num]

            # Build per-over text: "shortText. text" for each delivery
            parts = []
            for ball in over_balls:
                short = (ball.get("shortText") or "").strip()
                text = (ball.get("text") or "").strip()
                if short and text:
                    parts.append(f"{short}. {text}")
                elif text:
                    parts.append(text)
            if not parts:
                continue

            over_text = "\n".join(parts)

            # Team/bowler from last delivery in the over (most complete state)
            last = over_balls[-1]
            batting_team = (last.get("team") or {}).get("name") or ""
            bowler_info = last.get("bowler") or {}
            bowling_team = (bowler_info.get("team") or {}).get("name") or ""
            bowler_name = (bowler_info.get("athlete") or {}).get("name") or ""

            rows.append((
                match_id,
                inning_num,
                over_num,
                phase(over_num),
                match_stage,
                season,
                batting_team,
                bowling_team,
                bowler_name,
                "over",
                over_text,
            ))

    if not rows:
        return 0

    with conn.cursor() as cur:
        psycopg2.extras.execute_values(
            cur,
            """
            INSERT INTO commentary_embeddings
                (match_id, inning, over, phase, match_stage, season,
                 batting_team, bowling_team, bowler, granularity, text)
            VALUES %s
            """,
            rows,
        )
    conn.commit()
    return len(rows)


def main():
    conn = psycopg2.connect(**DB)
    match_meta = load_match_meta(conn)
    print(f"Loaded metadata for {len(match_meta)} matches")

    json_files = []
    for root, _, files in os.walk(COMMENTARY_DIR):
        for fname in files:
            if fname.endswith(".json"):
                json_files.append(os.path.join(root, fname))

    json_files.sort()
    total_files = len(json_files)
    total_rows = 0
    skipped = 0

    for i, path in enumerate(json_files, 1):
        try:
            n = process_file(path, match_meta, conn)
            total_rows += n
            if n == 0:
                skipped += 1
            if i % 100 == 0 or i == total_files:
                print(f"  [{i}/{total_files}] rows inserted so far: {total_rows}, skipped: {skipped}")
        except Exception as e:
            print(f"  ERROR {path}: {e}", file=sys.stderr)
            conn.rollback()

    conn.close()
    print(f"\nDone. {total_rows} rows inserted across {total_files - skipped} files. {skipped} skipped.")


if __name__ == "__main__":
    main()
