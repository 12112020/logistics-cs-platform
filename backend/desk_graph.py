"""客服分流图：分类 → 只记流水或建卡。落库仍走现有函数。"""

from __future__ import annotations

import sqlite3
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from backend.rule_router import rule_route
from backend.session_service import log_desk_session
from backend.ticket_service import create_ticket


class DeskState(TypedDict, total=False):
    query: str
    routed: dict[str, Any]
    intent: str
    ticket: dict[str, Any] | None
    hint: str
    reused: bool
    result: dict[str, Any]


def _agent_for_owner(conn: sqlite3.Connection, owner: str) -> str:
    row = conn.execute(
        "SELECT username FROM users WHERE display_name = ? AND role = 'cs'",
        (owner,),
    ).fetchone()
    return row["username"] if row else "cs1"


def _find_open_ticket(conn: sqlite3.Connection, description: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT * FROM tickets
        WHERE source = ? AND description = ? AND status IN ('待确认', '处理中')
        ORDER BY id DESC LIMIT 1
        """,
        ("客服会话", description),
    ).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "type": row["type"],
        "source": row["source"],
        "description": row["description"],
        "priority": row["priority"],
        "status": row["status"],
        "owner": row["owner"],
        "created_at": row["created_at"],
    }


def build_desk_graph(conn: sqlite3.Connection):
    def classify(state: DeskState) -> dict[str, Any]:
        routed = rule_route(conn, state["query"])
        return {"routed": routed, "intent": routed["intent"]}

    def log_only(state: DeskState) -> dict[str, Any]:
        log_desk_session(
            conn,
            query=state["query"],
            intent="handbook",
            engine="langgraph",
            ticket_id=None,
            source="客服会话",
        )
        return {"ticket": None, "hint": "本次为答手册，未写入需求卡。", "reused": False}

    def persist(state: DeskState) -> dict[str, Any]:
        routed = state["routed"]
        draft = routed.get("ticketDraft") or {}
        description = draft.get("description") or state["query"]
        existing = _find_open_ticket(conn, description)
        if existing:
            ticket = existing
            reused = True
        else:
            from backend.db import pick_cs_owner

            owner = pick_cs_owner(conn)
            ticket = create_ticket(
                conn,
                {
                    "type": draft.get("type") or "其他",
                    "source": "客服会话",
                    "description": description,
                    "priority": draft.get("priority") or "Should",
                    "owner": owner,
                },
            )
            reused = False
        log_desk_session(
            conn,
            query=state["query"],
            intent=state["intent"],
            engine="langgraph",
            ticket_id=ticket["id"],
            source="客服会话",
            agent=_agent_for_owner(conn, ticket.get("owner") or ""),
        )
        hint = (
            f"已关联已有需求卡 #{ticket['id']}，未重复建卡。"
            if reused
            else f"需求卡 #{ticket['id']} 已写入（待确认，负责人 {ticket.get('owner')}）。"
        )
        return {"ticket": ticket, "hint": hint, "reused": reused}

    def finish(state: DeskState) -> dict[str, Any]:
        from backend.agent_tone import compose_customer_answer
        from backend.track_service import find_tracks_in_text

        routed = state["routed"]
        intent = routed.get("intent")
        hits = routed.get("hits") or []
        tracks = find_tracks_in_text(conn, state["query"])
        answer = compose_customer_answer(
            intent=intent or "ticket",
            hits=hits,
            tracks=tracks,
            query=state["query"],
        )
        return {
            "result": {
                **routed,
                "engine": "langgraph",
                "ticket": state.get("ticket"),
                "hint": state.get("hint", ""),
                "reused": state.get("reused", False),
                "needsHuman": intent in ("ticket", "both"),
                "answer": answer,
                "tracks": tracks,
            }
        }

    graph = StateGraph(DeskState)
    graph.add_node("classify", classify)
    graph.add_node("log_only", log_only)
    graph.add_node("persist", persist)
    graph.add_node("finish", finish)
    graph.add_edge(START, "classify")
    graph.add_conditional_edges(
        "classify",
        lambda state: "log_only" if state["intent"] == "handbook" else "persist",
        {"log_only": "log_only", "persist": "persist"},
    )
    graph.add_edge("log_only", "finish")
    graph.add_edge("persist", "finish")
    graph.add_edge("finish", END)
    return graph.compile()


def run_desk_graph(conn: sqlite3.Connection, query: str) -> dict[str, Any]:
    result = build_desk_graph(conn).invoke({"query": query.strip()})
    return result["result"]
