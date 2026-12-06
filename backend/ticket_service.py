"""需求卡列表、新建、编辑与状态机。"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

TICKET_TYPES = (
    "破损理赔",
    "丢件理赔",
    "退款申诉",
    "查件求助",
    "时效咨询",
    "运费争议",
    "功能诉求",
    "流程优化",
    "转人工跟进",
    "其他",
)
TICKET_SOURCES = ("客服会话", "销售反馈", "内部发现", "客户邮件", "其他")
PRIORITIES = ("Must", "Should", "Could", "Won't")
TICKET_STATUSES = ("待确认", "处理中", "已上线", "已驳回")
NEXT_STATUS = {
    "待确认": ("处理中", "已驳回"),
    "处理中": ("已上线", "已驳回"),
    "已上线": (),
    "已驳回": (),
}


class TicketError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


@dataclass(frozen=True)
class TicketFilters:
    type: str | None = None
    status: str | None = None
    priority: str | None = None
    source: str | None = None
    q: str | None = None
    owner: str | None = None


def ticket_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    keys = row.keys()
    video = None
    if "video_json" in keys and row["video_json"]:
        try:
            video = json.loads(row["video_json"])
        except json.JSONDecodeError:
            video = None
    return {
        "id": row["id"],
        "type": row["type"],
        "source": row["source"],
        "description": row["description"],
        "priority": row["priority"],
        "status": row["status"],
        "owner": row["owner"],
        "confirmed_at": row["confirmed_at"] if "confirmed_at" in keys else None,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"] if "updated_at" in keys else row["created_at"],
        "videoAnalysis": video,
        "hasVideoAnalysis": bool(video),
    }


def _require_text(value: str | None, field: str) -> str:
    trimmed = (value or "").strip()
    if not trimmed:
        raise TicketError(400, f"{field} 不能为空")
    return trimmed


def list_tickets(conn: sqlite3.Connection, filters: TicketFilters) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[str] = []

    if filters.type:
        if filters.type not in TICKET_TYPES:
            raise TicketError(400, "类型取值不合法")
        clauses.append("type = ?")
        params.append(filters.type)

    if filters.status:
        if filters.status not in TICKET_STATUSES:
            raise TicketError(400, "状态取值不合法")
        clauses.append("status = ?")
        params.append(filters.status)

    if filters.priority:
        if filters.priority not in PRIORITIES:
            raise TicketError(400, "优先级取值不合法")
        clauses.append("priority = ?")
        params.append(filters.priority)

    if filters.source:
        if filters.source not in TICKET_SOURCES:
            raise TicketError(400, "来源取值不合法")
        clauses.append("source = ?")
        params.append(filters.source)

    if filters.q and filters.q.strip():
        like = f"%{filters.q.strip()}%"
        clauses.append("(description LIKE ? OR owner LIKE ? OR type LIKE ?)")
        params.extend([like, like, like])

    if filters.owner and filters.owner.strip():
        clauses.append("owner = ?")
        params.append(filters.owner.strip())

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"SELECT * FROM tickets {where} ORDER BY id DESC",
        params,
    ).fetchall()
    return [ticket_to_dict(row) for row in rows]


def get_ticket(conn: sqlite3.Connection, ticket_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    if row is None:
        raise TicketError(404, "需求卡不存在")
    return ticket_to_dict(row)


def create_ticket(conn: sqlite3.Connection, body: dict[str, Any]) -> dict[str, Any]:
    if "status" in body:
        raise TicketError(400, "创建时状态固定为待确认，请勿传 status")

    ticket_type = _require_text(
        body.get("type") if isinstance(body.get("type"), str) else None,
        "类型",
    )
    source = _require_text(
        body.get("source") if isinstance(body.get("source"), str) else None,
        "来源",
    )
    description = _require_text(
        body.get("description") if isinstance(body.get("description"), str) else None,
        "描述",
    )
    priority = _require_text(
        body.get("priority") if isinstance(body.get("priority"), str) else None,
        "优先级",
    )
    owner = _require_text(
        body.get("owner") if isinstance(body.get("owner"), str) else None,
        "负责人",
    )

    if ticket_type not in TICKET_TYPES:
        raise TicketError(400, "类型取值不合法")
    if source not in TICKET_SOURCES:
        raise TicketError(400, "来源取值不合法")
    if priority not in PRIORITIES:
        raise TicketError(400, "优先级取值不合法")

    cur = conn.execute(
        """
        INSERT INTO tickets (type, source, description, priority, status, owner)
        VALUES (?, ?, ?, ?, '待确认', ?)
        """,
        (ticket_type, source, description, priority, owner),
    )
    conn.commit()
    return get_ticket(conn, int(cur.lastrowid))


def update_ticket(conn: sqlite3.Connection, ticket_id: int, body: dict[str, Any]) -> dict[str, Any]:
    if "status" in body:
        raise TicketError(400, "请用状态接口改状态，勿在编辑里传 status")
    get_ticket(conn, ticket_id)

    ticket_type = _require_text(
        body.get("type") if isinstance(body.get("type"), str) else None,
        "类型",
    )
    source = _require_text(
        body.get("source") if isinstance(body.get("source"), str) else None,
        "来源",
    )
    description = _require_text(
        body.get("description") if isinstance(body.get("description"), str) else None,
        "描述",
    )
    priority = _require_text(
        body.get("priority") if isinstance(body.get("priority"), str) else None,
        "优先级",
    )
    owner = _require_text(
        body.get("owner") if isinstance(body.get("owner"), str) else None,
        "负责人",
    )
    if ticket_type not in TICKET_TYPES:
        raise TicketError(400, "类型取值不合法")
    if source not in TICKET_SOURCES:
        raise TicketError(400, "来源取值不合法")
    if priority not in PRIORITIES:
        raise TicketError(400, "优先级取值不合法")

    conn.execute(
        """
        UPDATE tickets
        SET type = ?, source = ?, description = ?, priority = ?, owner = ?,
            updated_at = datetime('now', 'localtime')
        WHERE id = ?
        """,
        (ticket_type, source, description, priority, owner, ticket_id),
    )
    conn.commit()
    return get_ticket(conn, ticket_id)


def transition_ticket(
    conn: sqlite3.Connection,
    ticket_id: int,
    next_status_raw: str | None,
) -> dict[str, Any]:
    next_status = _require_text(next_status_raw, "状态")
    if next_status not in TICKET_STATUSES:
        raise TicketError(400, "状态取值不合法")

    row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    if row is None:
        raise TicketError(404, "需求卡不存在")

    current = row["status"]
    allowed = NEXT_STATUS[current]
    if next_status not in allowed:
        raise TicketError(400, f"非法状态迁移：{current} → {next_status}")

    confirmed_sql = ""
    params: list[Any] = [next_status]
    if current == "待确认" and next_status in ("处理中", "已驳回"):
        confirmed_sql = ", confirmed_at = datetime('now', 'localtime')"
    params.append(ticket_id)

    conn.execute(
        f"""
        UPDATE tickets
        SET status = ?, updated_at = datetime('now', 'localtime'){confirmed_sql}
        WHERE id = ?
        """,
        params,
    )
    conn.commit()
    return get_ticket(conn, ticket_id)


def attach_video_analysis(
    conn: sqlite3.Connection,
    ticket_id: int,
    video_payload: dict[str, Any],
) -> dict[str, Any]:
    """把多模态视频参考结论挂到需求卡，供人工点开核对。"""
    get_ticket(conn, ticket_id)
    conn.execute(
        """
        UPDATE tickets
        SET video_json = ?, updated_at = datetime('now', 'localtime')
        WHERE id = ?
        """,
        (json.dumps(video_payload, ensure_ascii=False), ticket_id),
    )
    conn.commit()
    return get_ticket(conn, ticket_id)
