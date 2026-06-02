# CustomerService

一个面向电商独立站的可插拔智能客服服务，基于 Python、FastAPI、LangChain 和 Redis 构建。

当前仓库的目标不是“把所有客服能力一次性堆满”，而是先把一个可以独立部署、可被宿主站接入、可逐步增强的客服服务骨架做稳定。现阶段主线重点是：

- 独立 API 服务 + worker 进程拆分
- Redis 队列并发模型
- 规则优先、LLM 兜底
- API 认证、幂等、健康检查、可靠消费
- 中文学习镜像代码和阶段学习文档

## 当前状态

下面这张表只描述**已经接入当前主流程**的能力。

| 能力 | 当前状态 | 说明 |
| --- | --- | --- |
| `POST /v1/chat` | 已接入 | 支持规则直答、排队、降级和同步直答三种路径 |
| `GET /v1/tasks/{task_id}` | 已接入 | 查询排队任务状态和结果 |
| `POST /v1/tasks/{task_id}/cancel` | 已接入 | 取消任务 |
| `GET /v1/metrics/concurrency` | 已接入 | 查看当前队列和并发令牌状态 |
| `/health` `/live` `/ready` | 已接入 | 基础健康检查和 Redis 就绪检查 |
| Bearer / HMAC 认证 | 已接入 | 公共 API 已挂认证依赖 |
| Redis 队列 + worker | 已接入 | 支持排队、结果存储、取消、可靠消费 |
| 本机非 Docker 启动脚本 | 已接入 | 见 `scripts/dev/` |
| pytest / ruff | 已接入 | 测试和静态检查已纳入仓库 |

下面这张表描述的是**仓库里已有模块，但还没有完整接入主聊天主流程**的能力。

| 模块 | 当前状态 | 说明 |
| --- | --- | --- |
| 多模型工厂 | 部分完成 | 工厂和配置存在，但当前 `CustomerAgent` 默认仍使用 `FakeChatModel`，未作为主线默认入口 |
| 宿主站知识库读取 | 部分完成 | 适配器和结构已存在，但当前聊天主流程未做完整检索接线 |
| 服务自身知识库 | 部分完成 | 模块存在，主流程尚未形成完整检索闭环 |
| 管理端知识库 / 模板 API | 代码存在 | 目前未挂到 `src.customer_service.main:app` |
| 模板系统 | 代码存在 | 当前主流程仍以规则路由为主，模板未形成默认回答链 |

这点必须区分清楚：**“模块存在”不等于“已经接入当前运行主链路”**。

## 项目结构

```text
CustomerService/
├── app/                         # 兼容入口（保留 uvicorn app.main:app 的旧启动方式）
├── src/
│   └── customer_service/        # 正式生产源码
├── learning-code/               # 学习镜像代码，与 src 同结构
├── tests/                       # 自动化测试
├── scripts/
│   └── dev/                     # 本机开发脚本
├── config.yaml.example          # 配置示例
├── .env.example                 # 环境变量示例
└── doc/
    ├── documents/              # 项目说明、审计、学习记录
    ├── plans/                  # 开发计划
    └── specs/                  # 规格、任务、检查清单
```

### 运行入口

- 正式入口：`src.customer_service.main:app`
- 兼容入口：`app.main:app`

`app.main:app` 只是为了兼容旧的启动方式，实际代码实现已经统一收口到 `src/customer_service.main:app`。后续文档、脚本、测试和部署都应优先使用正式入口。

## 当前主流程

### 1. 聊天请求

`POST /v1/chat`

当前路径如下：

1. 进入认证依赖，校验 Bearer token 或 HMAC。
2. 进入 `SecurityContext`。
3. 先走规则路由：
   - 如果规则足够回答，直接返回 `RULE`。
   - 如果需要 LLM，再进入后续路径。
4. 根据并发模式分流：
   - `disabled`：直接同步调用 Agent。
   - `redis_queue` 且 Redis 正常：写入 Redis 队列，返回 `QUEUED`。
   - `redis_queue` 但 Redis 不可用：走降级策略，返回 `FALLBACK` 或 `REJECTED`。

### 2. worker 消费

worker 从 Redis 队列拉取任务，进入处理队列，执行业务逻辑，写回任务状态和结果，并在成功或失败后完成确认。当前已经补上基础可靠消费能力，包括：

- processing queue
- ack
- visibility timeout
- 重试计数
- 死信队列
- 取消状态检查

### 3. 查询与取消

- `GET /v1/tasks/{task_id}`
- `POST /v1/tasks/{task_id}/cancel`

宿主站可以自行轮询任务状态，也可以在 UI 层决定是否展示“排队中”“处理中”“已完成”。

## 快速开始

### 方式一：本机开发（推荐）

适合学习 Python、FastAPI、LangChain、Redis，以及调试 API/worker/队列流转。

### 1. 安装依赖

```powershell
pip install -e .[dev]
```

### 2. 准备配置

```powershell
Copy-Item .env.example .env
Copy-Item config.yaml.example config.yaml
```

### 3. 启动 Redis

默认配置读取：

```text
CUSTOMER_SERVICE_REDIS_URL=redis://127.0.0.1:6379/0
```

如果当前不准备使用 Redis 队列开发，可以把 `config.yaml` 中的：

```yaml
concurrency:
  mode: disabled
```

这样会退回同步直答路径。

### 4. 检查 Redis

```powershell
.\scripts\dev\check_redis.ps1
```

### 5. 启动 API

```powershell
.\scripts\dev\start_api.ps1
```

### 6. 启动 worker

```powershell
.\scripts\dev\start_worker.ps1
```

### 7. 冒烟测试

```powershell
.\scripts\dev\smoke_chat.ps1
```

### 方式二：Docker / Docker Compose

Docker 现在是**可选部署方案**，不是本机开发必需条件。

推荐顺序：

1. 本机开发：Python + 本机 Redis
2. 集成验收：本机 Redis 或 Docker Redis
3. 部署演练：Docker Compose
4. 生产部署：systemd、Windows 服务、Docker Compose 或云平台

## API 概览

### 公共 API

- `POST /v1/chat`
- `GET /v1/tasks/{task_id}`
- `POST /v1/tasks/{task_id}/cancel`
- `GET /v1/metrics/concurrency`

### 运维接口

- `GET /health`
- `GET /live`
- `GET /ready`

说明：

- `/live` 只判断进程是否存活。
- `/ready` 会实时检查 Redis 是否可用，并据此返回 200 或 503。
- `/health` 用于返回服务摘要信息，不建议把它当成唯一的就绪判断依据。

## 配置要点

当前最关键的配置分三类：

### 服务配置

- `service.name`
- `service.version`
- `service.host`
- `service.port`

### 并发与队列配置

- `concurrency.mode`
- `concurrency.max_global_queue_size`
- `concurrency.max_tenant_queue_size`
- `concurrency.max_global_llm_concurrency`
- `concurrency.max_tenant_llm_concurrency`
- `concurrency.task_ttl_seconds`
- `concurrency.result_ttl_seconds`

### 安全配置

- `CUSTOMER_SERVICE_API_TOKEN`
- `CUSTOMER_SERVICE_HMAC_SECRET`
- `security.allowlist_fields`
- `security.denylist_fields`

## 测试与质量检查

不要在 README 中写死测试数量，直接以命令为准。

```powershell
python -m pytest -q
python -m pytest -q -m integration
python -m ruff check src tests scripts
```

说明：

- `integration` 测试依赖本机 Redis 或其他外部环境。
- `learning-code/` 不参与生产构建和 ruff 检查。

## 学习路径

如果你的目标不仅是跑起来，而是借这个项目学习 Python、FastAPI、LangChain 和 Redis，建议按这个顺序读：

1. `doc/documents/learning-notes/README.md`
2. `phase-01` 到 `phase-12`
3. `phase-14` 之后的高并发与工程加固文档
4. `learning-code/` 对应模块源码
5. `src/` 正式运行版源码

当前 `learning-notes` 还在整改中，后续会继续补齐：

- 缺失阶段说明
- 请求生命周期总览
- Redis key / 状态机说明
- 测试地图
- 从零调试指南

## 已知边界

当前仓库已经具备一个可运行的客服服务骨架，但还不是“所有设计都已完全落地”的状态。至少还有这些边界需要你知道：

1. 主流程当前仍是“规则优先 + 默认假模型兜底”的实现，真实多模型接线还需要继续推进。
2. 双知识库、模板系统、管理 API 已有设计和部分代码，但还没有全部接入主聊天链路。
3. 文档版本已经推进到 `v0.2.x`，而部分配置示例和包元数据仍保留 `0.1.0`，后续需要统一。

## 许可证

当前仓库未单独声明许可证，使用前请先按你的发布方式补齐。
