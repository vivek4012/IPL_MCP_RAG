from db import fetch_all


BLOCKED = ("insert", "update", "delete", "drop", "truncate", "alter", "create", "grant", "revoke")


def execute_query(sql: str) -> list[dict]:
    """
    Run an arbitrary read-only SELECT query against ipl_db.
    Rejects any statement that contains DML/DDL keywords.
    """
    normalised = sql.strip().lower()
    for keyword in BLOCKED:
        if keyword in normalised:
            return [{"error": f"Statement contains disallowed keyword: '{keyword}'. Only SELECT queries are permitted."}]

    if not normalised.startswith("select"):
        return [{"error": "Only SELECT statements are allowed."}]

    try:
        return fetch_all(sql)
    except Exception as exc:
        return [{"error": str(exc)}]
