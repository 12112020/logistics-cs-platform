# -*- coding: utf-8 -*-
"""从《客服应答手册》抽取【参考话术】写入 knowledge_articles，供 RAG/desk 真正检索到。"""
from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.db import DB_PATH, get_conn  # noqa: E402

HANDBOOK = Path(r"F:\Finish\问答依据\三大手册\客服应答手册.md")

# 场景码 → 检索关键词（口语也能命中）
SCENE_KEYWORDS = {
    "A0": "破损 理赔 赔偿 怎么赔 丢了 短少 破了 外箱 视频 拍好 拆箱",
    "B1": "保价 未保价 差价 怎么分",
    "B2": "签收 外包装 外箱 先验后签 留证 照片",
    "B3": "投诉 7日 申诉 12305 邮政",
    "B4": "延误 晚点 超时 算不算延误",
    "C1": "顺丰 保价 95338 理赔中心",
    "C2": "中通 保价 95311 未保价",
    "C3": "圆通 95554 赔多少",
    "C4": "京东 全额保 950616",
    "D1": "改规则 加功能 希望 建议 专人",
    "D2": "查件 运单 到哪了 何时到 轨迹",
}


def _extract_blockquote(block: str) -> str:
    lines: list[str] = []
    for line in block.splitlines():
        s = line.strip()
        if s.startswith(">"):
            lines.append(s.lstrip("> ").strip())
    return "\n".join(lines).strip()


def _split_scripts(part: str) -> list[tuple[str, str]]:
    """按【参考话术…】切分，返回 [(标签, 引用正文), ...]。兼容 CRLF。"""
    markers = list(
        re.finditer(r"【参考话术([^】]*)】", part)
    )
    out: list[tuple[str, str]] = []
    for i, m in enumerate(markers):
        label = (m.group(1) or "").strip(" ·")
        end = markers[i + 1].start() if i + 1 < len(markers) else len(part)
        # 截到下一个【系统/依据/禁止/场景】内部标题，避免吃进非话术
        chunk = part[m.end() : end]
        stop = re.search(r"\n【(系统动作|依据|禁止|场景|先收集)", chunk)
        if stop:
            chunk = chunk[: stop.start()]
        body = _extract_blockquote(chunk)
        if body:
            out.append((label, body))
    return out


def parse_scenes(md: str) -> list[dict[str, str]]:
    """解析 ### Xx · 标题 块中的参考话术。"""
    parts = re.split(r"\n(?=### )", md)
    scenes: list[dict[str, str]] = []
    for part in parts:
        m = re.match(
            r"###\s+([A-Z]\d+)\s*[·.．]\s*(.+?)(?:【|$)",
            part.strip(),
            re.S,
        )
        if not m:
            continue
        code, title_rest = m.group(1), m.group(2).strip()
        title_rest = re.sub(r"\s+", " ", title_rest).strip(" ·")
        scripts = _split_scripts(part)
        if not scripts:
            continue
        script = scripts[0][1]
        if len(scripts) > 1:
            label2, script2 = scripts[1][0], scripts[1][1]
            if code == "D2":
                script = f"{script}\n\n【若暂未查到】\n{script2}"
            elif code == "A0" or "视频" in label2:
                script = f"{script}\n\n【若视频已拍好】\n{script2}"
            else:
                script = f"{script}\n\n【补充】\n{script2}"
        scene_m = re.search(r"【场景】(.*?)\n", part)
        scene = (scene_m.group(1).strip() if scene_m else "").strip()
        content = (
            f"【场景码】{code}\n"
            f"【适用】{scene or title_rest}\n\n"
            f"【参考话术】\n{script}\n"
        )
        scenes.append(
            {
                "code": code,
                "title": f"{code} {title_rest}"[:80],
                "content": content,
                "source": f"客服应答手册.md · {code}",
                "keywords": SCENE_KEYWORDS.get(code, code),
                "category": "应答手册",
            }
        )
    return scenes


def upsert(conn: sqlite3.Connection, scene: dict[str, str]) -> str:
    row = conn.execute(
        "SELECT id FROM knowledge_articles WHERE source = ?",
        (scene["source"],),
    ).fetchone()
    if row:
        conn.execute(
            """
            UPDATE knowledge_articles
            SET title = ?, category = ?, content = ?, keywords = ?
            WHERE id = ?
            """,
            (
                scene["title"],
                scene["category"],
                scene["content"],
                scene["keywords"],
                row["id"],
            ),
        )
        return "update"
    conn.execute(
        """
        INSERT INTO knowledge_articles (title, category, content, source, keywords)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            scene["title"],
            scene["category"],
            scene["content"],
            scene["source"],
            scene["keywords"],
        ),
    )
    return "insert"


def main() -> None:
    if not HANDBOOK.exists():
        raise SystemExit(f"找不到手册：{HANDBOOK}")
    md = HANDBOOK.read_text(encoding="utf-8")
    scenes = parse_scenes(md)
    if not scenes:
        raise SystemExit("未解析到任何场景话术，请检查手册格式")

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        # 清掉旧的「缩写四条」里会被手册场景覆盖认知的短条可保留；手册场景按 source 幂等写入
        stats = {"insert": 0, "update": 0}
        for scene in scenes:
            stats[upsert(conn, scene)] += 1
        conn.commit()
        n = conn.execute("SELECT COUNT(*) AS c FROM knowledge_articles").fetchone()["c"]

    # 失效内存向量索引，下次检索重建
    try:
        import backend.rag_service as rag

        rag._store = None
        rag._stamp = ""
    except Exception:
        pass

    print(f"OK handbook scenes={len(scenes)} insert={stats['insert']} update={stats['update']} total_articles={n}")
    for s in scenes:
        print(f"  - {s['code']}: {s['title']}")


if __name__ == "__main__":
    main()
