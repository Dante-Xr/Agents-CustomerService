# CustomerService v0.2.7 LiteLLM Proxy 与灰度发布规格说明

## 关联文档
- [v0.2.7 开发计划](../../plans/CustomerService-v0.2.7-litellm-proxy-and-rollout-plan.md)
- [v0.2.7 任务清单](./tasks.md)
- [v0.2.7 检查清单](./checklist.md)

## 1. 目标和边界

v0.2.7 引入 LiteLLM Proxy 模式，实现独立部署的 LLM 路由服务，并通过灰度发布验证生产稳定性。

**核心目标**：
- 实现 `LiteLLMProxyProvider`，通过 HTTP 调用 LiteLLM Proxy
- 部署 LiteLLM Proxy（Docker Compose）
- 实现灰度发布机制（10% → 50% → 100%）
- 配置监控和告警
- 生产验证并收集成本数据

**边界说明**：
- ✅ 实现 Proxy 模式（独立进程）
- ✅ 支持灰度配置（百分比、白名单）
- ✅ 配置 Prometheus metrics 和告警
- ❌ 不做性能优化（留到 v0.2.8）
- ❌ 不引入语义路由（留到 v0.3.0）

## 2. 架构设计

### 2.1 LiteLLM Proxy 部署

```yaml
# docker-compose.litellm.yml
services:
  litellm-proxy:
    image: ghcr.io/berriai/litellm:v1.35.0
    ports:
      - "4000:4000"
    volumes:
      - ./litellm_config.yaml:/app/config.yaml
    environment:
      - ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY}
      - OPENAI_API_KEY=${OPENAI_API_KEY}
    command: --config /app/config.yaml
```

### 2.2 LiteLLMProxyProvider

```python
class LiteLLMProxyProvider:
    def __init__(
        self,
        base_url: str = "http://litellm-proxy:4000",
        timeout: int = 30,
        max_retries: int = 3,
        fallback_provider: LLMProvider | None = None,
    ):
        self.base_url = base_url
        self.client = httpx.AsyncClient(timeout=timeout)
        self.fallback_provider = fallback_provider
    
    async def ainvoke(self, input: dict[str, Any]) -> LLMResponse:
        try:
            response = await self.client.post(
                f"{self.base_url}/chat/completions",
                json={"model": "auto", "messages": ...}
            )
            return self._build_response(response.json())
        except Exception as e:
            if self.fallback_provider:
                return await self.fallback_provider.ainvoke(input)
            raise
```

### 2.3 灰度配置

```yaml
llm:
  litellm:
    enabled: true
    mode: "proxy"
    
    proxy:
      base_url: "http://litellm-proxy:4000"
      timeout: 30
    
    # 灰度配置
    rollout:
      strategy: "percentage"  # percentage | tenant_list
      percentage: 10  # 10% → 50% → 100%
      
      # 白名单模式
      tenant_allowlist:
        - "tenant-test-001"
      
      # 黑名单（VIP 客户暂不灰度）
      tenant_denylist:
        - "tenant-vip-001"
```

## 3. 灰度发布策略

### 3.1 灰度阶段

| 阶段 | 流量占比 | 观察期 | 回滚条件 |
|------|---------|--------|----------|
| Phase 1 | 10% | 2 天 | 成功率 < 99% 或 P95延迟 > +20% |
| Phase 2 | 50% | 2 天 | 成功率 < 99.5% 或成本不降反升 |
| Phase 3 | 100% | 7 天 | 严重故障 |

### 3.2 灰度实现

```python
def _should_use_litellm(rollout_config: dict, tenant_id: str) -> bool:
    """一致性哈希，保证同一租户走同一路径"""
    strategy = rollout_config.get("strategy", "percentage")
    
    # 黑名单优先
    if tenant_id in rollout_config.get("tenant_denylist", []):
        return False
    
    if strategy == "percentage":
        percentage = rollout_config.get("percentage", 0)
        hash_val = int(hashlib.md5(tenant_id.encode()).hexdigest(), 16)
        return (hash_val % 100) < percentage
    
    elif strategy == "tenant_list":
        return tenant_id in rollout_config.get("tenant_allowlist", [])
    
    return False
```

## 4. 监控与告警

### 4.1 Prometheus Metrics

```python
# 新增 metrics
llm_provider_requests_total  # 按 provider 统计
llm_provider_latency_seconds  # 延迟分布
llm_fallback_triggered_total  # Fallback 次数
llm_routing_distribution  # 灰度流量分布
```

### 4.2 告警规则

```yaml
# prometheus/alerts/litellm.yml
- alert: LiteLLMHighFailureRate
  expr: |
    rate(llm_provider_requests_total{provider="litellm_proxy",status="error"}[5m])
    / rate(llm_provider_requests_total{provider="litellm_proxy"}[5m])
    > 0.05
  for: 5m
  annotations:
    summary: "LiteLLM 错误率 > 5%"

- alert: LiteLLMFrequentFallback
  expr: rate(llm_fallback_triggered_total[5m]) > 0.1
  annotations:
    summary: "Fallback 触发频繁"
```

## 5. 部署清单

### 5.1 Docker 配置

- `docker-compose.litellm.yml` - Proxy 部署配置
- `litellm_config.yaml` - Proxy 路由配置
- `nginx.conf` - 负载均衡（可选）

### 5.2 运维脚本

- `scripts/ops/deploy_litellm_proxy.sh` - 部署脚本
- `scripts/ops/rollback_litellm.sh` - 回滚脚本
- `scripts/ops/check_litellm_health.sh` - 健康检查

## 6. 验收标准

- [ ] LiteLLMProxyProvider 实现完成
- [ ] Proxy 可成功部署
- [ ] 灰度配置生效
- [ ] 监控告警配置完成
- [ ] 10% → 50% → 100% 灰度验证通过
- [ ] 成本数据收集完成
- [ ] 文档完善

## 7. 风险与缓解

### 风险 1：Proxy 成为单点故障

**缓解**：
- 多副本部署（3 个实例）
- 健康检查和自动重启
- Fallback 到 DirectAnthropicProvider

### 风险 2：灰度期间用户体验不一致

**缓解**：
- 使用一致性哈希（同一用户走同一路径）
- 设置保守的回滚条件

## 8. 后续版本预留

- v0.2.8：生产优化（成本分析、性能调优）
- v0.3.0：语义路由 + 混合检索

## 9. 当前实施状态

截至 2026-07-03，v0.2.7 等待 v0.2.6 完成。
