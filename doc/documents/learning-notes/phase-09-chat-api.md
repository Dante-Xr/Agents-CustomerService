# 阶段 9 学习记录：Chat API

版本：v0.1.0  
开发日期：2026-05-27  
关联任务：阶段 9 - Chat API

## 本阶段目标

本阶段实现主聊天接口 `POST /v1/chat`，先串联低 token 规则引擎和 LLM fallback，为后续模板、知识库和完整 LangChain 编排预留结构。

完成内容：

- 新增 `src/customer_service/schemas/chat.py`。
- 新增 `src/customer_service/service/customer_agent.py`。
- 新增 `src/customer_service/api/chat.py`。
- 更新 `src/customer_service/main.py`，挂载 Chat API router。
- 新增 `tests/test_chat_api.py`。
- 同步新增 `learning-code/customer_service/schemas/` 和 `learning-code/customer_service/service/` 学习镜像。

## Python 知识点

### 1. Pydantic API 模型

`ChatRequest` 用来校验请求体，`ChatResponse` 用来统一响应结构。

```python
class ChatRequest(BaseModel):
    tenant_id: str
    message: str
    context: dict[str, Any] = Field(default_factory=dict)
    locale: str = "zh-CN"
```

### 2. AnswerMode

`AnswerMode` 标识回答来源：

- `rule`
- `template`
- `knowledge`
- `llm`
- `fallback`

这样前端和日志可以知道本次回复是否消耗了 LLM token。

### 3. 依赖注入测试

`create_chat_router(agent)` 支持传入自定义 agent。

测试中可以注入 `EchoLLM` 或 `TimeoutLLM`，避免真实调用大模型。

## FastAPI 知识点

### 1. APIRouter

`build_chat_router` 返回 `APIRouter`，主应用通过：

```python
app.include_router(build_chat_router(CustomerAgent()))
```

把 `/v1/chat` 挂载到服务中。

### 2. response_model

```python
@router.post("/chat", response_model=ChatResponse)
```

FastAPI 会根据 `ChatResponse` 输出 OpenAPI 文档，也会把返回值序列化成标准 JSON。

## Agent 编排流程

当前阶段流程：

```text
ChatRequest -> CustomerAgent -> RuleRouter -> LLM 或 fallback -> ChatResponse
```

规则命中时：

```text
answer_mode = rule
llm_used = false
```

规则未命中且 LLM 正常时：

```text
answer_mode = llm
llm_used = true
```

LLM 超时时：

```text
answer_mode = fallback
llm_used = true
```

## 安全设计

上下文为空时不能编造订单或退款结果。

例如用户问“我的订单退款了吗”，但没有订单号和订单状态时，系统会返回追问订单号，而不是编造“已退款”或“已发货”。

这是客服系统非常重要的边界：没有宿主站提供的可信业务数据，就不能给确定性业务结论。

## LangChain 关联知识点

当前阶段的 `llm.invoke(...)` 仍是简单调用。后续可以把 `_build_llm_input` 替换为 LangChain prompt、Runnable 或 AgentExecutor。

现阶段先保持接口稳定：

```python
llm.invoke(input)
```

这样 FakeChatModel、测试 LLM、真实 LangChain ChatModel 都可以逐步接入。

## 调试命令

### 运行 Chat API 测试

```bash
python -m pytest -q tests/test_chat_api.py
```

### 启动服务

```bash
uvicorn app.main:app --port 8001
```

### 调用 Chat API

```bash
curl -X POST http://127.0.0.1:8001/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"tenant_id":"tenant-a","message":"你好","context":{},"locale":"zh-CN"}'
```

## 常见错误与排查

### 1. `/v1/chat` 返回 404

检查 `main.py` 是否调用：

```python
app.include_router(build_chat_router(CustomerAgent()))
```

### 2. 响应没有 `answer_mode`

检查 API 返回是否使用 `ChatResponse` 和 `ChatAnswer`。

### 3. LLM 超时直接抛异常

检查 `CustomerAgent.chat` 是否捕获 `TimeoutError` 并返回 fallback。

## 日志样例

```text
INFO chat request tenant=tenant-a mode=rule llm_used=false intent=greeting
INFO chat request tenant=tenant-a mode=llm llm_used=true
WARN chat fallback reason=llm_timeout tenant=tenant-a
```