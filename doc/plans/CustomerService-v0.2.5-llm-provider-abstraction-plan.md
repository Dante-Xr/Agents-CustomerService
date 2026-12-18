# CustomerService v0.2.5 LLM Provider 抽象层开发计划

> 面向执行代理的要求：实施本计划时，应继续遵循双代码规范。所有生产代码写入 `src/`，同步维护 `learning-code/` 学习镜像，并为每个阶段补充中文学习记录。

## 关联文档
- [v0.2.5 规格说明](../specs/v0.2.5-llm-provider-abstraction/spec.md)
- [v0.2.5 任务清单](../specs/v0.2.5-llm-provider-abstraction/tasks.md)
- [v0.2.5 检查清单](../specs/v0.2.5-llm-provider-abstraction/checklist.md)
- [v0.2.5 需求综述](../documents/CustomerService-v0.2.5-llm-provider-abstraction-requirements.md)

## 1. 背景和目标

### 1.1 为什么需要 LLM Provider 抽象层

v0.2.4 完成了 framework hardening，预留了多个框架边界（LangGraph、Langfuse、RAG adapter）。下一步要切换到 LiteLLM 实现统一路由和成本优化，但直接引入 LiteLLM 风险较大：

**问题**：
1. 现有代码直接依赖 `FakeChatModel`，缺少抽象层
2. 同步调用无法充分利用 async/await
3. 缺少统一的响应结构（usage、latency、metadata）
4. 一次性引入 LiteLLM 变更太大，难以定位问题

**解决方案**：
先建立 LLM Provider 抽象层，再逐步引入 LiteLLM。

### 1.2 v0.2.5 的目标

- ✅ 定义 `LLMProvider` Protocol，统一 LLM 调用接口
- ✅ 重构现有代码为 `DirectAnthropicProvider`
- ✅ 实现依赖注入，CustomerAgent 依赖抽象而非具体实现
- ✅ 为 v0.2.6 引入 LiteLLM 做好准备
- ✅ 保持向后兼容，现有功能零影响

### 1.3 不包含的内容

v0.2.5 **不包含**：
- ❌ 引入 LiteLLM 依赖
- ❌ 修改 LLM 调用逻辑
- ❌ 性能优化
- ❌ 新增功能

## 2. 范围界定

### 2.1 包含的工作

1. **接口定义**：`LLMProvider` Protocol 和 `LLMResponse`
2. **实现类**：`DirectAnthropicProvider`、`FakeLLMProvider`
3. **工厂方法**：`create_llm_provider` 根据配置创建实例
4. **配置更新**：新增 `llm.provider` 配置项
5. **集成变更**：CustomerAgent 和 main.py 使用新接口
6. **测试更新**：所有测试使用新接口
7. **文档更新**：README、ADR、learning-notes

### 2.2 不包含的工作

1. **LiteLLM 集成**：留到 v0.2.6
2. **Proxy 部署**：留到 v0.2.7
3. **语义路由**：留到 v0.3.0
4. **性能优化**：留到后续版本

## 3. 架构设计

### 3.1 核心抽象

```python
# LLMProvider Protocol（依赖倒置）
LLMProvider
    ├── invoke(input) -> LLMResponse
    ├── ainvoke(input) -> LLMResponse
    ├── get_model_name() -> str
    └── get_provider_type() -> str

# 实现类
DirectAnthropicProvider (implements LLMProvider)
FakeLLMProvider (implements LLMProvider)
```

### 3.2 依赖关系

```
CustomerAgent
    ↓ 依赖
LLMProvider (Protocol)
    ↑ 实现
DirectAnthropicProvider / FakeLLMProvider
```

**好处**：
- CustomerAgent 不依赖具体实现，易于测试和扩展
- 新增 Provider（如 LiteLLM）只需实现接口
- 符合 SOLID 原则（依赖倒置、开闭原则）

## 4. 实施计划

### 4.1 阶段划分

| 阶段 | 工作内容 | 工期 | 输出物 |
|------|---------|------|--------|
| **Phase 1** | 接口定义 | 2 天 | `provider.py` |
| **Phase 2** | FakeLLMProvider | 1 天 | `fake_provider.py` |
| **Phase 3** | DirectAnthropicProvider | 2 天 | `anthropic_provider.py` |
| **Phase 4** | Provider Factory | 1 天 | `factory.py` |
| **Phase 5** | 配置更新 | 0.5 天 | `config.py`, `config.yaml.example` |
| **Phase 6** | 集成到 CustomerAgent | 1 天 | `customer_agent.py`, `main.py` |
| **Phase 7** | 清理旧代码 | 0.5 天 | 删除 `FakeChatModel` |
| **Phase 8** | 文档和学习资料 | 1 天 | README, ADR, learning-notes |
| **Phase 9** | 验收和发布 | 1 天 | Tag v0.2.5 |

**总工期**：10 天（2 周）

### 4.2 关键路径

```
Phase 1 → Phase 3 → Phase 4 → Phase 6 → Phase 9
```

Phase 2 可以与 Phase 3 并行。

## 5. 风险评估

### 5.1 技术风险

| 风险 | 概率 | 影响 | 缓解措施 |
|------|------|------|----------|
| 抽象设计不合理 | 20% | 高 | 参考 LangChain、LiteLLM 设计 |
| 异步改造引入 bug | 15% | 中 | 充分测试，保留同步方法 |
| 测试覆盖不足 | 25% | 中 | 运行全量测试（186+ passed） |
| 性能下降 | 10% | 低 | 性能测试，抽象层开销可忽略 |

### 5.2 进度风险

| 风险 | 概率 | 影响 | 缓解措施 |
|------|------|------|----------|
| 集成测试耗时超预期 | 30% | 中 | 预留缓冲时间 |
| 文档编写不充分 | 20% | 低 | 提前准备模板 |

## 6. 验收标准

### 6.1 功能验收

- [ ] `LLMProvider` Protocol 定义完整
- [ ] `DirectAnthropicProvider` 实现正确
- [ ] `FakeLLMProvider` 实现正确
- [ ] `create_llm_provider` 工厂方法工作正常
- [ ] `CustomerAgent` 使用新接口
- [ ] `main.py` 使用 Provider 工厂

### 6.2 测试验收

- [ ] 全部测试通过（186+ passed）
- [ ] 代码覆盖率 >= 90%（llm 模块）
- [ ] 静态检查通过（ruff）
- [ ] 格式检查通过（git diff --check）

### 6.3 文档验收

- [ ] README.md 更新（配置说明）
- [ ] ADR-004 编写完成
- [ ] learning-notes/phase-37 编写完成
- [ ] 教学代码同步

### 6.4 质量验收

- [ ] 代码 review 通过
- [ ] 无新增 security 警告
- [ ] 性能无下降（延迟 < +1ms）
- [ ] 向后兼容（现有功能零影响）

## 7. 时间线

### 7.1 详细时间表

**Week 1（Day 1-5）**：
- Day 1-2：Phase 1（接口定义）
- Day 2：Phase 2（FakeLLMProvider）
- Day 3-4：Phase 3（DirectAnthropicProvider）
- Day 4：Phase 4（Provider Factory）
- Day 5：Phase 5（配置更新）

**Week 2（Day 6-10）**：
- Day 6：Phase 6（集成到 CustomerAgent）
- Day 6：Phase 7（清理旧代码）
- Day 7-8：Phase 8（文档和学习资料）
- Day 9-10：Phase 9（验收和发布）

### 7.2 里程碑

- **M1（Day 2）**：接口定义完成
- **M2（Day 4）**：核心实现完成
- **M3（Day 6）**：集成完成，测试通过
- **M4（Day 10）**：发布 v0.2.5

## 8. 团队协作

### 8.1 角色分工

- **后端开发**：实现 Provider 类和集成
- **QA 测试**：编写测试用例，验收测试
- **技术文档**：编写 ADR 和 learning-notes

### 8.2 沟通机制

- 每日站会：同步进度和风险
- Code review：Phase 完成后提交 PR
- 技术分享：Phase 8 完成后分享设计思路

## 9. 后续版本规划

v0.2.5 是 LiteLLM 切换的第一步，后续版本规划：

- **v0.2.6**（1.5 周）：引入 LiteLLM Embedded 模式
- **v0.2.7**（1.5 周）：引入 LiteLLM Proxy 模式 + 灰度发布
- **v0.2.8**（1 周）：生产优化（成本分析、性能调优）
- **v0.3.0**（2 周）：引入语义路由 + 混合检索

## 10. 当前实施状态

截至 2026-07-03，v0.2.5 尚未开始实施。

下一步：根据本计划开始 Phase 1（接口定义）。
