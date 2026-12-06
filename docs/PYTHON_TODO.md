# 练习版待办

## 已完成（可保留勾选）

- [x] 知识手册检索 API（返回带 source 出处）
- [x] 客服分流 handbook / ticket / both（规则版 desk/route）
- [x] assist fallback + 红线
- [x] desk_sessions + 去重建卡

## 后续功能

- [ ] 演示运单轨迹 API（Day14 仅登记，未实现）
- [ ] 效果看板（会话统计）
- [ ] 可选：有 DEEPSEEK_API_KEY 时接通模型生成

## 第 1 周补齐（有空再做）

- [ ] GET `/api/tickets/{id}` 详情
- [ ] PUT `/api/tickets/{id}` 更新字段（禁止改 status）
- [ ] `/docs` 声明 Bearer（Authorize 小锁）
- [ ] 密码哈希（勿明文存 password）
- [ ] session 过期 / 登出

## 不要做

- 自动判定「必赔」「必迟到」
- 对接真实承运商 API
