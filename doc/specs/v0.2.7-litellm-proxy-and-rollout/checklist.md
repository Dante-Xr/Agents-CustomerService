# CustomerService v0.2.7 LiteLLM Proxy 与灰度发布检查清单

## LiteLLMProxyProvider 实现检查
- [ ] 实现 `LLMProvider` 接口
- [ ] HTTP 调用 Proxy 正确
- [ ] Fallback 机制生效
- [ ] 重试逻辑正确
- [ ] 单元测试覆盖率 >= 90%

## Proxy 部署检查
- [ ] `docker-compose.litellm.yml` 配置正确
- [ ] `litellm_config.yaml` 路由规则正确
- [ ] Proxy 可成功启动
- [ ] 健康检查端点可访问
- [ ] 多模型配置生效

## 灰度配置检查
- [ ] `rollout` 配置项已定义
- [ ] 一致性哈希逻辑正确
- [ ] 百分比模式工作正常
- [ ] 白名单模式工作正常
- [ ] 黑名单生效

## 监控告警检查
- [ ] Prometheus metrics 已添加
- [ ] 告警规则已配置
- [ ] Metrics 采集正常
- [ ] 告警测试通过

## 灰度验证检查
- [ ] 10% 灰度验证通过（2 天观察期）
- [ ] 50% 灰度验证通过（2 天观察期）
- [ ] 100% 切换验证通过（7 天稳定期）
- [ ] 成功率 >= 99.5%
- [ ] P95 延迟增加 < 10%
- [ ] Fallback 触发率 < 1%

## 文档检查
- [ ] README.md 更新
- [ ] 运维手册完成
- [ ] learning-notes/phase-39 完成

## 发布检查
- [ ] Tag v0.2.7 已创建
- [ ] CHANGELOG.md 已更新
