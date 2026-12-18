# CustomerService v0.2.6 LiteLLM Embedded 集成规格说明

## 关联文档
- [v0.2.6 开发计划](../../plans/CustomerService-v0.2.6-litellm-embedded-plan.md)
- [v0.2.6 任务清单](./tasks.md)
- [v0.2.6 检查清单](./checklist.md)

## 1. 目标和边界

v0.2.6 的目标是集成 LiteLLM Embedded 模式，实现多模型统一调用和路由能力。

**核心目标**：
- 实现 `LiteLLMEmbeddedProvider`，基于 LiteLLM SDK
- 支持多模型配置（Anthropic、OpenAI 等）
- 实现成本优化路由（cost-based routing）
- 实现 fallback 降级机制
- 保持与 v0.2.5 接口兼容

**边界说明**：
- ✅ 集成 LiteLLM Python SDK
- ✅ 支持 Embedded 模式（进程内调用）
- ✅ 支持 2-3 个主流 LLM provider
- ❌ 不引入 Proxy 模式（留到 v0.2.7）
- ❌ 不进行灰度发布（留到 v0.2.7）

## 2. 架构设计

### 2.1 LiteLLMEmbeddedProvider

```python
from litellm import Router, acompletion

class LiteLLMEmbeddedProvider:
    def __init__(
        self,
        model_list: list[dict],
        routing_strategy: str = "cost-based",
        fallback_provider: LLMProvider | None = None,
    ):
        self.router = Router(
            model_list=model_list,
            routing_strategy=routing_strategy,
        )
        self.fallback_provider = fallback_provider
    
    async def ainvoke(self, input: dict[str, Any]) -> LLMResponse:
        try:
            response = await acompletion(
                model="auto",  # LiteLLM 自动路由
                messages=self._build_messages(input),
                router=self.router,
            )
            return self._build_response(response)
        except Exception as e:
            if self.fallback_provider:
                return await self.fallback_provider.ainvoke(input)
            raise
```

### 2.2 配置结构

```yaml
llm:
  provider: "anthropic"  # 默认保持 anthropic
  
  # 新增 LiteLLM 配置（可选）
  litellm:
    enabled: false  # 默认关闭
    mode: "embedded"
    
    model_list:
      - model_name: "claude-fast"
        litellm_params:
          model: "anthropic/claude-3-haiku-20240307"
          api_key: "${ANTHROPIC_API_KEY}"
      - model_name: "claude-smart"
        litellm_params:
          model: "anthropic/claude-3-5-sonnet-20241022"
          api_key: "${ANTHROPIC_API_KEY}"
      - model_name: "gpt-4"
        litellm_params:
          model: "openai/gpt-4-turbo"
          api_key: "${OPENAI_API_KEY}"
    
    routing_strategy: "cost-based"  # cost-based, latency-based
    
    fallback:
      enabled: true
      provider: "anthropic"
```

## 3. 依赖变更

### 3.1 新增依赖

```toml
[project.dependencies]
litellm = ">=1.35.0,<2.0.0"  # 锁定主版本
```

### 3.2 版本兼容性

- LiteLLM 1.35.0+ 支持 Router 和 cost-based routing
- 兼容 Anthropic SDK >= 0.25.0
- 兼容 OpenAI SDK >= 1.0.0

## 4. 核心功能

### 4.1 多模型支持

- Anthropic（Claude 3.5 Sonnet、Haiku）
- OpenAI（GPT-4、GPT-3.5-turbo）
- Azure OpenAI（可选）

### 4.2 路由策略

**cost-based（成本优化）**：
- 自动选择最便宜的模型
- 适合简单查询使用 Haiku，复杂查询使用 Sonnet

**latency-based（延迟优化）**：
- 自动选择最快的模型
- 适合对延迟敏感的场景

### 4.3 Fallback 机制

```python
# 配置多级 fallback
model_list=[
    {"model_name": "gpt-4", ...},
    {"model_name": "claude-sonnet", ...},  # fallback 1
]

# LiteLLM 自动降级
# gpt-4 失败 → claude-sonnet
```

## 5. 集成方式

### 5.1 更新 Factory

```python
# factory.py
def create_llm_provider(config: dict) -> LLMProvider:
    llm_config = config.get("llm", {})
    litellm_config = llm_config.get("litellm", {})
    
    # 如果 LiteLLM 启用
    if litellm_config.get("enabled", False):
        # 创建 fallback provider
        fallback = DirectAnthropicProvider(...) if litellm_config.get("fallback", {}).get("enabled") else None
        
        return LiteLLMEmbeddedProvider(
            model_list=litellm_config["model_list"],
            routing_strategy=litellm_config.get("routing_strategy", "cost-based"),
            fallback_provider=fallback,
        )
    
    # 否则使用默认 Anthropic
    return DirectAnthropicProvider(...)
```

### 5.2 向后兼容

- `litellm.enabled: false` 时使用 DirectAnthropicProvider
- 配置向后兼容，不影响现有部署
- API 接口和响应格式不变

## 6. 测试策略

### 6.1 单元测试

- Mock LiteLLM Router
- 测试 fallback 逻辑
- 测试错误处理

### 6.2 集成测试

```python
@pytest.mark.integration
async def test_litellm_embedded_anthropic():
    """需要真实 ANTHROPIC_API_KEY"""
    provider = LiteLLMEmbeddedProvider(
        model_list=[{
            "model_name": "claude",
            "litellm_params": {
                "model": "anthropic/claude-3-5-sonnet-20241022",
                "api_key": os.getenv("ANTHROPIC_API_KEY"),
            }
        }]
    )
    
    response = await provider.ainvoke({"message": "你好"})
    assert len(response.content) > 0
```

## 7. 验收标准

- [ ] `LiteLLMEmbeddedProvider` 实现完成
- [ ] 支持 Anthropic、OpenAI 模型
- [ ] cost-based routing 工作正常
- [ ] fallback 机制生效
- [ ] 所有测试通过（186+ passed）
- [ ] 文档完善（README、learning-notes）

## 8. 风险与缓解

### 风险 1：LiteLLM SDK 不稳定

**概率**：25%  
**影响**：功能异常

**缓解**：
- 锁定版本号（1.35.0）
- 启用 fallback 到 DirectAnthropicProvider
- 充分测试

### 风险 2：成本不降反升

**概率**：20%  
**影响**：预算超支

**缓解**：
- 本地测试验证路由逻辑
- 监控成本指标
- 设置成本上限

## 9. 后续版本预留

- v0.2.7：LiteLLM Proxy 模式
- v0.2.8：生产优化
- v0.3.0：语义路由

## 10. 当前实施状态

截至 2026-07-03，v0.2.6 尚未开始实施，等待 v0.2.5 完成。
