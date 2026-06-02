# CustomerService v0.2.0 高并发开发计划

> 面向执行代理的要求：实施本计划时，应继续遵循 v0.1.0 的双代码规范。所有生产代码写入 `src/`，同步维护 `learning-code/` 学习镜像，并为每个阶段补充中文学习记录。


## 关联文档
- [高并发规格说明](../specs/customer-service-agent/v0.2.0-high-concurrency-spec.md)
- [高并发任务清单](../specs/customer-service-agent/v0.2.0-high-concurrency-tasks.md)
- [开发审计](../documents/CustomerService-v0.2.0-development-audit.md)

## 当前状态

v0.2.0 的代码主线已经完成到 Redis-backed queue/store/limiter、主应用装配、worker 入口、非 Docker 本机启动和真实 Redis integration 测试框架。当前剩余的主要是环境验收与联动验证，不再是高并发骨架本身的缺口。

## 下一步

下一步应优先按 [开发审计导航页](../documents/CustomerService-v0.2.0-development-audit.md) 继续做环境验证，再衔接 v0.2.1 的非 Docker 本机启动说明和真实 Redis 集成验证。
## 1. 阶段目标

v0.2.0 的目标是把 CustomerService 从 v0.1.0 的单进程同步客服服务，升级为具备高并发连接保护、任务排队、限流、背压和 worker 消费能力的可插拔智能客服服务。

并发口径定义为：支持 100000+ 同时连接或排队会话能力，不承诺 100000 个 LLM 任务同时执行。LLM 调用、宿主站知识库读取、复杂 RAG 和长耗时操作必须进入受控队列，由 worker 按全局和租户配额消费。

## 2. 架构方向

v0.2.0 采用以下结构：

```text
宿主站 / SoloSales
        |
        v
CustomerService FastAPI API
        |
        | 规则直答 / 模板直答 / 入队 / 查询任务
        v
Redis 队列和任务状态
        |
        v
CustomerService Worker
        |
        | 受控并发执行 Agent / LLM / 宿主站知识库读取
        v
模型供应商和知识库
```

API 服务负责快速处理请求、执行低成本规则直答、创建任务、查询任务状态和执行背压拒绝。worker 负责执行高耗时任务，避免 API 请求线程被 LLM 或宿主站接口阻塞。

## 3. 与 v0.1.0 的差异

- v0.1.0 的 `/v1/chat` 是同步调用；v0.2.0 将支持立即回复和异步入队两种模式。
- v0.1.0 使用内存知识库和同步 HTTP client；v0.2.0 引入 Redis 管理任务状态、队列、限流和幂等。
- v0.1.0 主要验证功能完整性；v0.2.0 重点验证高并发安全边界和服务不雪崩。
- v0.1.0 Docker 入口仍有历史遗留需要修正；v0.2.0 必须统一为 `src.customer_service.main:app`。

## 4. v0.2.0 范围

包含：FastAPI async Chat API 改造、Redis 连接、任务模型、任务状态机、入队出队、取消查询、全局和租户限流、LLM 并发令牌、队列背压、Redis 不可用降级、API + worker + Redis Compose 示例、并发测试、学习镜像和学习记录。

不包含：K8s、HPA、API Gateway、Prometheus、Grafana、云负载均衡、100000 RPS 承诺、100000 个 LLM 任务同时执行、生产级分布式压测平台。

## 5. v0.3.0 预留方向

v0.3.0 或后续版本再引入云原生全套，包括 API Gateway、K8s、多副本、HPA、Prometheus、Grafana、集中日志、分布式链路追踪和生产级压测。v0.2.0 的 Redis key、任务状态和指标接口应为这些能力预留兼容空间。

## 8. 当前实现状态（2026-05-31）

v0.2.0 当前完成了高并发基础结构、Redis-backed 队列/状态/限流集成、非 Docker 本机启动方案和真实 Redis integration 测试框架。尚未完成的是 Docker daemon 实机 build/run、Docker Compose 联动验收，以及 Redis server 可用环境下的 integration 实机执行。详见 [CustomerService-v0.2.0-development-audit.md](../documents/CustomerService-v0.2.0-development-audit.md)。
