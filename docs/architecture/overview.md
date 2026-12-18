# 架构概览

## 系统边界

CustomerService 是独立的多租户客服后端：它提供对话、异步任务、基础管理配置与健康检查。宿主电商站负责身份、订单权限和业务真相；本服务不得自行确认订单或退款结果。

## 组件

| 组件 | 职责 | 证据 |
| --- | --- | --- |
| FastAPI app factory | 配置依赖、挂载路由与中间件 | `src/customer_service/main.py` |
| Chat router / CustomerAgent | 鉴权后执行业务链路 | `api/chat.py`、`service/customer_agent.py` |
| Rule / template / knowledge | 优先低成本、确定性回复 | `rules/`、`templates/`、`knowledge/` |
| LLM boundary | 当前为 `FakeChatModel` 或兼容调用边界 | `llm/base.py`、`service/customer_agent.py` |
| Redis queue / store / limiter | 可选异步队列、任务状态和并发令牌 | `concurrency/` |
| Worker | 消费任务、重试、dead-letter 与心跳 | `worker.py`、`concurrency/heartbeat.py` |
| Security / observability | Bearer/HMAC、限流、trace、Prometheus | `security/`、`observability/` |

## 依赖方向

`api -> service -> rules/templates/knowledge/llm`；`api` 和 `worker` 可通过 `concurrency` 使用 Redis。配置由 `core/config.py` 提供，安全依赖由路由层注入。未来 LiteLLM、LangGraph、RQ、向量检索仅为规划，不属于当前架构。
