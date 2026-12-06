from __future__ import annotations

import sqlite3
from typing import Any

from backend.desk_graph import run_desk_graph


def desk_route(conn: sqlite3.Connection, query: str) -> dict[str, Any]:
    """分流入口。内部由 LangGraph 决定只记流水或建卡。"""
    return run_desk_graph(conn, query)
