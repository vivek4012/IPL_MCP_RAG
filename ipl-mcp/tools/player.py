from db import fetch_all, fetch_one


def get_player_batting_stats(player_name: str) -> dict:
    """Career batting stats for a player: runs, balls, average, strike rate, 50s, 100s."""
    row = fetch_one(
        """
        SELECT
            batsman,
            COUNT(DISTINCT match_id)                                        AS matches,
            SUM(batsman_runs)                                               AS total_runs,
            COUNT(*)                                                        AS balls_faced,
            ROUND(AVG(batsman_runs) FILTER (WHERE is_wide = false AND is_no_ball = false) * 100, 2) AS strike_rate,
            COUNT(DISTINCT match_id) FILTER (
                WHERE match_id IN (
                    SELECT match_id FROM deliveries
                    WHERE batsman = d.batsman
                    GROUP BY match_id
                    HAVING SUM(batsman_runs) >= 50
                )
            )                                                               AS fifties,
            COUNT(DISTINCT match_id) FILTER (
                WHERE match_id IN (
                    SELECT match_id FROM deliveries
                    WHERE batsman = d.batsman
                    GROUP BY match_id
                    HAVING SUM(batsman_runs) >= 100
                )
            )                                                               AS hundreds
        FROM deliveries d
        WHERE LOWER(batsman) = LOWER(%s)
        GROUP BY batsman
        """,
        (player_name,),
    )
    return row or {"error": f"No batting data found for '{player_name}'"}


def get_player_bowling_stats(player_name: str) -> dict:
    """Career bowling stats: wickets, economy, average, strike rate."""
    row = fetch_one(
        """
        SELECT
            bowler,
            COUNT(DISTINCT match_id)                                AS matches,
            COUNT(*) FILTER (WHERE is_wide = false AND is_no_ball = false) AS balls_bowled,
            SUM(batsman_runs + extras)                              AS runs_conceded,
            COUNT(*) FILTER (
                WHERE dismissal_kind IS NOT NULL
                  AND dismissal_kind NOT IN ('run out', 'retired hurt', 'retired out', 'obstructing the field')
            )                                                       AS wickets,
            ROUND(
                SUM(batsman_runs + extras)::numeric /
                NULLIF(COUNT(*) FILTER (WHERE is_wide = false AND is_no_ball = false), 0) * 6,
                2
            )                                                       AS economy
        FROM deliveries
        WHERE LOWER(bowler) = LOWER(%s)
        GROUP BY bowler
        """,
        (player_name,),
    )
    return row or {"error": f"No bowling data found for '{player_name}'"}


def get_player_profile(player_name: str) -> dict:
    """Profile info: batting style, bowling style, keeper status."""
    row = fetch_one(
        """
        SELECT player_name, player_full_name, bat_style, bowl_style, is_keeper
        FROM players
        WHERE LOWER(player_name) = LOWER(%s)
           OR LOWER(player_full_name) = LOWER(%s)
        """,
        (player_name, player_name),
    )
    return row or {"error": f"Player '{player_name}' not found"}


def get_top_run_scorers(season: str | None = None, limit: int = 10) -> list[dict]:
    """Top run scorers overall or for a specific season."""
    if season:
        rows = fetch_all(
            """
            SELECT batsman, SUM(batsman_runs) AS runs, COUNT(DISTINCT match_id) AS matches
            FROM deliveries
            WHERE EXTRACT(YEAR FROM date)::text = %s OR date IN (
                SELECT date FROM matches WHERE season = %s
            )
            GROUP BY batsman
            ORDER BY runs DESC
            LIMIT %s
            """,
            (season, season, limit),
        )
    else:
        rows = fetch_all(
            """
            SELECT batsman, SUM(batsman_runs) AS runs, COUNT(DISTINCT match_id) AS matches
            FROM deliveries
            GROUP BY batsman
            ORDER BY runs DESC
            LIMIT %s
            """,
            (limit,),
        )
    return rows


def get_top_wicket_takers(season: str | None = None, limit: int = 10) -> list[dict]:
    """Top wicket takers overall or for a specific season."""
    if season:
        rows = fetch_all(
            """
            SELECT bowler,
                   COUNT(*) AS wickets,
                   COUNT(DISTINCT match_id) AS matches
            FROM deliveries
            WHERE dismissal_kind IS NOT NULL
              AND dismissal_kind NOT IN ('run out', 'retired hurt', 'retired out', 'obstructing the field')
              AND (EXTRACT(YEAR FROM date)::text = %s OR date IN (
                  SELECT date FROM matches WHERE season = %s
              ))
            GROUP BY bowler
            ORDER BY wickets DESC
            LIMIT %s
            """,
            (season, season, limit),
        )
    else:
        rows = fetch_all(
            """
            SELECT bowler,
                   COUNT(*) AS wickets,
                   COUNT(DISTINCT match_id) AS matches
            FROM deliveries
            WHERE dismissal_kind IS NOT NULL
              AND dismissal_kind NOT IN ('run out', 'retired hurt', 'retired out', 'obstructing the field')
            GROUP BY bowler
            ORDER BY wickets DESC
            LIMIT %s
            """,
            (limit,),
        )
    return rows
