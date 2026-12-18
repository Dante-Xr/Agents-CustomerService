# CustomerService v0.2.8 生产优化规格说明

## 关联文档
- [v0.2.8 开发计划](../../plans/CustomerService-v0.2.8-production-optimization-plan.md)
- [v0.2.8 任务清单](./tasks.md)
- [v0.2.8 检查清单](./checklist.md)

## 1. 目标和边界

v0.2.8 基于 v0.2.7 的生产数据，进行成本分析、性能优化和路由策略调优。

**核心目标**：
- 分析生产成本数据，验证 ROI
- 优化路由策略（基于真实使用情况）
- 性能调优（延迟优化、批量调用）
- 完善监控面板和告警
- 编写运维手册和故障排查指南

**边界说明**：
- ✅ 基于真实数据优化
- ✅ 完善可观测性
- ✅ 提升运维效率
- ❌ 不引入新功能
- ❌ 不做架构变更

## 2. 成本分析

### 2.1 成本对比报表

```python
# scripts/cost/generate_cost_report.py

def generate_daily_cost_report(date: str):
    """生成每日成本对比报表"""
    
    # 查询 Prometheus metrics
    litellm_cost = query_prometheus(
        'sum(increase(llm_provider_cost_usd{provider="litellm_proxy"}[1d]))'
    )
    
    anthropic_cost_baseline = query_prometheus(
        'sum(increase(llm_provider_cost_usd{provider="anthropic"}[1d]))'
    )
    
    report = {
        "date": date,
        "litellm_cost": litellm_cost,
        "baseline_cost": anthropic_cost_baseline,
        "savings": anthropic_cost_baseline - litellm_cost,
        "savings_pct": (anthropic_cost_baseline - litellm_cost) / anthropic_cost_baseline * 100,
    }
    
    return report
```

### 2.2 模型使用分布

分析各模型的调用量和成本：
- Claude Haiku：简单查询（预期 40%）
- Claude Sonnet：中等查询（预期 50%）
- GPT-4：复杂查询（预期 10%）

## 3. 路由策略优化

### 3.1 自定义路由规则

基于真实数据，定义自定义路由规则：

```yaml
llm:
  litellm:
    custom_routes:
      # 简单问题用便宜模型
      - pattern: ".*退款.*|.*退货.*|.*发货时间.*"
        model: "claude-haiku"
        reason: "简单查询，使用 Haiku 节省成本"
      
      # 复杂问题用强模型
      - pattern: ".*投诉.*|.*法律.*|.*纠纷.*"
        model: "gpt-4"
        reason: "复杂问题，需要强推理能力"
      
      # 默认使用 Sonnet
      - pattern: ".*"
        model: "claude-sonnet"
        reason: "通用问题，平衡成本和质量"
```

### 3.2 A/B 测试框架

```python
class ABTestRouter:
    """A/B 测试不同路由策略"""
    
    def __init__(self, variant_a: dict, variant_b: dict):
        self.variant_a = variant_a  # 控制组
        self.variant_b = variant_b  # 实验组
    
    async def route(self, tenant_id: str, query: str):
        # 一致性哈希分组
        if self._hash_to_variant(tenant_id) == "A":
            return self.variant_a
        else:
            return self.variant_b
```

## 4. 性能优化

### 4.1 批量调用优化

```python
class BatchLLMProvider:
    """批量调用 LLM，减少网络往返"""
    
    async def batch_invoke(
        self,
        inputs: list[dict[str, Any]],
        batch_size: int = 10,
    ) -> list[LLMResponse]:
        """批量调用，并发执行"""
        tasks = [self.provider.ainvoke(inp) for inp in inputs]
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        return [r for r in responses if not isinstance(r, Exception)]
```

### 4.2 缓存策略

```python
from functools import lru_cache
import hashlib

class CachedLLMProvider:
    """缓存相似查询的结果"""
    
    def __init__(self, provider: LLMProvider, ttl: int = 3600):
        self.provider = provider
        self.cache = {}  # 生产环境使用 Redis
    
    async def ainvoke(self, input: dict[str, Any]) -> LLMResponse:
        cache_key = self._compute_cache_key(input)
        
        if cache_key in self.cache:
            return self.cache[cache_key]
        
        response = await self.provider.ainvoke(input)
        self.cache[cache_key] = response
        
        return response
```

## 5. 监控优化

### 5.1 Grafana 面板

创建可视化监控面板：
- LLM 调用量趋势
- 成本趋势（日/周/月）
- 延迟分布（P50/P95/P99）
- 模型使用分布
- Fallback 触发率

### 5.2 成本告警

```yaml
- alert: LLMDailyCostExceedsBudget
  expr: sum(increase(llm_provider_cost_usd[1d])) > 100
  annotations:
    summary: "LLM 日成本超过预算 $100"
```

## 6. 运维手册

### 6.1 故障排查

**场景 1：LiteLLM Proxy 无响应**
```bash
# 1. 检查健康状态
curl http://litellm-proxy:4000/health

# 2. 查看日志
docker logs litellm-proxy --tail 100

# 3. 重启 Proxy
docker restart litellm-proxy
```

**场景 2：成本突增**
```bash
# 1. 查询模型使用分布
curl http://prometheus:9090/api/v1/query?query=sum(rate(llm_provider_requests_total[1h]))by(model)

# 2. 检查是否有异常流量
# 3. 验证路由策略是否生效
```

### 6.2 扩容指南

当 QPS > 1000 时，扩容 LiteLLM Proxy：
```yaml
services:
  litellm-proxy:
    deploy:
      replicas: 3
```

## 7. 验收标准

- [ ] 成本分析报告完成
- [ ] 路由策略优化（成本节省 >= 30%）
- [ ] 性能优化（P95 延迟降低 >= 10%）
- [ ] Grafana 面板部署完成
- [ ] 运维手册编写完成
- [ ] 文档完善

## 8. 当前实施状态

截至 2026-07-03，v0.2.8 等待 v0.2.7 灰度完成后实施。
