# CustomerService v0.2.3 管理配置页与工程加固开发计划

版本：v0.2.3
计划日期：2026-06-10
计划来源：前端配置页需求、后端架构、安全、SRE、前端和技术文档五视角评审

## 关联文档

- [管理配置页规格说明](../specs/customer-service-agent/v0.2.3-admin-config-console-spec.md)
- [管理配置页任务清单](../specs/customer-service-agent/v0.2.3-admin-config-console-tasks.md)
- [管理配置页检查清单](../specs/customer-service-agent/v0.2.3-admin-config-console-checklist.md)
- [v0.2.3 评审导航页](../documents/CustomerService-v0.2.3-admin-config-console-review.md)
- [阶段 25 学习记录](../documents/learning-notes/phase-25-admin-config-and-chat-console.md)

## 当前状态

CustomerService 当前是 Python / FastAPI 后端服务，已有 `/v1/chat`、`/v1/tasks/*`、`/v1/metrics/concurrency`、`/health`、`/live` 和 `/ready` 等接口。项目尚无独立前端页面，也没有统一的配置读写 API。

本阶段新增的前端页面不是普通静态页面，而是受保护的运维控制台。它能够读取和保存 `config.yaml`，并发起智能客服问答测试，因此必须先定义 Admin 认证、配置保存、安全响应头、审计日志和运行状态边界。

## 阶段目标

v0.2.3 的目标是增加 FastAPI 内置管理配置页和问答测试台，同时补齐支撑该页面安全运行所需的工程边界。

本阶段默认使用 FastAPI 内置原生 HTML / CSS / JavaScript 页面，不引入 React、Vite 或独立前端工程。配置保存目标固定为 `config.yaml`，真实 secret 继续由 `.env` 或系统环境变量维护。

同时，本阶段必须保证宿主站接入时可以选择管理界面形态：可以使用本项目内置 `/admin`，也可以关闭内置页面只使用管理 API，或者完全由宿主站自己的控制台管理配置。

## 五视角评审摘要

### 后端架构视角

- 管理页必须拆成静态页面、配置读写 API、问答测试台三层边界。
- 配置保存成功不等于运行配置已经生效，API 和 worker 默认需要重启。
- Redis processing queue 和 ack 语义仍需修复，避免任务丢失或 processing 项残留。

### 安全视角

- `/admin` 和 `/v1/admin/config` 必须使用独立 Admin 认证边界。
- 不允许把 service token、HMAC secret、LLM API key、Redis URL 明文返回到浏览器。
- 配置写入必须限制固定文件路径，并使用校验、备份和原子替换。

### SRE 视角

- `/ready` 需要逐步增强为配置、Redis、worker、队列积压的就绪状态。
- 配置保存应生成版本、hash、保存人和保存时间，便于回滚和审计。
- 队列、worker、LLM 调用和降级路径需要指标化。

### 前端可用性视角

- 页面应按服务、LLM、知识库、模板、安全字段、Redis、并发分组。
- 保存流程应包含校验、差异预览和确认保存。
- 问答测试台必须正确展示 `rule`、`fallback`、`queued` 和任务轮询状态。

### 技术文档视角

- README 需要增加内置管理页面使用方式。
- 学习笔记应解释 FastAPI 静态页面、配置原子保存、Admin 认证和 queued 轮询。
- `learning-code/` 需要同步核心后端代码，前端静态资源可做最小学习镜像。

## 范围内

- 新增 Admin 认证边界和管理 API 设计。
- 新增配置读取、校验、备份、原子写入和脱敏返回设计。
- 新增 FastAPI 内置管理页面设计。
- 新增问答测试台和 queued 任务轮询设计。
- 新增宿主站管理界面接入模式设计，支持内置控制台、headless 管理 API、宿主管理和完全关闭。
- 补充 Redis 可靠消费、worker 心跳、`/ready` 和指标增强任务。
- 更新 v0.2.3 计划、规格、任务、检查清单、评审导航和学习笔记。

## 范围外

- 不做完整多用户后台。
- 不引入数据库配置中心。
- 不做全量热加载。
- 不创建 React / Vite 独立前端工程。
- 不在本阶段承诺完整 Prometheus / OTEL 生产化平台。
- 不在本阶段完成 100000+ 全链路真实压测。

## 优先级

### P0：必须先完成

1. 新增 `require_admin_auth`，保护 `/admin` 和 `/v1/admin/config`。
2. 配置保存只接受结构化 JSON，服务端校验后写入固定 `config.yaml`。
3. 配置写入必须备份、原子替换，并禁止 secret 明文落盘。
4. 页面明确显示保存后需要重启 API / worker。
5. 问答测试台正确处理 401、403、`fallback`、`queued` 和任务轮询。
6. 新增 `admin_ui.mode`，明确宿主站可选择内置控制台、只用管理 API、宿主管理或关闭管理能力。

### P1：上线前应完成

1. 增加 CSP、Same-Origin / CSRF 防护和 XSS 防护。
2. 增加配置保存、认证失败、测试台调用的审计日志。
3. 增加 message 长度、context 大小和 context key 限制。
4. 修复 Redis processing ack 和可靠消费语义。
5. 增加 worker 心跳和 `/ready` 依赖状态。

### P2：后续增强

1. 配置 diff、版本历史和一键回滚。
2. 测试 Redis、测试 LLM、测试宿主站知识库 URL。
3. Prometheus / OTEL 指标。
4. 错误预算和容量基线。
5. 常用客服测试模板和更完整的学习示例。

## 文档要求

- 所有新增文档使用中文 UTF-8。
- 文档中统一使用 `src.customer_service.main:app` 作为当前运行入口。
- 继续遵循运行版代码、`learning-code/` 学习镜像和学习笔记三层交付规范。
- 后续进入实现阶段时，每个运行版代码文件必须有中文文件头。
- README 和接入文档必须说明四种管理界面接入模式，避免宿主站被强制使用本项目 `/admin`。

## 测试计划

```powershell
Test-Path D:\coding\codex-project\Agents\CustomerService\doc\plans\CustomerService-v0.2.3-admin-config-console-plan.md
Test-Path D:\coding\codex-project\Agents\CustomerService\doc\specs\customer-service-agent\v0.2.3-admin-config-console-spec.md
Test-Path D:\coding\codex-project\Agents\CustomerService\doc\specs\customer-service-agent\v0.2.3-admin-config-console-tasks.md
Test-Path D:\coding\codex-project\Agents\CustomerService\doc\specs\customer-service-agent\v0.2.3-admin-config-console-checklist.md
Test-Path D:\coding\codex-project\Agents\CustomerService\doc\documents\CustomerService-v0.2.3-admin-config-console-review.md
Test-Path D:\coding\codex-project\Agents\CustomerService\doc\documents\learning-notes\phase-25-admin-config-and-chat-console.md
git diff --check
```

后续实现阶段追加：

```powershell
python -m pytest -q
python -m ruff check src tests scripts
```
