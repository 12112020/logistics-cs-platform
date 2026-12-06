from __future__ import annotations

import sqlite3

ALLOWED_INTENTS = ("handbook", "ticket", "both")


def log_desk_session(
    conn: sqlite3.Connection,
    *,
    query: str,
    intent: str,
    engine: str = "rules",
    ticket_id: int | None = None,
    source: str = "客服会话",
    agent: str = "cs",
) -> None:
    if intent not in ALLOWED_INTENTS:
        raise ValueError(f"intent 不合法: {intent}")

    conn.execute(
        """
        INSERT INTO desk_sessions (query, intent, engine, source, ticket_id, agent)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (query.strip(), intent, engine, source, ticket_id, agent or "cs"),
    )
    conn.commit()