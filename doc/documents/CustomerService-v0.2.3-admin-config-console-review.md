# CustomerService v0.2.3 管理配置页评审导航页

版本号：v0.2.3
评审日期：2026-06-10
项目根目录：`D:\coding\codex-project\Agents\CustomerService`
评审来源：`engineering-backend-architect`、`engineering-security-engineer`、`engineering-sre`、`engineering-frontend-developer`、`engineering-technical-writer`

## 说明

本文档汇总内置管理配置页和问答测试台的评审结论，并指向对应计划、规格、任务、检查清单和学习记录。

## 关联文档

- [v0.2.3 管理配置页开发计划](../plans/CustomerService-v0.2.3-admin-config-console-plan.md)
- [v0.2.3 管理配置页规格说明](../specs/customer-service-agent/v0.2.3-admin-config-console-spec.md)
- [v0.2.3 管理配置页任务清单](../specs/customer-service-agent/v0.2.3-admin-config-console-tasks.md)
- [v0.2.3 管理配置页检查清单](../specs/customer-service-agent/v0.2.3-admin-config-console-checklist.md)
- [阶段 25 学习记录](learning-notes/phase-25-admin-config-and-chat-console.md)
- [学习记录索引](learning-notes/README.md)
- [术语约定](learning-notes/naming-and-terms.md)

## 总体结论

CustomerService 当前没有前端页面。新增 `/admin` 页面可以提升学习和调试效率，但它会成为高风险管理面：页面可以保存 `config.yaml`，可以调用智能客服问答接口，也会暴露运行状态。

因此 v0.2.3 不能先做 UI 再补安全，而应先建立 Admin 认证、配置保存边界、secret 脱敏、审计日志和配置生效语义。同时，宿主站接入时不能被强制使用本项目 `/admin`，必须支持内置控制台、headless 管理 API、宿主管理和完全关闭四种模式。

## 安全性结论

- 管理页不能复用普通 service token 作为默认管理权限。
- `/admin` 和 `/v1/admin/config` 必须强制 Admin 认证。
- 配置 API 不得返回真实 token、HMAC secret、LLM API key 或 Redis URL。
- 配置保存必须限制固定 `config.yaml`，拒绝任意路径写入。
- 页面必须具备 CSP、Same-Origin / CSRF 防护和 XSS 防护。
- 测试台必须限制 message 长度、context 大小和请求频率。
- `headless_admin_api`、`host_managed` 和 `disabled` 模式不得暴露内置 `/admin`。

## 稳定性结论

- 保存 `config.yaml` 不等于 API 和 worker 已经生效。
- v0.2.3 默认采用“保存后重启 API / worker”策略。
- Redis processing queue 和 ack 语义需要修复。
- worker 需要 heartbeat、last_success、last_error 和 retry / dead letter 观测。
- `/ready` 后续应从 Redis ping 扩展到配置、队列和 worker 状态。

## 可用性结论

- 前端采用 FastAPI 内置原生 HTML / CSS / JavaScript，适合当前学习型项目。
- 宿主站可选择不用本项目内置页面，只调用管理 API 或完全使用宿主站控制台。
- 页面应按配置区块分组，不做营销页。
- 保存流程应包含校验、差异预览和确认。
- 问答测试台必须展示 `answer_mode`，不能只显示回答正文。
- queued 任务需要轮询状态、停止轮询和超时提示。

## 学习文档结论

- 需要新增阶段 25 学习记录，解释 FastAPI 静态页、配置读写、Admin 认证和 queued 轮询。
- `learning-code/` 应同步核心后端代码，前端静态资源可以最小镜像。
- README 需要说明 `/admin` 访问方式、宿主站接入模式、secret 边界和保存后重启要求。

## P0 行动清单

1. 新增 `require_admin_auth`。
2. 保护 `/admin` 和 `/v1/admin/config`。
3. 实现配置脱敏读取。
4. 实现结构化配置保存。
5. 实现备份和原子写 `config.yaml`。
6. 明确保存后需要重启 API / worker。
7. 实现问答测试台 queued 轮询。
8. 修复 Redis processing ack 可靠性问题。
9. 实现 `admin_ui.mode` 四种宿主站接入模式。

## P1 行动清单

1. 增加 CSP、Same-Origin / CSRF 防护和 XSS 防护。
2. 增加配置保存和测试台审计日志。
3. 增加 message 与 context 限制。
4. 增加 worker heartbeat。
5. 增强 `/ready` 和 metrics。
6. 更新 README、学习镜像和学习笔记。
7. 增加各接入模式的启用/禁用测试。

## P2 行动清单

1. 增加配置 diff、版本历史和回滚。
2. 增加测试 Redis、测试 LLM、测试宿主站知识库 URL。
3. 增加 Prometheus / OTEL 指标。
4. 增加错误预算和容量基线。
5. 增加常用客服场景测试模板。

## 推荐阅读顺序

1. [v0.2.3 管理配置页开发计划](../plans/CustomerService-v0.2.3-admin-config-console-plan.md)
2. [v0.2.3 管理配置页规格说明](../specs/customer-service-agent/v0.2.3-admin-config-console-spec.md)
3. [v0.2.3 管理配置页任务清单](../specs/customer-service-agent/v0.2.3-admin-config-console-tasks.md)
4. [v0.2.3 管理配置页检查清单](../specs/customer-service-agent/v0.2.3-admin-config-console-checklist.md)
5. [阶段 25 学习记录](learning-notes/phase-25-admin-config-and-chat-console.md)

## 验证命令

```powershell
python -m pytest -q
python -m ruff check src tests scripts
git diff --check
```

## 结论

v0.2.3 的重点不是简单增加一个页面，而是把“可配置、可测试、可审计、可恢复”的管理能力纳入 CustomerService 的工程主线。下一步应按 P0 行动清单先建立安全边界，再实现页面。
