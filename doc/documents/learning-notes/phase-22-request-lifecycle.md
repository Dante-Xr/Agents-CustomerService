# 阶段 22 学习记录：请求生命周期总览

- 版本：v0.2.2
- 开发日期：2026-06-02
- 关联任务：文档整改 - 请求生命周期桥接文档

## 本文档要解决什么问题

前面的阶段文档按功能拆得很细，但新学习者很容易在阅读时失去主线，尤其是不清楚一次客服请求到底是怎样从入口走到结果的。

这篇文档的作用是把主流程串起来，回答一个最关键的问题：

**一个客服请求从 `/v1/chat` 进来，到最终返回 answer，中间到底经历了什么。**

## 本次完成内容

- 把 `/v1/chat`、认证、tenant 校验、规则路由、队列、worker 和任务查询串成一条完整主线。
- 明确了 queued、fallback、rejected 和 direct response 的区别。
- 用 Mermaid 画出主流程图，方便从整体上理解系统。

## 涉及文件

- [src/customer_service/api/chat.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/chat.py)
- [src/customer_service/main.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/main.py)
- [src/customer_service/security/context.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/security/context.py)
- [src/customer_service/service/customer_agent.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/service/customer_agent.py)
- [src/customer_service/concurrency/queue.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/queue.py)
- [src/customer_service/worker.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/worker.py)
- [src/customer_service/api/tasks.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/tasks.py)

## 当前主流程

当前仓库里，客服请求的主路径大致如下：

```text
客户端
  -> FastAPI `/v1/chat`
  -> 认证依赖 `require_auth`
  -> tenant 校验
  -> 规则路由 `RuleRouter`
  -> 直接回答 / 入队 / 降级 / 同步直答
  -> worker 消费任务
  -> 写回任务状态和结果
  -> 客户端轮询 `/v1/tasks/{task_id}`
```

如果你希望把它看成一条“学习路径”，可以把它拆成 6 步：

1. 请求进入
2. 安全校验
3. 快速决策
4. 任务受理
5. 后台处理
6. 结果查询

## 1. 请求进入

入口代码在：

- [src/customer_service/api/chat.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/chat.py)
- [src/customer_service/main.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/main.py)

请求体使用 `ChatRequest`，核心字段是：

- `tenant_id`
- `message`
- `context`
- `locale`

这一步的重点不是“字段多”，而是“接口输入先结构化”。只有这样，后面的认证、幂等、限流、模板和知识库才能围绕统一输入处理。

## 2. 安全校验

公共 API 已经挂上认证依赖：

- [src/customer_service/security/context.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/security/context.py)
- [src/customer_service/security/auth.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/security/auth.py)

当前主流程里会做两件事：

1. 检查请求是否通过 Bearer 或 HMAC 认证
2. 若认证上下文里带有 tenant，则校验请求 body 的 tenant 是否一致

这里的工程意义是：

- API 不再默认信任匿名请求
- tenant 边界开始被显式约束

## 3. 快速决策

一条聊天请求不是立刻进 LLM，而是先经过规则路由：

- [src/customer_service/rules/router.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/rules/router.py)
- [src/customer_service/service/customer_agent.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/service/customer_agent.py)

规则优先的意义是：

- 高频问题直接回答
- 减少 token 消耗
- 降低平均延迟
- 保持系统稳定

如果规则命中，接口可以直接返回，不需要进入队列。

## 4. 任务受理

当请求需要慢处理时，系统会把任务送入队列。

相关代码在：

- [src/customer_service/concurrency/queue.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/queue.py)
- [src/customer_service/security/idempotency.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/security/idempotency.py)
- [src/customer_service/concurrency/degradation.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/degradation.py)

这个阶段关注的是“是否允许收单”，而不是“是否已经算完答案”。

API 可能返回三类结果：

- `QUEUED`：任务已进入队列
- `FALLBACK`：系统退化到低成本回答
- `REJECTED`：系统压力过大，拒绝新任务

## 5. 后台处理

worker 是慢任务真正执行的地方：

- [src/customer_service/worker.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/worker.py)
- [src/customer_service/concurrency/worker.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/worker.py)

worker 会做这些事：

1. 从队列取任务
2. 检查并发令牌
3. 调用 Agent 或 LLM
4. 写回任务状态
5. 失败时重试或进入死信队列

这是把“请求受理”和“请求完成”拆开的关键一步。

## 6. 结果查询

受理后的任务不会阻塞 API 请求，客户端需要查询结果：

- [src/customer_service/api/tasks.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/tasks.py)

接口包括：

- `GET /v1/tasks/{task_id}`
- `POST /v1/tasks/{task_id}/cancel`

这意味着前端或宿主站要接受一个现实：客服系统可以先给你任务号，再给你最终结果。

## Mermaid 总览图

```mermaid
flowchart TD
    A["Client"] --> B["POST /v1/chat"]
    B --> C["require_auth"]
    C --> D["tenant check"]
    D --> E["RuleRouter"]
    E -->|rule hit| F["Direct response"]
    E -->|LLM required| G["Queue / Degradation"]
    G -->|queued| H["worker"]
    G -->|fallback| I["Fallback response"]
    G -->|rejected| J["Rejected response"]
    H --> K["Task state + result"]
    K --> L["GET /v1/tasks/{task_id}"]
```

## 调试命令

```powershell
python -m uvicorn src.customer_service.main:app --port 8001
python -m pytest -q tests/test_chat_api.py
python -m pytest -q tests/test_worker_entry.py
python -m pytest -q tests/test_redis_backed_concurrency.py
```

如果要手工跟踪一次请求，建议顺序看这几个文件：

1. `src/customer_service/api/chat.py`
2. `src/customer_service/security/context.py`
3. `src/customer_service/service/customer_agent.py`
4. `src/customer_service/concurrency/queue.py`
5. `src/customer_service/worker.py`
6. `src/customer_service/api/tasks.py`

## 常见错误

## 1. 只看 `/v1/chat`，不看任务接口

很多人会误以为“聊天接口返回了 queued 就结束了”。实际上 queued 只是开始，真正结果要靠 task 查询。

## 2. 把规则命中和 LLM 命中混为一谈

规则命中时不该消耗 LLM token。学习时一定要先分清回答模式。

## 3. 把认证上下文和请求体 tenant 当成同一个东西

它们不是一个来源。认证上下文是安全边界，请求体只是用户输入。

## 4. 认为 worker 是可有可无的

在高并发和慢任务场景里，worker 是系统结构的一部分，不是后补脚本。

## 本文档的学习顺序建议

建议读法是：

1. 先看 [phase-09-chat-api.md](D:/coding/codex-project/Agents/CustomerService/doc/documents/learning-notes/phase-09-chat-api.md)
2. 再看本篇请求生命周期
3. 然后看 [phase-23-redis-key-and-state-machine.md](D:/coding/codex-project/Agents/CustomerService/doc/documents/learning-notes/phase-23-redis-key-and-state-machine.md)
4. 最后看 [phase-24-test-map.md](D:/coding/codex-project/Agents/CustomerService/doc/documents/learning-notes/phase-24-test-map.md)

## 验收结果

本篇文档已完成，并能作为客服请求主线的入口阅读说明。
