from __future__ import annotations

import sqlite3
from typing import Any

from backend.knowledge_service import search_articles

CHANGE_HINTS = ["投诉", "建议", "希望", "加功能", "改系统", "开发", "做不到"]
REFUND_HINTS = ["退款", "退费", "退钱", "退货退款"]
LOST_HINTS = ["丢件", "丢失", "不见了", "找不到了", "没收到", "丢了"]
DAMAGE_HINTS = ["破损", "破了", "碎了", "损坏", "弄坏", "坏了", "外箱", "短少"]
CLAIM_HINTS = [
    "赔",
    "理赔",
    "赔偿",
    "必须赔",
    "要赔",
    *DAMAGE_HINTS,
    *LOST_HINTS,
]

# 看板/玫瑰图用的会话场景（比需求卡 type 更贴一线口语）
SCENE_LABELS = (
    "查快递单号",
    "破损理赔",
    "丢件理赔",
    "退款",
    "转人工",
    "手册咨询",
    "功能诉求",
    "其他",
)


def keyword_hits(conn: sqlite3.Connection, query: str) -> list[dict[str, Any]]:
    return search_articles(conn, query)[:3]


def wants_change(query: str) -> bool:
    return any(word in query for word in CHANGE_HINTS)


def wants_claim(query: str) -> bool:
    return any(word in query for word in CLAIM_HINTS)


def wants_refund(query: str) -> bool:
    return any(word in query for word in REFUND_HINTS)


def is_greeting(query: str) -> bool:
    """纯寒暄：不要走「无命中建卡」。"""
    q = (query or "").strip()
    if not q or len(q) > 20:
        return False
    # 去掉标点后再判
    compact = (
        q.replace(" ", "")
        .replace("，", "")
        .replace("。", "")
        .replace("！", "")
        .replace("!", "")
        .replace("？", "")
        .replace("?", "")
        .replace(",", "")
        .replace(".", "")
    )
    greetings = (
        "你好",
        "您好",
        "在吗",
        "在不在",
        "嗨",
        "hello",
        "hi",
        "早上好",
        "下午好",
        "晚上好",
        "您好啊",
        "你好啊",
    )
    if compact.lower() in greetings:
        return True
    # 「您好～」「你好呀」等短寒暄
    return compact.lower() in {g + "呀" for g in ("你好", "您好")} or compact.lower() in {
        g + "啊" for g in ("你好", "您好")
    }


def is_lost_query(query: str) -> bool:
    q = query or ""
    return any(k in q for k in LOST_HINTS) and not any(k in q for k in DAMAGE_HINTS)


def classify_scene(
    query: str,
    *,
    intent: str | None = None,
    ticket_id: int | None = None,
) -> str:
    """给会话打场景标签，供效果看板玫瑰图使用。"""
    from backend.track_service import looks_like_track_query

    q = (query or "").strip()
    if wants_refund(q):
        return "退款"
    if is_lost_query(q) or any(k in q for k in LOST_HINTS):
        return "丢件理赔"
    if wants_claim(q):
        return "破损理赔"
    if looks_like_track_query(q):
        return "查快递单号"
    if wants_change(q):
        return "功能诉求"
    if intent in ("ticket", "both") or ticket_id is not None:
        return "转人工"
    if intent == "handbook":
        return "手册咨询"
    return "其他"


def _claim_ticket_type(query: str) -> str:
    if wants_refund(query):
        return "退款申诉"
    if is_lost_query(query):
        return "丢件理赔"
    return "破损理赔"


def rule_route(conn: sqlite3.Connection, query: str) -> dict[str, Any]:
    from backend.track_service import looks_like_track_query

    q = (query or "").strip()
    hits = keyword_hits(conn, q)
    change = wants_change(q)
    claim = wants_claim(q)
    refund = wants_refund(q)
    track_q = looks_like_track_query(q) and not claim and not refund
    greeting = is_greeting(q)

    # 纯寒暄：handbook，不建卡
    if greeting and not claim and not refund and not change and not track_q:
        scene = classify_scene(q, intent="handbook", ticket_id=None)
        return {
            "intent": "handbook",
            "hits": hits,
            "wants_change": False,
            "wants_claim": False,
            "wants_refund": False,
            "scene": "手册咨询",
            "ticketDraft": None,
            "reason": "寒暄问候 → handbook（不建卡）",
            "is_greeting": True,
        }

    # 退款 / 办赔优先：不能只走 handbook
    if refund or claim:
        intent = "both"
        ticket_type = _claim_ticket_type(q)
        draft = {
            "type": ticket_type,
            "priority": "Must" if ("必须" in q or "今天" in q) else "Should",
            "description": q,
        }
        reason = f"办赔/退款 → both + ticketDraft（{ticket_type}）"
    elif track_q:
        # 查件：答轨迹，不建卡
        intent = "handbook"
        draft = None
        reason = "查件/运单号 → handbook（轨迹优先，不建卡）"
    elif change:
        intent = "both" if hits else "ticket"
        draft = {
            "type": "功能诉求",
            "priority": "Should",
            "description": q,
        }
        reason = "分支B：改规则/加功能 → ticket/both + ticketDraft"
    elif not hits:
        intent = "ticket"
        draft = {
            "type": "转人工跟进",
            "priority": "Should",
            "description": q,
        }
        reason = "分支A：无命中 → ticket（转人工跟进）"
    else:
        intent = "handbook"
        draft = None
        reason = "分支C：纯咨询 handbook，ticketDraft=None"

    scene = classify_scene(q, intent=intent, ticket_id=None)
    return {
        "intent": intent,
        "hits": hits,
        "wants_change": change,
        "wants_claim": claim,
        "wants_refund": refund,
        "scene": scene,
        "ticketDraft": draft,
        "reason": reason,
        "is_greeting": False,
    }