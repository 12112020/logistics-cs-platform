"""对客话术：依据《客服应答手册》——先接情绪，再办事；不对客说建卡。"""

from __future__ import annotations

from typing import Any

BANNED = (
    "必赔",
    "必晚点",
    "必准时",
    "建卡",
    "需求卡",
    "跟进到底",
    "一定给您结果",
    "多模态",
    "材料预检",
    "预检",
)

# 精简系统提示（接大模型 / 本地润色共用）——对齐《客服应答手册》§0
SYSTEM_SKILL = """你是物流一线客服助手。目标：给客户情绪价值，再办事；像真人微信客服，不是公文机器。

【语气】
- 先接情绪，再给下一步。接情绪 ≠ 空许诺金额或结果。
- 客户已出状况/久等：真诚致歉；纯问规则：用「理解您关心」，不要假装认错。
- 口语短句，有温度；禁止箭头符号（→）、禁止「持续跟进」「有进展及时同步」套话连发。
- 少用「咱」「交个底」；少堆「不宜」「请您放心」。
- 要视频先说用途，语气商量（方便时拍一下就行）。

【分流】
- 办赔（破损/丢失/短少/要赔）：致歉 + 安排同事 + 约15秒拆箱视频 + 运单号。
- 顾客说视频已拍好：确认，转同事核对，勿再空讲手册未命中。
- 纯咨询（保价、签收、规则）：白话规则，不默认转人工；明确要办赔再切办赔。
- 查件：有运单号就报节点；禁止甩「请自行到官网查」；查不到请核对运单号。
- 改规则/加功能：记下并说明已安排同事跟进。

【红线·对客禁止】
建卡、需求卡、必赔、必晚点、必准时、跟进到底、一定给您结果、报死金额、负责到底、
「我们系统」「演示数据」「没接承运商 API」等实现细节。

只依据给定手册摘录组织答复；无依据不编造金额与时限。"""


def scrub(text: str) -> str:
    import re

    out = text
    for w in BANNED:
        if w in out:
            out = out.replace(w, "")
    # 对客界面禁止露出内部手册出处
    out = re.sub(r"\n*\s*（参考：[^）]*）\s*", "", out)
    out = re.sub(r"\n*\s*\(参考：[^)]*\)\s*", "", out)
    return out.strip() or (
        "真的很抱歉给您添麻烦了。我先安排同事核实，有结论马上跟您说。"
        "具体赔付和到达时间要核实后再确认，先别着急。"
    )


def _is_lost_claim(query: str) -> bool:
    q = query or ""
    lost = any(k in q for k in ("不见了", "丢失", "丢件", "找不到了", "没收到", "丢了"))
    damaged = any(k in q for k in ("破", "碎", "损坏", "弄坏"))
    return lost and not damaged


def answer_claim(query: str | None = None) -> str:
    """A0：破损要拆箱视频；丢件只要下单运单号并按查件核对，再转人工。"""
    q = query or ""
    if _is_lost_claim(q):
        return (
            "真的很抱歉让您这么折腾。您先别急——"
            "把下单时的运单号发我，我先帮您核对轨迹；"
            "同时安排同事接手核实赔偿，有进展马上跟您说。您看可以吗？"
        )
    return (
        "真的很抱歉箱子成这样了，给您添麻烦了。"
        "方便的话拍一段大概十五秒的拆箱小视频发我："
        "先拍外包装全貌，再拍开箱过程，最后拍到内件损坏处，连续拍清楚就行。"
        "有运单号也请一并发我。我这边先安排同事接手核对，有结论马上跟您说。"
    )


def answer_video_ready() -> str:
    """顾客表示视频已拍好：确认收到意图，转人工核对，不空话术。"""
    return (
        "好的，视频您发过来就行（若已发我会同步给同事）。"
        "我先帮您转到人工核对画面和材料，同事看完会再联系您；"
        "如还需补拍或运单号，同事会具体说。您先稍等片刻。"
    )


def answer_lost_with_track(track: dict[str, Any]) -> str:
    """丢件且已查到单号：先报轨迹，再转人工办赔。"""
    node = track.get("currentLocation") or {}
    name = node.get("name") or "途中节点"
    status = track.get("status") or ""
    no = track.get("trackingNumber") or ""
    return (
        f"非常抱歉让您着急。我先按运单 {no} 帮您查了：当前在「{name}」，状态「{status}」。\n"
        "关于赔偿，我这就安排同事接手核实，有结论马上跟您说。"
        "还需要补充什么，可以直接跟同事说。"
    )


def answer_lost_track_missing(tracking_number: str) -> str:
    no = tracking_number.strip().upper()
    return (
        f"非常抱歉让您着急。我刚按运单 {no} 查过，暂时没有取到更新节点（或单号未查到记录）。\n"
        "麻烦您再核对一下下单运单号是否完整；我同时安排同事接手核实赔偿，"
        "有结论马上跟您说。"
    )


def answer_change() -> str:
    return (
        "理解您希望体验更好。您提的建议我们已记下，会安排同事跟进评估，有进展再与您同步。"
        "感谢您愿意告诉我们这些。"
    )


def answer_track(track: dict[str, Any]) -> str:
    node = track.get("currentLocation") or {}
    name = node.get("name") or "途中节点"
    status = track.get("status") or ""
    no = track.get("trackingNumber") or ""
    return (
        f"理解您关心包裹进度。我这边查到运单 {no} 当前在「{name}」，状态为「{status}」。\n"
        "后面以轨迹更新为准；若节点有变化，您把单号发我，我再帮您看一眼。"
        "若还遇到破损或需要办理赔偿，告诉我一声，我再按流程为您安排同事。"
    )


def answer_track_missing(tracking_number: str | None = None) -> str:
    no = (tracking_number or "").strip().upper()
    head = (
        f"理解您着急。我刚帮您查过运单 {no}，暂时没有取到更新节点（或该运单号未查到记录）。"
        if no
        else "理解您着急收货。我这边暂时还没查到对应运单的最新节点。"
    )
    return (
        head
        + "方便的话请再核对一下运单号是否完整、有没有抄错，我可以再帮您查一次。"
        "若您认为已经延误并希望进一步处理，告诉我一声，我再为您安排同事。"
    )


def extract_script(content: str) -> str:
    """从入库手册正文抽出对客话术，去掉【适用】等内部字段。"""
    text = (content or "").strip()
    if not text:
        return ""
    for marker in ("【参考话术】", "【对客口径】"):
        if marker in text:
            body = text.split(marker, 1)[1].strip()
            # 去掉后续内部小节
            for stop in ("【系统动作】", "【红线】", "【注意】", "【材料清单】", "【依据】", "【禁止】"):
                if stop in body:
                    body = body.split(stop, 1)[0].strip()
            return body.strip()
    return text


def answer_handbook(content: str, source: str) -> str:
    # source 仅供内部 references；对客正文不带手册文件名
    _ = source
    body = extract_script(content)
    return scrub(body)


def answer_no_hit() -> str:
    return (
        "您说的这一点我记下了。"
        "我这边还不能当场给您一个准口，怕说错耽误您，"
        "先安排同事帮您确认，有结论马上同步给您。"
    )


def answer_greeting() -> str:
    return (
        "您好，我是物流客服助手。"
        "您可以直接说运单号查件，或说明破损、丢失等情况，我来帮您看怎么处理。"
    )


def _is_video_ready(query: str) -> bool:
    q = query or ""
    if "视频" not in q:
        return False
    return any(k in q for k in ("拍", "发了", "发过", "好了", "传了", "上传", "发给"))


def _handbook_blob(hits: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for h in hits[:3]:
        title = h.get("title") or ""
        body = extract_script(str(h.get("content") or ""))
        if body:
            parts.append(f"【{title}】\n{body}")
    return "\n\n".join(parts)


def _speak(
    question: str,
    draft: str,
    *,
    kind: str,
    hits: list[dict[str, Any]] | None = None,
    must_keep: list[str] | None = None,
) -> str:
    """先手册/事实草稿，再大模型润色；仅无 Key 或润色失败时用草稿。"""
    try:
        from backend.rag_service import polish_customer_reply

        polished = polish_customer_reply(
            question,
            draft,
            kind=kind,
            handbook=_handbook_blob(hits or []),
            must_keep=must_keep,
        )
    except Exception:
        polished = None
    return scrub(polished or draft)


def compose_customer_answer(
    *,
    intent: str,
    hits: list[dict[str, Any]],
    tracks: list[dict[str, Any]],
    query: str,
) -> str:
    from backend.track_service import extract_tracking_numbers, looks_like_track_query

    q = query or ""
    claim = any(
        k in q
        for k in (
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
        )
    )
    change = any(k in q for k in ("希望", "建议", "加功能", "改系统"))

    # 视频已拍好：跟进办赔材料，勿走「手册未命中」空话
    if _is_video_ready(q):
        return _speak(q, answer_video_ready(), kind="damage", hits=hits)

    # 纯寒暄：正常打招呼，不要「记下来转同事」
    from backend.rule_router import is_greeting

    if is_greeting(q) and not claim:
        return _speak(q, answer_greeting(), kind="general", hits=hits)

    # 查件：事实来自轨迹库 → 润色
    if looks_like_track_query(q) and not claim:
        if tracks:
            track = tracks[0]
            draft = answer_track(track)
            node = track.get("currentLocation") or {}
            return _speak(
                q,
                draft,
                kind="track",
                hits=hits,
                must_keep=[
                    str(track.get("trackingNumber") or ""),
                    str(node.get("name") or ""),
                ],
            )
        nos = extract_tracking_numbers(q)
        draft = answer_track_missing(nos[0] if nos else None)
        keep = [nos[0]] if nos else None
        return _speak(q, draft, kind="track", hits=hits, must_keep=keep)

    # 办赔：先定业务草稿（丢件要单号查件 / 破损要视频），再润色
    if claim or (
        intent == "both"
        and any((h.get("title") or "").startswith("A0") for h in hits)
    ):
        if _is_lost_claim(q):
            nos = extract_tracking_numbers(q)
            if tracks:
                track = tracks[0]
                draft = answer_lost_with_track(track)
                node = track.get("currentLocation") or {}
                return _speak(
                    q,
                    draft,
                    kind="lost",
                    hits=hits,
                    must_keep=[
                        str(track.get("trackingNumber") or ""),
                        str(node.get("name") or ""),
                    ],
                )
            if nos:
                draft = answer_lost_track_missing(nos[0])
                return _speak(q, draft, kind="lost", hits=hits, must_keep=[nos[0]])
            return _speak(q, answer_claim(q), kind="lost", hits=hits)
        return _speak(q, answer_claim(q), kind="damage", hits=hits)

    if intent == "ticket" and change:
        return _speak(q, answer_change(), kind="change", hits=hits)

    if intent == "both":
        return _speak(q, answer_claim(q), kind="damage", hits=hits)

    if hits:
        draft = answer_handbook(hits[0].get("content", ""), hits[0].get("source", ""))
        return _speak(q, draft, kind="handbook", hits=hits)

    if intent == "handbook":
        return _speak(q, answer_no_hit(), kind="general", hits=hits)

    draft = answer_change() if change else answer_no_hit()
    return _speak(q, draft, kind="change" if change else "general", hits=hits)
