# CustomerService Agent

CustomerService 是一个面向电商独立站的可插拔智能客服服务，基于 Python、FastAPI、Redis 和 LangChain 相关抽象构建。

当前仓库推进到 `v0.2.3`，重点能力已经从“聊天接口”扩展到“管理配置页 + 问答测试台 + 可靠消费 + 运行指标 + 宿主站接入模式”：

- 公开 API 认证基线
- `SecurityContext` 与 tenant 绑定
- Redis 幂等键 hash 化
- Redis Lua 原子入队
- `/live`、`/ready`、`/health` 健康检查
- worker 可靠消费：processing queue / ack / retry / dead letter queue
- worker 心跳与运行期指标：失败、超时、重试、降级、拒绝、限流、死信计数
- `admin_ui.mode` 宿主站接入模式
- 内置 `/admin` 管理页和 `/v1/admin/config` 配置 API
- 内置 Chat 问答测试台

这不是一个已经把所有业务插件都接好的完整 SaaS 平台，而是一个正在按学习型、可插拔、可服务化方向推进的后端项目。

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-green.svg)](https://fastapi.tiangolo.com/)
[![LangChain](https://img.shields.io/badge/LangChain-0.2+-orange.svg)](https://python.langchain.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## 项目简介

CustomerService 的设计目标，是把“智能客服能力”从宿主电商站点中拆出来，作为独立服务运行：

- 宿主站继续掌控用户身份、订单权限和业务数据
- CustomerService 负责规则路由、对话编排、知识检索、异步任务排队和 LLM 调用
- 通过配置和适配器接入不同站点，而不是把客服逻辑直接写进业务代码

## 版本重点

`v0.2.3` 的主要变化，不是再扩展一个孤立接口，而是把“管理能力”补成一个完整闭环：

1. 内置管理配置页
2. 管理配置读写 API
3. Chat 测试台
4. 运行态指标和 worker 心跳
5. 宿主站可选接管管理界面
6. 配置保存与 secret 边界收紧

## 运行模式

项目当前支持以下运行模式，具体由 `config.yaml` 中的 `admin_ui.mode` 和 `concurrency.mode` 决定：

| 模式 | 行为 | 适用场景 |
|------|------|----------|
| `standalone_admin` | 启用 `/admin` 和 `/v1/admin/config` | 本机学习、独立部署 |
| `headless_admin_api` | 禁用 `/admin`，保留受保护的配置 API | 宿主站自己做后台页面 |
| `host_managed` | 禁用 `/admin`，配置写入只读或禁用 | 宿主站配置中心统一管理 |
| `disabled` | 关闭管理页面和管理 API | 最小攻击面模式 |

`concurrency.mode` 目前常用两个值：

| 模式 | 行为 |
|------|------|
| `disabled` | 不启用 Redis 队列，适合最小本地调试 |
| `redis_queue` | 启用 Redis 队列、限流和 worker |

## 运行入口

推荐入口：

- API：`python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001 --reload`
- worker：`python -m src.customer_service.worker`

兼容入口 `app.main:app` 只保留给历史过渡使用。后续开发、测试、文档和部署统一以 `src.customer_service.main:app` 为准。

## 管理配置页与 Chat 测试台

### `/admin`

`/admin` 是内置的最小管理控制台，只在 `standalone_admin` 模式下启用。

它的目标不是替代宿主站后台，而是提供：

- 查看当前配置的脱敏视图
- 修改结构化配置
- 快速验证 Chat 行为
- 在没有独立前端时完成基础运维操作

### `/v1/admin/config`

管理配置 API 采用独立的 Admin 认证边界，不复用普通 service token。

- `GET /v1/admin/config`：返回脱敏后的配置视图
- `PUT /v1/admin/config`：保存 `config.yaml`
- 保存后会提示 `requires_restart: true`
- 保存过程只记录审计动作，不记录 token、HMAC secret、LLM API key 或 Redis URL 明文

### Chat 测试台

管理页内置的 Chat 测试台会直接复用 `/v1/chat` 的主链路，可以测试：

- 规则直答
- fallback
- queued
- 任务轮询 `/v1/tasks/{task_id}`

这部分的目的，是让配置修改、问答验证和队列消费都能在同一条链路上完成。

## 可靠消费与运行指标

当前项目已经把异步处理拆成了“API 接入层”和“worker 消费层”：

```text
Client
  -> /v1/chat
  -> require_auth
  -> tenant 校验
  -> RuleRouter
     -> 命中规则：直接返回
     -> 需要 LLM：RedisTaskQueue.enqueue()
        -> 返回 queued + task_id

Worker
  -> dequeue
  -> 检查 cancelled
  -> acquire LLM token
  -> 调用 CustomerAgent / LLM
  -> save_result
  -> ack / retry / dead letter
```

`/v1/metrics/concurrency` 目前可以查看：

- `queue_length`
- `global_llm_in_use`
- `tenant_llm_in_use`
- `worker_heartbeat`
- `runtime_metrics`

其中 `runtime_metrics` 包含：

- `failed_total`
- `timeout_total`
- `retry_total`
- `degraded_total`
- `rejected_total`
- `rate_limited_total`
- `dead_letter_total`

如果 Redis 不可用，且请求需要慢处理，系统会走降级逻辑，返回 fallback，而不是在 API 层同步阻塞。

## 宿主站接入模式

CustomerService 不是强制要求宿主站使用本项目自带的控制界面。`admin_ui.mode` 提供了明确的边界：

- 想直接用本项目页面：选 `standalone_admin`
- 想让宿主站自己做后台：选 `headless_admin_api`
- 想让宿主站配置中心接管：选 `host_managed`
- 想关掉管理面：选 `disabled`

因此，宿主站接入时可以选择：

1. 使用本项目控制界面
2. 使用宿主站本身的配置控制界面
3. 只保留管理 API，由宿主站前端调用

## 快速开始

### 前置条件

- Python 3.11+
- 建议本机可用 Redis
- Windows PowerShell 或等效终端

### 安装依赖

```powershell
pip install -e .
```

如需开发依赖：

```powershell
pip install -e .[dev]
```

### 初始化配置

优先复制配置示例文件：

```powershell
copy config.yaml.example config.yaml
```

如你使用本机环境变量管理，也可以按需复制 `.env.example`：

```powershell
copy .env.example .env
```

常用环境变量如下：

```env
CUSTOMER_SERVICE_API_TOKEN=change-me-service-token
CUSTOMER_SERVICE_HMAC_SECRET=change-me-hmac-secret
CUSTOMER_SERVICE_ADMIN_TOKEN=change-me-admin-token
CUSTOMER_SERVICE_REDIS_URL=redis://127.0.0.1:6379/0
CUSTOMER_SERVICE_LLM_API_KEY=sk-your-api-key
```

注意：

- `CUSTOMER_SERVICE_API_TOKEN` 是普通服务认证
- `CUSTOMER_SERVICE_ADMIN_TOKEN` 是管理认证
- 两者不要混用

### 本机 Python 开发推荐流程

1. 检查 Redis：

```powershell
.\scripts\dev\check_redis.ps1
```

2. 启动 API：

```powershell
.\scripts\dev\start_api.ps1
```

3. 启动 worker：

```powershell
.\scripts\dev\start_worker.ps1
```

4. 一键启动：

```powershell
.\scripts\dev\start_local_dev.ps1
```

5. 冒烟测试：

```powershell
.\scripts\dev\smoke_chat.ps1
```

## Docker 用法

Docker 现在是可选的集成验收和部署演练方式，不是本机开发必需条件。

### Docker Compose

```bash
docker compose -f docker-compose.example.yml up --build
```

### Docker build

```bash
docker build -t customer-service-agent:v0.2.3 .
```

执行这些命令前，需要 Docker daemon 可用。

## API 概览

### 公开 API

这些接口默认需要 Bearer Token 或 HMAC 认证。

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/v1/chat` | 发起客服对话 |
| `GET` | `/v1/tasks/{task_id}` | 查询异步任务状态 |
| `POST` | `/v1/tasks/{task_id}/cancel` | 取消任务 |
| `GET` | `/v1/metrics/concurrency` | 查看队列与并发指标 |

### 系统端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/health` | 兼容型健康检查 |
| `GET` | `/live` | 进程存活检查 |
| `GET` | `/ready` | 依赖就绪检查 |

### 管理 API

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/admin` | 内置管理配置页，仅 `standalone_admin` 模式启用 |
| `GET` | `/v1/admin/config` | 读取脱敏配置 |
| `PUT` | `/v1/admin/config` | 保存 `config.yaml`，保存后需要重启 API / worker |

仓库里还保留了历史管理路由模块：

- `src/customer_service/api/admin_knowledge.py`
- `src/customer_service/api/admin_templates.py`

但默认 `create_app()` 还没有把这些知识库和模板管理路由作为开箱即用主链路挂载，因此 README 不把它们写成当前默认运行能力。

## 配置说明

`config.yaml.example` 当前包含这些关键区块：

- `service`：服务名、版本、监听地址和端口
- `llm`：模型 provider、model、timeout、retries
- `knowledge`：本地知识库、宿主站知识库开关
- `templates`：模板默认语言等
- `security`：认证环境变量、字段 allowlist / denylist
- `admin_ui`：内置管理页和宿主站接入模式
- `redis`：Redis URL 与超时配置
- `concurrency`：队列上限、LLM 并发、TTL、出队阻塞时间

配置写入时，项目只允许写入固定的 `config.yaml`，不会把真实 secret 写回配置文件明文。

## 项目结构

```text
CustomerService/
├── app/                            # uvicorn 兼容入口
├── src/customer_service/           # 运行版源码
│   ├── adapters/                   # 宿主站知识库适配器（SoloSales 等）
│   ├── admin/                      # 管理配置读取与保存服务
│   ├── api/                        # chat / tasks / metrics / admin routers
│   ├── concurrency/                # Redis 队列、限流、降级、worker
│   ├── core/                       # 配置与错误定义
│   ├── knowledge/                  # 本地知识库
│   ├── llm/                        # 模型工厂与 Fake LLM
│   ├── rules/                      # 低 token 规则引擎
│   ├── schemas/                    # Pydantic 数据模型
│   ├── security/                   # 认证、上下文、幂等键、脱敏
│   ├── service/                    # CustomerAgent 编排
│   ├── templates/                  # 回复模板
│   ├── main.py                     # 推荐 FastAPI 入口
│   └── worker.py                   # 推荐 worker 入口
├── learning-code/                  # 学习镜像代码
├── scripts/dev/                    # 本机开发脚本
├── tests/                          # pytest 测试
├── doc/                            # plans / specs / documents / learning-notes
├── config.yaml.example             # 配置示例
├── docker-compose.example.yml      # Docker Compose 示例
├── Dockerfile                      # 容器镜像构建文件
└── pyproject.toml                  # 依赖与测试配置
```

### 关于 `learning-code/`

`learning-code/` 不是运行版源码，不参与生产构建。

它的用途是：

- 和 `src/` 保持同路径、同函数、同行为
- 为每个模块、类、函数补充详细中文讲解
- 作为学习 FastAPI、LangChain、Redis 队列和调试方法的镜像代码

真正用于测试、打包和部署的只有 `src/`。

## 学习路径

如果你的目标不仅是使用项目，而是借这个项目学习 Python、FastAPI、Redis 队列、测试和服务化设计，建议按这个顺序阅读：

1. `README.md`
2. `doc/documents/learning-notes/README.md`
3. `doc/documents/learning-notes/phase-01` 到 `phase-25`
4. `src/customer_service/main.py`、`src/customer_service/api/chat.py`、`src/customer_service/concurrency/queue.py`、`src/customer_service/concurrency/worker.py`
5. `tests/` 中对应模块测试
6. `learning-code/` 中的镜像代码

## 文档目录

- `doc/plans/`：开发计划文档
- `doc/specs/customer-service-agent/`：版本化 spec / tasks / checklist
- `doc/documents/`：项目说明、审计文档与评审文档
- `doc/documents/learning-notes/`：按阶段编写的学习记录

## 测试

运行全部测试：

```bash
python -m pytest -q
```

只跑 Redis 集成测试：

```bash
python -m pytest -q -m integration
```

静态检查：

```bash
python -m ruff check src tests scripts
```

查看当前测试规模：

```bash
python -m pytest --collect-only -q
```

## 许可证

MIT License
