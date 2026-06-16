import json
import requests
import time
from pathlib import Path

MATCH_IDS_FILE = "ipl_match_ids_by_year.json"
OUTPUT_DIR = Path("ipl_commentary")

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.espncricinfo.com",
    "Referer": "https://www.espncricinfo.com/",
})

BASE_URL = "https://site.web.api.espn.com/apis/site/v2/sports/cricket/8048/playbyplay"


def fetch_innings(match_id: int, period: int):
    page = 1
    all_items = []

    while True:
        params = {
            "contentorigin": "espn",
            "event": match_id,
            "period": period,
            "page": page,
        }

        try:
            r = session.get(BASE_URL, params=params, timeout=20)
            r.raise_for_status()

            data = r.json()
            commentary = data.get("commentary", {})

            page_count = commentary.get("pageCount", 1)
            items = commentary.get("items", [])

            all_items.extend(items)

            print(
                f"    Period {period}: page {page}/{page_count} "
                f"({len(items)} items)"
            )

            if page >= page_count:
                break

            page += 1
            time.sleep(0.5)

        except Exception as e:
            print(
                f"    Error fetching match={match_id} "
                f"period={period} page={page}: {e}"
            )
            break

    return all_items


def fetch_match_commentary(match_id: int):
    return {
        "1": fetch_innings(match_id, 1),
        "2": fetch_innings(match_id, 2),
    }


def already_scraped(filepath: Path):
    return filepath.exists()


def main():
    OUTPUT_DIR.mkdir(exist_ok=True)

    with open(MATCH_IDS_FILE, "r") as f:
        matches_by_year = json.load(f)

    for year, match_ids in sorted(matches_by_year.items()):
        print(f"\n{'=' * 60}")
        print(f"IPL {year}")
        print(f"{'=' * 60}")

        year_dir = OUTPUT_DIR / year
        year_dir.mkdir(exist_ok=True)

        for idx, match_id in enumerate(match_ids, start=1):
            output_file = year_dir / f"match_{match_id}.json"

            if already_scraped(output_file):
                print(
                    f"[{idx}/{len(match_ids)}] "
                    f"Skipping {match_id} (already exists)"
                )
                continue

            print(
                f"\n[{idx}/{len(match_ids)}] "
                f"Fetching match {match_id}"
            )

            try:
                innings = fetch_match_commentary(match_id)

                total_items = (
                    len(innings["1"]) +
                    len(innings["2"])
                )

                output = {
                    "match_id": match_id,
                    "year": year,
                    "total_items": total_items,
                    "innings": innings,
                }

                with open(output_file, "w") as f:
                    json.dump(output, f, indent=2)

                print(
                    f"  Saved {output_file.name} "
                    f"({total_items} commentary items)"
                )

                time.sleep(1)

            except Exception as e:
                print(f"  Failed match {match_id}: {e}")

        print(f"Finished IPL {year}")


if __name__ == "__main__":
    main()