# Phase 32：CustomerAgent 显式 Pipeline 与 LangGraph 预留边界

版本：v0.2.4  
日期：2026-06-12  
关联任务：v0.2.4 M7 - CustomerAgent 主链路补齐

## 本阶段目标

本阶段把 `CustomerAgent` 的问答主链路从隐式 `if/else` 扩展为更清晰的 step pipeline：

```text
rule -> template -> knowledge -> llm -> fallback
```

这一步仍不引入 LangGraph 运行时。目标是先把业务边界拆清楚，让未来从“问答型客服”升级到“售前/售后业务流程自动化”时，可以把这些 step 平滑映射成 graph node。

## 本次完成内容

- 在 [customer_agent.py](../../../src/customer_service/service/customer_agent.py) 中新增 `template_service` 和 `knowledge_service` 注入点。
- 新增 `last_pipeline_steps`，用于测试和学习一次请求经过的 step。
- 模板命中时返回 `answer_mode=template`，不调用 LLM。
- 知识库命中时返回 `answer_mode=knowledge`，不调用 LLM。
- 保持规则短路第一优先级。
- 保持 LLM 超时 fallback。
- 同步 `learning-code/` 学习镜像。

## Step 职责

### rule

规则 step 处理高频、确定、低成本问题，例如问候、感谢、缺少订单号提示等。

它的优先级最高，因为规则直答不消耗 LLM token，响应也最稳定。

### template

模板 step 处理可控回复，例如标准售后政策、物流说明、缺字段提示。

模板命中后直接返回，不进入知识库和 LLM。

### knowledge

知识库 step 处理项目自身知识库或宿主站知识库中的内容。

当前实现是知识命中后直接返回知识正文，并记录 `knowledge_sources`。后续可以升级为 RAG：知识命中后把内容补充给 LLM，再由 LLM 组织自然语言回复。

### llm

LLM step 只在规则、模板、知识都未命中时执行。

这能减少 token 消耗，也降低 LLM 幻觉概率。

### fallback

fallback step 在 LLM 超时时返回安全兜底回复。

后续可以扩展为转人工、创建工单或返回重试建议。

## 和 LangGraph 的关系

当前不直接引入 LangGraph，因为项目仍以问答型客服为主，业务流程还没有复杂到需要图编排。

但本阶段已经为未来做了边界预留：

- `rule` 可以映射为规则节点。
- `template` 可以映射为模板节点。
- `knowledge` 可以映射为 RAG 检索节点。
- `llm` 可以映射为模型生成节点。
- `fallback` 可以映射为异常兜底节点。

当出现以下复杂业务时，再引入 LangGraph 更合适：

- 售前：商品推荐、库存确认、优惠策略判断、线索收集、转销售。
- 售后：退款申请、订单修改、物流异常处理、工单流转、人工审批。
- 多工具链：订单查询、CRM/ERP 接口、优惠券发放、人工回填、状态恢复。
- 人工介入：human-in-the-loop、审批节点、暂停/恢复执行。

## TDD 验证点

本阶段新增测试覆盖：

- 模板命中时，pipeline 为 `["rule", "template"]`，不调用知识库和 LLM。
- 模板未命中、知识库命中时，pipeline 为 `["rule", "template", "knowledge"]`，不调用 LLM。

这两个测试保证主链路优先级不会被后续改动破坏。

## 调试命令

```powershell
python -m pytest -q tests/test_chat_api.py::test_agent_pipeline_uses_template_before_knowledge_and_llm
python -m pytest -q tests/test_chat_api.py::test_agent_pipeline_uses_knowledge_before_llm_when_template_misses
```

全量验证：

```powershell
python -m pytest -q
python -m ruff check src tests
git diff --check
```

## 常见错误

1. 模板命中后仍调用 LLM。
   - 检查 `_try_template_step()` 是否在 LLM step 前执行。
   - 检查 `RenderedTemplate.answer` 是否为空。

2. 知识库命中后仍调用 LLM。
   - 检查 `_try_knowledge_step()` 是否在 LLM step 前执行。
   - 检查 `knowledge_service.search()` 是否返回已发布条目。

3. 规则命中后进入模板或知识库。
   - 规则短路必须保持第一优先级。

4. 误以为已经 LangGraph 化。
   - 本阶段只是拆 step 和边界，不引入 LangGraph 运行时。
