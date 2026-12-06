from __future__ import annotations

import os
import sqlite3
from typing import Any

# 向量相似度下限（越大越像）。过弱且无关键词命中 → 视为未命中。
# 可用环境变量 RAG_VECTOR_MIN_SCORE 覆盖；默认按样例问句标定约 0.20。
def _vector_min_score() -> float:
    raw = (os.getenv("RAG_VECTOR_MIN_SCORE") or "0.20").strip()
    try:
        return float(raw)
    except ValueError:
        return 0.20


def _row_to_article(row: sqlite3.Row) -> dict[str, Any]:
    keys = row.keys()
    return {
        "id": row["id"],
        "title": row["title"],
        "content": row["content"],
        "source": row["source"],
        "category": row["category"] if "category" in keys else "通用",
        "keywords": row["keywords"] if "keywords" in keys else "",
    }


def _is_test_article(row: sqlite3.Row) -> bool:
    title = str(row["title"] or "")
    source = str(row["source"] or "")
    content = str(row["content"] or "")
    return (
        "PM手册" in title
        or "手册-测试" in source
        or "仅PM可写" in content
    )


def list_articles(conn: sqlite3.Connection, q: str | None = None) -> list[dict[str, Any]]:
    keyword = (q or "").strip()
    if not keyword:
        rows = conn.execute(
            "SELECT * FROM knowledge_articles ORDER BY id ASC"
        ).fetchall()
        return [_row_to_article(r) for r in rows if not _is_test_article(r)]
    pattern = f"%{keyword}%"
    rows = conn.execute(
        """
        SELECT * FROM knowledge_articles
        WHERE title LIKE ? OR content LIKE ? OR source LIKE ?
           OR category LIKE ? OR keywords LIKE ?
        ORDER BY id ASC
        """,
        (pattern, pattern, pattern, pattern, pattern),
    ).fetchall()
    return [_row_to_article(r) for r in rows if not _is_test_article(r)]


def get_article(conn: sqlite3.Connection, article_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM knowledge_articles WHERE id = ?",
        (article_id,),
    ).fetchone()
    return None if row is None else _row_to_article(row)


def _like_search(conn: sqlite3.Connection, keyword: str) -> list[dict[str, Any]]:
    return list_articles(conn, keyword)


# 整句 LIKE 常匹配不到；口语词映射到手册用词后再查。
_LIKE_HINTS = (
    "破损",
    "破了",
    "碎了",
    "损坏",
    "外箱",
    "理赔",
    "赔偿",
    "保价",
    "运费",
    "时效",
    "签收",
    "丢件",
    "丢失",
    "短少",
    "顺丰",
    "中通",
    "圆通",
    "京东",
    "投诉",
    "申诉",
    "延误",
    "查件",
    "运单",
)
# 口语 → 手册侧检索词（例：破了/外箱/赔 → 破损、理赔）
_LIKE_EXPAND = {
    "破了": ("破损", "A0"),
    "碎了": ("破损", "A0"),
    "损坏": ("破损", "A0"),
    "外箱": ("破损", "B2", "签收"),
    "赔": ("破损", "理赔", "A0"),
    "弄坏": ("破损", "A0"),
    "坏了": ("破损", "A0"),
    "不见了": ("丢失", "丢件", "A0"),
    "找不到了": ("丢失", "丢件", "A0"),
    "没收到": ("丢失", "丢件", "A0"),
    "丢失": ("丢失", "丢件", "A0"),
    "丢件": ("丢失", "丢件", "A0"),
    "保价": ("B1", "保价"),
    "延误": ("B4", "延误"),
    "晚点": ("B4", "延误"),
    "投诉": ("B3", "投诉"),
    "顺丰": ("C1", "顺丰"),
    "中通": ("C2", "中通"),
    "圆通": ("C3", "圆通"),
    "京东": ("C4", "京东"),
    "到哪": ("D2", "查件", "运单"),
    "何时到": ("D2", "查件"),
}


def _like_terms(keyword: str) -> list[str]:
    terms: list[str] = [keyword]
    for tip in _LIKE_HINTS:
        if tip in keyword and tip not in terms:
            terms.append(tip)
    for tip, extras in _LIKE_EXPAND.items():
        if tip in keyword:
            for extra in extras:
                if extra not in terms:
                    terms.append(extra)
    return terms


def _like_search_expanded(conn: sqlite3.Connection, keyword: str) -> list[dict[str, Any]]:
    merged: dict[int, dict[str, Any]] = {}
    for term in _like_terms(keyword):
        for row in _like_search(conn, term):
            merged[row["id"]] = row
    return list(merged.values())


def _strip_score(row: dict[str, Any]) -> dict[str, Any]:
    cleaned = dict(row)
    cleaned.pop("score", None)
    return cleaned


def search_articles(conn: sqlite3.Connection, q: str | None) -> list[dict[str, Any]]:
    """双路召回：LIKE 保专名；向量过阈值保语义。仅弱向量且无 LIKE → 空列表（未命中）。"""
    keyword = (q or "").strip()
    if not keyword:
        return []

    min_score = _vector_min_score()
    strong_vector: list[dict[str, Any]] = []
    try:
        from backend.rag_service import vector_search

        for row in vector_search(conn, keyword, k=3):
            score = row.get("score")
            if score is not None and float(score) >= min_score:
                strong_vector.append(row)
    except Exception:
        pass

    like_hits = _like_search_expanded(conn, keyword)

    claimish = any(
        x in keyword
        for x in (
            "赔",
            "破损",
            "破了",
            "碎了",
            "损坏",
            "弄坏",
            "坏了",
            "丢了",
            "丢失",
            "丢件",
            "不见了",
            "找不到了",
            "没收到",
            "短少",
            "理赔",
            "怎么赔",
        )
    )

    def _rank_key(row: dict[str, Any]) -> tuple[int, int, int, int]:
        # 客服应答手册场景优先；非办赔不问 A0；承运商/场景词再加分
        src = str(row.get("source") or "")
        cat = str(row.get("category") or "")
        title = str(row.get("title") or "")
        handbook = 0 if ("客服应答手册" in src or cat == "应答手册") else 1
        a0_pen = 2 if (not claimish and title.startswith("A0")) else 0
        scene_boost = 0
        for tip, code, weight in (
            ("顺丰", "C1", -3),
            ("中通", "C2", -3),
            ("圆通", "C3", -3),
            ("京东", "C4", -3),
            ("签收", "B2", -2),
            ("外包装", "B2", -2),
            ("投诉", "B3", -2),
            ("申诉", "B3", -2),
            ("延误", "B4", -2),
            ("晚点", "B4", -2),
            ("保价", "B1", -1),
        ):
            if tip in keyword and code in title:
                scene_boost = min(scene_boost, weight)
        return (handbook, a0_pen, scene_boost, int(row.get("id") or 0))

    # LIKE 非空：专名托底，并集强向量；仅弱向量：当未命中
    if like_hits:
        merged: dict[int, dict[str, Any]] = {row["id"]: row for row in like_hits}
        for row in strong_vector:
            merged.setdefault(row["id"], row)
        ordered = sorted(merged.values(), key=_rank_key)
        return [_strip_score(v) for v in ordered]

    if strong_vector:
        ordered = sorted(strong_vector, key=_rank_key)
        return [_strip_score(row) for row in ordered]

    return []


class KnowledgeError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def _require(text: str | None, field: str) -> str:
    value = (text or "").strip()
    if not value:
        raise KnowledgeError(400, f"{field} 不能为空")
    return value


def create_article(conn: sqlite3.Connection, body: dict[str, Any]) -> dict[str, Any]:
    title = _require(body.get("title") if isinstance(body.get("title"), str) else None, "标题")
    content = _require(body.get("content") if isinstance(body.get("content"), str) else None, "正文")
    source = _require(body.get("source") if isinstance(body.get("source"), str) else None, "出处")
    category = (body.get("category") if isinstance(body.get("category"), str) else "通用").strip() or "通用"
    keywords = (body.get("keywords") if isinstance(body.get("keywords"), str) else "").strip()
    cur = conn.execute(
        """
        INSERT INTO knowledge_articles (title, category, content, source, keywords)
        VALUES (?, ?, ?, ?, ?)
        """,
        (title, category, content, source, keywords),
    )
    conn.commit()
    article = get_article(conn, int(cur.lastrowid))
    if article is None:
        raise KnowledgeError(500, "创建后读取失败")
    return article


def update_article(conn: sqlite3.Connection, article_id: int, body: dict[str, Any]) -> dict[str, Any]:
    if get_article(conn, article_id) is None:
        raise KnowledgeError(404, "手册不存在")
    title = _require(body.get("title") if isinstance(body.get("title"), str) else None, "标题")
    content = _require(body.get("content") if isinstance(body.get("content"), str) else None, "正文")
    source = _require(body.get("source") if isinstance(body.get("source"), str) else None, "出处")
    category = (body.get("category") if isinstance(body.get("category"), str) else "通用").strip() or "通用"
    keywords = (body.get("keywords") if isinstance(body.get("keywords"), str) else "").strip()
    conn.execute(
        """
        UPDATE knowledge_articles
        SET title = ?, category = ?, content = ?, source = ?, keywords = ?
        WHERE id = ?
        """,
        (title, category, content, source, keywords, article_id),
    )
    conn.commit()
    article = get_article(conn, article_id)
    if article is None:
        raise KnowledgeError(500, "更新后读取失败")
    return article


def delete_article(conn: sqlite3.Connection, article_id: int) -> None:
    if get_article(conn, article_id) is None:
        raise KnowledgeError(404, "手册不存在")
    conn.execute("DELETE FROM knowledge_articles WHERE id = ?", (article_id,))
    conn.commit()