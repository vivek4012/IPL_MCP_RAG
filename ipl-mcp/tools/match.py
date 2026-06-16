from db import fetch_all, fetch_one


def get_match_summary(match_id: int) -> dict:
    """Full summary of a match: teams, venue, result, player of match."""
    row = fetch_one(
        """
        SELECT match_id, season, date, venue, city,
               team1, team2, toss_winner, toss_decision,
               winner, winner_runs, winner_wickets,
               player_of_match, method, outcome, match_stage
        FROM matches
        WHERE match_id = %s
        """,
        (match_id,),
    )
    return row or {"error": f"Match {match_id} not found"}


def get_matches_by_season(season: str) -> list[dict]:
    """All matches in a given IPL season."""
    return fetch_all(
        """
        SELECT match_id, date, venue, team1, team2, winner, player_of_match
        FROM matches
        WHERE season = %s
        ORDER BY date
        """,
        (season,),
    )


def get_matches_between_teams(team1: str, team2: str) -> list[dict]:
    """Head-to-head matches between two teams."""
    return fetch_all(
        """
        SELECT match_id, season, date, venue,
               team1, team2, winner, winner_runs, winner_wickets, player_of_match
        FROM matches
        WHERE (LOWER(team1) LIKE LOWER(%s) AND LOWER(team2) LIKE LOWER(%s))
           OR (LOWER(team1) LIKE LOWER(%s) AND LOWER(team2) LIKE LOWER(%s))
        ORDER BY date
        """,
        (f"%{team1}%", f"%{team2}%", f"%{team2}%", f"%{team1}%"),
    )


def get_match_scorecard(match_id: int) -> dict:
    """Innings-level scorecard: runs per batting team per over summary."""
    innings = fetch_all(
        """
        SELECT inning, batting_team, bowling_team,
               SUM(batsman_runs + extras) AS total_runs,
               COUNT(*) FILTER (
                   WHERE dismissal_kind IS NOT NULL
                     AND dismissal_kind NOT IN ('run out','retired hurt','retired out','obstructing the field')
               ) AS wickets
        FROM deliveries
        WHERE match_id = %s
        GROUP BY inning, batting_team, bowling_team
        ORDER BY inning
        """,
        (match_id,),
    )

    batting_details = fetch_all(
        """
        SELECT inning, batsman,
               SUM(batsman_runs) AS runs,
               COUNT(*) FILTER (WHERE is_wide = false AND is_no_ball = false) AS balls,
               MAX(dismissal_kind) AS dismissal
        FROM deliveries
        WHERE match_id = %s
        GROUP BY inning, batsman
        ORDER BY inning, runs DESC
        """,
        (match_id,),
    )

    return {"innings_summary": innings, "batting": batting_details}


def get_season_winners() -> list[dict]:
    """IPL season champions across all years."""
    return fetch_all(
        """
        SELECT season, winner, venue, date
        FROM matches
        WHERE match_stage IN ('Final', 'final')
        ORDER BY season
        """
    )


def get_player_of_match_leaders(limit: int = 10) -> list[dict]:
    """Players with most Player of the Match awards."""
    return fetch_all(
        """
        SELECT player_of_match, COUNT(*) AS awards
        FROM matches
        WHERE player_of_match IS NOT NULL
        GROUP BY player_of_match
        ORDER BY awards DESC
        LIMIT %s
        """,
        (limit,),
    )
