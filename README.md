# CustomerService Agent

> 可插拔的电商独立站智能客服服务。宿主站只需配置，无需修改业务代码即可获得 AI 客服能力。

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-green.svg)](https://fastapi.tiangolo.com/)
[![LangChain](https://img.shields.io/badge/LangChain-0.2+-orange.svg)](https://python.langchain.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## 为什么需要这个

电商独立站的客服需求重复度高（查订单、问物流、退换货政策），但每个站点的业务系统、知识库、订单模型各不相同。直接把 AI 客服写进业务代码会导致：模型厂商切换困难、客服逻辑与电商耦合过深、LLM API key 与用户敏感数据混在同一个系统里。

CustomerService 把这些痛点拆开：宿主站继续控制用户身份、订单权限和业务数据；CustomerService 只接收经过脱敏的最小上下文，专注于意图识别、知识检索和回答生成。

## 快速开始

**前置条件**：Python 3.11+

```powershell
# 1. 安装依赖
pip install -e .

# 2. 创建配置文件
copy .env.example .env
copy config.yaml.example config.yaml

# 3. 启动服务
python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001 --reload
```

**5 秒验证**：打开浏览器访问 `http://127.0.0.1:8001/health`，看到 `{"status": "ok"}` 即成功。

## 项目结构

```
CustomerService/
├── src/customer_service/        # 生产代码
│   ├── adapters/                 # 宿主站适配器（SoloSales 等）
│   ├── api/                      # Chat API、Tasks API、Metrics API
│   ├── concurrency/             # Redis 队列、限流器、Worker
│   ├── core/                     # 配置与错误定义
│   ├── knowledge/                # 本地知识库
│   ├── llm/                      # 多模型工厂（OpenAI/Gemini/DeepSeek 等）
│   ├── rules/                    # 低 token 规则引擎
│   ├── schemas/                  # Pydantic 数据模型
│   ├── security/                 # 认证、脱敏、幂等键安全化
│   ├── service/                  # 业务编排（CustomerAgent）
│   ├── templates/                # 参数化回复模板
│   ├── main.py                  # FastAPI 应用入口
│   └── worker.py                # Worker 入口
├── tests/                        # pytest 测试（130 个用例）
├── scripts/dev/                  # 本机开发脚本
├── doc/                          # 规格、计划、学习笔记
├── learning-code/                # 学习镜像代码（带教学注释）
├── config.yaml.example           # 配置示例
├── docker-compose.example.yml    # Docker 编排示例
└── Dockerfile                    # 容器构建文件
```

## API 概览

### 公开 API（需要认证）

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/v1/chat` | 客服对话 |
| `GET` | `/v1/tasks/{task_id}` | 查询异步任务状态 |
| `POST` | `/v1/tasks/{task_id}/cancel` | 取消排队中的任务 |
| `GET` | `/v1/metrics/concurrency` | 查看并发度和队列长度 |

### 运维端点（无需认证）

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/health` | 综合健康检查（兼容 Docker） |
| `GET` | `/live` | 进程存活检查（K8s liveness probe） |
| `GET` | `/ready` | 依赖就绪检查（K8s readiness probe），Redis 不可用时返回 503 |

### 管理 API

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET/POST` | `/v1/admin/knowledge/articles` | 知识库文章管理 |
| `PUT` | `/v1/admin/knowledge/articles/{id}` | 编辑文章 |
| `POST` | `/v1/admin/knowledge/articles/{id}/publish` | 发布文章 |
| `POST` | `/v1/admin/knowledge/articles/{id}/archive` | 归档文章 |
| `GET/POST` | `/v1/admin/templates` | 回复模板管理 |

### 聊天请求示例

```powershell
# 携带认证 Token 发起客服对话
curl -X POST http://127.0.0.1:8001/v1/chat \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer local-dev-token" \
  -d '{"tenant_id": "tenant-a", "message": "你好", "context": {}, "locale": "zh-CN"}'
```

响应结构：

```json
{
  "success": true,
  "data": {
    "answer": "您好！请问有什么可以帮您的？",
    "answer_mode": "rule",
    "llm_used": false,
    "intent": "greeting"
  }
}
```

## 核心能力

### 规则引擎 — 零 token 处理高频问题

问候、感谢、查订单缺号等高频场景不调用 LLM，直接由规则引擎返回。降低 60%+ 的 LLM 调用成本。

### 知识库 — 双源检索

- **本地知识库**：管理 FAQ、售后政策、品牌说明，支持发布/归档/关键词检索
- **宿主站知识库**：通过只读 HTTP 接口读取宿主站已发布内容，不暴露草稿和管理信息

### 回复模板 — 参数化减少 token 消耗

```text
您的订单 {{order.id_masked}} 当前状态是 {{order.status_label}}。
预计 {{shipping.estimated_days}} 天内送达。
```

模板分三类：字段齐全直接返回（`exact`）、模板 + LLM 润色（`guided`）、兜底回复（`fallback`）。

### 安全边界 — 数据属于宿主站

- **认证**：公开 API 默认需要 Bearer Token 或 HMAC 签名认证
- **租户隔离**：`SecurityContext` 将认证身份与 tenant 绑定，防止跨租户访问
- **脱敏**：邮箱、手机号、地址、支付流水在发送 LLM 前自动遮罩
- **幂等键安全**：Redis key 使用 SHA-256 hash，不含原始消息或 PII

### 高并发架构 — Redis 队列 + Worker

```
POST /v1/chat → 规则命中？→ 直接返回
              → 需要 LLM？→ Redis 原子入队（Lua 脚本）→ 返回 queued + task_id

Worker 轮询 → 取消检查 → 获取 LLM 令牌 → 执行 → 成功/重试/死信队列
```

- **原子入队**：Lua 脚本保证幂等检查 + 全局/租户上限 + 写入在一步完成
- **可靠消费**：processing queue + ack + retry count + dead letter queue
- **并发控制**：全局 LLM 令牌上限 × 租户 LLM 令牌上限

## 部署方式

### 方式一：本机 Python（开发推荐）

```powershell
copy .env.example .env
copy config.yaml.example config.yaml

# 编辑 .env 填入 LLM API key 和 Redis 地址
# 启动 Redis（可选，不启动时自动降级为 disabled 模式）

python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001 --reload
python -m src.customer_service.worker   # 另一个终端
```

快捷脚本：

```powershell
.\scripts\dev\check_redis.ps1          # 检查 Redis 可用性
.\scripts\dev\start_local_dev.ps1      # 一键启动 API + Worker
.\scripts\dev\smoke_chat.ps1           # 冒烟测试
```

### 方式二：Docker Compose（集成验收）

```bash
docker compose -f docker-compose.example.yml up --build
```

会启动三个容器：Redis、API（端口 8001）、Worker。

### 方式三：生产部署

```bash
docker build -t customer-service-agent:v0.2.2 .
docker run --rm -p 8001:8001 \
  -e CUSTOMER_SERVICE_REDIS_URL=redis://your-redis:6379/0 \
  -e CUSTOMER_SERVICE_API_TOKEN=your-secure-token \
  customer-service-agent:v0.2.2
```

## 配置要点

`config.yaml` 关键字段：

```yaml
llm:
  provider: openai          # openai / gemini / deepseek / fake
  model: gpt-4o-mini        # 模型名

concurrency:
  mode: redis_queue         # disabled / redis_queue
  max_global_queue_size: 100000
  max_tenant_queue_size: 5000
  max_global_llm_concurrency: 100
  max_tenant_llm_concurrency: 10

security:
  bearer_token_env: CUSTOMER_SERVICE_API_TOKEN
  hmac_secret_env: CUSTOMER_SERVICE_HMAC_SECRET
```

`.env` 必须配置：

```env
CUSTOMER_SERVICE_API_TOKEN=your-service-token
CUSTOMER_SERVICE_HMAC_SECRET=your-hmac-secret
CUSTOMER_SERVICE_REDIS_URL=redis://127.0.0.1:6379/0
CUSTOMER_SERVICE_LLM_API_KEY=sk-your-api-key
```

## 测试

```bash
# 全部测试（130 个用例）
python -m pytest -q

# 代码质量
python -m ruff check src tests scripts

# 需要真实 Redis 的集成测试
python -m pytest -q -m integration
```

Windows 环境注意：`.pytest_cache` 目录可能有权限问题导致缓存警告，不影响测试结果。

## 架构设计

```
商城前台 / 管理后台
        │
        v
宿主站 API 网关（鉴权、脱敏、上下文组装）
        │
        v
CustomerService FastAPI ──→ 规则引擎（低 token）
        │                   → 知识库检索（本地 + 宿主站）
        │                   → 回复模板引擎
        │                   → LLM（OpenAI/Gemini/DeepSeek）
        │
        ├──→ Redis ──→ 任务队列（Lua 原子入队）
        │             → 并发限流（LLM 令牌管理）
        │             → Worker（可靠消费 + 重试 + DLQ）
        │
        └──→ LangChain ──→ 多模型路由
```

核心设计原则：**宿主站拥有数据，CustomerService 拥有推理**。

## 开发指南

- **版本号**：`src/customer_service/__init__.py` 中 `SERVICE_VERSION`
- **学习镜像**：`learning-code/` 目录包含带详细中文注释的教学版代码，与 `src/` 保持同步
- **学习笔记**：`doc/documents/learning-notes/` 按阶段记录设计决策和技术要点
- **规格文档**：`doc/specs/customer-service-agent/` 包含各版本的 spec、tasks、checklist

## 许可证

MIT License
