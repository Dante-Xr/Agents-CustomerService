# CustomerService v0.2.7 LiteLLM Proxy 与灰度发布任务清单

## 里程碑 M1：实现 LiteLLMProxyProvider（Day 1-2，2 天）

- [ ] 创建 `src/customer_service/llm/litellm_provider.py`（更新）
- [ ] 实现 `LiteLLMProxyProvider` 类
- [ ] 使用 `httpx.AsyncClient` 调用 Proxy
- [ ] 实现 fallback 机制
- [ ] 实现重试逻辑
- [ ] 编写单元测试（Mock HTTP 调用）

## 里程碑 M2：Proxy 部署配置（Day 2-3，1 天）

- [ ] 创建 `docker-compose.litellm.yml`
- [ ] 创建 `litellm_config.yaml`（Proxy 配置）
- [ ] 配置多模型路由
- [ ] 配置 fallback 规则
- [ ] 测试 Proxy 启动和健康检查

## 里程碑 M3：灰度配置实现（Day 3-4，1 天）

- [ ] 更新 `config.yaml` 添加 `rollout` 配置
- [ ] 实现 `_should_use_litellm` 灰度逻辑
- [ ] 实现一致性哈希
- [ ] 支持百分比和白名单模式
- [ ] 编写灰度逻辑测试

## 里程碑 M4：监控和告警（Day 4-5，1 天）

- [ ] 新增 Prometheus metrics
- [ ] 创建 `prometheus/alerts/litellm.yml`
- [ ] 配置告警规则
- [ ] 测试 metrics 采集
- [ ] 配置 Grafana 面板（可选）

## 里程碑 M5：运维脚本（Day 5，0.5 天）

- [ ] 编写 `scripts/ops/deploy_litellm_proxy.sh`
- [ ] 编写 `scripts/ops/rollback_litellm.sh`
- [ ] 编写 `scripts/ops/check_litellm_health.sh`
- [ ] 测试脚本可用性

## 里程碑 M6：灰度验证（Day 6-10，5 天）

- [ ] Day 6-7：10% 灰度
  - [ ] 配置 `percentage: 10`
  - [ ] 观察成功率、延迟、fallback
  - [ ] 收集成本数据
- [ ] Day 8-9：50% 灰度
  - [ ] 配置 `percentage: 50`
  - [ ] 持续观察指标
- [ ] Day 10：100% 切换
  - [ ] 配置 `percentage: 100`
  - [ ] 最终验收

## 里程碑 M7：文档和发布（Day 10，1 天）

- [ ] 更新 README.md
- [ ] 编写 learning-notes/phase-39
- [ ] 同步教学代码
- [ ] 打 tag v0.2.7

**总工期**：10 天（2 周）
