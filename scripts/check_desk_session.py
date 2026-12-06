import sqlite3
from pathlib import Path

from backend.session_service import log_desk_session

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "db" / "app.db"


def main() -> None:
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row

    # 模拟：纯咨询 → 不建卡
    log_desk_session(
        conn,
        query="保价和普通件有啥区别",
        intent="handbook",
        engine="rules",
        ticket_id=None,
    )

    # 模拟：要改功能 → 建卡（这里先写死一个已存在的 ticket id，没有就先查一张）
    row = conn.execute("SELECT id FROM tickets ORDER BY id DESC LIMIT 1").fetchone()
    tid = row["id"] if row else None
    log_desk_session(
        conn,
        query="希望小程序能改派送时间",
        intent="ticket",
        engine="rules",
        ticket_id=tid,
    )

    print("当前 desk_sessions：")
    for r in conn.execute(
        "SELECT id, query, intent, engine, ticket_id, created_at FROM desk_sessions ORDER BY id"
    ):
        print(dict(r))

    conn.close()


if __name__ == "__main__":
    main()