# CustomerService v0.2.3 管理配置页与问答测试台检查清单

版本：v0.2.3
检查日期：2026-06-10
关联规格：[v0.2.3-admin-config-console-spec.md](./v0.2.3-admin-config-console-spec.md)
关联任务：[v0.2.3-admin-config-console-tasks.md](./v0.2.3-admin-config-console-tasks.md)

## Admin 认证检查

- [ ] `/admin` 不在未授权状态下暴露敏感功能。
- [ ] `/v1/admin/config` 未认证返回 401。
- [ ] 非 admin 身份返回 403。
- [ ] 普通 service token 不默认等同于 admin。
- [ ] 认证失败响应不泄露 token、签名或内部配置。
- [ ] 预留 admin role 扩展点。

## 宿主站接入模式检查

- [ ] 新增 `admin_ui.mode` 配置。
- [ ] 支持 `standalone_admin` 模式。
- [ ] 支持 `headless_admin_api` 模式。
- [ ] 支持 `host_managed` 模式。
- [ ] 支持 `disabled` 模式。
- [ ] `standalone_admin` 模式启用本项目 `/admin`。
- [ ] `headless_admin_api` 模式禁用 `/admin`，保留受保护的 `/v1/admin/config`。
- [ ] `host_managed` 模式禁用 `/admin`，不由本项目写宿主站配置。
- [ ] `disabled` 模式禁用 `/admin` 和 `/v1/admin/config`。
- [ ] README 明确宿主站可以选择自己的配置控制界面。

## 配置保存安全检查

- [ ] 配置保存只接受结构化 JSON。
- [ ] 服务端使用 Pydantic 校验配置。
- [ ] 只允许写固定 `config.yaml`。
- [ ] 拒绝任意路径、`..` 和异常文件目标。
- [ ] 保存前备份上一版。
- [ ] 使用临时文件和原子替换。
- [ ] 保存失败不破坏旧配置。
- [ ] 保存成功返回 config hash 和需要重启提示。

## Secret 脱敏检查

- [ ] 不返回 `service_token` 明文。
- [ ] 不返回 `hmac_secret` 明文。
- [ ] 不返回 LLM API key 明文。
- [ ] 不返回 Redis URL 明文。
- [ ] 不返回 `.env` 原始内容。
- [ ] `config.yaml` 中不写入真实 secret。
- [ ] 审计日志不记录 secret 明文。

## 前端安全检查

- [ ] 页面使用 Same-Origin 请求。
- [ ] 配置保存接口具备 CSRF 或等价防护。
- [ ] 页面不使用 `innerHTML` 渲染服务端文本。
- [ ] 页面不把 token 保存到 `localStorage`。
- [ ] `/admin` 响应包含 CSP。
- [ ] 响应包含 `X-Content-Type-Options`。
- [ ] 响应包含 `Referrer-Policy`。
- [ ] 页面可键盘操作，错误提示可被辅助技术识别。

## 问答测试台检查

- [ ] 可输入 `tenant_id`。
- [ ] 可输入 `locale`。
- [ ] 可输入 `message`。
- [ ] `context` JSON 有格式校验。
- [ ] message 长度有限制。
- [ ] context 大小有限制。
- [ ] 支持展示 `rule`。
- [ ] 支持展示 `fallback`。
- [ ] 支持展示 `queued`。
- [ ] queued 时可轮询 `/v1/tasks/{task_id}`。
- [ ] 轮询可停止并有超时上限。
- [ ] 原始 JSON 默认折叠展示。

## Redis 可靠性检查

- [ ] processing item 使用稳定 task id 或等价结构。
- [ ] ack 能可靠清理 processing 项。
- [ ] worker 崩溃后任务不静默丢失。
- [ ] retry count 可观测。
- [ ] 超过重试上限进入 dead letter。
- [ ] Redis 不可用时保留规则和模板降级回复。

## 可观测性检查

- [ ] 配置保存成功和失败可审计。
- [ ] 测试台调用可审计。
- [ ] worker heartbeat 可查询。
- [ ] `/ready` 能反映 Redis 状态。
- [ ] `/ready` 能反映 worker 心跳。
- [ ] metrics 包含队列长度。
- [ ] metrics 包含 rejected、failed、timeout、retry 和 dead letter。
- [ ] 日志包含 request_id、tenant_id、task_id 和 config hash。

## 文档与学习镜像检查

- [ ] README 增加 `/admin` 使用方式。
- [ ] README 增加宿主站接入模式说明。
- [ ] README 说明 secret 不由页面保存。
- [ ] README 说明保存后需要重启 API / worker。
- [ ] `learning-code/` 同步核心后端代码。
- [ ] 学习镜像函数签名与运行版一致。
- [ ] 学习笔记新增阶段 25。
- [ ] 新增文档使用中文 UTF-8。

## 测试验收检查

- [ ] `python -m pytest -q` 通过。
- [ ] `python -m ruff check src tests scripts` 通过。
- [ ] `git diff --check` 通过。
- [ ] 真实 Redis 可用时 integration 测试通过。
- [ ] 管理页面人工访问验证通过。
- [ ] 问答测试台 rule / queued / fallback 验证通过。
