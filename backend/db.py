from __future__ import annotations

import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "app.db"

CS_ROSTER = (
    ("cs1", "客服一"),
    ("cs2", "客服二"),
    ("cs3", "客服三"),
)
PM_USER = ("pm", "产品")
_CS_PASSWORD = os.getenv("DEMO_CS_PASSWORD", "change-me")
_PM_PASSWORD = os.getenv("DEMO_PM_PASSWORD", "change-me")


def _ensure_meta(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_meta (
          key TEXT PRIMARY KEY,
          value TEXT NOT NULL
        )
        """
    )


def _meta_get(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
    return None if row is None else str(row["value"])


def _meta_set(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        """
        INSERT INTO app_meta (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (key, value),
    )


def _ensure_migrations(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(desk_sessions)").fetchall()}
    if cols and "agent" not in cols:
        conn.execute(
            "ALTER TABLE desk_sessions ADD COLUMN agent TEXT NOT NULL DEFAULT 'cs'"
        )

    ticket_cols = {r[1] for r in conn.execute("PRAGMA table_info(tickets)").fetchall()}
    if ticket_cols and "video_json" not in ticket_cols:
        conn.execute("ALTER TABLE tickets ADD COLUMN video_json TEXT")

    conn.execute(
        """
        DELETE FROM knowledge_articles
        WHERE title LIKE '%PM手册%' OR source LIKE '%手册-测试%' OR content LIKE '%仅PM可写%'
        """
    )

    _ensure_meta(conn)
    if _meta_get(conn, "roster") != "v3_zhangling":
        # 仅在首次写入花名册时建本地演示账号；密码来自环境变量，仓库不放真实口令
        conn.execute("DELETE FROM sessions")
        conn.execute("DELETE FROM users")
        for username, display in CS_ROSTER:
            conn.execute(
                """
                INSERT INTO users (username, display_name, role, password)
                VALUES (?, ?, 'cs', ?)
                """,
                (username, display, _CS_PASSWORD),
            )
        conn.execute(
            """
            INSERT INTO users (username, display_name, role, password)
            VALUES (?, ?, 'pm', ?)
            """,
            (*PM_USER, _PM_PASSWORD),
        )

        # 清空聊天（客服台 + 模拟窗共用）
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
              ticket_id INTEGER
            )
            """
        )
        conn.execute("DELETE FROM chat_messages")
        conn.execute("DELETE FROM chat_threads")
        conn.execute("DELETE FROM tickets")
        conn.execute("DELETE FROM desk_sessions")

        _meta_set(conn, "roster", "v3_zhangling")

    # 种子短文对客口径（口语化；meta 升级时强制覆盖）
    longer = {
        "破损如何申请": (
            "【适用】客户明确破损、丢失、短少或要求办理赔偿。\n\n"
            "【对客口径】\n真的很抱歉箱子成这样了，给您添麻烦了。\n"
            "方便的话拍一段大概十五秒的拆箱小视频发我："
            "先拍外包装全貌，再拍开箱过程，最后拍到内件损坏处，连续拍清楚就行。"
            "有运单号也请一并发我。我先安排同事接手核对，有结论马上跟您说。\n\n"
            "【红线】不对客承诺必赔、不报死金额、不对客说建卡。"
        ),
        "时效咨询口径": (
            "【适用】询问一般几天到、会否晚点（尚未主张赔偿）。\n\n"
            "【对客口径】\n理解您关心时效。到达时间以承运商轨迹与运单约定为准，"
            "不能口头保证必准时或必晚点。有运单号时先查节点再告诉您。"
        ),
        "运费核对说明": (
            "【适用】运费争议、计费核对。\n\n"
            "【对客口径】\n理解您想核对清楚。运费以计费规则与系统记录为准；"
            "有出入可发运单号，安排同事按明细核实后再跟您说。不现场口头改价。"
        ),
        "保价差价说明": (
            "【适用】只咨询保价与未保价差异（尚未办赔）。\n\n"
            "【对客口径】\n保过价的一般按保价约定；没保价的结合运单约定，"
            "不好用一个数字概括。若已丢损要办赔，再切赔偿流程。"
        ),
    }
    seed_tone = _meta_get(conn, "seed_tone")
    force_seed = seed_tone != "v2_oral"
    for title, content in longer.items():
        row = conn.execute(
            "SELECT id, content FROM knowledge_articles WHERE title = ?",
            (title,),
        ).fetchone()
        if not row:
            continue
        if force_seed or len(str(row["content"] or "")) < 80:
            conn.execute(
                "UPDATE knowledge_articles SET content = ? WHERE id = ?",
                (content, row["id"]),
            )
    if force_seed:
        _meta_set(conn, "seed_tone", "v2_oral")
    conn.commit()


def list_cs_agents(conn: sqlite3.Connection) -> list[dict[str, str]]:
    rows = conn.execute(
        """
        SELECT username, display_name FROM users
        WHERE role = 'cs'
        ORDER BY id ASC
        """
    ).fetchall()
    if rows:
        return [{"username": r["username"], "displayName": r["display_name"]} for r in rows]
    return [{"username": u, "displayName": n} for u, n in CS_ROSTER]


def pick_cs_owner(conn: sqlite3.Connection) -> str:
    """自动建卡时轮询分给一线客服（按已有卡数量最少的）。"""
    agents = list_cs_agents(conn)
    if not agents:
        return "客服一"
    best = agents[0]["displayName"]
    best_n = 10**9
    for a in agents:
        n = conn.execute(
            "SELECT COUNT(*) AS c FROM tickets WHERE owner = ?",
            (a["displayName"],),
        ).fetchone()["c"]
        if int(n) < best_n:
            best_n = int(n)
            best = a["displayName"]
    return best


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        _ensure_migrations(conn)
    except sqlite3.Error:
        pass
    return conn
