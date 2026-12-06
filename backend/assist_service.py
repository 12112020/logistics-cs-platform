from __future__ import annotations

import sqlite3
from typing import Any

from backend.knowledge_service import search_articles

from backend.agent_tone import answer_handbook, scrub

NO_HIT = (
    "理解您的问题。我这边暂时没在手册里找到完全对应的说明，"
    "为避免说错，会安排同事再帮您确认，有结论及时与您同步。"
)
BANNED = ("必赔", "必晚点", "必准时", "建卡", "需求卡")


class AssistError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def _safe_answer(text: str) -> str:
    for word in BANNED:
        if word in text:
            return scrub(text)
    return scrub(text)


def assist_question(conn: sqlite3.Connection, question: str | None) -> dict[str, Any]:
    q = (question or "").strip()
    if not q:
        raise AssistError(400, "请输入问题")

    articles = search_articles(conn, q)[:3]
    if not articles:
        return {
            "answer": NO_HIT,
            "references": [],
            "usedKnowledge": False,
        }

    references = [
        {"id": a["id"], "title": a["title"], "source": a["source"]}
        for a in articles
    ]
    snippets = [
        {
            "id": a["id"],
            "title": a["title"],
            "source": a["source"],
            "content": a["content"],
        }
        for a in articles
    ]

    top = articles[0]
    script_answer = answer_handbook(top.get("content", ""), top.get("source", ""))
    handbook_blob = "\n\n".join(
        f"【{a.get('title') or ''}】\n{a.get('content') or ''}" for a in articles
    )

    try:
        from backend.rag_service import answer_with_llm, polish_customer_reply

        generated = answer_with_llm(q, articles)
        if not generated:
            generated = polish_customer_reply(
                q,
                script_answer,
                kind="handbook",
                handbook=handbook_blob,
            )
    except Exception:
        generated = None

    return {
        "answer": _safe_answer(generated or script_answer),
        "references": references,
        "usedKnowledge": True,
        "fallback": generated is None,
        "fallbackSnippets": snippets,
    }