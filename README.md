# CustomerService Agent

可插拔的电商独立站智能客服服务，基于 Python、FastAPI、Redis 和 LangChain 相关抽象构建。

当前仓库已经推进到 `v0.2.3` 的管理配置页开发阶段，重点包括：

- 公开 API 认证基线
- `SecurityContext` 与 tenant 绑定
- Redis 幂等键 hash 化
- Redis Lua 原子入队
- `/live` 与 `/ready` 健康检查
- worker 可靠消费：`processing queue / ack / retry / dead letter queue`
- worker 心跳与运行期指标：失败、超时、重试、降级、拒绝、限流、死信计数
- 验证后优先修复：结构化字段错误、配置写入根目录校验、CSP 加固、Redis processing 失败路径清理
- `admin_ui.mode` 宿主站接入模式
- 内置 `/admin` 管理页和 `/v1/admin/config` 配置 API 的第一版能力

这不是一个“已经接好所有业务插件的完整 SaaS 客服平台”，而是一个正在按学习型、可插拔、可服务化方向推进的后端项目。

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-green.svg)](https://fastapi.tiangolo.com/)
[![LangChain](https://img.shields.io/badge/LangChain-0.2+-orange.svg)](https://python.langchain.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## 项目目标

CustomerService 的设计目标是把“智能客服能力”从宿主电商站点中拆出来，作为独立服务运行：

- 宿主站继续掌控用户身份、订单权限和业务数据
- CustomerService 负责规则路由、对话编排、知识检索、异步任务排队和 LLM 调用
- 通过配置和适配器接入不同站点，而不是把客服逻辑直接写进业务代码

## 当前状态

### 已接入主链路的能力

- `POST /v1/chat`：公开聊天接口，默认需要认证
- `GET /v1/tasks/{task_id}`：查询异步任务状态
- `POST /v1/tasks/{task_id}/cancel`：取消队列中的任务
- `GET /v1/metrics/concurrency`：查看队列长度、并发占用、worker 心跳和运行期计数
- `GET /admin`：内置管理配置页，仅 `standalone_admin` 模式启用
- `GET /v1/admin/config`：读取脱敏配置
- `PUT /v1/admin/config`：保存 `config.yaml`，保存后需要重启 API / worker
- `GET /health`、`/live`、`/ready`：系统健康检查
- 低 token 规则直答
- Redis 队列模式下的原子入队、并发限制、worker 消费
- 本机非 Docker 开发脚本

### 已实现模块，但尚未完整接入主聊天链路

- 本地知识库模块：`src/customer_service/knowledge/`
- 宿主站知识库适配器：`src/customer_service/adapters/`
- 回复模板系统：`src/customer_service/templates/`
- 多模型工厂：`src/customer_service/llm/factory.py`
- 管理 API 路由模块：`src/customer_service/api/admin_knowledge.py`、`src/customer_service/api/admin_templates.py`

这些模块已经存在，但当前默认 FastAPI 应用入口还没有把它们全部挂载到生产链路中。阅读和开发时，需要区分“模块存在”和“主流程已启用”。

## 主流程

当前默认运行流程如下：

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

如果 Redis 不可用，且请求需要慢处理，系统会走降级逻辑，返回 fallback，而不是在 API 层同步阻塞。

`/v1/metrics/concurrency` 当前会返回：

- `queue_length`：等待队列长度。
- `global_llm_in_use`：全局 LLM 并发占用。
- `tenant_llm_in_use`：租户级 LLM 并发占用。
- `worker_heartbeat`：worker 是否在线、最近心跳时间和 worker id。
- `runtime_metrics`：`failed_total`、`timeout_total`、`retry_total`、`degraded_total`、`rejected_total`、`rate_limited_total`、`dead_letter_total`。

## 项目结构

```text
CustomerService/
├── app/                            # uvicorn 兼容入口：app.main:app
├── src/customer_service/           # 运行版源码
│   ├── adapters/                   # 宿主站知识库适配器（SoloSales 等）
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

## 入口说明

推荐入口：

- API：`python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001 --reload`
- worker：`python -m src.customer_service.worker`

兼容入口仅用于历史过渡。`app.main:app` 只是包装层，内部仍然导入 `src.customer_service.main:app`。后续开发、测试、文档和部署统一以 `src.customer_service.main:app` 为主。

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

```powershell
copy .env.example .env
copy config.yaml.example config.yaml
```

默认关键环境变量：

```env
CUSTOMER_SERVICE_API_TOKEN=change-me-service-token
CUSTOMER_SERVICE_HMAC_SECRET=change-me-hmac-secret
CUSTOMER_SERVICE_ADMIN_TOKEN=change-me-admin-token
CUSTOMER_SERVICE_REDIS_URL=redis://127.0.0.1:6379/0
CUSTOMER_SERVICE_LLM_API_KEY=sk-your-api-key
```

### 本机 Python（开发推荐）

优先使用本机 Python + 本机 Redis 进行学习和开发。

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
docker build -t customer-service-agent:v0.2.2 .
```

注意：执行这些命令前需要 Docker daemon 可用。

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

v0.2.3 新增了基础配置管理能力：

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/admin` | 内置管理配置页，仅 `standalone_admin` 模式启用 |
| `GET` | `/v1/admin/config` | 读取脱敏配置 |
| `PUT` | `/v1/admin/config` | 保存 `config.yaml`，保存后需要重启 API / worker |

宿主站接入时不必强制使用本项目页面，可以通过 `admin_ui.mode` 选择控制界面形态：

| 模式 | 行为 | 适用场景 |
|------|------|----------|
| `standalone_admin` | 启用 `/admin` 和 `/v1/admin/config` | 本机学习、独立部署 |
| `headless_admin_api` | 禁用 `/admin`，保留受保护配置 API | 宿主站自己做后台页面 |
| `host_managed` | 禁用 `/admin`，配置写入只读或禁用 | 宿主站配置中心统一管理 |
| `disabled` | 关闭管理页面和管理 API | 生产最小攻击面 |

管理 API 只返回 secret 的环境变量名和配置状态，不返回真实 token、HMAC secret、LLM API key 或 Redis URL。

仓库里还保留以下历史管理路由模块：

- `src/customer_service/api/admin_knowledge.py`
- `src/customer_service/api/admin_templates.py`

但默认 `create_app()` 还没有挂载这些知识库和模板管理路由，因此 README 不把它们写成“开箱即用的当前运行能力”。

## 调用示例

### 健康检查

```bash
curl http://127.0.0.1:8001/live
curl http://127.0.0.1:8001/ready
```

### 发送聊天请求

```bash
curl -X POST http://127.0.0.1:8001/v1/chat \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer local-dev-token" \
  -d "{\"tenant_id\":\"tenant-a\",\"message\":\"你好\",\"context\":{},\"locale\":\"zh-CN\"}"
```

返回结构示例：

```json
{
  "success": true,
  "data": {
    "answer": "您好，请问有什么可以帮您的？",
    "answer_mode": "rule",
    "llm_used": false,
    "intent": "greeting"
  }
}
```

如果进入异步队列，则会返回：

```json
{
  "success": true,
  "data": {
    "answer_mode": "queued",
    "llm_used": false,
    "intent": "llm_required",
    "task_id": "xxxx",
    "queue_position": 1
  }
}
```

## 配置说明

`config.yaml.example` 当前包含这些关键区块：

- `llm`：模型 provider、model、timeout、retries
- `knowledge`：本地知识库、宿主站知识库开关
- `templates`：模板默认语言等
- `security`：认证环境变量、字段 allowlist / denylist
- `admin_ui`：内置管理页和宿主站接入模式
- `redis`：Redis URL 与超时配置
- `concurrency`：队列上限、LLM 并发、TTL、出队阻塞时间

并发模式当前支持：

- `disabled`：不开启队列，适合最小本地调试
- `redis_queue`：启用 Redis 队列、限流和 worker

## 当前实现边界

为了让 README 准确，这里明确当前边界：

- `CustomerAgent` 默认仍使用 `FakeChatModel`，真实 LLM 工厂尚未接入默认应用装配
- 本地知识库、宿主站知识库、模板系统尚未完整接入默认聊天主流程
- 知识库和模板 admin 路由模块存在，但未在默认应用中挂载
- `/v1/admin/config` 保存配置后默认需要重启 API 和 worker 才会生效
- 项目已经具备 Redis 队列和 worker 的可靠消费基础，但还不是完整生产级 SaaS 平台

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

## 学习路径

如果你的目标不仅是使用项目，而是借这个项目学习 Python、FastAPI、Redis 队列、测试和服务化设计，建议按这个顺序阅读：

1. `README.md`
2. `doc/documents/learning-notes/README.md`
3. `doc/documents/learning-notes/phase-01` 到 `phase-25`
4. `src/customer_service/main.py`、`api/chat.py`、`concurrency/queue.py`、`concurrency/worker.py`
5. `tests/` 中对应模块测试
6. `learning-code/` 中的镜像代码

## 文档目录

- `doc/plans/`：开发计划文档
- `doc/specs/customer-service-agent/`：版本化 spec / tasks / checklist
- `doc/documents/`：项目说明与审计文档
- `doc/documents/learning-notes/`：按阶段编写的学习记录

## 许可证

MIT License
