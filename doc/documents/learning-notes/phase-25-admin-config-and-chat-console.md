# 阶段 25：管理配置页与问答测试台

## 基本信息

- 版本：v0.2.3
- 开发日期：2026-06-10
- 关联任务：[v0.2.3 管理配置页任务清单](../../specs/customer-service-agent/v0.2.3-admin-config-console-tasks.md)

## 本阶段目标

本阶段学习如何在 FastAPI 后端服务中增加一个内置管理页面，用于读取和保存 `config.yaml`，并在同一个页面中测试智能客服问答能力。

这个页面不是普通前端页面，而是受保护的运维控制台。学习重点包括：Admin 认证、配置文件原子保存、secret 脱敏、前端 fetch 调试、queued 任务轮询和保存后重启的工程语义。

## 本次完成内容

- 新增 `AdminUIConfig`，支持 `standalone_admin`、`headless_admin_api`、`host_managed`、`disabled` 四种宿主站接入模式。
- 新增 `require_admin_auth`，让管理 API 使用独立 Admin token，不把普通 service token 当作管理权限。
- 新增 `/v1/admin/config`，支持脱敏读取配置和安全保存 `config.yaml`。
- 新增配置保存服务，包含 secret 明文字段拒绝、Pydantic 校验、备份和原子替换。
- 新增 FastAPI 内置 `/admin` 页面和最小 JavaScript 测试台入口。
- 更新 `.env.example` 和 `config.yaml.example`，加入 Admin token 和 `admin_ui` 示例。
- 修复 Redis processing queue 的 ack 格式不一致问题，避免处理完成的任务残留在 processing 队列。
- 同步 `learning-code/` 中的配置、认证、主应用、配置 API、配置服务和 Redis queue 学习镜像。
- 更新 README 和学习记录索引。

## 涉及文件

- [管理配置页开发计划](../../plans/CustomerService-v0.2.3-admin-config-console-plan.md)
- [管理配置页规格说明](../../specs/customer-service-agent/v0.2.3-admin-config-console-spec.md)
- [管理配置页任务清单](../../specs/customer-service-agent/v0.2.3-admin-config-console-tasks.md)
- [管理配置页检查清单](../../specs/customer-service-agent/v0.2.3-admin-config-console-checklist.md)
- [管理配置页评审导航页](../CustomerService-v0.2.3-admin-config-console-review.md)
- [运行版配置模型](../../../src/customer_service/core/config.py)
- [运行版 Admin 配置 API](../../../src/customer_service/api/admin_config.py)
- [运行版配置保存服务](../../../src/customer_service/admin/config_service.py)
- [运行版安全上下文](../../../src/customer_service/security/context.py)
- [运行版主应用入口](../../../src/customer_service/main.py)
- [学习镜像配置保存服务](../../../learning-code/customer_service/admin/config_service.py)
- [v0.2.3 配置页测试](../../../tests/test_admin_config_console.py)

## Python 知识点

### Pydantic 校验

配置保存不能直接相信前端提交内容。推荐流程是前端提交结构化 JSON，后端使用 Pydantic 模型校验字段类型、范围和 URL 格式。

关键点：

- `Field(ge=1)` 可限制数值下限。
- `HttpUrl` 可校验 URL。
- `model_validate()` 可把 dict 转换为受校验对象。
- 校验失败应返回字段级错误，方便前端定位。

### 原子写文件

直接覆盖 `config.yaml` 有风险。如果写到一半进程退出，配置文件可能损坏。

推荐流程：

1. 读取当前 `config.yaml`。
2. 备份为 `config.yaml.bak` 或带时间戳的备份。
3. 写入临时文件。
4. 刷新文件内容。
5. 用原子替换把临时文件替换为 `config.yaml`。

学习重点是区分“写文件成功”和“服务已经使用新配置”。本阶段默认保存后需要重启 API / worker。

## FastAPI 知识点

### 静态页面托管

FastAPI 可以直接返回 HTML，也可以挂载静态文件目录。v0.2.3 计划使用内置页面，避免为了学习配置功能额外引入 Node、React 或 Vite。

管理页建议拆分为：

- HTML：页面结构。
- CSS：布局和状态样式。
- JavaScript：fetch 请求、表单状态、问答测试台、轮询逻辑。

## 宿主站接入模式知识点

智能客服作为可插拔服务时，不能假设所有宿主站都会使用本项目内置 `/admin`。独立站、CMS 或电商后台可能已经有自己的配置控制台。

v0.2.3 需要学习四种接入模式：

- `standalone_admin`：启用本项目 `/admin` 和 `/v1/admin/config`，适合本机学习和独立部署。
- `headless_admin_api`：禁用 `/admin`，只开放受保护的 `/v1/admin/config`，由宿主站自己做页面。
- `host_managed`：宿主站完全管理配置，本项目只读取注入配置。
- `disabled`：关闭管理页面和管理 API，只保留客服对话能力。

这个设计体现了插件化服务的一个原则：服务可以自带默认控制台，但不能强制宿主站使用它。

### Dependency 认证

普通客服 API 使用 service 认证，但管理页需要更高权限。新增 `require_admin_auth` 的原因是：

- 管理页可以修改配置。
- 管理页可以发起测试请求。
- 管理页可能看到运行状态。

所以 Admin 认证应独立于普通 service token，后续可扩展 admin role、session、HMAC 防重放或反向代理鉴权。

## LangChain / LLM 知识点

问答测试台测试的是主链路，而不是直接调用模型。它应复用 `/v1/chat`，这样才能观察规则直答、模板、知识库、LLM 和队列模式。

结果中最重要的字段是：

- `answer_mode`：回答来源。
- `llm_used`：是否消耗 LLM。
- `intent`：规则识别结果。
- `task_id`：queued 模式下的异步任务 ID。

当 `answer_mode=queued` 时，不代表系统失败，而是任务进入 Redis 队列等待 worker 执行。

## Redis 知识点

queued 轮询依赖 Redis 队列和任务状态。

测试台需要理解三个状态：

- API 已接收请求并入队。
- worker 正在处理任务。
- 任务成功、失败、超时、取消或进入 dead letter。

后续 v0.2.3 实现时还要修复 processing queue 和 ack 语义，避免 worker 崩溃造成任务静默丢失。

## 前端 fetch 调试

基础请求示例：

```javascript
await fetch("/v1/chat", {
  method: "POST",
  headers: {
    "Content-Type": "application/json",
    "Authorization": "Bearer <token>"
  },
  body: JSON.stringify({
    tenant_id: "tenant-a",
    message: "你好",
    context: {},
    locale: "zh-CN"
  })
});
```

调试重点：

- 401：认证缺失或 token 错误。
- 403：身份不是 admin 或 tenant 不匹配。
- 422：请求体字段校验失败。
- 503：Redis 或关键依赖未就绪。

## queued 任务轮询调试

当 `/v1/chat` 返回 `task_id` 后，页面应轮询：

```text
GET /v1/tasks/{task_id}?tenant_id=tenant-a
```

前端需要设置轮询间隔和超时上限，不能无限轮询。用户也应能手动停止轮询。

## 常见错误

### 401 或 403

症状：页面无法读取配置或无法发送测试消息。

排查：

- 检查是否输入 Admin token。
- 检查调用的是管理 API 还是普通客服 API。
- 检查 service token 是否被误当成 admin token。
- 检查当前 `admin_ui.mode` 是否允许访问 `/admin` 或 `/v1/admin/config`。

### 配置保存后未生效

症状：页面显示保存成功，但 API 行为没有变化。

原因：v0.2.3 默认保存后需要重启 API / worker。

处理：

- 重启 `src.customer_service.main:app`。
- 重启 worker。
- 再访问 `/ready` 和 `/admin` 检查状态。

### Redis 不可用

症状：LLM 问答返回 fallback 或 queued 任务不被消费。

排查：

- 检查 `CUSTOMER_SERVICE_REDIS_URL`。
- 运行 `.\scripts\dev\check_redis.ps1`。
- 检查 worker 是否启动。

### context JSON 格式错误

症状：前端无法发送测试消息，或 API 返回 422。

处理：

- 确认 context 是 JSON object。
- 不要输入注释、尾逗号或非 JSON 字符串。

### secret 被误写入配置文件

症状：`config.yaml` 出现 token、API key 或 Redis URL 明文。

处理：

- 立即撤销该配置。
- 轮换泄露的 secret。
- 恢复上一版备份。
- 补充测试，确保保存接口拒绝 secret 明文字段。

## 调试命令

```powershell
python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001 --reload
python -m src.customer_service.worker
.\scripts\dev\check_redis.ps1
.\scripts\dev\smoke_chat.ps1
python -m pytest -q
python -m ruff check src tests scripts
git diff --check
```

## 排查思路

按以下顺序排查：

1. 页面是否能打开 `/admin`。
2. 当前 `admin_ui.mode` 是否允许本项目页面。
3. 管理 API 是否返回 401、403、422 或 500。
4. 配置文件是否写入成功且没有 secret 明文。
5. 保存后是否已经重启 API / worker。
6. `/ready` 是否显示依赖就绪。
7. `/v1/chat` 是 rule、fallback 还是 queued。
8. queued 任务是否能通过 `/v1/tasks/{task_id}` 查到状态。

## 验收结果

本阶段已完成第一批 P0/P1 基础能力：Admin UI 接入模式、Admin 认证、配置 API、配置脱敏读取、安全保存、内置页面骨架、Redis processing ack 修复、README 和 `learning-code/` 同步。

已通过：

```powershell
python -m pytest -q
python -m ruff check src tests
git diff --check
```

剩余后续任务包括：完整配置表单交互、queued 自动轮询 UI、审计日志、worker heartbeat、`/ready` 增强和更完整的可观测性指标。
