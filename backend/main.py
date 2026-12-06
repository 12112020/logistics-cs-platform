import os
import secrets

# 启动时加载 .env，供 DeepSeek 等可选增强使用
try:
    from backend.rag_service import _ensure_env_loaded

    _ensure_env_loaded()
except Exception:
    pass

from backend.analytics_service import get_analytics
from backend.assist_service import AssistError, assist_question
from backend.db import get_conn, pick_cs_owner
from backend.desk_service import desk_route
from backend.knowledge_service import (
    KnowledgeError,
    create_article,
    delete_article,
    get_article,
    list_articles,
    search_articles,
    update_article,
)
from backend.rule_router import rule_route
from backend.ticket_service import (
    TicketError,
    TicketFilters,
    attach_video_analysis,
    create_ticket,
    get_ticket,
    list_tickets,
    transition_ticket,
    update_ticket,
)
from backend.track_service import get_track, list_demo_numbers
from backend.chat_service import (
    append_message,
    ensure_thread,
    get_thread_by_ticket,
    list_customers,
    list_messages,
    list_threads,
    mark_thread_read,
    take_over,
)
from fastapi import FastAPI, File, Form, Header, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.video_analysis_service import (
    VideoAnalysisError,
    UPLOAD_ROOT,
    analyze_video_bytes,
    format_staff_hint,
    ticket_video_payload,
)

app = FastAPI(title="物流客服平台 API")
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
(UPLOAD_ROOT / "videos").mkdir(parents=True, exist_ok=True)
(UPLOAD_ROOT / "frames").mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_ROOT)), name="uploads")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return """
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
      <meta charset="utf-8" />
      <title>物流客服 · 后端 API</title>
      <style>
        body { font-family: "Segoe UI", "Microsoft YaHei", sans-serif; max-width: 640px; margin: 48px auto; padding: 0 16px; color: #4a5c54; background:#f3f7f5; }
        a { color: #3d8b7a; }
        code { background: #e8efeb; padding: 2px 6px; border-radius: 4px; }
      </style>
    </head>
    <body>
      <h1>物流客服平台 · 后端已启动</h1>
      <p>前端请打开 <code>http://127.0.0.1:5173</code>。接口文档：<a href="/docs">/docs</a></p>
      <p>健康检查：<a href="/api/health">/api/health</a></p>
    </body>
    </html>
    """


@app.get("/favicon.ico")
def favicon() -> Response:
    return Response(status_code=204)


def fail(status: int, msg: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"code": status, "data": None, "msg": msg},
    )


def current_user(authorization: str | None):
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.removeprefix("Bearer ").strip()
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT u.id, u.username, u.display_name, u.role
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()


def _user_payload(user) -> dict:
    return {
        "id": user["id"],
        "username": user["username"],
        "displayName": user["display_name"],
        "role": user["role"],
    }


def require_pm(authorization: str | None):
    user = current_user(authorization)
    if user is None:
        return None, fail(401, "请先登录")
    if user["role"] != "pm":
        return None, fail(403, "仅产品经理可修改知识手册")
    return user, None


@app.get("/api/health")
def health() -> dict:
    from backend.rag_service import _ensure_env_loaded

    _ensure_env_loaded()
    llm = bool((os.getenv("DEEPSEEK_API_KEY") or "").strip())
    vision = bool(
        (os.getenv("VISION_API_KEY") or os.getenv("DEEPSEEK_API_KEY") or "").strip()
    )
    return {
        "code": 0,
        "data": {
            "status": "up",
            "name": "logistics-cs",
            "llm": llm,
            "vision": vision,
            "videoAnalysis": True,
        },
        "msg": "ok",
    }


@app.post("/api/auth/login")
async def login(request: Request) -> JSONResponse:
    body = await request.json()
    raw = str(body.get("username", "")).strip()
    password = str(body.get("password", "")).strip()
    if not raw or not password:
        return fail(400, "请输入账号和密码")

    # 兼容：账号、显示名，或「账号 显示名」
    candidates = [raw]
    if " " in raw or "\u3000" in raw:
        first = raw.replace("\u3000", " ").split()[0]
        if first and first not in candidates:
            candidates.append(first)

    with get_conn() as conn:
        user = None
        for key in candidates:
            user = conn.execute(
                """
                SELECT id, username, display_name, role, password FROM users
                WHERE username = ? OR display_name = ?
                """,
                (key, key),
            ).fetchone()
            if user is not None:
                break
        if user is None or user["password"] != password:
            return fail(401, "账号或密码错误")

        token = secrets.token_hex(16)
        conn.execute(
            "INSERT INTO sessions (token, user_id) VALUES (?, ?)",
            (token, user["id"]),
        )
        conn.commit()

    return JSONResponse(
        {
            "code": 0,
            "data": {"token": token, "user": _user_payload(user)},
            "msg": "ok",
        }
    )


@app.post("/api/auth/logout")
def logout(authorization: str | None = Header(default=None)) -> JSONResponse:
    if authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
        with get_conn() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
    return JSONResponse({"code": 0, "data": None, "msg": "ok"})


@app.get("/api/auth/me")
def me(authorization: str | None = Header(default=None)) -> JSONResponse:
    user = current_user(authorization)
    if user is None:
        return fail(401, "请先登录")
    return JSONResponse({"code": 0, "data": _user_payload(user), "msg": "ok"})


@app.get("/api/auth/session")
def session(authorization: str | None = Header(default=None)) -> JSONResponse:
    user = current_user(authorization)
    return JSONResponse(
        {
            "code": 0,
            "data": None if user is None else _user_payload(user),
            "msg": "ok",
        }
    )


@app.get("/api/tickets")
def api_list_tickets(
    authorization: str | None = Header(default=None),
    ticket_type: str | None = Query(default=None, alias="type"),
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    source: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> JSONResponse:
    user = current_user(authorization)
    if user is None:
        return fail(401, "请先登录")
    # CS 只看自己名下；PM 看全部
    owner = user["display_name"] if user["role"] == "cs" else None
    filters = TicketFilters(
        type=ticket_type,
        status=status,
        priority=priority,
        source=source,
        q=q,
        owner=owner,
    )
    try:
        with get_conn() as conn:
            data = list_tickets(conn, filters)
    except TicketError as e:
        return fail(e.status_code, e.message)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.get("/api/tickets/{ticket_id}")
def api_get_ticket(
    ticket_id: int,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    user = current_user(authorization)
    if user is None:
        return fail(401, "请先登录")
    try:
        with get_conn() as conn:
            data = get_ticket(conn, ticket_id)
            if user["role"] == "cs" and data.get("owner") != user["display_name"]:
                return fail(403, "只能查看自己名下的需求卡")
    except TicketError as e:
        return fail(e.status_code, e.message)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.post("/api/tickets")
async def api_create_ticket(
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    user = current_user(authorization)
    if user is None:
        return fail(401, "请先登录")
    body = await request.json()
    if not isinstance(body, dict):
        body = {}
    else:
        body = dict(body)
    # 一线客服新建默认挂自己；PM 可指定，未指定则待分派给轮询 CS
    if user["role"] == "cs":
        body["owner"] = user["display_name"]
    elif not str(body.get("owner") or "").strip() or body.get("owner") == "待分派":
        with get_conn() as conn:
            from backend.db import pick_cs_owner

            body["owner"] = pick_cs_owner(conn)
    try:
        with get_conn() as conn:
            data = create_ticket(conn, body)
    except TicketError as e:
        return fail(e.status_code, e.message)
    return JSONResponse(status_code=201, content={"code": 0, "data": data, "msg": "ok"})


@app.put("/api/tickets/{ticket_id}")
async def api_update_ticket(
    ticket_id: int,
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    body = await request.json()
    try:
        with get_conn() as conn:
            data = update_ticket(conn, ticket_id, body)
    except TicketError as e:
        return fail(e.status_code, e.message)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.patch("/api/tickets/{ticket_id}/status")
async def api_patch_ticket_status(
    ticket_id: int,
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    body = await request.json()
    status = body.get("status") if isinstance(body.get("status"), str) else ""
    try:
        with get_conn() as conn:
            data = transition_ticket(conn, ticket_id, status)
    except TicketError as e:
        return fail(e.status_code, e.message)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.get("/api/knowledge")
def api_knowledge_list(
    authorization: str | None = Header(default=None),
    q: str | None = Query(default=None),
) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    with get_conn() as conn:
        data = list_articles(conn, q)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.get("/api/knowledge/search")
def api_knowledge_search(
    authorization: str | None = Header(default=None),
    q: str | None = Query(default=None),
) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    if not (q or "").strip():
        return fail(400, "请输入 q")
    with get_conn() as conn:
        data = search_articles(conn, q)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.get("/api/knowledge/{article_id}")
def api_knowledge_one(
    article_id: int,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    with get_conn() as conn:
        data = get_article(conn, article_id)
    if data is None:
        return fail(404, "手册不存在")
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.post("/api/knowledge")
async def api_knowledge_create(
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    _, err = require_pm(authorization)
    if err is not None:
        return err
    body = await request.json()
    try:
        with get_conn() as conn:
            data = create_article(conn, body)
    except KnowledgeError as e:
        return fail(e.status_code, e.message)
    return JSONResponse(status_code=201, content={"code": 0, "data": data, "msg": "ok"})


@app.put("/api/knowledge/{article_id}")
async def api_knowledge_update(
    article_id: int,
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    _, err = require_pm(authorization)
    if err is not None:
        return err
    body = await request.json()
    try:
        with get_conn() as conn:
            data = update_article(conn, article_id, body)
    except KnowledgeError as e:
        return fail(e.status_code, e.message)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.delete("/api/knowledge/{article_id}")
def api_knowledge_delete(
    article_id: int,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    _, err = require_pm(authorization)
    if err is not None:
        return err
    try:
        with get_conn() as conn:
            delete_article(conn, article_id)
    except KnowledgeError as e:
        return fail(e.status_code, e.message)
    return JSONResponse({"code": 0, "data": None, "msg": "ok"})


@app.post("/api/assist")
async def api_assist(
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    body = await request.json()
    question = body.get("question") if isinstance(body.get("question"), str) else ""
    try:
        with get_conn() as conn:
            data = assist_question(conn, question)
    except AssistError as e:
        return fail(e.status_code, e.message)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.post("/api/route/rules")
async def api_route_rules(
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    body = await request.json()
    query = body.get("query") if isinstance(body.get("query"), str) else ""
    if not query.strip():
        return fail(400, "请输入 query")
    with get_conn() as conn:
        data = rule_route(conn, query)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.post("/api/desk/route")
async def api_desk_route(
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    body = await request.json()
    query = body.get("query") if isinstance(body.get("query"), str) else ""
    if not query.strip():
        return fail(400, "请输入 query")
    try:
        with get_conn() as conn:
            data = desk_route(conn, query)
    except TicketError as e:
        return fail(e.status_code, e.message)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.get("/api/analytics")
def api_analytics(
    authorization: str | None = Header(default=None),
    days: str | None = Query(default=None),
    source: str | None = Query(default=None),
    view: str | None = Query(default=None),
) -> JSONResponse:
    user = current_user(authorization)
    if user is None:
        return fail(401, "请先登录")
    try:
        with get_conn() as conn:
            data = get_analytics(
                conn, days, source, role=user["role"], view=view
            )
    except TicketError as e:
        return fail(e.status_code, e.message)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.post("/api/analytics/summary")
def api_analytics_summary(
    authorization: str | None = Header(default=None),
    days: str | None = Query(default=None),
    source: str | None = Query(default=None),
) -> JSONResponse:
    """用大模型根据当前看板统计写运营总结。"""
    user = current_user(authorization)
    if user is None:
        return fail(401, "请先登录")
    try:
        with get_conn() as conn:
            data = get_analytics(
                conn, days, source, role=user["role"], view=None
            )
        from backend.rag_service import summarize_analytics_brief

        text = summarize_analytics_brief(data)
        if not text:
            return fail(503, "大模型暂不可用，请检查 DEEPSEEK_API_KEY 后重试")
        return JSONResponse(
            {
                "code": 0,
                "data": {"summary": text, "range": data.get("range"), "sample": data.get("sample")},
                "msg": "ok",
            }
        )
    except TicketError as e:
        return fail(e.status_code, e.message)


@app.post("/api/media/video/analyze")
async def api_video_analyze(
    file: UploadFile = File(...),
    customer_id: str | None = Form(default=None),
    customer_name: str | None = Form(default=None),
    ticket_id: str | None = Form(default=None),
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    """拆箱视频：多模态参考结论（秒数/破裂情况/破裂图）→ 写入需求卡 → 一律转人工核对。"""
    _ = current_user(authorization)
    raw = await file.read()
    try:
        result = analyze_video_bytes(file.filename or "clip.mp4", raw)
    except VideoAnalysisError as e:
        return fail(e.status_code, e.message)

    cid = (customer_id or "").strip()
    cname = (customer_name or "").strip() or "顾客"
    video_card = ticket_video_payload(result)
    a = result.get("analysis") or {}
    linked_ticket_id: int | None = None

    try:
        linked_ticket_id = int(ticket_id) if (ticket_id or "").strip() else None
    except ValueError:
        linked_ticket_id = None

    with get_conn() as conn:
        if cid:
            thread = ensure_thread(conn, cid, cname)
            if linked_ticket_id is None and thread.get("ticketId"):
                linked_ticket_id = int(thread["ticketId"])

        if linked_ticket_id is None and cid:
            owner = pick_cs_owner(conn)
            situation = a.get("damage_situation") or "拆箱视频已上传，待人工核对"
            ticket = create_ticket(
                conn,
                {
                    "type": "破损理赔",
                    "source": "客服会话",
                    "description": f"【视频理赔·待人工】{cname}：{situation}"[:500],
                    "priority": "Must",
                    "owner": owner,
                },
            )
            linked_ticket_id = int(ticket["id"])
            conn.execute(
                "UPDATE chat_threads SET ticket_id = ?, needs_human = 1 WHERE customer_id = ?",
                (linked_ticket_id, cid),
            )
            conn.commit()

        if linked_ticket_id is not None:
            ticket = attach_video_analysis(conn, linked_ticket_id, video_card)
            result = {
                **result,
                "ticketId": linked_ticket_id,
                "ticket": ticket,
            }

        if cid:
            take_over(conn, cid)
            hint = format_staff_hint(result)
            staff = {
                "intent": "both",
                "engine": f"video:{a.get('engine')}",
                "needsHuman": True,
                "ticketId": linked_ticket_id,
                "hint": hint,
                "videoAnalysis": {
                    "videoId": result.get("videoId"),
                    "frameUrls": result.get("frameUrls"),
                    "analysis": a,
                    "ticketId": linked_ticket_id,
                },
            }
            # 对客正文必须走口语草稿 + 大模型润色；禁止把「多模态/预检」等内部词甩给顾客
            from backend.agent_tone import answer_video_ready, _speak, scrub

            customer_line = scrub((a.get("customer_hint") or "").strip())
            for banned in ("多模态", "材料预检", "预检", "仅供参考，不代表赔付结论", "参考结论"):
                customer_line = customer_line.replace(banned, "")
            customer_line = customer_line.strip(" ，,。\n")
            draft = answer_video_ready()
            if customer_line:
                draft = f"{draft}\n{customer_line}"
            bot_text = _speak(
                "顾客上传了拆箱视频",
                draft,
                kind="damage",
            )
            append_message(
                conn,
                customer_id=cid,
                customer_name=cname,
                role="bot",
                text=bot_text,
                staff=staff,
            )
            result = {**result, "postedToChat": True, "customerId": cid, "handedToHuman": True}

    return JSONResponse({"code": 0, "data": result, "msg": "ok"})


@app.get("/api/track")
def api_track_list(authorization: str | None = Header(default=None)) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    with get_conn() as conn:
        numbers = list_demo_numbers(conn)
    return JSONResponse(
        {"code": 0, "data": {"numbers": numbers, "mock": True}, "msg": "ok"}
    )


@app.get("/api/track/{tracking_number}")
def api_track_one(
    tracking_number: str,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    try:
        with get_conn() as conn:
            data = get_track(conn, tracking_number)
    except TicketError as e:
        return fail(e.status_code, e.message)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.get("/api/chat/customers")
def api_chat_customers() -> JSONResponse:
    with get_conn() as conn:
        data = list_customers(conn)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.get("/api/chat/public/{customer_id}")
def api_chat_public(customer_id: str) -> JSONResponse:
    """模拟顾客窗口轮询：无需登录，只返回该顾客自己的消息。"""
    with get_conn() as conn:
        threads = {t["customerId"]: t for t in list_threads(conn)}
        thread = threads.get(customer_id)
        if thread is None:
            return JSONResponse(
                {
                    "code": 0,
                    "data": {
                        "customerId": customer_id,
                        "customerName": customer_id,
                        "needsHuman": False,
                        "takenOver": False,
                        "ticketId": None,
                        "messages": [],
                    },
                    "msg": "ok",
                }
            )
        messages = list_messages(conn, customer_id)
    return JSONResponse(
        {"code": 0, "data": {**thread, "messages": messages}, "msg": "ok"}
    )


@app.get("/api/chat/threads")
def api_chat_threads(authorization: str | None = Header(default=None)) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    with get_conn() as conn:
        data = list_threads(conn)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.get("/api/chat/threads/{customer_id}")
def api_chat_thread_detail(
    customer_id: str,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    with get_conn() as conn:
        threads = {t["customerId"]: t for t in list_threads(conn)}
        thread = threads.get(customer_id)
        if thread is None:
            return fail(404, "客户不存在")
        messages = list_messages(conn, customer_id)
        # 打开会话即已读（微信式未读清零）
        marked = mark_thread_read(conn, customer_id)
        if marked:
            thread = {**marked, "unreadCount": 0}
    return JSONResponse(
        {"code": 0, "data": {**thread, "messages": messages}, "msg": "ok"}
    )


@app.get("/api/chat/by-ticket/{ticket_id}")
def api_chat_by_ticket(
    ticket_id: int,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    with get_conn() as conn:
        data = get_thread_by_ticket(conn, ticket_id)
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.post("/api/chat/customer-send")
async def api_chat_customer_send(request: Request) -> JSONResponse:
    """模拟顾客程序调用：可不带客服 token，但需本机后端。"""
    body = await request.json()
    customer_id = str(body.get("customerId") or "").strip()
    customer_name = str(body.get("customerName") or "").strip()
    query = str(body.get("query") or "").strip()
    if not customer_id or not customer_name or not query:
        return fail(400, "请提供 customerId、customerName、query")
    try:
        with get_conn() as conn:
            # 若已接管，顾客侧不能再走自动回复
            threads = {t["customerId"]: t for t in list_threads(conn)}
            th = threads.get(customer_id)
            append_message(
                conn,
                customer_id=customer_id,
                customer_name=customer_name,
                role="user",
                text=query,
            )
            data: dict | None = None
            if th and th.get("takenOver"):
                # 已人工接管：只收顾客消息，不自动回复
                pass
            else:
                data = desk_route(conn, query)
                staff = {
                    "intent": data.get("intent"),
                    "engine": data.get("engine"),
                    "needsHuman": bool(data.get("needsHuman")),
                    "hint": data.get("hint") or "",
                    "ticketId": (data.get("ticket") or {}).get("id")
                    if data.get("ticket")
                    else None,
                }
                append_message(
                    conn,
                    customer_id=customer_id,
                    customer_name=customer_name,
                    role="bot",
                    text=data.get("answer") or "",
                    staff=staff,
                )
            messages = list_messages(conn, customer_id)
            thread = next(t for t in list_threads(conn) if t["customerId"] == customer_id)
    except TicketError as e:
        return fail(e.status_code, e.message)
    return JSONResponse(
        {
            "code": 0,
            "data": {"thread": thread, "messages": messages, "desk": data},
            "msg": "ok",
        }
    )


@app.post("/api/chat/takeover")
async def api_chat_takeover(
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    body = await request.json()
    customer_id = str(body.get("customerId") or "").strip()
    if not customer_id:
        return fail(400, "请提供 customerId")
    with get_conn() as conn:
        data = take_over(conn, customer_id)
    if data is None:
        return fail(404, "客户不存在")
    return JSONResponse({"code": 0, "data": data, "msg": "ok"})


@app.post("/api/chat/agent-reply")
async def api_chat_agent_reply(
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    if current_user(authorization) is None:
        return fail(401, "请先登录")
    body = await request.json()
    customer_id = str(body.get("customerId") or "").strip()
    text = str(body.get("text") or "").strip()
    if not customer_id or not text:
        return fail(400, "请提供 customerId 与 text")
    with get_conn() as conn:
        threads = {t["customerId"]: t for t in list_threads(conn)}
        th = threads.get(customer_id)
        if th is None:
            return fail(404, "客户不存在")
        take_over(conn, customer_id)
        append_message(
            conn,
            customer_id=customer_id,
            customer_name=th["customerName"],
            role="agent",
            text=text,
        )
        messages = list_messages(conn, customer_id)
        thread = next(t for t in list_threads(conn) if t["customerId"] == customer_id)
    return JSONResponse(
        {"code": 0, "data": {"thread": thread, "messages": messages}, "msg": "ok"}
    )
