from db import fetch_all, fetch_one


def get_team_win_loss(team_name: str) -> dict:
    """Overall win/loss record for a team."""
    row = fetch_one(
        """
        SELECT
            %s AS team,
            COUNT(*) AS total_matches,
            COUNT(*) FILTER (WHERE LOWER(winner) LIKE LOWER(%s)) AS wins,
            COUNT(*) FILTER (
                WHERE (LOWER(team1) LIKE LOWER(%s) OR LOWER(team2) LIKE LOWER(%s))
                  AND (winner IS NULL OR LOWER(winner) NOT LIKE LOWER(%s))
            ) AS losses
        FROM matches
        WHERE LOWER(team1) LIKE LOWER(%s) OR LOWER(team2) LIKE LOWER(%s)
        """,
        (
            team_name,
            f"%{team_name}%",
            f"%{team_name}%", f"%{team_name}%", f"%{team_name}%",
            f"%{team_name}%", f"%{team_name}%",
        ),
    )
    return row or {"error": f"No data for team '{team_name}'"}


def get_team_season_record(team_name: str, season: str) -> dict:
    """Win/loss for a team in a specific season."""
    row = fetch_one(
        """
        SELECT
            %s AS team, %s AS season,
            COUNT(*) AS total_matches,
            COUNT(*) FILTER (WHERE LOWER(winner) LIKE LOWER(%s)) AS wins
        FROM matches
        WHERE season = %s
          AND (LOWER(team1) LIKE LOWER(%s) OR LOWER(team2) LIKE LOWER(%s))
        """,
        (
            team_name, season,
            f"%{team_name}%",
            season, f"%{team_name}%", f"%{team_name}%",
        ),
    )
    return row or {"error": f"No data for {team_name} in season {season}"}


def get_team_top_batters(team_name: str, limit: int = 5) -> list[dict]:
    """Top run scorers when batting for a team."""
    return fetch_all(
        """
        SELECT batsman, SUM(batsman_runs) AS runs, COUNT(DISTINCT match_id) AS matches
        FROM deliveries
        WHERE LOWER(batting_team) LIKE LOWER(%s)
        GROUP BY batsman
        ORDER BY runs DESC
        LIMIT %s
        """,
        (f"%{team_name}%", limit),
    )


def get_team_top_bowlers(team_name: str, limit: int = 5) -> list[dict]:
    """Top wicket takers when bowling for a team."""
    return fetch_all(
        """
        SELECT bowler, COUNT(*) AS wickets, COUNT(DISTINCT match_id) AS matches
        FROM deliveries
        WHERE LOWER(bowling_team) LIKE LOWER(%s)
          AND dismissal_kind IS NOT NULL
          AND dismissal_kind NOT IN ('run out', 'retired hurt', 'retired out', 'obstructing the field')
        GROUP BY bowler
        ORDER BY wickets DESC
        LIMIT %s
        """,
        (f"%{team_name}%", limit),
    )


def get_all_teams() -> list[dict]:
    """List all teams in the database."""
    return fetch_all("SELECT team_id, team_name FROM teams ORDER BY team_name")


def get_head_to_head(team1: str, team2: str) -> dict:
    """Head-to-head win record between two teams."""
    row = fetch_one(
        """
        SELECT
            COUNT(*) AS total_matches,
            COUNT(*) FILTER (WHERE LOWER(winner) LIKE LOWER(%s)) AS team1_wins,
            COUNT(*) FILTER (WHERE LOWER(winner) LIKE LOWER(%s)) AS team2_wins
        FROM matches
        WHERE (LOWER(team1) LIKE LOWER(%s) AND LOWER(team2) LIKE LOWER(%s))
           OR (LOWER(team1) LIKE LOWER(%s) AND LOWER(team2) LIKE LOWER(%s))
        """,
        (
            f"%{team1}%", f"%{team2}%",
            f"%{team1}%", f"%{team2}%",
            f"%{team2}%", f"%{team1}%",
        ),
    )
    return row or {"error": "No matches found between these teams"}
