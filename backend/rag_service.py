"""手册 RAG：LangChain 文档 + 本地向量检索。无模型时仍可召回。"""

from __future__ import annotations

import hashlib
import math
import os
import sqlite3
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore

_DIM = 256
_store: InMemoryVectorStore | None = None
_stamp = ""
_ENV_LOADED = False


def _ensure_env_loaded() -> None:
    """把项目根目录 .env 灌进 os.environ（不覆盖已有环境变量）。"""
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    path = Path(__file__).resolve().parents[1] / ".env"
    if not path.exists():
        return
    try:
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


class LocalNgramEmbeddings(Embeddings):
    """不下载大模型的字符二元组向量，供离线检索。"""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [_embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return _embed(text)


def _embed(text: str) -> list[float]:
    vec = [0.0] * _DIM
    chars = "".join(text.split())
    grams = [chars[i : i + 2] for i in range(max(len(chars) - 1, 0))] or [chars or " "]
    for gram in grams:
        digest = hashlib.md5(gram.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:2], "little") % _DIM
        vec[idx] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _rows(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, title, content, source FROM knowledge_articles ORDER BY id ASC"
    ).fetchall()


def _stamp_of(rows: list[sqlite3.Row]) -> str:
    return "|".join(f"{row['id']}:{row['title']}:{row['content']}" for row in rows)


def _store_for(conn: sqlite3.Connection) -> InMemoryVectorStore:
    global _store, _stamp
    rows = _rows(conn)
    stamp = _stamp_of(rows)
    if _store is not None and stamp == _stamp:
        return _store
    docs = [
        Document(
            page_content=f"{row['title']}\n{row['content']}",
            metadata={
                "id": row["id"],
                "title": row["title"],
                "source": row["source"],
                "content": row["content"],
            },
        )
        for row in rows
    ]
    store = InMemoryVectorStore(embedding=LocalNgramEmbeddings())
    if docs:
        store.add_documents(docs)
    _store = store
    _stamp = stamp
    return store


def vector_search(conn: sqlite3.Connection, query: str, k: int = 3) -> list[dict[str, Any]]:
    """本地向量召回。score 为相似度（越大越像），供上层做阈值门禁。"""
    q = (query or "").strip()
    if not q:
        return []
    hits = _store_for(conn).similarity_search_with_score(q, k=k)
    out: list[dict[str, Any]] = []
    for doc, score in hits:
        meta = doc.metadata
        out.append(
            {
                "id": meta["id"],
                "title": meta["title"],
                "content": meta["content"],
                "source": meta["source"],
                "score": float(score),
            }
        )
    return out


def _llm_client():
    _ensure_env_loaded()
    api_key = (os.getenv("DEEPSEEK_API_KEY") or "").strip()
    if not api_key or api_key == "your_key_here":
        return None
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
        api_key=api_key,
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        temperature=float(os.getenv("DEEPSEEK_TEMPERATURE", "0.55")),
    )


def answer_with_llm(question: str, articles: list[dict[str, Any]]) -> str | None:
    llm = _llm_client()
    if llm is None:
        return None
    from langchain_core.messages import HumanMessage, SystemMessage

    context = "\n\n".join(
        f"[{i}] 标题：{a['title']}\n来源：{a['source']}\n内容：{a['content']}"
        for i, a in enumerate(articles, start=1)
    )
    msg = llm.invoke(
        [
            SystemMessage(
                content=(
                    __import__("backend.agent_tone", fromlist=["SYSTEM_SKILL"]).SYSTEM_SKILL
                    + "\n只根据给出的手册回答；不要在对客正文写手册文件名或「参考：」。"
                    "不足以回答时温和说明暂无对应说明，并表示可安排同事确认；不要说建卡。"
                )
            ),
            HumanMessage(content=f"问题：{question}\n\n手册：\n{context}"),
        ]
    )
    text = msg.content if isinstance(msg.content, str) else str(msg.content)
    return text.strip() or None


def polish_customer_reply(
    question: str,
    draft: str,
    *,
    kind: str = "general",
    handbook: str = "",
    must_keep: list[str] | None = None,
) -> str | None:
    """每次对客前：依据手册/事实草稿，用大模型润色表达。失败返回 None。"""
    llm = _llm_client()
    if llm is None:
        return None
    from langchain_core.messages import HumanMessage, SystemMessage

    skill = __import__("backend.agent_tone", fromlist=["SYSTEM_SKILL"]).SYSTEM_SKILL
    keep = [k for k in (must_keep or []) if k]
    keep_line = "、".join(keep) if keep else "（无强制逐字保留项）"
    kind_hint = {
        "track": "查件：先接情绪，再报节点；不报死时效。",
        "lost": "丢件：安抚；要运单号并说明会查轨迹；安排同事接手；不要外包装照片。",
        "damage": "破损：安抚；要拆箱短视频+运单号；安排同事接手；视频已拍好则确认转人工核对。",
        "handbook": "咨询：白话说清规则；未办赔不默认转人工。",
        "change": "建议/功能：记下并安排同事跟进。",
        "general": "自然对客，先情绪再办事。",
    }.get(kind, "自然对客，先情绪再办事。")

    msg = llm.invoke(
        [
            SystemMessage(
                content=(
                    skill
                    + "\n你的任务：把业务草稿改写成「一线微信客服」会说的话，必须口语、自然、有温度。"
                    "\n改写要求："
                    "\n1) 允许大幅重组句子，不要逐句复述草稿；事实与动作保留即可。"
                    "\n2) 禁止公文腔、禁止箭头符号（→）、禁止「持续跟进」「有进展及时同步」等套话堆砌。"
                    "\n3) 短句为主，像真人打字；可适当分段，总长别明显长于草稿。"
                    "\n4) 不要提手册、系统、引擎、需求卡。"
                    f"\n场景要点：{kind_hint}"
                    f"\n必须保留的事实/关键词：{keep_line}"
                    "\n禁止：建卡、需求卡、必赔、报死金额/时效、手册文件名、「参考：」、"
                    "「不作绝对承诺」「我这边不能口头保证」。"
                    "\n只输出对客正文，不要解释过程。"
                )
            ),
            HumanMessage(
                content=(
                    f"顾客原话：{question}\n\n"
                    f"业务要点草稿（保留动作与事实，表达请重写得口语）：\n{draft}\n\n"
                    f"手册摘录（可吸收说法，勿整段粘贴）：\n{handbook or '（无）'}\n\n"
                    "请输出口语化对客正文。"
                )
            ),
        ]
    )
    text = msg.content if isinstance(msg.content, str) else str(msg.content)
    text = (text or "").strip()
    if not text:
        return None
    for item in keep:
        if item and item not in text:
            return None
    return text


def polish_track_reply(
    question: str,
    draft: str,
    *,
    tracking_number: str,
    location: str,
    status: str,
) -> str | None:
    """查件润色（兼容旧调用）。"""
    return polish_customer_reply(
        question,
        draft,
        kind="track",
        must_keep=[tracking_number, location] if tracking_number and location else None,
    )


def summarize_analytics_brief(stats: dict[str, Any]) -> str | None:
    """根据效果看板统计生成每日/周期运营总结（大模型）。"""
    llm = _llm_client()
    if llm is None:
        return None
    from langchain_core.messages import HumanMessage, SystemMessage

    sample = stats.get("sample") or {}
    kpis = stats.get("kpis") or []
    scenes = [s for s in (stats.get("byScene") or []) if s.get("value")]
    funnel = [s for s in (stats.get("funnel") or []) if s.get("value")]
    topics = stats.get("unmatchedTopics") or []
    rng = stats.get("range") or {}

    kpi_lines = []
    for k in kpis:
        val = k.get("value")
        unit = k.get("unit") or ""
        kpi_lines.append(
            f"- {k.get('name')}: {('样本不足' if val is None else f'{val}{unit}')}（目标 {k.get('target')}）"
        )

    payload = (
        f"统计区间：近 {rng.get('days', 14)} 天"
        + (f"；来源={rng.get('source')}" if rng.get("source") else "")
        + "\n"
        f"样本：会话 {sample.get('sessions', 0)}，"
        f"模型/图引擎 {sample.get('modelSessions', 0)}，"
        f"转人工相关 {sample.get('humanSessions', 0)}，"
        f"写入需求卡 {sample.get('ticketCards', 0)}，"
        f"工单 {sample.get('tickets', 0)}\n"
        f"KPI：\n" + ("\n".join(kpi_lines) or "（无）") + "\n"
        f"会话场景：{scenes}\n"
        f"分流阶段：{funnel}\n"
        f"高频诉求（建议补手册）：{topics}\n"
    )

    msg = llm.invoke(
        [
            SystemMessage(
                content=(
                    "你是物流客服运营助手，根据统计数据写「每日/周期总结」。"
                    "要求：中文、口语清楚、分段短小；先给结论，再给 3～5 条要点，"
                    "最后给 1～2 条可执行建议（如优先补哪类手册、关注哪个阶段掉量）。"
                    "不要编造统计里没有的数字；不要提建卡系统实现细节；不要输出 Markdown 标题符号堆砌。"
                )
            ),
            HumanMessage(content=f"请基于以下数据写总结：\n{payload}"),
        ]
    )
    text = msg.content if isinstance(msg.content, str) else str(msg.content)
    return (text or "").strip() or None
