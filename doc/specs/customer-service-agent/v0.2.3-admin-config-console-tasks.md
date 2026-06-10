# CustomerService v0.2.3 管理配置页与问答测试台任务清单

版本：v0.2.3
任务日期：2026-06-10
关联计划：[CustomerService-v0.2.3-admin-config-console-plan.md](../../plans/CustomerService-v0.2.3-admin-config-console-plan.md)
关联规格：[v0.2.3-admin-config-console-spec.md](./v0.2.3-admin-config-console-spec.md)
关联检查清单：[v0.2.3-admin-config-console-checklist.md](./v0.2.3-admin-config-console-checklist.md)

## Milestone 1：Admin 认证边界

目标：为管理页面和配置 API 建立独立 Admin 认证。

文件范围：

- `src/customer_service/security/`
- `src/customer_service/api/`
- `tests/`
- `learning-code/customer_service/security/`

验收点：

- 新增 `require_admin_auth`。
- 未认证访问 `/v1/admin/config` 返回 401。
- 非 admin 访问返回 403。
- 普通 service token 不默认等同于 admin 权限。
- 学习镜像同步认证逻辑。
- 学习笔记解释 Admin 认证和 service 认证区别。

## Milestone 2：配置读写服务

目标：实现配置读取、脱敏、校验、备份和原子写入服务。

文件范围：

- `src/customer_service/core/`
- `src/customer_service/admin/`
- `tests/`
- `learning-code/customer_service/core/`

验收点：

- 只允许写固定 `config.yaml`。
- 保存前使用 Pydantic 校验。
- 不允许保存真实 secret。
- 保存前生成备份。
- 保存失败不破坏原文件。
- 写入结果可再次被配置加载器读取。

## Milestone 2.5：宿主站管理界面接入模式

目标：让宿主站可以选择使用本项目控制界面、只使用管理 API、完全使用宿主站控制台或关闭管理能力。

文件范围：

- `src/customer_service/core/config.py`
- `src/customer_service/admin/`
- `src/customer_service/main.py`
- `tests/`
- `learning-code/customer_service/core/config.py`

验收点：

- 新增 `AdminUIConfig` 或等价配置模型。
- 支持 `standalone_admin`、`headless_admin_api`、`host_managed`、`disabled` 四种模式。
- `standalone_admin` 启用 `/admin` 和 `/v1/admin/config`。
- `headless_admin_api` 禁用 `/admin`，保留受保护的 `/v1/admin/config`。
- `host_managed` 禁用 `/admin`，配置写入接口禁用或只读。
- `disabled` 禁用 `/admin` 和 `/v1/admin/config`。
- README 和学习笔记说明宿主站无需强制使用本项目控制台。

## Milestone 3：配置 API

目标：提供 `/v1/admin/config` 读取和保存接口。

文件范围：

- `src/customer_service/api/admin_config.py`
- `src/customer_service/main.py`
- `tests/`
- `learning-code/customer_service/api/admin_config.py`

验收点：

- `GET /v1/admin/config` 返回脱敏配置视图。
- `PUT /v1/admin/config` 保存合法配置。
- `GET /v1/admin/config` 返回当前 `admin_ui.mode`。
- 非法配置返回字段级错误。
- 响应明确 `requires_restart=true`。
- 不返回 `.env` 内容和 secret 明文。

## Milestone 4：安全响应头与审计日志

目标：增加管理页需要的基础 Web 安全和审计能力。

文件范围：

- `src/customer_service/security/`
- `src/customer_service/main.py`
- `tests/`

验收点：

- `/admin` 响应包含 CSP。
- 添加 `X-Content-Type-Options`、`Referrer-Policy`、`frame-ancestors` 等安全策略。
- 配置读取、保存、失败和测试台调用写审计日志。
- 审计日志不包含 secret 明文。

## Milestone 5：内置前端页面

目标：新增 FastAPI 内置原生 HTML / CSS / JavaScript 管理页面。

文件范围：

- `src/customer_service/web/admin/`
- `src/customer_service/main.py`
- `tests/`

验收点：

- `GET /admin` 返回页面。
- 仅 `standalone_admin` 模式启用 `/admin`。
- 页面按服务、LLM、知识库、模板、安全字段、Redis、并发分组。
- 页面可读取配置并渲染字段级错误。
- 页面保存前支持校验和确认。
- 页面不使用 `localStorage` 保存 token。
- 页面输出使用纯文本渲染。

## Milestone 6：问答测试台与 queued 轮询

目标：在管理页内提供智能客服问答测试能力。

文件范围：

- `src/customer_service/web/admin/`
- `tests/`
- `doc/documents/learning-notes/`

验收点：

- 可输入 `tenant_id`、`locale`、`message` 和 `context` JSON。
- 可调用 `/v1/chat`。
- 可展示 `rule`、`fallback`、`queued` 和 `llm` 模式。
- queued 时可轮询 `/v1/tasks/{task_id}`。
- 可停止轮询并处理超时。
- context JSON 格式错误时禁止发送。

## Milestone 7：Redis 队列可靠性修复

目标：修复 processing queue 和 ack 语义。

文件范围：

- `src/customer_service/concurrency/queue.py`
- `src/customer_service/concurrency/worker.py`
- `tests/`
- `learning-code/customer_service/concurrency/`

验收点：

- processing item 使用稳定 task id 或等价结构。
- ack 能可靠清理 processing 项。
- worker 崩溃后任务不静默丢失。
- retry 和 dead letter 行为有测试覆盖。

## Milestone 8：ready / metrics / worker 心跳增强

目标：增强可运行性和观测能力。

文件范围：

- `src/customer_service/main.py`
- `src/customer_service/api/metrics.py`
- `src/customer_service/concurrency/worker.py`
- `src/customer_service/worker.py`
- `tests/`

验收点：

- worker 写入 heartbeat。
- `/ready` 可反映 Redis、配置状态和 worker 心跳。
- metrics 包含队列长度、失败、超时、重试和降级计数。
- Docker healthcheck 后续可切换到 `/ready`。

## Milestone 9：测试覆盖

目标：建立 v0.2.3 回归测试。

文件范围：

- `tests/`

验收点：

- Admin API 未认证 401。
- 非 admin 403。
- 各 `admin_ui.mode` 下 `/admin` 和 `/v1/admin/config` 的启用/禁用行为正确。
- secret 不回显。
- secret 不写入 `config.yaml`。
- 路径穿越被拒绝。
- 原子写失败不破坏旧配置。
- `/admin` 返回 HTML。
- 安全响应头存在。
- 问答测试台支持 rule、fallback、queued。

## Milestone 10：learning-code 同步

目标：同步运行版后端核心代码到学习镜像。

文件范围：

- `learning-code/customer_service/`

验收点：

- Admin 认证、配置读写、配置 API、Redis 修复和 worker 心跳同步。
- 学习镜像函数签名与运行版保持一致。
- 学习镜像包含详细中文解释注释。
- 前端静态资源如不完整镜像，需要在学习笔记说明边界。

## Milestone 11：README 与学习文档更新

目标：更新用户上手和学习路径。

文件范围：

- `README.md`
- `doc/documents/learning-notes/phase-25-admin-config-and-chat-console.md`
- `doc/documents/learning-notes/README.md`

验收点：

- README 包含 `/admin` 使用方式。
- README 包含宿主站接入模式说明。
- README 说明 secret 不在页面保存。
- README 说明保存配置后需要重启 API / worker。
- 学习笔记覆盖 FastAPI 静态页、fetch、原子保存、Admin 认证和 queued 轮询。

## 总体验收

```powershell
python -m pytest -q
python -m ruff check src tests scripts
git diff --check
```

真实 Redis 可用时追加：

```powershell
python -m pytest -q -m integration
.\scripts\dev\smoke_chat.ps1
```
