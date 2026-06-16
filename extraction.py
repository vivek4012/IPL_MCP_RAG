"""
Transform Script — IPL Commentary ETL (newestscrape ESPN format)
Reads raw JSON files from newestscrape/ipl_commentary/
Extracts ball-level chunks with metadata
Saves as processed_chunks.jsonl (one chunk per line)

Usage:
    python extraction.py --file newestscrape/ipl_commentary/2026/match_1527674.json
    python extraction.py --input_dir newestscrape/ipl_commentary --output processed_chunks.jsonl
    python extraction.py --input_dir newestscrape/ipl_commentary --output processed_chunks.jsonl --seasons 2024 2025
"""

import json
import argparse
from pathlib import Path

# ── PHASE MAP ─────────────────────────────────────────────────────────────────

PHASE_MAP = {
    range(0, 6):   "powerplay",
    range(6, 15):  "middle",
    range(15, 20): "death",
}

def get_phase(over_0indexed: int) -> str:
    for r, phase in PHASE_MAP.items():
        if over_0indexed in r:
            return phase
    return "death"  # super over / extra overs


# ── PLAY TYPE IDs ─────────────────────────────────────────────────────────────
# From ESPN format: playType.id → meaning
# 3=four, 4=six, 6=wide, 9=out, 10=no ball

_FOUR_ID    = "3"
_SIX_ID     = "4"
_WIDE_ID    = "6"
_WICKET_ID  = "9"
_NOBALL_IDS = {"10", "11"}  # no ball variants


# ── BUILD BALL CHUNK ──────────────────────────────────────────────────────────

def build_ball_chunk(entry: dict, match_id: int, year: int, match_stage: str) -> dict | None:
    text = (entry.get("text") or "").strip()
    if not text:
        return None

    over = entry.get("over") or {}
    innings = entry.get("innings") or {}
    play_type_id = str((entry.get("playType") or {}).get("id", ""))

    over_number = over.get("number")  # 1-indexed
    if over_number is None:
        return None
    over_0 = over_number - 1
    ball_num = over.get("ball")
    inning = innings.get("number")

    bowler_info  = entry.get("bowler") or {}
    batsman_info = entry.get("batsman") or {}
    team_info    = entry.get("team") or {}

    bowler  = (bowler_info.get("athlete") or {}).get("name", "")
    batsman = (batsman_info.get("athlete") or {}).get("name", "")
    batting_team = team_info.get("name", "")

    # Bowling team comes from bowler's team field
    bowling_team = ((bowler_info.get("team") or {}).get("name", ""))

    return {
        "text":          text,
        "match_id":      match_id,
        "season":        int(year),
        "match_stage":   match_stage,
        "inning":        inning,
        "over":          over_0,
        "ball":          ball_num,
        "phase":         get_phase(over_0),
        "batting_team":  batting_team,
        "bowling_team":  bowling_team,
        "bowler":        bowler,
        "batsman":       batsman,
        "is_four":       play_type_id == _FOUR_ID,
        "is_six":        play_type_id == _SIX_ID,
        "is_wicket":     play_type_id == _WICKET_ID,
        "is_wide":       play_type_id == _WIDE_ID,
        "is_no_ball":    play_type_id in _NOBALL_IDS,
    }


# ── INFER MATCH STAGE ─────────────────────────────────────────────────────────

def infer_match_stage(title: str) -> str:
    t = (title or "").lower()
    if "final" in t:
        return "final"
    if "qualifier" in t:
        return "qualifier"
    if "eliminator" in t:
        return "eliminator"
    return "league"


# ── PROCESS ONE MATCH FILE ────────────────────────────────────────────────────

def process_match_file(filepath: Path) -> list[dict]:
    with open(filepath) as f:
        data = json.load(f)

    match_id    = data["match_id"]
    year        = data["year"]
    match_stage = infer_match_stage(data.get("title", ""))

    chunks = []
    for entries in data.get("innings", {}).values():
        if not entries:
            continue
        for entry in entries:
            chunk = build_ball_chunk(entry, match_id, year, match_stage)
            if chunk:
                chunks.append(chunk)

    return chunks


# ── MAIN ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file",       default=None,                          help="Process a single match JSON file")
    parser.add_argument("--input_dir",  default="newestscrape/ipl_commentary", help="Root directory with year subdirs")
    parser.add_argument("--output",     default="processed_chunks.jsonl",      help="Output JSONL file")
    parser.add_argument("--seasons",    nargs="*", type=str,                   help="Only process these seasons e.g. 2023 2024")
    args = parser.parse_args()

    if args.file:
        chunks = process_match_file(Path(args.file))
        for chunk in chunks:
            print(json.dumps(chunk, indent=2))
        print(f"\n--- {len(chunks)} ball chunks extracted ---")
        return

    input_dir   = Path(args.input_dir)
    output_path = Path(args.output)

    all_files = []
    for year_dir in sorted(input_dir.iterdir()):
        if not year_dir.is_dir():
            continue
        if args.seasons and year_dir.name not in args.seasons:
            continue
        for f in sorted(year_dir.glob("match_*.json")):
            all_files.append((year_dir.name, f))

    print(f"Found {len(all_files)} match files")

    total_chunks = 0
    errors = 0

    with open(output_path, "w") as out:
        for i, (year, filepath) in enumerate(all_files):
            try:
                chunks = process_match_file(filepath)
                for chunk in chunks:
                    out.write(json.dumps(chunk) + "\n")
                total_chunks += len(chunks)

                if (i + 1) % 50 == 0:
                    print(f"  [{i+1}/{len(all_files)}] {year} | {filepath.name} → {len(chunks)} chunks | total: {total_chunks}")

            except Exception as e:
                errors += 1
                print(f"  ERROR {filepath.name}: {e}")

    print(f"\nDone!")
    print(f"  matches processed : {len(all_files) - errors}")
    print(f"  total chunks      : {total_chunks}")
    print(f"  errors            : {errors}")
    print(f"  output            : {output_path}")


if __name__ == "__main__":
    main()
