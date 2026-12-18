# CustomerService v0.2.5 LLM Provider 抽象层任务清单

> 状态口径：v0.2.5 专注于建立 LLM 调用的统一抽象层，为后续切换 LiteLLM 打基础。本版本不引入 LiteLLM，不改变实际调用逻辑，只做接口抽象和代码重构。

## 关联文档

- [v0.2.5 规格说明](./spec.md)
- [v0.2.5 检查清单](./checklist.md)
- [v0.2.5 开发计划](../../plans/CustomerService-v0.2.5-llm-provider-abstraction-plan.md)
- [v0.2.5 需求综述](../../documents/CustomerService-v0.2.5-llm-provider-abstraction-requirements.md)

## 里程碑 M1：接口定义（Day 1-2，2 天）

### M1.1 定义 LLMProvider Protocol

- [ ] 创建 `src/customer_service/llm/provider.py`
- [ ] 定义 `LLMResponse` Pydantic 模型
  - [ ] `content: str` - 回复内容
  - [ ] `model: str` - 模型名称
  - [ ] `usage: dict[str, int] | None` - token 使用情况
  - [ ] `latency_ms: float | None` - 延迟（毫秒）
  - [ ] `metadata: dict[str, Any]` - 扩展元数据
- [ ] 定义 `LLMProvider` Protocol
  - [ ] `invoke(input: dict[str, Any]) -> LLMResponse` - 同步调用
  - [ ] `ainvoke(input: dict[str, Any]) -> LLMResponse` - 异步调用
  - [ ] `get_model_name() -> str` - 获取模型名称
  - [ ] `get_provider_type() -> str` - 获取 provider 类型
- [ ] 添加类型注解和 docstring
- [ ] 编写单元测试 `tests/test_llm_provider_protocol.py`

**验收标准**：
- Protocol 定义清晰，类型注解完整
- Pydantic 模型验证正确
- 单元测试覆盖所有字段

---

## 里程碑 M2：实现 FakeLLMProvider（Day 2，1 天）

### M2.1 重构 FakeChatModel

- [ ] 创建 `src/customer_service/llm/fake_provider.py`
- [ ] 实现 `FakeLLMProvider` 类
  - [ ] 实现 `invoke` 方法（同步）
  - [ ] 实现 `ainvoke` 方法（异步）
  - [ ] 实现 `get_model_name` 方法
  - [ ] 实现 `get_provider_type` 方法
  - [ ] 返回固定的模拟回复
  - [ ] 模拟 usage 和 latency
- [ ] 添加类型注解和 docstring
- [ ] 编写单元测试 `tests/test_fake_llm_provider.py`
  - [ ] 测试同步调用
  - [ ] 测试异步调用
  - [ ] 验证返回结构

**验收标准**：
- `FakeLLMProvider` 实现 `LLMProvider` 接口
- 单元测试覆盖率 >= 95%
- 可用于替换现有 `FakeChatModel`

---

## 里程碑 M3：实现 DirectAnthropicProvider（Day 3-4，2 天）

### M3.1 创建 DirectAnthropicProvider

- [ ] 创建 `src/customer_service/llm/anthropic_provider.py`
- [ ] 实现 `DirectAnthropicProvider` 类
  - [ ] 初始化 `Anthropic` 和 `AsyncAnthropic` client
  - [ ] 实现 `invoke` 方法（同步）
    - [ ] 调用 `client.messages.create`
    - [ ] 记录延迟
    - [ ] 构建 `LLMResponse`
  - [ ] 实现 `ainvoke` 方法（异步）
    - [ ] 调用 `async_client.messages.create`
    - [ ] 记录延迟
    - [ ] 构建 `LLMResponse`
  - [ ] 实现 `_build_messages` 辅助方法
    - [ ] 将标准 input 转换为 Anthropic messages 格式
    - [ ] 处理 context 和 message
  - [ ] 实现 `get_model_name` 方法
  - [ ] 实现 `get_provider_type` 方法
- [ ] 添加类型注解和 docstring
- [ ] 添加错误处理（API 调用失败）

### M3.2 编写测试

- [ ] 创建 `tests/test_anthropic_provider.py`
- [ ] Mock Anthropic API 响应
- [ ] 测试同步调用
- [ ] 测试异步调用
- [ ] 测试错误处理
- [ ] 验证 usage 和 latency 记录

**验收标准**：
- `DirectAnthropicProvider` 实现 `LLMProvider` 接口
- 单元测试覆盖率 >= 90%
- 错误处理完善

---

## 里程碑 M4：实现 Provider Factory（Day 4，1 天）

### M4.1 创建工厂方法

- [ ] 创建 `src/customer_service/llm/factory.py`
- [ ] 实现 `create_llm_provider(config: dict) -> LLMProvider`
  - [ ] 读取 `config["llm"]["provider"]`
  - [ ] 支持 `provider="anthropic"` → `DirectAnthropicProvider`
  - [ ] 支持 `provider="fake"` → `FakeLLMProvider`
  - [ ] 从环境变量读取 API key
  - [ ] 传递 model、timeout 等配置
  - [ ] 未知 provider 抛出 `ValueError`
- [ ] 添加类型注解和 docstring
- [ ] 添加错误处理

### M4.2 编写测试

- [ ] 创建 `tests/test_llm_factory.py`
- [ ] 测试创建 `DirectAnthropicProvider`
- [ ] 测试创建 `FakeLLMProvider`
- [ ] 测试未知 provider 异常
- [ ] 测试环境变量注入

**验收标准**：
- 工厂方法正确创建 Provider 实例
- 配置解析正确
- 单元测试覆盖所有分支

---

## 里程碑 M5：更新配置模型（Day 4，0.5 天）

### M5.1 更新 Config

- [ ] 修改 `src/customer_service/core/config.py`
- [ ] 定义 `LLMConfig` Pydantic 模型
  - [ ] `provider: str = "anthropic"`
  - [ ] `model: str = "claude-3-5-sonnet-20241022"`
  - [ ] `timeout: int = 30`
  - [ ] `api_key_env: str = "ANTHROPIC_API_KEY"`
- [ ] 将 `LLMConfig` 集成到 `Config` 模型
- [ ] 更新 `config.yaml.example`
  - [ ] 添加 `llm.provider` 配置项
  - [ ] 添加注释说明
- [ ] 编写配置验证测试

**验收标准**：
- 配置模型定义完整
- 配置验证正确
- `config.yaml.example` 更新

---

## 里程碑 M6：集成到 CustomerAgent（Day 5，1 天）

### M6.1 更新 CustomerAgent

- [ ] 修改 `src/customer_service/service/customer_agent.py`
- [ ] 更新 `__init__` 方法
  - [ ] 参数类型改为 `llm: LLMProvider | None = None`
  - [ ] 默认值使用 `FakeLLMProvider`
- [ ] 更新 `chat` 方法
  - [ ] 改为异步：`async def chat(...) -> ChatAnswer`
  - [ ] 使用 `await self.llm.ainvoke(llm_input)`
  - [ ] 处理 `LLMResponse` 结构
  - [ ] 传递 metadata（model, provider, usage）
- [ ] 更新 `_record_llm_trace` 方法
  - [ ] 传递 latency_ms

### M6.2 更新 main.py

- [ ] 修改 `src/customer_service/main.py`
- [ ] 在 `create_app` 中使用 `create_llm_provider`
  - [ ] 调用 `llm_provider = create_llm_provider(config.model_dump())`
  - [ ] 注入到 `CustomerAgent(llm=llm_provider, ...)`
- [ ] 确保 `/v1/chat` 路由支持 async

### M6.3 更新测试

- [ ] 修改 `tests/test_chat_api.py`
  - [ ] 使用 `FakeLLMProvider` 替换 `FakeChatModel`
  - [ ] 验证 `LLMResponse` 结构
- [ ] 修改 `tests/test_customer_agent.py`
  - [ ] 使用 `FakeLLMProvider`
  - [ ] 测试异步调用
- [ ] 确保所有测试通过

**验收标准**：
- `CustomerAgent` 使用 `LLMProvider` 接口
- `main.py` 使用 Provider 工厂
- 所有测试通过（186+ passed）

---

## 里程碑 M7：清理旧代码（Day 5，0.5 天）

### M7.1 移除 FakeChatModel

- [ ] 检查 `FakeChatModel` 的所有引用
- [ ] 确认已全部替换为 `FakeLLMProvider`
- [ ] 保留 `src/customer_service/llm/base.py`（可能有其他基类）
- [ ] 或删除 `src/customer_service/llm/base.py`（如果为空）
- [ ] 更新导入语句

### M7.2 代码格式化

- [ ] 运行 `ruff check src tests`
- [ ] 运行 `black src tests`（如果使用）
- [ ] 修复所有 lint 警告

**验收标准**：
- 无废弃代码
- 代码格式统一
- Lint 检查通过

---

## 里程碑 M8：文档和学习资料（Day 6-7，1 天）

### M8.1 更新项目文档

- [ ] 更新 `README.md`
  - [ ] 添加 LLM Provider 配置说明
  - [ ] 更新架构图
- [ ] 编写 `doc/adr/ADR-004-llm-provider-abstraction.md`
  - [ ] 背景和问题
  - [ ] 决策内容
  - [ ] 替代方案
  - [ ] 后果分析

### M8.2 编写学习笔记

- [ ] 创建 `doc/documents/learning-notes/phase-37-llm-provider-abstraction.md`
- [ ] 说明本阶段目标
- [ ] 说明为什么要做抽象层
- [ ] 说明 Protocol 的设计思路
- [ ] 说明依赖注入的好处
- [ ] 提供调试命令
- [ ] 列举常见错误

### M8.3 同步教学代码

- [ ] 同步 `learning-code/customer_service/llm/` 目录
  - [ ] 复制 `provider.py`
  - [ ] 复制 `anthropic_provider.py`
  - [ ] 复制 `fake_provider.py`
  - [ ] 复制 `factory.py`
- [ ] 同步 `learning-code/customer_service/service/customer_agent.py`
- [ ] 同步 `learning-code/customer_service/main.py`

**验收标准**：
- 文档完整清晰
- 学习笔记说明"为什么"
- 教学代码与生产代码同步

---

## 里程碑 M9：验收和发布（Day 7，1 天）

### M9.1 全量测试

- [ ] 运行 `python -m pytest -q`
  - [ ] 预期：186+ passed
- [ ] 运行 `python -m pytest --cov=src.customer_service.llm`
  - [ ] 预期：覆盖率 >= 90%
- [ ] 运行 `python -m ruff check src tests`
  - [ ] 预期：0 errors
- [ ] 运行 `git diff --check`
  - [ ] 预期：无格式问题

### M9.2 手动验证

- [ ] 启动 API：`python -m uvicorn src.customer_service.main:app --reload`
- [ ] 测试 `/v1/chat` 端点
  - [ ] 使用 `provider=fake`
  - [ ] 使用 `provider=anthropic`（如果有 API key）
- [ ] 验证响应格式
- [ ] 验证 metadata 字段

### M9.3 代码审查

- [ ] 提交 Pull Request
- [ ] 团队 code review
- [ ] 修复 review 意见
- [ ] 合并到 main 分支

### M9.4 发布

- [ ] 打 tag：`git tag v0.2.5`
- [ ] 推送 tag：`git push origin v0.2.5`
- [ ] 更新 CHANGELOG.md
- [ ] 通知团队

**验收标准**：
- 所有测试通过
- Code review 通过
- 文档完整
- Tag 已创建

---

## 任务依赖关系

```
M1 (接口定义)
  ↓
M2 (FakeLLMProvider) ──┐
  ↓                    │
M3 (DirectAnthropicProvider)
  ↓                    │
M4 (Factory) ──────────┘
  ↓
M5 (配置更新)
  ↓
M6 (集成到 CustomerAgent)
  ↓
M7 (清理旧代码)
  ↓
M8 (文档和学习资料)
  ↓
M9 (验收和发布)
```

## 预计工期

| 里程碑 | 预计工期 | 累计工期 |
|--------|---------|---------|
| M1 | 2 天 | 2 天 |
| M2 | 1 天 | 3 天 |
| M3 | 2 天 | 5 天 |
| M4 | 1 天 | 6 天 |
| M5 | 0.5 天 | 6.5 天 |
| M6 | 1 天 | 7.5 天 |
| M7 | 0.5 天 | 8 天 |
| M8 | 1 天 | 9 天 |
| M9 | 1 天 | 10 天 |

**总工期**：10 个工作日（2 周）

**关键路径**：M1 → M3 → M4 → M6 → M9

---

## 当前实施状态

截至 2026-07-03，v0.2.5 尚未开始实施。

下一步：根据本任务清单开始 M1（接口定义）。
