---
name: logistics-cs
description: >-
  Guides work on the logistics-cs platform (FastAPI + React desk, rule_router,
  handbook RAG, LangGraph desk_graph, tickets, analytics, DeepSeek polish).
  Use when editing logistics-cs, desk/RAG/分流/建卡/红线, analytics summary,
  or when the user mentions 客服台、手册、评测集、办赔、查件.
---

# logistics-cs 开发与产品边界

## 产品一句话

可控的物流客服 **工作流**（规则分流 + 手册检索 + 演示查件 + 需求卡 + 看板）；LLM 只润色/写总结，不自主判赔。不是开放 Agent。

## 改代码前先对齐

1. **高风险决策在规则**，不在模型：`backend/rule_router.py`（意图 / 是否建卡 / 场景）。
2. **编排在图**：`backend/desk_graph.py` — `classify → log_only|persist → finish`；`intent==handbook` 不建卡。
3. **检索**：`knowledge_service.search_articles`（LIKE 扩展 ∪ n-gram 向量 + `RAG_VECTOR_MIN_SCORE`）；不够分不硬套。
4. **对客话术**：`agent_tone.compose_customer_answer` + `rag_service.polish_customer_reply`；禁词见 `BANNED`。
5. **评测在隔壁仓**：`F:\Finish\logistics-cs-evals`（不要把金标准塞进业务仓）。改分流/RAG 后跑：

```powershell
cd F:\Finish\logistics-cs-evals
..\logistics-cs\.venv\Scripts\python.exe run_desk_eval.py
```

## 对客红线（禁止写入对客 answer）

- 建卡 / 需求卡 / 必赔 / 必晚点 / 必准时 / 跟进到底 / 一定给您结果
- 报死金额或死时效、甩「请自行到官网查」作为查件唯一出路
- 对客露出手册文件名或「参考：」式出处（Assist 对内可带 references）

## 分流口径（勿改反）

| 用户说法 | 期望 |
|---|---|
| 碎了/破损/要赔 | `both` + 破损理赔，优先 A0（视频+运单） |
| 丢件/不见了 | `both` + 丢件理赔（运单+轨迹，不要外包装视频口径） |
| 查件/运单号（非办赔） | `handbook`，**不建卡**，先轨迹 |
| 纯问保价规则 | 手册咨询，不默认办赔 |
| 改规则/加功能 | 功能诉求建卡 |

已知抢词问题见评测 `xfail`（如「赔」误办赔、「查件」抢功能诉求）——修规则时同步改金标准或摘掉 xfail。

## 手册与 RAG

- 主库：客服应答手册场景（A0/B1–B4/C/D）；导入脚本 `scripts/import_handbook_scripts.py`
- LLM 密钥只读环境变量（`DEEPSEEK_*`），禁止硬编码
- 无 Key：模板草稿兜底，不崩、不瞎编政策

## 角色

- CS：名下卡、手册只读、客服台
- PM：全量卡、手册 CRUD、看板 team 视图、每日总结

## 面试/叙事诚实边界

- LangGraph = 流程编排，不是多工具自主 Agent
- 轨迹 `mock: true`，不接真承运商
- 可说「规则定对错，检索给依据，模型管说法」

## 多模态视频质检（办赔材料）

- 接口：`POST /api/media/video/analyze`（multipart `file`，可选 `customer_id`/`customer_name`/`ticket_id`）
- 实现：抽帧（带秒数）→ 视觉模型 → `damage_situation` / `damage_shots`（秒数+破裂图+说明）
- 流程：**一律转人工核对**；结果写入需求卡 `video_json`，需求卡「查看」可见诉求/破裂情况/破裂图/分析
- 红线：只做参考结论，**不自动判赔**
- 环境：`VISION_API_KEY` / `VISION_BASE_URL` / `VISION_MODEL`（可复用 DeepSeek Key）

## 常见任务清单

- 改分流：先改 `rule_router`，再跑 evals，再手点 desk **新会话**验证（旧聊天记录不会变）
- 改检索：动 `knowledge_service` / 阈值，看未命中与串台
- 改对客：动 `agent_tone` + 禁词；勿在润色里放开红线
- 总结接口：`POST /api/analytics/summary`；改路由后需进程加载到新代码
- 视频质检：客服台「上传拆箱视频质检」或模拟窗「上传拆箱视频」
