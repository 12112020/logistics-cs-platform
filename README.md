# 物流客服知识库与诉求管理（30 天练习版）

- 做：需求卡、手册/RAG 检索、答手册/报诉求分流、演示轨迹与看板
- 不做：自动判定必赔/必迟到；不接真实承运商 API
- 接口：`{ code, data, msg }`

## 本周已完成（第 1 周）

1. 登录（token）
2. 需求卡：列表 / 新建 / 状态机（详情与普通更新见 `docs/PYTHON_TODO.md`）

## 后续

3. 知识手册检索（带出处）
4. 客服分流（handbook / ticket / both）
5. 演示运单轨迹
6. 效果看板（会话统计）

## 本地账号

账号写在本地数据库里。密码用环境变量 `DEMO_CS_PASSWORD`、`DEMO_PM_PASSWORD`，不要写进仓库，也不要写在登录页上。

## 建库

```powershell
cd F:\Finish\logistics-cs
.\.venv\Scripts\python.exe scripts\init_db.py
```

注意：会删除旧 `db\app.db` 后重建。

## 启动后端

```powershell
cd F:\Finish\logistics-cs
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 3001
```

浏览器：

- 首页：http://127.0.0.1:3001/
- 接口文档：http://127.0.0.1:3001/docs

演示请求备忘：根目录 `tests.http`  
接口说明：`docs/API列表.md`  
后续待办：`docs/PYTHON_TODO.md`

## PowerShell 带中文建卡（避免乱码）

先登录把 token 放进 `$token`，再：

```powershell
$json = '{"type":"功能诉求","source":"客服会话","description":"测试","priority":"Should","owner":"林舟"}'
$bytes = [System.Text.Encoding]::UTF8.GetBytes($json)
Invoke-RestMethod -Method POST -Uri http://127.0.0.1:3001/api/tickets -Headers @{ Authorization = "Bearer $token" } -ContentType "application/json; charset=utf-8" -Body $bytes
```

## 分流 intent 说明

客服一句话经 `POST /api/desk/route` 后：

| intent | 含义 | 是否建需求卡 |
|--------|------|----------------|
| handbook | 纯咨询，按手册答 | 否（desk_sessions.ticket_id 为空） |
| ticket | 要跟进的事 | 是 |
| both | 既答手册又记诉求（如办赔） | 是 |

建卡时：来源固定「客服会话」，负责人「待分派」，状态「待确认」。  
同句重复分流会去重，复用未结束的卡。
