# -*- coding: utf-8 -*-
"""按 2026-11-19 定稿重写 F:\\Last\\计划 十日 Excel + Word。"""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT

OUT_DIR = Path(r"F:\Last\计划")
XLSX_MAIN = OUT_DIR / "十日文件复刻计划表.xlsx"
XLSX_ALT = OUT_DIR / "十日定稿计划表-按今日.xlsx"
DOCX_MAIN = OUT_DIR / "十日文件复刻计划表.docx"
DOCX_ALT = OUT_DIR / "十日定稿计划表-按今日.docx"

DAYS = [
    {
        "day": "D1",
        "title": "库与账号地基",
        "goal": "表结构、种子账号、连库、一键重建与 roster 迁移写完",
        "why": "没有库和定稿账号，后面权限、看板、建卡分人都无处落脚。",
        "files": [
            "db/schema.sql — tickets/users/sessions/knowledge/desk_sessions(含 agent)/shipment_tracks",
            "db/seed.sql — 本地演示账号（密码不入库）；手册全文；3 个演示运单（无预置顾客、无演示需求卡）",
            "backend/db.py — get_conn、roster 迁移、pick_cs_owner、清空旧聊天",
            "scripts/init_db.py — 删旧库并执行 schema+seed",
            "requirements.txt — Python 依赖",
            ".env.example — PORT 与 DEEPSEEK_API_KEY 模板（无真钥匙）",
        ],
        "checks": [
            "python scripts/init_db.py 打印 OK",
            "本地演示账号可登录，显示名正确",
            "chat_threads / chat_messages 为空",
        ],
    },
    {
        "day": "D2",
        "title": "需求卡 + 按人可见",
        "goal": "需求卡 CRUD/状态机写完；CS 只看自己、PM 看全部；自动建卡轮询分给 CS",
        "why": "需求卡是分流落点；按负责人可见是今日定稿权限。",
        "files": [
            "backend/ticket_service.py — 列表/新建/状态机 NEXT_STATUS；Filters.owner",
            "backend/main.py（工单段）— /api/tickets*；CS 强制 owner=display_name；PM 看全部",
            "backend/db.py — pick_cs_owner 轮询分卡",
        ],
        "checks": [
            "客服登录后只看到自己负责的需求卡",
            "pm 登录可见全部卡",
            "待确认→处理中成功；非法迁移返回 msg",
        ],
    },
    {
        "day": "D3",
        "title": "登录鉴权",
        "goal": "login/logout/me/session 写完；兼容账号/中文名/「账号 姓名」",
        "why": "业务接口要 Bearer；前端要存 role 才能分看板与手册写权限。",
        "files": [
            "backend/main.py（鉴权段）— login 兼容账号或显示名",
            "frontend/src/api.ts — token、user、isPm",
            "frontend/src/pages/LoginPage.tsx — 提示定稿账号（无明文一键登录）",
        ],
        "checks": [
            "使用本地账号和本地密码可以登录",
            "无 token 调 tickets → 401",
        ],
    },
    {
        "day": "D4",
        "title": "知识手册全文 + PM 增删改",
        "goal": "列表超链接进全文；仅 PM 可增删改；去掉 PM 测试条",
        "why": "RAG 读手册；产品经理维护口径；客服只读检索。",
        "files": [
            "backend/knowledge_service.py — list/get/create/update/delete；过滤测试条",
            "backend/main.py（知识段）— /api/knowledge* 写操作 require_pm",
            "frontend/src/pages/KnowledgePage.tsx — 超链接列表；PM 顶部新增/编辑/删除",
            "frontend/src/pages/KnowledgeDetailPage.tsx — 全文页",
        ],
        "checks": [
            "点「破损如何申请」能打开全文",
            "CS 写手册 → 403；PM 可新增",
            "列表无「PM手册（测试）」",
        ],
    },
    {
        "day": "D5",
        "title": "应答 skill + 红线",
        "goal": "对客先情绪再办事；禁建卡/必赔等；A0 办赔口径落地",
        "why": "情绪价值靠 skill+手册，不靠前端堆辞令。",
        "files": [
            "backend/agent_tone.py — SYSTEM_SKILL、compose_customer_answer、scrub",
            "docs/客服应答-skill.md — 可粘贴系统提示",
            "backend/assist_service.py / rag_service.py — 引用 SYSTEM_SKILL",
        ],
        "checks": [
            "纸箱破了怎么赔 → A0 致歉+视频+安排同事",
            "对客答复不含建卡/需求卡/必赔",
            "纯咨询不默认转人工话术",
        ],
    },
    {
        "day": "D6",
        "title": "规则分流 + desk 图",
        "goal": "rule_router + LangGraph desk；建卡去重；会话挂 agent",
        "why": "分流先规则钉死；图只编排，模型不写 SQL。后续改 LangGraph 主要动这批 Python。",
        "files": [
            "backend/rule_router.py — handbook/ticket/both",
            "backend/desk_graph.py — classify→log_only/persist→finish；owner=pick_cs_owner",
            "backend/desk_service.py — desk_route 薄封装",
            "backend/session_service.py — log_desk_session(含 agent)",
            "backend/main.py — POST /api/desk/route",
        ],
        "checks": [
            "运费怎么核对 → handbook 不建卡",
            "外箱破了必须赔 → both 建卡且负责人是三位 CS 之一",
            "同一描述两次 ticket_id 相同（去重）",
        ],
    },
    {
        "day": "D7",
        "title": "跨窗会话总线",
        "goal": "chat 表 + /api/chat/* + CORS；无预置顾客，新增后才出现",
        "why": "模拟窗与客服台分程序，靠服务端会话同步。",
        "files": [
            "backend/chat_service.py — threads/messages；不预置小张小李",
            "backend/main.py（chat 段）— customers/public/threads/customer-send/takeover/agent-reply/by-ticket",
            "CORSMiddleware allow_origins=*",
        ],
        "checks": [
            "GET /api/chat/threads 初始为空列表",
            "customer-send 后客服台能拉到该顾客",
            "接管后顾客消息不再自动 bot 回复",
        ],
    },
    {
        "day": "D8",
        "title": "前端壳 + 翠白主题",
        "goal": "登录与布局壳写完；路由无站内 /simulate",
        "why": "壳一次成型，后面只填页面。",
        "files": [
            "frontend/vite.config.ts — 5173 代理 /api→3001",
            "frontend/src/main.tsx、App.tsx、RequireAuth.tsx",
            "frontend/src/layouts/AppLayout.tsx — 五菜单",
            "frontend/src/index.css — 翠白主题、白聊天区、手册链接样式",
            "frontend/src/pages/LoginPage.tsx",
        ],
        "checks": [
            "登录后进 /desk",
            "侧栏五菜单可点",
            "路由表无 /simulate",
        ],
    },
    {
        "day": "D9",
        "title": "客服台 + 需求卡 + 独立模拟窗",
        "goal": "Desk 白聊天区；Tickets 进会话；独立模拟窗新增/选择",
        "why": "演示主路径：模拟窗新增→发消息→客服台同步→可转人工。",
        "files": [
            "frontend/src/pages/DeskPage.tsx — 左顾客列表（默认真空）、白聊天区、轮询 /api/chat",
            "frontend/src/pages/TicketsPage.tsx — 筛选/新建/改状态；进会话 ?ticket=",
            "F:\\Finish\\模拟顾客窗口\\index.html — 新增/选择；左侧列表；无预置顾客",
        ],
        "checks": [
            "模拟窗新增顾客发「纸箱破了」→ 客服台出现该顾客与回复",
            "需求卡「进入会话」跳回对应顾客",
            "客服台无「打开模拟客户窗口」按钮",
        ],
    },
    {
        "day": "D10",
        "title": "看板分角色 + 真底图轨迹 + 收口",
        "goal": "CS 个人看板 vs PM 团队洞；Leaflet 真底图；文档收口可演示",
        "why": "作品集完整度；地图逼真但轨迹仍演示；微调/真承运商不在这十天。",
        "files": [
            "backend/analytics_service.py — view=cs / view=pm_team",
            "frontend/src/pages/AnalyticsPage.tsx — PM 三人产出卡片",
            "frontend/src/pages/TrackPage.tsx — Leaflet + 街道底图 + 演示轨迹",
            "README.md — 启动说明（后端 3001、前端、模拟窗）",
        ],
        "checks": [
            "pm 看板显示一线客服席位",
            "查 SF123456789 见真底图折线与节点",
            "README 三行能起服；无提交真密钥",
        ],
    },
]


def _wrap(ws):
    for row in ws.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")


def write_xlsx(path: Path) -> None:
    wb = Workbook()

    ws1 = wb.active
    ws1.title = "十日总表"
    ws1.append(["天数", "主题", "今日目标", "当日文件（全部写完）", "为何这样排"])
    for d in DAYS:
        ws1.append(
            [
                d["day"],
                d["title"],
                d["goal"],
                "\n".join(d["files"]),
                d["why"],
            ]
        )
    ws1.append([])
    ws1.append(
        [
            "说明",
            "按今日定稿（2026-11-19）重写。按文件单位推进；上班上午 4～5 小时。",
            None,
            None,
            None,
        ]
    )
    ws1.append(
        [
            "结论",
            "10 天够完成主链路与演示壳。情绪精调/LoRA/真承运商 API 不在这十天；后续改 LangGraph/LangChain 默认只动 backend Python。",
            None,
            None,
            None,
        ]
    )
    ws1.column_dimensions["A"].width = 8
    ws1.column_dimensions["B"].width = 22
    ws1.column_dimensions["C"].width = 36
    ws1.column_dimensions["D"].width = 70
    ws1.column_dimensions["E"].width = 36
    for cell in ws1[1]:
        cell.font = Font(bold=True)
    _wrap(ws1)

    ws2 = wb.create_sheet("分日勾选")
    ws2.append(["天数", "序号", "文件或任务", "验收点", "完成□"])
    for d in DAYS:
        n = 0
        for f in d["files"]:
            n += 1
            ws2.append([d["day"], n, f, None, "□"])
        for c in d["checks"]:
            n += 1
            ws2.append([d["day"], n, f"【验收】{c}", c, "□"])
    ws2.column_dimensions["A"].width = 8
    ws2.column_dimensions["B"].width = 6
    ws2.column_dimensions["C"].width = 78
    ws2.column_dimensions["D"].width = 40
    ws2.column_dimensions["E"].width = 8
    for cell in ws2[1]:
        cell.font = Font(bold=True)
    _wrap(ws2)

    ws3 = wb.create_sheet("执行规则")
    rules = [
        ("规则", "说明"),
        ("单位", "按文件（或强绑定的一对文件），不是百分比进度"),
        ("完成定义", "当日列出的文件都写完，且验收条目打勾"),
        ("禁止", "当天文件没写完就提前开下一天的文件"),
        ("可顺延", "宁可 11～12 天，也不要拆碎"),
        ("工时", "建议上午 4～5 小时"),
        ("项目路径", r"F:\Finish\logistics-cs（Python 定稿）"),
        ("模拟窗", r"F:\Finish\模拟顾客窗口（独立 HTML，不在前端路由）"),
        ("对照路径", r"F:\物流项目\物流客服平台（只读对照）"),
        ("账号", "本地配置，不要把账号密码写入仓库"),
        ("权限", "CS 只看自己的需求卡；PM 看全部；仅 PM 改知识手册；PM 看板看团队洞"),
        ("LangGraph", "后续改 LangGraph/LangChain 默认只动 backend Python，前端吃稳定 API"),
        ("不上这十天", "LoRA 实操、真承运商 API、情绪价值精调（后续改手册/微调，不拆壳）"),
    ]
    for row in rules:
        ws3.append(list(row))
    ws3.column_dimensions["A"].width = 14
    ws3.column_dimensions["B"].width = 78
    for cell in ws3[1]:
        cell.font = Font(bold=True)
    _wrap(ws3)

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def write_docx(path: Path) -> None:
    doc = Document()
    title = doc.add_heading("物流客服 Python 定稿 · 十日文件计划", level=0)
    title.alignment = WD_PARAGRAPH_ALIGNMENT.LEFT

    doc.add_paragraph(
        "项目：F:\\Finish\\logistics-cs。模拟窗：F:\\Finish\\模拟顾客窗口。"
        "对照：F:\\物流项目\\物流客服平台（只读）。"
        "口径日期：2026-11-19 定稿。"
    )
    doc.add_paragraph(
        "原则：按文件单位推进——当天文件写完再停。"
        "结论：10 天够完成主链路与演示壳。"
        "后续改 LangGraph/LangChain 默认只动 backend Python。"
        "不上这十天：LoRA 实操、真承运商 API、情绪精调。"
    )

    doc.add_heading("执行规则", level=1)
    for label, text in [
        ("单位", "文件或强绑定的一对文件"),
        ("完成定义", "当日文件写完且验收打勾"),
        ("禁止", "没写完就开下一天文件"),
        ("账号", "本地配置，不要把账号密码写入仓库"),
        ("权限", "CS 只看自己的需求卡；PM 看全部"),
    ]:
        doc.add_paragraph(f"{label}：{text}")

    for d in DAYS:
        doc.add_heading(f"{d['day']} {d['title']}", level=1)
        doc.add_paragraph(f"今日目标：{d['goal']}")
        doc.add_paragraph(f"为何这样排：{d['why']}")
        doc.add_paragraph("当日文件（必须全部写完）：")
        for f in d["files"]:
            doc.add_paragraph(f"□ {f}", style="List Bullet")
        doc.add_paragraph("验收：")
        for c in d["checks"]:
            doc.add_paragraph(f"□ {c}", style="List Bullet")
        doc.add_paragraph("完成情况：□完成  □部分完成  □未完成    实际工时：________小时")
        doc.add_paragraph("卡点与明日优先：________________________________")

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)


def main() -> None:
    saved: list[str] = []
    for target, writer in (
        (XLSX_MAIN, write_xlsx),
        (DOCX_MAIN, write_docx),
    ):
        try:
            writer(target)
            saved.append(str(target))
        except PermissionError:
            alt = XLSX_ALT if target.suffix == ".xlsx" else DOCX_ALT
            writer(alt)
            saved.append(str(alt) + " (主文件被占用)")
    # 始终再写一份定稿副本，方便对照
    write_xlsx(XLSX_ALT)
    write_docx(DOCX_ALT)
    saved.append(str(XLSX_ALT))
    saved.append(str(DOCX_ALT))
    print("saved:")
    for s in saved:
        print(" ", s)


if __name__ == "__main__":
    main()
