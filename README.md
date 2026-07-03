# CustomerService Agent

> 面向电商独立站的可插拔智能客服服务，基于 Python、FastAPI、Redis 队列、worker 和 LangChain 相关抽象构建。

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-green.svg)](https://fastapi.tiangolo.com/)
[![LangChain](https://img.shields.io/badge/LangChain-0.2+-orange.svg)](https://python.langchain.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

CustomerService 的目标是把“智能客服能力”从宿主电商站点中拆出来，作为独立服务运行。宿主站继续掌控用户身份、订单权限和业务数据；CustomerService 负责规则路由、模板回复、知识检索、异步排队、worker 消费和 LLM 调用。

## 当前状态

当前功能阶段是 `v0.2.4 framework hardening`。这个阶段重点补齐安全、可靠性、可观测性和未来框架迁移边界。

需要区分几个版本标识：

| 标识 | 当前值 | 说明 |
|------|--------|------|
| 功能阶段 | `v0.2.4` | 当前开发文档和功能验收阶段 |
| `pyproject.toml` 包版本 | `0.1.0` | Python package version 尚未同步到功能阶段 |
| `config.yaml.example` 默认 `service.version` | `v0.1.0` | 配置示例中的服务版本字段 |
| `src/customer_service/__init__.py` `SERVICE_VERSION` | `v0.2.2` | 运行时健康检查等接口使用的版本常量 |

这不是完整 SaaS 平台，也不是已经接好 LangGraph、RQ、LlamaIndex、Haystack 的生产系统。当前项目适合学习 Python/FastAPI/LangChain/Redis 服务化设计，也适合作为独立站智能客服模块的后端原型。

## 你可以用它做什么

- 提供 `POST /v1/chat` 智能客服接口。
- 用 Redis queue + worker 处理需要 LLM 的慢任务。
- 用规则回复和模板回复减少 token 消耗。
- 读取服务自身知识库，并预留宿主站知识库接入边界。
- 通过 `/admin` 管理配置页做基础配置和 Chat 测试。
- 通过 `admin_ui.mode` 选择使用本项目管理页，或由宿主站接管配置界面。
- 使用请求级限流、HMAC 防重放、tenant 绑定和配置写锁增强安全边界。
- 暴露 `/v1/metrics/concurrency` 业务诊断指标。
- 可选暴露 Prometheus `/metrics` 文本指标。
- 使用 trace context 和 LLM tracing 脱敏 hook 做可观测性预留。
- 通过 `learning-code/` 和 `doc/documents/learning-notes/` 学习项目实现路径。

## 快速开始

### 前置条件

- Python 3.11+
- Windows PowerShell 或等效终端
- 可选：本机 Redis，用于 `concurrency.mode: redis_queue`

### 安装依赖

```powershell
pip install -e .
pip install -e .[dev]
```

### 准备配置

```powershell
copy config.yaml.example config.yaml
copy .env.example .env
```

常用环境变量：

```env
CUSTOMER_SERVICE_CONFIG_FILE=config.yaml
CUSTOMER_SERVICE_API_TOKEN=change-me-service-token
CUSTOMER_SERVICE_HMAC_SECRET=change-me-hmac-secret
CUSTOMER_SERVICE_ADMIN_TOKEN=change-me-admin-token
CUSTOMER_SERVICE_REDIS_URL=redis://127.0.0.1:6379/0
CUSTOMER_SERVICE_LLM_API_KEY=sk-your-api-key
```

真实 token、HMAC secret、LLM API key 和 Redis URL 应放在 `.env` 或系统环境变量中，不要写入 `config.yaml` 明文。

### 本机 Python（开发推荐）

#### 启动 API

当前推荐开发入口：

```powershell
python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001 --reload
```

注意：当前模块级 `src.customer_service.main:app` 使用默认 disabled 配置创建，默认 token 为：

- service token：`local-dev-token`
- admin token：`local-dev-admin-token`

它不会因为设置 `CUSTOMER_SERVICE_CONFIG_FILE=config.yaml` 自动加载完整配置。需要使用自定义配置时，应通过 `create_app(config=load_config(...))` 的 app factory 路径接入，或后续补齐配置加载入口。

#### 启动 worker

```powershell
python -m src.customer_service.worker
```

worker 会读取配置和 Redis 环境变量。使用 Redis queue 模式前，请确保 Redis 可用。

本机辅助脚本位于 `scripts/dev/`：

```powershell
.\scripts\dev\check_redis.ps1
.\scripts\dev\start_api.ps1
.\scripts\dev\start_worker.ps1
.\scripts\dev\start_local_dev.ps1
```

#### 发送第一条请求

```powershell
$headers = @{ Authorization = "Bearer local-dev-token" }
$body = @{
  tenant_id = "tenant-a"
  message = "你好"
  context = @{}
  locale = "zh-CN"
} | ConvertTo-Json

Invoke-RestMethod `
  -Method Post `
  -Uri "http://127.0.0.1:8001/v1/chat" `
  -Headers $headers `
  -Body $body `
  -ContentType "application/json"
```

#### 打开管理页

`/admin` 只在 `admin_ui.mode: standalone_admin` 且对应 app 配置已加载时启用。当前默认模块级 app 不会自动读取 `config.yaml`，因此如果你直接使用上面的 uvicorn 命令，管理页不一定按配置启用。

启用后访问：

```text
http://127.0.0.1:8001/admin
```

管理 API 使用独立 Admin token，不复用普通 service token。

## 运行模式

### 并发模式

| `concurrency.mode` | 行为 |
|--------------------|------|
| `disabled` | 不启用 Redis 队列，适合最小本地调试 |
| `redis_queue` | 启用 Redis queue、worker、任务状态、LLM 并发令牌 |

### 管理界面模式

| `admin_ui.mode` | 行为 | 适用场景 |
|-----------------|------|----------|
| `standalone_admin` | 启用 `/admin` 和 `/v1/admin/config` | 本机学习、独立部署 |
| `headless_admin_api` | 禁用 `/admin`，保留配置 API | 宿主站自己做后台页面 |
| `host_managed` | 禁用 `/admin`，配置 API 只读 | 宿主站配置中心接管 |
| `disabled` | 关闭管理页面和管理 API | 最小攻击面 |

CustomerService 不强制宿主站使用本项目控制界面。宿主站可以直接使用 `/admin`，也可以自己实现后台页面并调用 `/v1/admin/config`，或者完全接管配置。

## 核心链路

### Chat 请求生命周期

```text
Client
  -> POST /v1/chat
  -> require_auth
  -> tenant 校验
  -> RuleRouter
     -> 命中规则：直接返回
     -> 需要 LLM：进入 RedisTaskQueue 或 fallback

Worker
  -> dequeue
  -> 检查 cancelled
  -> acquire LLM token
  -> CustomerAgent.chat()
  -> save_result
  -> ack / retry / dead letter
```

### CustomerAgent pipeline

`CustomerAgent` 当前主链路是显式 Python pipeline：

```text
rule -> template -> knowledge -> llm -> fallback
```

规则、模板和知识库命中时会优先短路，减少 LLM token 消耗。只有前面都未命中时才进入 LLM 分支。

### Redis queue 与 worker

Redis queue 当前支持：

- Lua 原子入队。
- 幂等键 SHA-256 hash 化。
- processing queue。
- ack。
- retry。
- dead letter queue。
- processing 恢复。
- 全局和租户级 LLM 并发令牌。

## API 概览

### 系统端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/health` | 兼容型健康检查 |
| `GET` | `/live` | 进程存活检查 |
| `GET` | `/ready` | 依赖就绪检查，Redis queue 模式下包含 worker 心跳 |

### Chat 与任务端点

这些接口默认需要 Bearer Token 或 HMAC 认证。

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/v1/chat` | 发起客服对话 |
| `GET` | `/v1/tasks/{task_id}` | 查询异步任务状态 |
| `POST` | `/v1/tasks/{task_id}/cancel` | 取消未完成任务 |
| `GET` | `/v1/metrics/concurrency` | 查看队列、LLM 并发、worker 心跳和运行计数 |

### 管理端点

管理端点需要独立 Admin token。

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/admin` | 内置管理配置页，仅 `standalone_admin` 模式启用 |
| `GET` | `/admin/static/admin.js` | 内置管理页脚本 |
| `GET` | `/v1/admin/config` | 读取脱敏配置 |
| `PUT` | `/v1/admin/config` | 保存 `config.yaml`，返回 `requires_restart: true` |

配置保存使用 `config.yaml.lock` 文件锁、备份文件和原子替换。保存后不会热生效，需要重启 API 和 worker。

### 指标端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/v1/metrics/concurrency` | 业务诊断 JSON，需要认证 |
| `GET` | `/metrics` | Prometheus 文本指标，仅 `observability.prometheus_enabled: true` 时挂载 |

不要把这两个接口混用：`/v1/metrics/concurrency` 面向业务诊断，`/metrics` 面向 Prometheus 抓取。

## 配置说明

`config.yaml.example` 当前包含这些关键区块：

| 区块 | 说明 |
|------|------|
| `service` | 服务名、版本、监听地址和端口 |
| `llm` | 模型 provider、model、base_url、timeout、retries |
| `knowledge` | 本地知识库和宿主站知识库开关 |
| `templates` | 模板默认语言和精确回复开关 |
| `security` | 认证环境变量、字段 allowlist / denylist |
| `admin_ui` | 内置管理页和宿主站接入模式 |
| `redis` | Redis URL 环境变量名和超时配置 |
| `concurrency` | 队列上限、LLM 并发、TTL、出队阻塞时间 |
| `rate_limit` | 请求级限流开关、窗口和路径前缀 |
| `observability` | Prometheus、trace、Langfuse hook 开关 |

必须保持准确的关键配置项：

- `admin_ui.mode`
- `admin_ui.enabled`
- `admin_ui.admin_token_env`
- `concurrency.mode`
- `redis.url_env`
- `rate_limit.enabled`
- `rate_limit.max_requests`
- `rate_limit.window_seconds`
- `rate_limit.protected_path_prefixes`
- `observability.prometheus_enabled`
- `observability.trace_enabled`
- `observability.langfuse_enabled`
- `security.bearer_token_env`
- `security.hmac_secret_env`

## 可观测性与安全边界

当前已实现：

- Bearer token 认证。
- HMAC 签名认证。
- HMAC 300 秒时间窗。
- 进程内 HMAC 防重放缓存。
- `X-Tenant-Id` tenant 绑定。
- 请求级限流 middleware。
- Prometheus `/metrics` 可选端点。
- trace context middleware，返回 `X-Trace-Id` 和 `traceparent`。
- LLM tracing 脱敏 hook。
- 管理配置保存审计日志。
- 配置 hash 审计字段。

当前未实现完整 OpenTelemetry exporter、collector、Grafana 或云原生监控平台。

## 未来预留边界

### LangGraph

当前没有把 `CustomerAgent` 改写成 LangGraph，也没有引入 `langgraph` 运行时依赖。

v0.2.4 只预留：

- `AgentContext`
- `AgentStepResult`
- `ToolInvocation`
- `HumanApprovalRequest`
- `StateRecoveryPoint`

当客服从“问答型”升级到“售前 / 售后业务流程自动化”时，再评估引入 LangGraph，例如退款审批、订单修改、库存确认、CRM/ERP 工具链和 human-in-the-loop。

### RQ

当前默认队列仍是现有 `InMemoryTaskQueue` / `RedisTaskQueue`。v0.2.4 只新增 `TaskQueuePort` 和 `RQTaskQueueAdapterPlaceholder`，不启用 RQ。

### RAG adapter

当前没有引入 LlamaIndex 或 Haystack。v0.2.4 只定义：

- `RetrievalQuery`
- `RetrievalResult`
- `RetrievalAdapter`
- `LocalKnowledgeRetrievalAdapter`

后续可以把本地知识库、宿主站知识库、向量检索或混合检索接到同一 adapter 边界。

## 项目结构

```text
CustomerService/
├── app/                            # uvicorn 兼容入口
├── src/customer_service/           # 运行版源码
│   ├── adapters/                   # 宿主站知识库适配器
│   ├── admin/                      # 管理配置读取与保存
│   ├── api/                        # chat / tasks / metrics / admin routers
│   ├── concurrency/                # Redis 队列、限流、worker、队列 port
│   ├── core/                       # 配置与错误定义
│   ├── knowledge/                  # 本地知识库与 retrieval adapter
│   ├── llm/                        # 模型工厂与 Fake LLM
│   ├── observability/              # Prometheus 和 trace context
│   ├── rules/                      # 低 token 规则引擎
│   ├── schemas/                    # Pydantic 数据模型
│   ├── security/                   # 认证、HMAC、限流、脱敏
│   ├── service/                    # CustomerAgent、LLM tracing、graph contracts
│   ├── templates/                  # 回复模板
│   ├── main.py                     # FastAPI app factory 与模块级 app
│   └── worker.py                   # worker 入口
├── learning-code/                  # 学习镜像代码，不参与生产构建
├── scripts/dev/                    # 本机开发脚本
├── tests/                          # pytest 测试
├── doc/                            # plans / specs / documents / learning-notes
├── config.yaml.example             # 配置示例
├── docker-compose.example.yml      # Docker Compose 示例
├── Dockerfile                      # 容器镜像构建文件
└── pyproject.toml                  # Python 依赖与测试配置
```

## learning-code 与 learning-notes

运行版代码位于 `src/customer_service/`。

学习镜像代码位于 `learning-code/customer_service/`，它和 `src/` 保持同路径、同函数、同行为，但加入更详细的中文注释。`learning-code/` 不参与测试、打包和部署。

学习文档入口：

- `doc/documents/learning-notes/README.md`

当前学习记录已推进到 Phase 36，覆盖 Redis 原子限流、HMAC 防重放、请求限流、Prometheus、trace、LLM tracing、Agent pipeline、配置写锁、RQ 预留、LangGraph 预留和 RAG adapter 预留。

## 文档目录

- `doc/plans/`：开发计划文档
- `doc/specs/customer-service-agent/`：版本化 spec / tasks / checklist
- `doc/documents/`：项目介绍、评审、审计和学习文档
- `doc/documents/learning-notes/`：按阶段维护的学习记录

## 测试与检查

运行全部测试：

```powershell
python -m pytest -q
```

只跑外部服务集成测试：

```powershell
python -m pytest -q -m integration
```

静态检查：

```powershell
python -m ruff check src tests
```

检查格式问题：

```powershell
git diff --check
```

当前 v0.2.4 收口验证结果：

```text
186 passed, 1 skipped
```

## Docker 用法

Docker 是可选的集成验收和部署演练方式，不是本机开发必需条件。

```powershell
docker compose -f docker-compose.example.yml up --build
```

```powershell
docker build -t customer-service-agent:v0.2.4 .
```

执行这些命令前，需要 Docker daemon 可用。

## 许可证

MIT License
