"""效果看板：对齐官方 analyticsService 口径。"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from typing import Any

from backend.rule_router import SCENE_LABELS, classify_scene
from backend.ticket_service import TICKET_SOURCES, TICKET_TYPES, TicketError, ticket_to_dict


def _pad(n: int) -> str:
    return str(n).zfill(2)


def _format_day_start(dt: datetime) -> str:
    return f"{dt.year}-{_pad(dt.month)}-{_pad(dt.day)} 00:00:00"


def _day_key(raw: str) -> str:
    return raw[:10]


def _round1(n: float) -> float:
    return round(n * 10) / 10


def _pct(part: int, total: int) -> float | None:
    if total <= 0:
        return None
    return _round1(part / total * 100)


def _hours_between(from_s: str, to_s: str) -> float:
    try:
        start = datetime.fromisoformat(from_s.replace(" ", "T"))
        end = datetime.fromisoformat(to_s.replace(" ", "T"))
    except ValueError:
        return 0.0
    if end < start:
        return 0.0
    return (end - start).total_seconds() / 3600


def _tone_higher(value: float | None, good: float, warn: float) -> str:
    if value is None:
        return "empty"
    if value >= good:
        return "ok"
    if value >= warn:
        return "warn"
    return "bad"


def _tone_lower(value: float | None, good: float, warn: float) -> str:
    if value is None:
        return "empty"
    if value <= good:
        return "ok"
    if value <= warn:
        return "warn"
    return "bad"


def _tone_band(value: float | None, low: float, high: float) -> str:
    if value is None:
        return "empty"
    if low <= value <= high:
        return "ok"
    if low - 5 <= value <= high + 10:
        return "warn"
    return "bad"


def _count_by(names: list[str], rows: list[str]) -> list[dict[str, Any]]:
    m = {n: 0 for n in names}
    for name in rows:
        m[name] = m.get(name, 0) + 1
    return [{"name": k, "value": v} for k, v in m.items()]


def _list_cs_agents(conn: sqlite3.Connection) -> list[dict[str, str]]:
    from backend.db import list_cs_agents

    return list_cs_agents(conn)


def get_pm_team_analytics(
    conn: sqlite3.Connection,
    raw_days: str | None,
) -> dict[str, Any]:
    """PM 视角：看下属多个 CS 的会话量 / 建卡量 / 日产出。"""
    days = 7 if raw_days == "7" else 14
    from_s = _format_day_start(datetime.now() - timedelta(days=days - 1))
    agents = _list_cs_agents(conn)

    start = datetime.now() - timedelta(days=days - 1)
    day_keys = [
        f"{(start + timedelta(days=i)).year}-{_pad((start + timedelta(days=i)).month)}-{_pad((start + timedelta(days=i)).day)}"
        for i in range(days)
    ]

    team = []
    for agent in agents:
        uname = agent["username"]
        display = agent["displayName"]
        sessions = conn.execute(
            """
            SELECT id, intent, ticket_id, created_at
            FROM desk_sessions
            WHERE created_at >= ? AND agent = ?
            """,
            (from_s, uname),
        ).fetchall()
        # 需求卡：按负责人姓名或用户名挂靠
        tickets = conn.execute(
            """
            SELECT id, status, created_at FROM tickets
            WHERE created_at >= ? AND (owner = ? OR owner = ?)
            """,
            (from_s, display, uname),
        ).fetchall()
        daily = {k: {"date": k[5:], "sessions": 0, "tickets": 0} for k in day_keys}
        for s in sessions:
            key = _day_key(s["created_at"])
            if key in daily:
                daily[key]["sessions"] += 1
        for t in tickets:
            key = _day_key(t["created_at"])
            if key in daily:
                daily[key]["tickets"] += 1
        human = sum(1 for s in sessions if s["intent"] in ("ticket", "both"))
        cards = sum(1 for s in sessions if s["ticket_id"] is not None)
        team.append(
            {
                "username": uname,
                "displayName": display,
                "sessions": len(sessions),
                "humanRelated": human,
                "ticketCards": cards,
                "ticketsOwned": len(tickets),
                "daily": list(daily.values()),
            }
        )

    return {
        "view": "pm_team",
        "range": {"days": days, "from": from_s},
        "team": team,
        "totals": {
            "agents": len(team),
            "sessions": sum(t["sessions"] for t in team),
            "ticketCards": sum(t["ticketCards"] for t in team),
            "ticketsOwned": sum(t["ticketsOwned"] for t in team),
        },
    }


def get_analytics(
    conn: sqlite3.Connection,
    raw_days: str | None,
    raw_source: str | None,
    *,
    role: str | None = None,
    view: str | None = None,
) -> dict[str, Any]:
    # 团队席位大盘仅显式 view=team；默认给 PM/CS 同一套运营图表（PM 可看趋势与负责人）
    if role == "pm" and (view or "").strip().lower() == "team":
        return get_pm_team_analytics(conn, raw_days)

    days = 7 if raw_days == "7" else 14
    if raw_source and raw_source not in TICKET_SOURCES:
        raise TicketError(400, "来源取值不合法")
    source = raw_source or None

    from_s = _format_day_start(datetime.now() - timedelta(days=days - 1))
    to_row = conn.execute("SELECT datetime('now', 'localtime') AS now").fetchone()
    to_s = to_row["now"] if to_row else _format_day_start(datetime.now())

    session_params: list[Any] = [from_s]
    session_where = "created_at >= ?"
    if source:
        session_where += " AND source = ?"
        session_params.append(source)

    sessions = conn.execute(
        f"""
        SELECT id, query, intent, engine, source, ticket_id, created_at
        FROM desk_sessions
        WHERE {session_where}
        ORDER BY id DESC
        """,
        session_params,
    ).fetchall()

    ticket_params: list[Any] = [from_s]
    ticket_where = "created_at >= ?"
    if source:
        ticket_where += " AND source = ?"
        ticket_params.append(source)
    tickets = [
        ticket_to_dict(r)
        for r in conn.execute(
            f"SELECT * FROM tickets WHERE {ticket_where} ORDER BY id DESC",
            ticket_params,
        ).fetchall()
    ]

    handbook = sum(1 for s in sessions if s["intent"] == "handbook")
    ticket_intent = sum(1 for s in sessions if s["intent"] == "ticket")
    both = sum(1 for s in sessions if s["intent"] == "both")
    with_card = sum(1 for s in sessions if s["ticket_id"] is not None)
    model_sessions = sum(
        1 for s in sessions if str(s["engine"]).lower() in ("llm", "langgraph", "deepseek")
    )
    rule_sessions = sum(1 for s in sessions if str(s["engine"]).lower() in ("rules", "rule", "fallback"))
    human_sessions = ticket_intent + both

    hit_rate = _pct(handbook, len(sessions))
    review_rate = _pct(ticket_intent + both, len(sessions))

    confirmed = [t for t in tickets if t.get("confirmed_at")]
    handle_hours = (
        None
        if not confirmed
        else _round1(
            sum(_hours_between(t["created_at"], t["confirmed_at"] or t["created_at"]) for t in confirmed)
            / len(confirmed)
        )
    )
    processing = sum(1 for t in tickets if t["status"] in ("处理中", "已上线"))
    rejected = sum(1 for t in tickets if t["status"] == "已驳回")
    adopt_rate = _pct(processing, processing + rejected)

    kpis = [
        {
            "key": "hitRate",
            "name": "命中率",
            "value": hit_rate,
            "unit": "%",
            "target": "≥ 65%",
            "tone": _tone_higher(hit_rate, 65, 55),
            "definition": "答手册且给出处的会话 / 全部分流会话。不是判定必赔或必晚点。",
        },
        {
            "key": "reviewRate",
            "name": "人工复核率",
            "value": review_rate,
            "unit": "%",
            "target": "25%～40%",
            "tone": _tone_band(review_rate, 25, 40),
            "definition": "报诉求或手册兼诉求的会话 / 全部分流会话。",
        },
        {
            "key": "handleHours",
            "name": "处理时效",
            "value": handle_hours,
            "unit": "小时",
            "target": "≤ 8 小时",
            "tone": _tone_lower(handle_hours, 8, 12),
            "definition": "待确认 → 处理中/已驳回 的平均时长，只统计已确认卡。",
        },
        {
            "key": "adoptRate",
            "name": "采纳率",
            "value": adopt_rate,
            "unit": "%",
            "target": "≥ 60%",
            "tone": _tone_higher(adopt_rate, 60, 50),
            "definition": "(处理中 + 已上线) / (处理中 + 已上线 + 已驳回)。",
        },
    ]

    pending = sum(1 for t in tickets if t["status"] == "待确认")
    in_progress = sum(1 for t in tickets if t["status"] == "处理中")
    shipped = sum(1 for t in tickets if t["status"] == "已上线")

    funnel = [
        {"name": "咨询", "value": len(sessions)},
        {"name": "答手册", "value": handbook},
        {"name": "报诉求", "value": ticket_intent + both},
        {"name": "已写入需求池", "value": with_card},
        {"name": "待确认", "value": pending},
        {"name": "处理中", "value": in_progress},
        {"name": "已上线", "value": shipped},
        {"name": "已驳回", "value": rejected},
    ]

    aging = [{"name": "<2小时", "value": 0}, {"name": "2–8小时", "value": 0}, {"name": ">8小时", "value": 0}]
    for t in confirmed:
        hours = _hours_between(t["created_at"], t["confirmed_at"] or t["created_at"])
        if hours < 2:
            aging[0]["value"] += 1
        elif hours <= 8:
            aging[1]["value"] += 1
        else:
            aging[2]["value"] += 1

    daily_map: dict[str, dict[str, Any]] = {}
    start = datetime.now() - timedelta(days=days - 1)
    for i in range(days):
        d = start + timedelta(days=i)
        key = f"{d.year}-{_pad(d.month)}-{_pad(d.day)}"
        daily_map[key] = {"date": key[5:], "created": 0, "confirmed": 0}
    for t in tickets:
        created = daily_map.get(_day_key(t["created_at"]))
        if created:
            created["created"] += 1
        if t.get("confirmed_at"):
            point = daily_map.get(_day_key(t["confirmed_at"]))
            if point:
                point["confirmed"] += 1

    unmatched = [
        {
            "name": row["name"],
            "count": row["value"],
                "suggestHandbook": row["name"]
                in ("时效咨询", "运费争议", "破损理赔", "丢件理赔", "退款申诉", "查件求助"),
        }
        for row in sorted(
            [
                r
                for r in _count_by(
                    list(TICKET_TYPES),
                    [
                        t["type"]
                        for t in tickets
                        if t["status"] in ("待确认", "处理中", "已驳回")
                    ],
                )
                if r["value"] > 0
            ],
            key=lambda x: -x["value"],
        )[:5]
    ]

    owners = list({t.get("owner") or "待分派" for t in tickets}) or ["待分派"]

    return {
        "view": "cs",
        "range": {"days": days, "from": from_s, "to": to_s, "source": source},
        "sample": {
            "sessions": len(sessions),
            "tickets": len(tickets),
            "modelSessions": model_sessions,
            "ruleSessions": rule_sessions,
            "humanSessions": human_sessions,
            "ticketCards": with_card,
        },
        "kpis": kpis,
        "funnel": funnel,
        "byStatus": _count_by(["待确认", "处理中", "已上线", "已驳回"], [t["status"] for t in tickets]),
        "byType": _count_by(list(TICKET_TYPES), [t["type"] for t in tickets]),
        "byScene": _count_by(
            list(SCENE_LABELS),
            [
                classify_scene(
                    str(s["query"] or ""),
                    intent=str(s["intent"] or ""),
                    ticket_id=s["ticket_id"],
                )
                for s in sessions
            ],
        ),
        "byPriority": _count_by(["Must", "Should", "Could", "Won't"], [t["priority"] for t in tickets]),
        "byOwner": _count_by(owners, [t.get("owner") or "待分派" for t in tickets]),
        "unmatchedTopics": unmatched,
        "aging": aging,
        "daily": list(daily_map.values()),
        "sessions": [
            {
                "id": s["id"],
                "query": s["query"],
                "intent": s["intent"],
                "engine": s["engine"],
                "source": s["source"],
                "ticket_id": s["ticket_id"],
                "created_at": s["created_at"],
            }
            for s in sessions[:50]
        ],
        "tickets": tickets[:50],
    }
