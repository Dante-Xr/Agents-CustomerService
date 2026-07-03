# CustomerService v0.2.3 管理配置页与问答测试台规格说明

版本：v0.2.3
规格日期：2026-06-10
关联计划：[CustomerService-v0.2.3-admin-config-console-plan.md](../../plans/CustomerService-v0.2.3-admin-config-console-plan.md)
关联评审：[v0.2.3 评审导航页](../../documents/CustomerService-v0.2.3-admin-config-console-review.md)

## 目标

v0.2.3 的目标是为 CustomerService 增加一个 FastAPI 内置管理配置页，让开发者可以在浏览器中完成基础配置查看、配置保存和智能客服问答测试。

该页面属于受保护的运维控制台，必须先具备 Admin 认证、配置安全保存、secret 脱敏、审计日志和清晰的配置生效边界。

本版本还必须支持宿主站按需选择管理界面形态：宿主站可以使用本项目内置控制台，也可以只调用管理 API，或者完全使用宿主站自己的配置控制界面。

## 范围

### 范围内

- 新增 `/admin` 内置管理页面。
- 新增 `/v1/admin/config` 配置读取和保存 API。
- 新增 Admin 认证 dependency。
- 新增 `admin_ui` 接入模式配置。
- 配置保存到固定 `config.yaml`。
- 配置保存前进行 Pydantic 校验。
- 配置保存时备份上一版并原子替换。
- 页面内置问答测试台，复用 `/v1/chat` 和 `/v1/tasks/{task_id}`。
- 增加前端安全、审计、输入限制、queued 轮询和状态展示设计。
- 补充 Redis 可靠消费、worker 心跳、`/ready` 和指标增强任务。

### 范围外

- 不实现完整多用户后台。
- 不引入数据库配置中心。
- 不支持任意文件路径写入。
- 不在浏览器中编辑真实 secret。
- 不做全量热加载。
- 不引入 React / Vite 独立前端工程。
- 不强制宿主站使用本项目内置 `/admin` 页面。

## 管理界面接入模式

新增 `admin_ui` 配置区，用于决定管理界面由本项目提供，还是由宿主站提供。

建议配置：

```yaml
admin_ui:
  mode: standalone_admin
  enabled: true
  allow_host_override: true
```

环境变量可作为部署覆盖项：

```powershell
CUSTOMER_SERVICE_ADMIN_UI_MODE=standalone_admin
CUSTOMER_SERVICE_ADMIN_UI_ENABLED=true
```

### standalone_admin

启用本项目内置 `/admin` 页面和 `/v1/admin/config` API。

适用场景：

- 本机学习和开发。
- CustomerService 独立部署。
- 没有宿主站管理后台的场景。

要求：

- `/admin` 和 `/v1/admin/config` 必须使用 Admin 认证。
- 页面只作为本项目控制台，不假设宿主站前端存在。

### headless_admin_api

禁用本项目内置 `/admin` 页面，只开放受保护的 `/v1/admin/config` API。

适用场景：

- 宿主站有自己的后台 UI。
- 宿主站希望通过 API 管理 CustomerService 配置。
- 需要统一品牌、权限和操作入口。

要求：

- `/admin` 返回 404 或明确禁用响应。
- `/v1/admin/config` 保持可用，但必须强制 Admin 认证和 CSRF / Same-Origin 或等价保护。
- API 响应不得包含任何真实 secret。

### host_managed

宿主站完全管理配置，本项目不提供配置写入 UI，也不直接写 `config.yaml`。

适用场景：

- 独立站或电商后台已经有配置中心。
- CustomerService 作为可插拔服务被宿主站编排。
- 配置通过挂载文件、环境变量、宿主站下发或部署系统注入。

要求：

- `/admin` 禁用。
- `/v1/admin/config` 的写入接口禁用或只提供只读状态。
- 本项目只读取已注入配置，不主动持久化宿主站配置。

### disabled

关闭管理页面和管理 API，仅保留客服对话和任务相关 API。

适用场景：

- 生产环境最小攻击面部署。
- 配置只通过 CI/CD、环境变量或运维系统管理。

要求：

- `/admin` 禁用。
- `/v1/admin/config` 禁用。
- `/v1/chat`、`/v1/tasks/*` 和必要健康检查保持原有行为。

## 管理页面接口

### GET /admin

返回内置管理页面 HTML。

要求：

- 默认必须受 Admin 认证或管理 UI 开关保护。
- 页面仅从同源 API 读取数据。
- 页面不在 `localStorage` 中保存 token、secret 或 API key。
- 页面输出用户输入、LLM 输出和错误信息时必须按纯文本渲染。

### GET /v1/admin/config

读取当前可编辑配置视图。

响应必须包含：

- `config`：可编辑配置区块。
- `source`：配置来源，例如 `config.yaml`。
- `admin_ui`：当前管理界面接入模式。
- `requires_restart`：固定为 `true`，表示保存后需要重启 API / worker。
- `secrets`：secret 状态，只允许返回 env 名称和是否存在，不返回真实值。

不得返回：

- `service_token`
- `hmac_secret`
- LLM API key 明文
- Redis URL 明文
- `.env` 原始内容

### PUT /v1/admin/config

保存配置。

请求必须是结构化 JSON，不接受任意 YAML 字符串作为主要保存入口。

保存流程：

1. 校验 Admin 认证。
2. 校验请求体 schema。
3. 使用 Pydantic 子模型校验配置字段。
4. 拒绝 secret 明文字段。
5. 生成配置 diff 摘要。
6. 备份当前 `config.yaml`。
7. 写入临时文件。
8. 原子替换目标 `config.yaml`。
9. 返回配置版本、hash、保存时间和需要重启提示。

## Admin 认证边界

新增 `require_admin_auth`。

要求：

- 不复用普通 service token 作为默认管理权限。
- 预留 `admin` role。
- 未认证返回 401。
- 非 admin 返回 403。
- 认证失败不得泄露 token、签名、secret 或内部配置。
- 后续可扩展 HMAC timestamp、nonce 和防重放能力。

## 配置保存规则

### 可编辑字段

- `service.name`
- `service.version`
- `service.host`
- `service.port`
- `llm.provider`
- `llm.model`
- `llm.base_url`
- `llm.api_key_env`
- `llm.timeout_seconds`
- `llm.max_retries`
- `knowledge.local_enabled`
- `knowledge.host_enabled`
- `knowledge.host_search_url`
- `templates.default_locale`
- `templates.exact_reply_enabled`
- `security.bearer_token_env`
- `security.hmac_secret_env`
- `security.allowlist_fields`
- `security.denylist_fields`
- `admin_ui.mode`
- `admin_ui.enabled`
- `admin_ui.allow_host_override`
- `redis.url_env`
- `redis.socket_timeout_seconds`
- `redis.health_check_interval_seconds`
- `concurrency.mode`
- `concurrency.max_global_queue_size`
- `concurrency.max_tenant_queue_size`
- `concurrency.max_global_llm_concurrency`
- `concurrency.max_tenant_llm_concurrency`
- `concurrency.task_ttl_seconds`
- `concurrency.result_ttl_seconds`
- `concurrency.enqueue_timeout_ms`
- `concurrency.dequeue_block_seconds`

### 禁止字段

- `service_token`
- `hmac_secret`
- `CUSTOMER_SERVICE_API_TOKEN` 明文值
- `CUSTOMER_SERVICE_HMAC_SECRET` 明文值
- `CUSTOMER_SERVICE_LLM_API_KEY` 明文值
- Redis URL 明文值
- 任意未知 secret 字段

## 问答测试台行为

问答测试台复用现有主链路，不新增绕过 Agent 的测试接口。

测试字段：

- `tenant_id`
- `locale`
- `message`
- `context` JSON
- 认证方式

展示字段：

- 回答正文
- `answer_mode`
- `intent`
- `llm_used`
- `missing_fields`
- `knowledge_sources`
- `task_id`
- `queue_position`
- `retry_after_seconds`
- 原始 JSON 折叠区

queued 处理：

- 当 `/v1/chat` 返回 `answer_mode=queued` 时，页面展示任务 ID。
- 页面支持轮询 `/v1/tasks/{task_id}`。
- 页面支持停止轮询。
- 轮询超时后给出明确提示，不无限循环。

## 安全要求

- `/admin` 和 `/v1/admin/config` 必须强制 Admin 认证。
- `headless_admin_api`、`host_managed` 和 `disabled` 模式不得暴露可用的内置 `/admin` 控制台。
- `host_managed` 和 `disabled` 模式不得允许本项目写入宿主站配置。
- 配置保存接口必须限制 Same-Origin 或等价 CSRF 防护。
- 页面必须使用 CSP，禁止不必要的 inline script。
- 前端禁止使用 `innerHTML` 渲染服务端返回文本。
- 请求体大小、message 长度和 context JSON 大小必须有限制。
- 配置保存、认证失败、测试台调用必须写审计日志。
- 审计日志不得记录 secret 明文。
- CORS 默认关闭，生产环境必须显式白名单。

## 稳定性要求

- 配置保存必须备份和原子替换。
- 保存失败不得破坏原配置。
- 保存成功后明确提示需要重启 API / worker。
- `/ready` 后续应包含配置加载状态、Redis 状态、队列积压和 worker 心跳。
- Redis processing ack 必须修复为稳定 task id 或等价可靠语义。
- worker 应增加 heartbeat、last_success、last_error 和处理中 task 观测字段。

## 可观测性要求

后续指标至少应覆盖：

- API 请求数、延迟和错误率。
- 队列长度和最老排队时间。
- 入队 rejected 数。
- worker processed、failed、timeout、retry、dead letter 数。
- LLM 调用延迟、超时、限流和失败数。
- Redis ping 延迟。
- 配置保存成功、失败和当前 config hash。

## 文档与学习要求

- README 增加内置管理页面使用方式。
- README 增加宿主站接入模式说明，明确宿主站可以选择不用本项目 `/admin`。
- `learning-code/` 同步核心后端配置 API 和认证逻辑。
- 学习笔记新增 [阶段 25](../../documents/learning-notes/phase-25-admin-config-and-chat-console.md)。
- 前端静态资源可只做最小学习镜像，避免教学代码过重。

## 验收命令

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
