"""
Audit newestscrape/ipl_commentary against ipl_match_ids_by_year.json and the DB.

Checks:
  1. Missing files — match IDs in JSON with no scraped file
  2. Empty innings — file exists but innings 1 or 2 has 0 balls
  3. Ball count mismatch — file has fewer balls than DB for that (match, inning)

Usage:
    python audit.py
"""

import json
import glob
import sys
from pathlib import Path
from collections import defaultdict

import psycopg2

BASE      = Path(__file__).parent
IDS_FILE  = BASE / "ipl_match_ids_by_year.json"
COMM_DIR  = BASE / "ipl_commentary"

DB = dict(host="localhost", port=5432, dbname="ipl_db", user="postgres", password="postgres")


def load_match_ids() -> dict[str, list[int]]:
    with open(IDS_FILE) as f:
        raw = json.load(f)
    return {yr: [int(x) for x in ids] for yr, ids in raw.items()}


def scraped_files() -> dict[int, Path]:
    """Return {match_id: path} for all scraped JSON files."""
    result = {}
    for path in COMM_DIR.rglob("match_*.json"):
        try:
            mid = int(path.stem.replace("match_", ""))
            result[mid] = path
        except ValueError:
            pass
    return result


def db_ball_counts() -> dict[tuple[int, int], int]:
    """Return {(match_id, inning): ball_count} from deliveries table."""
    conn = psycopg2.connect(**DB)
    cur = conn.cursor()
    cur.execute("""
        SELECT match_id, inning, COUNT(*) AS balls
        FROM deliveries
        GROUP BY match_id, inning
    """)
    result = {(row[0], row[1]): row[2] for row in cur.fetchall()}
    conn.close()
    return result


def count_balls_in_file(path: Path) -> dict[int, int]:
    """Return {inning_number: ball_count} for a scraped file."""
    with open(path) as f:
        data = json.load(f)
    counts = {}
    innings = data.get("innings", {})
    for key, entries in innings.items():
        if not entries:
            counts[int(key)] = 0
            continue
        # group by actual innings number from the entry (not the key)
        per_inning = defaultdict(int)
        for e in entries:
            inn_num = e.get("innings", {}).get("number", int(key))
            per_inning[inn_num] += 1
        for inn_num, cnt in per_inning.items():
            counts[inn_num] = counts.get(inn_num, 0) + cnt
    return counts


def main():
    print("Loading match IDs ...")
    by_year   = load_match_ids()
    all_ids   = {mid for ids in by_year.values() for mid in ids}
    files     = scraped_files()
    db_counts = db_ball_counts()

    print(f"Expected matches : {len(all_ids)}")
    print(f"Scraped files    : {len(files)}")
    print()

    missing_files   = []
    empty_innings   = []
    short_innings   = []

    for yr, ids in sorted(by_year.items()):
        for mid in ids:
            if mid not in files:
                missing_files.append((yr, mid))
                continue

            file_counts = count_balls_in_file(files[mid])

            # Check both innings expected from DB
            for inning in [1, 2]:
                db_n  = db_counts.get((mid, inning))
                got_n = file_counts.get(inning, 0)

                if got_n == 0:
                    empty_innings.append((yr, mid, inning, db_n or "?"))
                elif db_n and got_n < db_n:
                    pct = got_n / db_n * 100
                    short_innings.append((yr, mid, inning, got_n, db_n, f"{pct:.0f}%"))

    # ── Report ────────────────────────────────────────────────────────────────
    print(f"{'='*60}")
    print(f"MISSING FILES: {len(missing_files)}")
    print(f"{'='*60}")
    if missing_files:
        for yr, mid in missing_files:
            print(f"  {yr}  match_{mid}")
    else:
        print("  None — all files present ✅")

    print()
    print(f"{'='*60}")
    print(f"EMPTY INNINGS (0 balls scraped): {len(empty_innings)}")
    print(f"{'='*60}")
    if empty_innings:
        for yr, mid, inn, db_n in empty_innings:
            print(f"  {yr}  match_{mid}  innings={inn}  (DB has {db_n} balls)")
    else:
        print("  None ✅")

    print()
    print(f"{'='*60}")
    print(f"SHORT INNINGS (scraped < DB ball count): {len(short_innings)}")
    print(f"{'='*60}")
    if short_innings:
        for yr, mid, inn, got, exp, pct in short_innings:
            print(f"  {yr}  match_{mid}  innings={inn}  got={got}  expected={exp}  ({pct})")
    else:
        print("  None ✅")

    print()
    total_issues = len(missing_files) + len(empty_innings) + len(short_innings)
    print(f"Total issues: {total_issues}")


if __name__ == "__main__":
    main()
