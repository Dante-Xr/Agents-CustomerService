# 阶段 9 学习记录：Chat API

- 版本：v0.1.0
- 开发日期：2026-05-27
- 关联任务：阶段 9 - Chat API

## 本阶段目标

把“客服对话”收口成一个真正可调用的 HTTP 接口：`POST /v1/chat`。

这一阶段完成后，项目第一次具备了“外部系统可以发起一次客服请求，并拿到统一响应”的能力。

## 本次完成内容

- 新增 `src/customer_service/schemas/chat.py`。
- 新增 `src/customer_service/service/customer_agent.py`。
- 新增 `src/customer_service/api/chat.py`。
- 更新 `src/customer_service/main.py` 挂载 Chat API router。
- 新增 `tests/test_chat_api.py`。
- 同步新增 `learning-code/customer_service/...` 学习镜像。

## 涉及文件

- [src/customer_service/schemas/chat.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/schemas/chat.py)
- [src/customer_service/service/customer_agent.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/service/customer_agent.py)
- [src/customer_service/api/chat.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/chat.py)
- [src/customer_service/main.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/main.py)
- [tests/test_chat_api.py](D:/coding/codex-project/Agents/CustomerService/tests/test_chat_api.py)
- [learning-code/customer_service/](D:/coding/codex-project/Agents/CustomerService/learning-code/customer_service)

## Python 知识点

### 1. Pydantic 模型的价值

```python
class ChatRequest(BaseModel):
    tenant_id: str
    message: str
    context: dict[str, Any] = Field(default_factory=dict)
    locale: str = "zh-CN"
```

这样做可以让 FastAPI 自动校验请求参数、自动生成 OpenAPI 文档，并让测试更容易构造稳定输入。

### 2. 枚举比字符串更稳定

`AnswerMode` 用来标识回答来源，例如：

- `rule`
- `template`
- `knowledge`
- `llm`
- `fallback`

这样前端、日志和测试都能用同一套语义。

### 3. 依赖注入让测试更轻

`create_chat_router(agent)` 这种写法允许测试注入假的 Agent 或假的 LLM，而不用真的调用外部模型。

## FastAPI 知识点

### 1. `APIRouter`

```python
router = APIRouter(prefix="/v1", tags=["chat"])
```

把聊天接口单独放进 `api/chat.py`，可以保持职责清晰。

### 2. `response_model`

```python
@router.post("/chat", response_model=ChatResponse)
```

这可以固定返回结构，并让接口文档和测试都更稳定。

## Agent 编排知识点

当前阶段的核心流程可以概括为：

```text
ChatRequest
  -> CustomerAgent
  -> RuleRouter
  -> 命中规则 ? 直接返回 : 调用 LLM
  -> ChatResponse
```

阶段 9 里最重要的设计判断是：

**高频问题优先规则直答，LLM 不是第一反应，而是后备能力。**

## 调试命令

```powershell
python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001 --reload
python -m pytest -q tests/test_chat_api.py
curl -X POST http://127.0.0.1:8001/v1/chat -H "Content-Type: application/json" -d "{\"tenant_id\":\"demo\",\"message\":\"你好\",\"context\":{},\"locale\":\"zh-CN\"}"
```

## 常见错误

### 1. 请求体字段不对

表现：

- 返回 422

检查：

- `tenant_id`
- `message`
- `context`

### 2. 规则没有命中

检查：

- `RuleRouter` 的规则条件。
- 输入 message 是否符合规则。
- 大小写、空格和关键词是否有差异。

### 3. LLM 调用异常导致 fallback

检查：

- 是否注入了超时测试模型。
- 模型调用配置是否正确。
- 超时参数是否合理。

## 排查思路

先判断请求是走规则还是走 LLM，再判断是请求体问题、路由问题还是模型问题。不要一上来就怀疑模型。

## 验收结果

本阶段完成了客服对话 HTTP 接口的最小闭环，为后续接宿主站、上队列、做认证和做测试打下基础。
