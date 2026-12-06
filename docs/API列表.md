# 第 1 周 API 列表（练习版）

统一响应：`{ "code": 0|错误码, "data": ..., "msg": "..." }`  
需登录的接口：请求头加 `Authorization: Bearer <token>`

## 账号

登录账号和密码只放在本地数据库或环境变量里，不要写入仓库。

## 接口

| 方法 | 路径 | 登录 | 说明 |
|------|------|------|------|
| GET | `/api/health` | 否 | 健康检查 |
| POST | `/api/auth/login` | 否 | 登录，返回 token |
| GET | `/api/auth/me` | 是 | 当前用户 |
| GET | `/api/tickets` | 是 | 列表；可选 query：`type` / `status` / `priority` |
| POST | `/api/tickets` | 是 | 新建；status 固定为「待确认」 |
| PATCH | `/api/tickets/{id}/status` | 是 | 状态迁移 |
| GET | `/api/knowledge/search?q=` | 是 | 手册检索；空 q → 400 |
| POST | `/api/assist` | 是 | 问答；无 LLM 时 fallback + snippets；空 question → 400 |
| POST | `/api/route/rules` | 是 | 仅规则分流（不落库建卡） |
| POST | `/api/desk/route` | 是 | 分流 + 建卡/去重 + desk_sessions；空 query → 400 |

## 新建 Body 示例

```json
{
  "type": "功能诉求",
  "source": "客服会话",
  "description": "希望能改派送时间",
  "priority": "Should",
  "owner": "林舟"
}
```

## 状态迁移 Body 示例

```json
{ "status": "处理中" }
```

合法迁移：

- 待确认 → 处理中 / 已驳回
- 处理中 → 已上线 / 已驳回
- 已上线、已驳回 → 不可再迁

## 本周未做（避免误称 CRUD 齐全）

- GET `/api/tickets/{id}` 详情
- PUT 更新六字段（不含改 status）
