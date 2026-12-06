"""跨窗口会话：模拟顾客程序与客服台共用。无预置顾客，新增后才出现。"""

from __future__ import annotations

import json
import sqlite3
from typing import Any


def ensure_chat_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_messages (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          customer_id TEXT NOT NULL,
          customer_name TEXT NOT NULL,
          role TEXT NOT NULL,
          text TEXT NOT NULL,
          staff_json TEXT,
          created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_threads (
          customer_id TEXT PRIMARY KEY,
          customer_name TEXT NOT NULL,
          needs_human INTEGER NOT NULL DEFAULT 0,
          taken_over INTEGER NOT NULL DEFAULT 0,
          ticket_id INTEGER,
          agent_last_read_id INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    cols = {
        row[1]
        for row in conn.execute("PRAGMA table_info(chat_threads)").fetchall()
    }
    if "agent_last_read_id" not in cols:
        conn.execute(
            "ALTER TABLE chat_threads ADD COLUMN agent_last_read_id INTEGER NOT NULL DEFAULT 0"
        )
    conn.commit()


def _unread_count(conn: sqlite3.Connection, customer_id: str, last_read_id: int) -> int:
    row = conn.execute(
        """
        SELECT COUNT(*) AS c FROM chat_messages
        WHERE customer_id = ? AND role = 'user' AND id > ?
        """,
        (customer_id, int(last_read_id or 0)),
    ).fetchone()
    return int(row["c"] if row else 0)


def _thread_dict(
    row: sqlite3.Row,
    unread: int = 0,
    *,
    last_message_id: int = 0,
    last_message_at: str | None = None,
) -> dict[str, Any]:
    keys = row.keys()
    return {
        "customerId": row["customer_id"],
        "customerName": row["customer_name"],
        "needsHuman": bool(row["needs_human"]),
        "takenOver": bool(row["taken_over"]),
        "ticketId": row["ticket_id"],
        "unreadCount": int(unread),
        "agentLastReadId": int(row["agent_last_read_id"] or 0)
        if "agent_last_read_id" in keys
        else 0,
        "lastMessageId": int(last_message_id or 0),
        "lastMessageAt": last_message_at,
    }


def list_customers(conn: sqlite3.Connection) -> list[dict[str, str]]:
    """仅返回已有会话的顾客（由模拟窗新增产生）。"""
    ensure_chat_table(conn)
    rows = conn.execute(
        "SELECT customer_id, customer_name FROM chat_threads ORDER BY customer_name"
    ).fetchall()
    return [{"id": r["customer_id"], "name": r["customer_name"]} for r in rows]


def _thread_row(conn: sqlite3.Connection, customer_id: str) -> dict[str, Any] | None:
    ensure_chat_table(conn)
    row = conn.execute(
        """
        SELECT
          t.*,
          (
            SELECT MAX(m.id) FROM chat_messages m
            WHERE m.customer_id = t.customer_id
          ) AS last_message_id,
          (
            SELECT m2.created_at FROM chat_messages m2
            WHERE m2.customer_id = t.customer_id
            ORDER BY m2.id DESC LIMIT 1
          ) AS last_message_at
        FROM chat_threads t
        WHERE t.customer_id = ?
        """,
        (customer_id,),
    ).fetchone()
    if row is None:
        return None
    last_read = int(row["agent_last_read_id"] or 0)
    return _thread_dict(
        row,
        unread=_unread_count(conn, customer_id, last_read),
        last_message_id=int(row["last_message_id"] or 0),
        last_message_at=row["last_message_at"],
    )


def ensure_thread(conn: sqlite3.Connection, customer_id: str, customer_name: str) -> dict[str, Any]:
    ensure_chat_table(conn)
    existing = _thread_row(conn, customer_id)
    if existing:
        return existing
    conn.execute(
        "INSERT INTO chat_threads (customer_id, customer_name) VALUES (?, ?)",
        (customer_id, customer_name),
    )
    conn.commit()
    return {
        "customerId": customer_id,
        "customerName": customer_name,
        "needsHuman": False,
        "takenOver": False,
        "ticketId": None,
        "unreadCount": 0,
        "agentLastReadId": 0,
    }


def list_threads(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    ensure_chat_table(conn)
    # 带上每条会话的最近消息，避免点开清未读后只剩「按姓名」沉底
    rows = conn.execute(
        """
        SELECT
          t.*,
          (
            SELECT MAX(m.id) FROM chat_messages m
            WHERE m.customer_id = t.customer_id
          ) AS last_message_id,
          (
            SELECT m2.created_at FROM chat_messages m2
            WHERE m2.customer_id = t.customer_id
            ORDER BY m2.id DESC LIMIT 1
          ) AS last_message_at
        FROM chat_threads t
        """
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        last_read = int(r["agent_last_read_id"] or 0)
        unread = _unread_count(conn, r["customer_id"], last_read)
        out.append(
            _thread_dict(
                r,
                unread=unread,
                last_message_id=int(r["last_message_id"] or 0),
                last_message_at=r["last_message_at"],
            )
        )
    # 未读优先 → 最近有消息的靠前 → 待人工 → 姓名兜底
    out.sort(
        key=lambda t: (
            -(t.get("unreadCount") or 0),
            -(t.get("lastMessageId") or 0),
            0 if t.get("needsHuman") else 1,
            t.get("customerName") or "",
        )
    )
    return out


def mark_thread_read(conn: sqlite3.Connection, customer_id: str) -> dict[str, Any] | None:
    """客服打开会话：未读清零（记到当前最大消息 id）。"""
    ensure_chat_table(conn)
    row = conn.execute(
        "SELECT MAX(id) AS m FROM chat_messages WHERE customer_id = ?",
        (customer_id,),
    ).fetchone()
    max_id = int(row["m"] or 0)
    conn.execute(
        """
        UPDATE chat_threads
        SET agent_last_read_id = ?
        WHERE customer_id = ?
        """,
        (max_id, customer_id),
    )
    conn.commit()
    return _thread_row(conn, customer_id)


def list_messages(conn: sqlite3.Connection, customer_id: str) -> list[dict[str, Any]]:
    ensure_chat_table(conn)
    rows = conn.execute(
        """
        SELECT id, role, text, staff_json, created_at
        FROM chat_messages
        WHERE customer_id = ?
        ORDER BY id ASC
        """,
        (customer_id,),
    ).fetchall()
    out = []
    for r in rows:
        staff = json.loads(r["staff_json"]) if r["staff_json"] else None
        out.append(
            {
                "id": r["id"],
                "role": r["role"],
                "text": r["text"],
                "at": r["created_at"],
                "staff": staff,
            }
        )
    return out


def append_message(
    conn: sqlite3.Connection,
    *,
    customer_id: str,
    customer_name: str,
    role: str,
    text: str,
    staff: dict[str, Any] | None = None,
) -> None:
    ensure_thread(conn, customer_id, customer_name)
    conn.execute(
        """
        INSERT INTO chat_messages (customer_id, customer_name, role, text, staff_json)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            customer_id,
            customer_name,
            role,
            text,
            json.dumps(staff, ensure_ascii=False) if staff else None,
        ),
    )
    if staff:
        needs = 1 if staff.get("needsHuman") else 0
        ticket_id = staff.get("ticketId")
        conn.execute(
            """
            UPDATE chat_threads
            SET needs_human = CASE WHEN ? = 1 OR needs_human = 1 THEN 1 ELSE 0 END,
                ticket_id = COALESCE(?, ticket_id)
            WHERE customer_id = ?
            """,
            (needs, ticket_id, customer_id),
        )
    conn.commit()


def take_over(conn: sqlite3.Connection, customer_id: str) -> dict[str, Any] | None:
    ensure_chat_table(conn)
    conn.execute(
        """
        UPDATE chat_threads
        SET taken_over = 1, needs_human = 1
        WHERE customer_id = ?
        """,
        (customer_id,),
    )
    conn.commit()
    return _thread_row(conn, customer_id)


def get_thread_by_ticket(conn: sqlite3.Connection, ticket_id: int) -> dict[str, Any] | None:
    ensure_chat_table(conn)
    row = conn.execute(
        "SELECT * FROM chat_threads WHERE ticket_id = ?",
        (ticket_id,),
    ).fetchone()
    if row is None:
        return None
    last_read = int(row["agent_last_read_id"] or 0)
    return _thread_dict(
        row, unread=_unread_count(conn, row["customer_id"], last_read)
    )
