# CustomerService v0.2.7 LiteLLM Proxy 与灰度发布需求综述

版本：v0.2.7  
日期：2026-07-03  
状态：规划中

## 关联文档
- [v0.2.7 规格说明](../specs/v0.2.7-litellm-proxy-and-rollout/spec.md)
- [v0.2.7 任务清单](../specs/v0.2.7-litellm-proxy-and-rollout/tasks.md)
- [v0.2.7 开发计划](../plans/CustomerService-v0.2.7-litellm-proxy-and-rollout-plan.md)

## 需求背景

v0.2.6 验证了 Embedded 模式，v0.2.7 引入 Proxy 模式（生产推荐），并通过灰度发布验证生产稳定性。

## 功能需求

### FR1：LiteLLM Proxy 模式
- 实现 `LiteLLMProxyProvider`
- 通过 HTTP 调用独立部署的 Proxy
- Docker Compose 部署配置

### FR2：灰度发布机制
- 支持百分比灰度（10% → 50% → 100%）
- 支持白名单灰度
- 一致性哈希（同一租户走同一路径）

### FR3：监控和告警
- Prometheus metrics
- 告警规则（错误率、延迟、fallback）
- Grafana 面板（可选）

## 非功能需求

### NFR1：可用性
- 服务可用性 >= 99.5%
- Fallback 触发率 < 1%

### NFR2：性能
- P95 延迟增加 < 10%
- 成本节省 >= 30%

### NFR3：可运维性
- 运维手册完善
- 一键部署和回滚

## 验收标准
- 灰度发布成功（10% → 50% → 100%）
- 监控告警配置完成
- 7 天稳定运行
- 成本数据收集完成
