"""演示运单轨迹（非承运商实时查询）。"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend.ticket_service import TicketError


def _to_track(row: sqlite3.Row) -> dict[str, Any]:
    current = json.loads(row["current_location_json"])
    return {
        "trackingNumber": row["tracking_number"],
        "status": row["status"],
        "currentLocation": current,
        "route": json.loads(row["route_json"]),
        "eta": row["eta"],
        "updatedAt": current.get("time") or "",
        "mock": True,
    }


def list_demo_numbers(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT tracking_number FROM shipment_tracks ORDER BY tracking_number"
    ).fetchall()
    return [r["tracking_number"] for r in rows]


def get_track(conn: sqlite3.Connection, tracking_number: str) -> dict[str, Any]:
    no = tracking_number.strip().upper()
    if not no:
        raise TicketError(400, "请输入运单号")
    row = conn.execute(
        "SELECT * FROM shipment_tracks WHERE upper(tracking_number) = ?",
        (no,),
    ).fetchone()
    if row is None:
        raise TicketError(404, "运单号不存在")
    return _to_track(row)


def extract_tracking_numbers(text: str) -> list[str]:
    """从原话提取运单号形态（如 SF123456789），不校验是否在库。"""
    import re

    seen: set[str] = set()
    out: list[str] = []
    for m in re.finditer(r"[A-Za-z]{2}\d{6,}", text or ""):
        no = m.group(0).upper()
        if no not in seen:
            seen.add(no)
            out.append(no)
    return out


def looks_like_track_query(text: str) -> bool:
    """是否在问查件/到哪了（有单号或查件口语）。"""
    q = text or ""
    if extract_tracking_numbers(q):
        return True
    tips = ("到哪", "到哪里", "到哪儿", "查件", "查一下", "物流", "轨迹", "运单", "快递到")
    return any(t in q for t in tips)


def find_tracks_in_text(conn: sqlite3.Connection, text: str) -> list[dict[str, Any]]:
    """从客户原话里捞演示运单号（仅库中存在的）。"""
    hits: list[dict[str, Any]] = []
    for no in extract_tracking_numbers(text):
        try:
            hits.append(get_track(conn, no))
        except TicketError:
            continue
    return hits
