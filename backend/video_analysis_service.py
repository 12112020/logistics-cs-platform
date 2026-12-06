"""破损办赔：拆箱视频抽帧 + 多模态参考结论（含秒数/破裂情况/破裂图）。不自动判赔，一律转人工核对。"""

from __future__ import annotations

import base64
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

from backend.rag_service import _ensure_env_loaded

ROOT = Path(__file__).resolve().parent.parent
UPLOAD_ROOT = ROOT / "uploads"
VIDEO_DIR = UPLOAD_ROOT / "videos"
FRAME_DIR = UPLOAD_ROOT / "frames"

VISION_SKILL = """你是物流客服「拆箱视频质检」助手。只做材料与破损现象的视觉参考分析，不判定是否应赔、不报金额。

你会看到带时间戳的抽帧图片（每张标注约第几秒）。请输出一个 JSON（不要 Markdown）：
{
  "has_outer_damage": true/false/null,
  "shows_unboxing": true/false/null,
  "shows_inner_damage": true/false/null,
  "tracking_visible": true/false/null,
  "quality": "ok"|"blurry"|"dark"|"too_short"|"unknown",
  "damage_situation": "用中文概括整体破裂/损坏情况（给一线看的参考，2～4句）",
  "damage_moments": [
    {
      "second": 3.5,
      "frame_index": 2,
      "label": "外箱破口"或"内件损坏"或"胶带异常"等短标签,
      "description": "该时刻画面里看到什么"
    }
  ],
  "missing": ["缺失项中文短句", ...],
  "summary_for_cs": "给一线的一句话摘要（强调需人工核对）",
  "customer_hint": "若需补拍给顾客的提示；否则空字符串"
}

要求：
- damage_moments 尽量标出「明显破损」出现的秒数；frame_index 对应当前提供的帧序号（从 0 开始）。
- 不确定的布尔用 null。
- 禁止出现：必赔、建卡、需求卡、赔偿金额、一定赔、必须赔。
- 结尾语义必须是「参考结论，需人工核对」。"""


class VideoAnalysisError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def _ensure_dirs() -> None:
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    FRAME_DIR.mkdir(parents=True, exist_ok=True)


def save_upload(filename: str, data: bytes) -> Path:
    _ensure_dirs()
    if not data:
        raise VideoAnalysisError("视频文件为空")
    if len(data) > 80 * 1024 * 1024:
        raise VideoAnalysisError("视频请控制在 80MB 以内")
    suffix = Path(filename or "clip.mp4").suffix.lower() or ".mp4"
    if suffix not in {".mp4", ".mov", ".webm", ".avi", ".mkv", ".m4v"}:
        raise VideoAnalysisError("仅支持 mp4/mov/webm/avi/mkv")
    path = VIDEO_DIR / f"{uuid.uuid4().hex}{suffix}"
    path.write_bytes(data)
    return path


def extract_frames(video_path: Path, max_frames: int = 8) -> list[dict[str, Any]]:
    """均匀抽帧，返回 [{path, second, frame_index, video_frame}]。"""
    try:
        import cv2
    except ImportError as e:
        raise VideoAnalysisError(
            "未安装 opencv，请执行: pip install opencv-python-headless",
            status_code=503,
        ) from e

    _ensure_dirs()
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise VideoAnalysisError("无法打开视频，请换 mp4 后重试")

    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0) or 25.0
    duration = (total / fps) if total > 0 else 0.0

    if total <= 0:
        indices = list(range(max_frames))
    else:
        n = min(max_frames, max(1, total))
        if n == 1:
            indices = [0]
        else:
            indices = [int(i * (total - 1) / (n - 1)) for i in range(n)]

    job = uuid.uuid4().hex
    out_dir = FRAME_DIR / job
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[dict[str, Any]] = []
    for video_frame in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, video_frame)
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        h, w = frame.shape[:2]
        scale = min(1.0, 768.0 / max(h, w))
        if scale < 1.0:
            frame = cv2.resize(frame, (int(w * scale), int(h * scale)))
        idx = len(saved)
        dest = out_dir / f"f{idx:02d}.jpg"
        cv2.imwrite(str(dest), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        second = round(video_frame / fps, 2) if fps else float(idx)
        saved.append(
            {
                "path": dest,
                "second": second,
                "frame_index": idx,
                "video_frame": int(video_frame),
            }
        )
    cap.release()

    if not saved:
        raise VideoAnalysisError("未能从视频抽出有效帧")

    (out_dir / "meta.json").write_text(
        json.dumps(
            {
                "frame_count": len(saved),
                "video_frames": total,
                "fps": fps,
                "duration_sec": round(duration, 2),
                "job": job,
                "frames": [
                    {
                        "frame_index": x["frame_index"],
                        "second": x["second"],
                        "file": x["path"].name,
                    }
                    for x in saved
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return saved


def _frame_heuristics(frame_items: list[dict[str, Any]]) -> dict[str, Any]:
    import cv2
    import numpy as np

    sharp: list[float] = []
    bright: list[float] = []
    for item in frame_items:
        img = cv2.imread(str(item["path"]), cv2.IMREAD_GRAYSCALE)
        if img is None:
            continue
        sharp.append(float(cv2.Laplacian(img, cv2.CV_64F).var()))
        bright.append(float(np.mean(img)))
    mean_sharp = sum(sharp) / len(sharp) if sharp else 0.0
    mean_bright = sum(bright) / len(bright) if bright else 0.0
    quality = "ok"
    missing: list[str] = []
    if len(frame_items) < 3:
        quality = "too_short"
        missing.append("视频有效画面过少，建议连续拍摄 10～15 秒")
    elif mean_sharp < 40:
        quality = "blurry"
        missing.append("画面偏糊，请固定手机、补光后再拍")
    elif mean_bright < 45:
        quality = "dark"
        missing.append("画面偏暗，请在光线充足处重拍")
    return {
        "quality_hint": quality,
        "mean_sharpness": round(mean_sharp, 1),
        "mean_brightness": round(mean_bright, 1),
        "missing_seed": missing,
    }


def _vision_client():
    _ensure_env_loaded()
    api_key = (
        os.getenv("VISION_API_KEY") or os.getenv("DEEPSEEK_API_KEY") or ""
    ).strip()
    if not api_key or api_key == "your_key_here":
        return None
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=os.getenv("VISION_MODEL", os.getenv("DEEPSEEK_VISION_MODEL", "deepseek-chat")),
        api_key=api_key,
        base_url=os.getenv(
            "VISION_BASE_URL",
            os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        ),
        temperature=0.1,
        max_tokens=1200,
    )


def _frames_to_content(frame_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    parts: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": "以下是拆箱视频抽帧，每张标注了大约秒数与 frame_index。请输出 JSON。",
        }
    ]
    for item in frame_items[:6]:
        p: Path = item["path"]
        caption = (
            f"frame_index={item['frame_index']} · 约第 {item['second']} 秒"
        )
        parts.append({"type": "text", "text": caption})
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        parts.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
            }
        )
    return parts


def _parse_json_loose(text: str) -> dict[str, Any] | None:
    raw = (text or "").strip()
    if not raw:
        return None
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw)
    if fence:
        raw = fence.group(1).strip()
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", raw)
        if not m:
            return None
        try:
            data = json.loads(m.group(0))
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            return None


def _scrub(text: str) -> str:
    out = text
    for w in ("必赔", "建卡", "需求卡", "一定赔", "必须赔"):
        out = out.replace(w, "")
    return out.strip()


def _public_url(path: Path) -> str | None:
    try:
        rel = path.relative_to(UPLOAD_ROOT).as_posix()
    except ValueError:
        return None
    return f"/uploads/{rel}"


def _build_damage_shots(
    moments: list[dict[str, Any]],
    frame_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    by_idx = {int(x["frame_index"]): x for x in frame_items}
    shots: list[dict[str, Any]] = []
    for m in moments:
        try:
            fi = int(m.get("frame_index"))
        except (TypeError, ValueError):
            fi = -1
        item = by_idx.get(fi)
        if item is None and frame_items:
            # 按秒数找最近帧
            try:
                sec = float(m.get("second"))
            except (TypeError, ValueError):
                sec = None
            if sec is not None:
                item = min(frame_items, key=lambda x: abs(float(x["second"]) - sec))
        if item is None:
            continue
        url = _public_url(item["path"])
        if not url:
            continue
        second = m.get("second", item["second"])
        try:
            second = round(float(second), 2)
        except (TypeError, ValueError):
            second = item["second"]
        label = _scrub(str(m.get("label") or "破损迹象"))
        desc = _scrub(str(m.get("description") or ""))
        shots.append(
            {
                "second": second,
                "frame_index": item["frame_index"],
                "label": label,
                "description": desc,
                "imageUrl": url,
            }
        )
    return shots


def _normalize_result(
    data: dict[str, Any],
    *,
    engine: str,
    heuristics: dict[str, Any],
    frame_items: list[dict[str, Any]],
) -> dict[str, Any]:
    def _tri(key: str):
        v = data.get(key)
        if v is True or v is False:
            return v
        return None

    missing = data.get("missing")
    if not isinstance(missing, list):
        missing = list(heuristics.get("missing_seed") or [])
    missing = [str(x) for x in missing if x]

    quality = str(data.get("quality") or heuristics.get("quality_hint") or "unknown")
    situation = _scrub(str(data.get("damage_situation") or "").strip())
    summary = _scrub(str(data.get("summary_for_cs") or "").strip())
    hint = _scrub(str(data.get("customer_hint") or "").strip())

    raw_moments = data.get("damage_moments")
    if not isinstance(raw_moments, list):
        raw_moments = []
    damage_shots = _build_damage_shots(
        [x for x in raw_moments if isinstance(x, dict)],
        frame_items,
    )

    if not situation:
        if damage_shots:
            situation = "；".join(
                f"约{s['second']}秒可见「{s['label']}」" for s in damage_shots[:3]
            )
        else:
            situation = "暂未从模型得到明确破裂描述，请人工逐帧核对。"

    if not summary:
        summary = "已完成多模态参考分析，结论仅供参考，需人工核对后处理。"

    if "人工" not in summary:
        summary = summary.rstrip("。") + "（需人工核对）"

    all_frames = []
    for item in frame_items:
        url = _public_url(item["path"])
        if url:
            all_frames.append(
                {
                    "second": item["second"],
                    "frame_index": item["frame_index"],
                    "imageUrl": url,
                }
            )

    return {
        "engine": engine,
        "needsHumanReview": True,
        "has_outer_damage": _tri("has_outer_damage"),
        "shows_unboxing": _tri("shows_unboxing"),
        "shows_inner_damage": _tri("shows_inner_damage"),
        "tracking_visible": _tri("tracking_visible"),
        "quality": quality,
        "damage_situation": situation,
        "damage_shots": damage_shots,
        "missing": missing,
        "summary_for_cs": summary,
        "customer_hint": hint,
        "frames": all_frames,
        "heuristics": {
            "mean_sharpness": heuristics.get("mean_sharpness"),
            "mean_brightness": heuristics.get("mean_brightness"),
        },
    }


def _fallback_result(
    heuristics: dict[str, Any], frame_items: list[dict[str, Any]]
) -> dict[str, Any]:
    missing = list(heuristics.get("missing_seed") or [])
    missing.append("视觉模型未给出可靠破裂标注时，请人工看帧确认")
    # 启发式：把偏中间的帧标成「待核破损候选」
    moments = []
    if frame_items:
        mid = frame_items[len(frame_items) // 2]
        moments.append(
            {
                "second": mid["second"],
                "frame_index": mid["frame_index"],
                "label": "待核破损候选",
                "description": "模型未确认，请人工查看该时刻画面是否有破损",
            }
        )
    return _normalize_result(
        {
            "has_outer_damage": None,
            "shows_unboxing": None,
            "shows_inner_damage": None,
            "tracking_visible": None,
            "quality": heuristics.get("quality_hint") or "unknown",
            "damage_situation": "已抽帧预检；破裂细节需人工核对。",
            "damage_moments": moments,
            "missing": missing,
            "summary_for_cs": "已抽帧并完成预检，参考结论待人工核对。",
            "customer_hint": "如需补拍：请连续拍外包装全貌、开箱过程、内件损坏处约十五秒，运单尽量入镜。",
        },
        engine="frames_heuristic",
        heuristics=heuristics,
        frame_items=frame_items,
    )


def analyze_with_vision(frame_items: list[dict[str, Any]]) -> dict[str, Any]:
    heuristics = _frame_heuristics(frame_items)
    llm = _vision_client()
    if llm is None:
        return _fallback_result(heuristics, frame_items)

    from langchain_core.messages import HumanMessage, SystemMessage

    try:
        msg = llm.invoke(
            [
                SystemMessage(content=VISION_SKILL),
                HumanMessage(content=_frames_to_content(frame_items)),
            ]
        )
        text = msg.content if isinstance(msg.content, str) else str(msg.content)
        parsed = _parse_json_loose(text)
        if not parsed:
            fb = _fallback_result(heuristics, frame_items)
            fb["engine"] = "frames_heuristic+vlm_unparsed"
            fb["raw_preview"] = (text or "")[:240]
            return fb
        return _normalize_result(
            parsed, engine="vision_llm", heuristics=heuristics, frame_items=frame_items
        )
    except Exception as e:
        fb = _fallback_result(heuristics, frame_items)
        fb["engine"] = "frames_heuristic+vlm_error"
        fb["error"] = str(e)[:200]
        return fb


def analyze_video_bytes(
    filename: str,
    data: bytes,
    *,
    max_frames: int = 8,
) -> dict[str, Any]:
    video_path = save_upload(filename, data)
    frame_items = extract_frames(video_path, max_frames=max_frames)
    analysis = analyze_with_vision(frame_items)
    frame_urls = [f["imageUrl"] for f in (analysis.get("frames") or []) if f.get("imageUrl")]
    return {
        "videoId": video_path.stem,
        "videoName": filename,
        "frameCount": len(frame_items),
        "frameUrls": frame_urls,
        "analysis": analysis,
        "note": "多模态参考结论，一律转人工核对；不构成赔付决定。",
    }


def format_staff_hint(result: dict[str, Any]) -> str:
    a = result.get("analysis") or {}
    lines = [
        f"【视频质检·转人工】{a.get('summary_for_cs') or ''}",
        f"破裂情况：{a.get('damage_situation') or '（待核）'}",
    ]
    shots = a.get("damage_shots") or []
    if shots:
        lines.append(
            "明显破损时刻："
            + "；".join(f"{s.get('second')}秒-{s.get('label')}" for s in shots[:5])
        )
    missing = a.get("missing") or []
    if missing:
        lines.append("待补：" + "；".join(str(x) for x in missing[:4]))
    lines.append("说明：仅供人工参考，不自动判赔。")
    return "\n".join(lines)


def ticket_video_payload(result: dict[str, Any]) -> dict[str, Any]:
    """写入需求卡的结构化字段。"""
    a = result.get("analysis") or {}
    return {
        "videoId": result.get("videoId"),
        "videoName": result.get("videoName"),
        "note": result.get("note"),
        "summary": a.get("summary_for_cs"),
        "damage_situation": a.get("damage_situation"),
        "damage_shots": a.get("damage_shots") or [],
        "frames": a.get("frames") or [],
        "quality": a.get("quality"),
        "missing": a.get("missing") or [],
        "checklist": {
            "has_outer_damage": a.get("has_outer_damage"),
            "shows_unboxing": a.get("shows_unboxing"),
            "shows_inner_damage": a.get("shows_inner_damage"),
            "tracking_visible": a.get("tracking_visible"),
        },
        "engine": a.get("engine"),
        "needsHumanReview": True,
    }
