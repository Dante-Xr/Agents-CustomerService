# CustomerService v0.2.5 LLM Provider 抽象层需求综述

版本：v0.2.5  
日期：2026-07-03  
状态：规划中

## 关联文档
- [v0.2.5 规格说明](../specs/v0.2.5-llm-provider-abstraction/spec.md)
- [v0.2.5 任务清单](../specs/v0.2.5-llm-provider-abstraction/tasks.md)
- [v0.2.5 开发计划](../plans/CustomerService-v0.2.5-llm-provider-abstraction-plan.md)

## 需求背景

v0.2.4 完成框架加固后，下一步需要切换到 LiteLLM 实现统一 LLM 路由和成本优化。但直接引入 LiteLLM 风险较大，需要先建立抽象层。

**核心问题**：
1. 现有代码直接依赖 `FakeChatModel`，缺少抽象接口
2. 一次性引入 LiteLLM 变更太大，难以回滚
3. 缺少统一的响应结构和元数据

**解决思路**：
渐进式演进，先抽象再实现。v0.2.5 只做抽象封装，v0.2.6 引入 LiteLLM。

## 功能需求

### FR1：定义 LLMProvider 抽象接口

**需求描述**：定义统一的 LLM Provider Protocol，规范 LLM 调用接口。

**验收标准**：
- [ ] Protocol 定义清晰，包含 `invoke`、`ainvoke`、`get_model_name`、`get_provider_type` 方法
- [ ] 类型注解完整
- [ ] Docstring 清晰

### FR2：定义 LLMResponse 统一响应结构

**需求描述**：定义统一的响应结构，包含内容、模型、用量、延迟、元数据。

**验收标准**：
- [ ] 使用 Pydantic 模型定义
- [ ] 包含 `content`、`model`、`usage`、`latency_ms`、`metadata` 字段
- [ ] 字段验证正确

### FR3：实现 DirectAnthropicProvider

**需求描述**：将现有 Anthropic API 调用逻辑封装为 Provider 实现。

**验收标准**：
- [ ] 实现 `LLMProvider` 接口
- [ ] 支持同步和异步调用
- [ ] 记录 usage 和 latency
- [ ] 错误处理完善

### FR4：实现 FakeLLMProvider

**需求描述**：提供模拟 LLM Provider 供测试使用。

**验收标准**：
- [ ] 实现 `LLMProvider` 接口
- [ ] 返回固定的模拟回复
- [ ] 可用于测试

### FR5：实现 Provider 工厂方法

**需求描述**：根据配置创建对应的 Provider 实例。

**验收标准**：
- [ ] 支持 `provider="anthropic"` 和 `provider="fake"`
- [ ] 从环境变量读取 API key
- [ ] 未知 provider 抛出异常

### FR6：集成到 CustomerAgent

**需求描述**：CustomerAgent 使用 `LLMProvider` 接口，支持依赖注入。

**验收标准**：
- [ ] `__init__` 接受 `LLMProvider` 参数
- [ ] `chat` 方法改为异步，使用 `ainvoke`
- [ ] 处理 `LLMResponse` 结构
- [ ] 所有测试通过

## 非功能需求

### NFR1：向后兼容

**需求描述**：保持现有 API 和行为不变。

**验收标准**：
- [ ] 所有现有测试通过（186+ passed）
- [ ] API 接口不变
- [ ] 响应格式不变

### NFR2：性能

**需求描述**：抽象层不引入明显性能开销。

**验收标准**：
- [ ] 延迟增加 < 1ms
- [ ] 内存增加 < 10MB
- [ ] 吞吐量无下降

### NFR3：可维护性

**需求描述**：代码清晰，易于理解和扩展。

**验收标准**：
- [ ] Protocol 定义清晰
- [ ] 实现类职责单一
- [ ] 文档完善

### NFR4：可测试性

**需求描述**：易于编写单元测试和集成测试。

**验收标准**：
- [ ] 可 Mock `LLMProvider` 接口
- [ ] 代码覆盖率 >= 90%
- [ ] 测试用例充分

## 约束条件

### 技术约束

1. **不引入新依赖**：本版本不引入 LiteLLM 或其他新依赖
2. **保持 Python 3.11+**：利用 Protocol 和类型注解
3. **保持 Pydantic v2**：使用 Pydantic 定义模型

### 业务约束

1. **不改变业务逻辑**：只做技术重构，不修改功能
2. **不影响现有功能**：向后兼容，零业务影响
3. **不修改配置格式**：配置向后兼容

### 时间约束

1. **工期 2 周**：10 个工作日完成开发和测试
2. **快速验证**：前 2 天完成接口定义，快速反馈

## 成功标准

### 必须达成（Must Have）

- ✅ `LLMProvider` Protocol 定义完整
- ✅ `DirectAnthropicProvider` 和 `FakeLLMProvider` 实现正确
- ✅ 所有测试通过（186+ passed）
- ✅ 文档完善（README、ADR、learning-notes）

### 应该达成（Should Have）

- ✅ 代码覆盖率 >= 90%
- ✅ 代码 review 通过
- ✅ 教学代码同步

### 可以达成（Could Have）

- ⚠️ 性能测试报告
- ⚠️ 架构图更新

### 不会达成（Won't Have）

- ❌ 引入 LiteLLM（留到 v0.2.6）
- ❌ 性能优化（留到后续版本）
- ❌ 新增功能

## 风险与依赖

### 风险

1. **抽象设计不合理**（概率 20%）：v0.2.6 引入 LiteLLM 时需要返工
2. **异步改造引入 bug**（概率 15%）：现有功能异常
3. **测试覆盖不足**（概率 25%）：隐藏 bug

### 依赖

1. **v0.2.4 已完成**：framework hardening 已完成
2. **Anthropic API 稳定**：现有 API 调用稳定
3. **团队可用**：开发和测试资源到位

## 后续版本关联

v0.2.5 是 LiteLLM 切换的第一步，为后续版本奠定基础：

- **v0.2.6**：引入 LiteLLM Embedded 模式
- **v0.2.7**：引入 LiteLLM Proxy 模式
- **v0.2.8**：生产优化
- **v0.3.0**：语义路由

## 验收会议

### 会议议程

1. 功能演示（15 分钟）
2. 测试结果展示（10 分钟）
3. 代码走查（15 分钟）
4. 文档审查（10 分钟）
5. 讨论和签字（10 分钟）

### 参会人员

- 技术负责人
- 后端开发
- QA 测试
- 产品经理

### 验收签字

- [ ] 技术负责人：___________  日期：_______
- [ ] 后端开发：___________  日期：_______
- [ ] QA 测试：___________  日期：_______
