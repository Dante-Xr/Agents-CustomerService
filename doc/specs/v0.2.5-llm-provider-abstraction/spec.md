# CustomerService v0.2.5 LLM Provider 抽象层规格说明

## 关联文档
- [v0.2.5 开发计划](../../plans/CustomerService-v0.2.5-llm-provider-abstraction-plan.md)
- [v0.2.5 任务清单](./tasks.md)
- [v0.2.5 检查清单](./checklist.md)
- [v0.2.5 需求综述](../../documents/CustomerService-v0.2.5-llm-provider-abstraction-requirements.md)

## 1. 目标和边界

v0.2.5 的目标是建立 LLM 调用的统一抽象层，为后续切换到 LiteLLM 打基础。

**核心目标**：
- 定义 `LLMProvider` Protocol，统一 LLM 调用接口
- 将现有 Anthropic 调用逻辑重构为 `DirectAnthropicProvider`
- 实现 `FakeLLMProvider` 供测试使用
- 实现 Provider 工厂方法，支持配置驱动的 Provider 创建
- 保持向后兼容，现有功能零影响

**边界说明**：
- ✅ 本版本只做抽象封装，不引入 LiteLLM
- ✅ 不改变实际 LLM 调用逻辑和行为
- ✅ 不修改 API 接口和响应格式
- ❌ 不进行性能优化
- ❌ 不引入新的依赖

## 2. v0.2.4 当前状态

v0.2.4 已完成 framework hardening：
- Redis 原子限流器
- HMAC 防重放和租户绑定
- 请求级限流
- Prometheus metrics
- Trace context
- LLM tracing 脱敏 hook
- 配置锁和审计
- 预留了 LangGraph、Langfuse、RAG adapter 边界

**当前 LLM 调用方式**：
```python
# src/customer_service/llm/base.py
class FakeChatModel:
    def __init__(self, model: str = "fake-chat-model"):
        self.model = model
    
    def invoke(self, input: dict[str, Any]) -> str:
        return "这是一个模拟的 LLM 回复。"

# src/customer_service/service/customer_agent.py
class CustomerAgent:
    def __init__(self, llm=None, ...):
        self.llm = llm or FakeChatModel(model="fake-chat-model")
    
    def chat(self, ...):
        llm_answer = self.llm.invoke(_build_llm_input(...))
        return ChatAnswer(answer=str(llm_answer), ...)
```

**问题**：
1. `FakeChatModel` 命名不准确（不是 Chat Model，是 LLM Provider）
2. 缺少抽象接口，直接依赖具体实现
3. 同步调用，未充分利用 async/await
4. 缺少统一的响应结构（usage、latency、metadata）

## 3. 架构设计

### 3.1 LLMProvider Protocol

定义统一的 LLM Provider 接口：

```python
# src/customer_service/llm/provider.py

from typing import Protocol, Any
from pydantic import BaseModel, Field

class LLMResponse(BaseModel):
    """LLM 统一响应结构"""
    content: str
    model: str
    usage: dict[str, int] | None = None
    latency_ms: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

class LLMProvider(Protocol):
    """LLM Provider 抽象接口"""
    
    def invoke(self, input: dict[str, Any]) -> LLMResponse:
        """同步调用（兼容性保留）"""
        ...
    
    async def ainvoke(self, input: dict[str, Any]) -> LLMResponse:
        """异步调用（推荐使用）"""
        ...
    
    def get_model_name(self) -> str:
        """返回当前模型名称"""
        ...
    
    def get_provider_type(self) -> str:
        """返回 provider 类型（anthropic, litellm, fake）"""
        ...
```

### 3.2 实现类层次

```
LLMProvider (Protocol)
    ├── DirectAnthropicProvider（直接调用 Anthropic API）
    ├── FakeLLMProvider（测试用）
    └── （v0.2.6 引入）LiteLLMProvider
```

### 3.3 依赖注入

```python
# customer_agent.py
from src.customer_service.llm.provider import LLMProvider

class CustomerAgent:
    def __init__(self, llm: LLMProvider | None = None, ...):
        self.llm = llm or FakeLLMProvider(model="fake-chat-model")
    
    async def chat(self, ...):
        llm_response = await self.llm.ainvoke(llm_input)
        return ChatAnswer(
            answer=llm_response.content,
            llm_used=True,
            metadata={
                "model": llm_response.model,
                "provider": llm_response.metadata.get("provider"),
                "usage": llm_response.usage,
            }
        )
```

## 4. 配置变更

### 4.1 新增配置结构

```yaml
# config.yaml.example
llm:
  # Provider 类型：anthropic（默认）| fake（测试）
  provider: "anthropic"
  
  # Anthropic 配置
  model: "claude-3-5-sonnet-20241022"
  timeout: 30
  api_key_env: "ANTHROPIC_API_KEY"
  
  # 未来预留（v0.2.6 引入）
  # litellm:
  #   enabled: false
```

### 4.2 配置 Pydantic 模型

```python
# src/customer_service/core/config.py

class LLMConfig(BaseModel):
    """LLM 配置"""
    provider: str = "anthropic"  # anthropic | fake
    model: str = "claude-3-5-sonnet-20241022"
    timeout: int = 30
    api_key_env: str = "ANTHROPIC_API_KEY"

class Config(BaseModel):
    llm: LLMConfig
    # ... 其他配置
```

## 5. 核心组件实现

### 5.1 DirectAnthropicProvider

**文件**：`src/customer_service/llm/anthropic_provider.py`

**职责**：
- 封装 Anthropic API 调用逻辑
- 将现有 `FakeChatModel` 的真实调用逻辑迁移到此类
- 实现 `LLMProvider` 接口
- 支持同步和异步调用
- 记录 usage 和 latency

**关键方法**：
```python
class DirectAnthropicProvider:
    def __init__(
        self,
        model: str = "claude-3-5-sonnet-20241022",
        api_key: str | None = None,
        timeout: int = 30,
    ):
        self.model = model
        self.client = Anthropic(api_key=api_key, timeout=timeout)
        self.async_client = AsyncAnthropic(api_key=api_key, timeout=timeout)
    
    async def ainvoke(self, input: dict[str, Any]) -> LLMResponse:
        started_at = time.perf_counter()
        
        messages = self._build_messages(input)
        response = await self.async_client.messages.create(
            model=self.model,
            max_tokens=1024,
            messages=messages,
        )
        
        latency_ms = (time.perf_counter() - started_at) * 1000
        
        return LLMResponse(
            content=response.content[0].text,
            model=response.model,
            usage={
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
            },
            latency_ms=latency_ms,
            metadata={"provider": "anthropic"},
        )
```

### 5.2 FakeLLMProvider

**文件**：`src/customer_service/llm/fake_provider.py`

**职责**：
- 模拟 LLM 调用，用于测试
- 返回固定的模拟回复
- 实现 `LLMProvider` 接口

### 5.3 Provider Factory

**文件**：`src/customer_service/llm/factory.py`

**职责**：
- 根据配置创建对应的 Provider 实例
- 支持环境变量注入（API key）
- 提供默认配置

```python
def create_llm_provider(config: dict) -> LLMProvider:
    """根据配置创建 LLM Provider"""
    llm_config = config.get("llm", {})
    provider_type = llm_config.get("provider", "anthropic")
    
    if provider_type == "anthropic":
        return DirectAnthropicProvider(
            model=llm_config.get("model", "claude-3-5-sonnet-20241022"),
            api_key=os.getenv(llm_config.get("api_key_env", "ANTHROPIC_API_KEY")),
            timeout=llm_config.get("timeout", 30),
        )
    elif provider_type == "fake":
        return FakeLLMProvider(
            model=llm_config.get("model", "fake-chat-model")
        )
    else:
        raise ValueError(f"Unknown provider type: {provider_type}")
```

## 6. 集成变更

### 6.1 main.py 变更

```python
# src/customer_service/main.py
from src.customer_service.llm.factory import create_llm_provider

def create_app(config: Config | None = None) -> FastAPI:
    ...
    
    # 创建 LLM Provider（根据配置）
    llm_provider = create_llm_provider(config.model_dump())
    
    # 创建 CustomerAgent
    customer_agent = CustomerAgent(
        llm=llm_provider,  # 注入 Provider
        rule_router=rule_router,
        template_service=template_service,
        knowledge_service=knowledge_service,
        llm_trace_sink=llm_trace_sink,
    )
    
    ...
```

### 6.2 CustomerAgent 变更

```python
# src/customer_service/service/customer_agent.py
from src.customer_service.llm.provider import LLMProvider, LLMResponse

class CustomerAgent:
    def __init__(
        self,
        llm: LLMProvider | None = None,
        ...
    ):
        from src.customer_service.llm.fake_provider import FakeLLMProvider
        self.llm = llm or FakeLLMProvider(model="fake-chat-model")
        ...
    
    async def chat(
        self,
        *,
        tenant_id: str,
        message: str,
        context: Mapping[str, Any],
        locale: str = "zh-CN",
    ) -> ChatAnswer:
        # ... 规则、模板、知识库 step 保持不变
        
        # LLM step（改用 ainvoke）
        llm_input = _build_llm_input(
            tenant_id=tenant_id,
            message=message,
            context=context,
            locale=locale,
        )
        
        llm_response: LLMResponse = await self.llm.ainvoke(llm_input)
        
        # 记录 LLM trace
        self._record_llm_trace(
            tenant_id=tenant_id,
            message=message,
            context=context,
            answer_mode="llm",
            intent="llm",
            latency_ms=llm_response.latency_ms or 0.0,
        )
        
        return ChatAnswer(
            answer=llm_response.content,
            answer_mode=AnswerMode.LLM,
            llm_used=True,
            metadata={
                "model": llm_response.model,
                "provider": llm_response.metadata.get("provider"),
                "usage": llm_response.usage,
            },
        )
```

## 7. 测试策略

### 7.1 单元测试

**文件**：`tests/test_llm_providers.py`

**覆盖**：
- `FakeLLMProvider` 的 invoke 和 ainvoke
- `DirectAnthropicProvider` 的基本功能（Mock Anthropic API）
- `create_llm_provider` 工厂方法
- `LLMResponse` 数据模型

### 7.2 集成测试

保持现有测试不变，确保重构后全部通过：
```bash
python -m pytest -q
# 预期：186+ passed
```

### 7.3 回归测试

- 所有 `/v1/chat` API 测试保持通过
- 所有 `CustomerAgent` 测试保持通过
- 确认现有功能零影响

## 8. 迁移路径

### 8.1 Phase 1：定义接口（Day 1-2）

- 创建 `src/customer_service/llm/provider.py`
- 定义 `LLMProvider` Protocol 和 `LLMResponse`

### 8.2 Phase 2：实现 Provider（Day 3-4）

- 实现 `DirectAnthropicProvider`（迁移现有逻辑）
- 实现 `FakeLLMProvider`（重构 `FakeChatModel`）
- 实现 `create_llm_provider` 工厂

### 8.3 Phase 3：集成到 CustomerAgent（Day 4-5）

- 更新 `CustomerAgent` 使用 `LLMProvider` 接口
- 更新 `main.py` 使用 Provider 工厂
- 更新所有测试

### 8.4 Phase 4：验证和文档（Day 5）

- 运行全量测试
- 更新配置文档
- 编写 ADR-004（架构决策记录）

## 9. 非功能需求

### 9.1 性能

- 延迟增加 < 1ms（抽象层开销可忽略）
- 内存增加 < 10MB（新增的类和对象）

### 9.2 兼容性

- 向后兼容：现有 API 和行为不变
- 配置兼容：原有配置继续工作

### 9.3 可维护性

- 代码清晰：Protocol 定义明确，实现类职责单一
- 易于测试：Mock `LLMProvider` 接口即可
- 易于扩展：新增 Provider 只需实现接口

## 10. 风险与缓解

### 风险 1：抽象设计不合理

**概率**：20%  
**影响**：v0.2.6 引入 LiteLLM 时需要返工

**缓解**：
- 参考 LangChain 的 `BaseLanguageModel` 设计
- 参考 LiteLLM 的接口设计
- 预留扩展字段（metadata）

### 风险 2：异步改造引入 bug

**概率**：15%  
**影响**：现有功能异常

**缓解**：
- 保留同步方法 `invoke`（兼容性）
- 充分的单元测试和集成测试
- 代码 review

### 风险 3：测试覆盖不足

**概率**：25%  
**影响**：隐藏的 bug 在生产环境暴露

**缓解**：
- 运行全量测试（186+ passed）
- 手动测试关键路径
- 灰度发布（先内部测试）

## 11. 验收标准

### 功能验收

- [ ] `LLMProvider` Protocol 定义完整
- [ ] `DirectAnthropicProvider` 实现正确
- [ ] `FakeLLMProvider` 实现正确
- [ ] `create_llm_provider` 工厂方法工作正常
- [ ] `CustomerAgent` 使用新接口
- [ ] `main.py` 使用 Provider 工厂

### 测试验收

- [ ] 全部测试通过（186+ passed）
- [ ] 代码覆盖率 >= 90%（llm 模块）
- [ ] 静态检查通过（ruff）

### 文档验收

- [ ] 更新 README.md（配置说明）
- [ ] 编写 ADR-004（架构决策记录）
- [ ] 编写 learning-notes/phase-37

### 质量验收

- [ ] 代码 review 通过
- [ ] 无新增 security 警告
- [ ] 性能无下降

## 12. 后续版本预留

v0.2.5 为后续版本预留了以下扩展点：

1. **v0.2.6**：引入 `LiteLLMProvider`（Embedded 模式）
2. **v0.2.7**：引入 `LiteLLMProxyProvider`（Proxy 模式）
3. **v0.3.0**：引入 Semantic Router（智能路由）

**预留字段**：
- `LLMResponse.metadata`：存储 provider 特定的元数据
- `LLMProvider` 支持扩展方法（不破坏接口）

## 13. 当前实现状态

截至 2026-07-03，v0.2.5 尚未开始实施。

本规格定义了 LLM Provider 抽象层的完整设计，包括接口定义、实现类、工厂方法、集成方式、测试策略和验收标准。

下一步：根据本规格编写任务清单和检查清单，然后开始实施。
