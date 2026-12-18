# CustomerService v0.2.6 LiteLLM Embedded 集成任务清单

## 关联文档
- [v0.2.6 规格说明](./spec.md)
- [v0.2.6 检查清单](./checklist.md)
- [v0.2.6 开发计划](../../plans/CustomerService-v0.2.6-litellm-embedded-plan.md)

## 里程碑 M1：LiteLLM 依赖引入（Day 1，1 天）

- [ ] 在 `pyproject.toml` 添加 `litellm>=1.35.0,<2.0.0`
- [ ] 运行 `pip install -e .` 安装依赖
- [ ] 验证 LiteLLM 导入成功
- [ ] 编写 LiteLLM 版本兼容性测试

## 里程碑 M2：实现 LiteLLMEmbeddedProvider（Day 2-3，2 天）

- [ ] 创建 `src/customer_service/llm/litellm_provider.py`
- [ ] 实现 `LiteLLMEmbeddedProvider` 类
- [ ] 实现 `ainvoke` 方法（调用 LiteLLM Router）
- [ ] 实现 `_build_messages` 方法（转换为 OpenAI 格式）
- [ ] 实现 `_build_response` 方法（构建 LLMResponse）
- [ ] 实现 fallback 机制
- [ ] 添加错误处理和重试逻辑
- [ ] 编写单元测试（Mock LiteLLM）

## 里程碑 M3：配置更新（Day 3，0.5 天）

- [ ] 更新 `src/customer_service/core/config.py` 添加 `LiteLLMConfig`
- [ ] 更新 `config.yaml.example` 添加 litellm 配置块
- [ ] 编写配置验证测试

## 里程碑 M4：更新 Factory（Day 4，0.5 天）

- [ ] 修改 `src/customer_service/llm/factory.py`
- [ ] 支持 `litellm.enabled=true` 创建 `LiteLLMEmbeddedProvider`
- [ ] 支持 fallback provider 创建
- [ ] 编写 factory 测试

## 里程碑 M5：集成测试（Day 4-5，1 天）

- [ ] 创建 `tests/test_litellm_integration.py`
- [ ] 测试 Anthropic 模型（标记 `@pytest.mark.integration`）
- [ ] 测试 OpenAI 模型（可选）
- [ ] 测试 fallback 机制
- [ ] 测试 cost-based routing
- [ ] 更新 CustomerAgent 测试

## 里程碑 M6：文档和学习资料（Day 6，1 天）

- [ ] 更新 README.md（LiteLLM 配置说明）
- [ ] 编写 `doc/documents/learning-notes/phase-38-litellm-embedded.md`
- [ ] 同步 `learning-code/` 目录
- [ ] 更新 `config.yaml.example` 注释

## 里程碑 M7：验收和发布（Day 7，1 天）

- [ ] 运行全量测试（186+ passed）
- [ ] 代码 review
- [ ] 合并到 main 分支
- [ ] 打 tag v0.2.6

**总工期**：7 天（1.5 周）
