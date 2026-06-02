# 阶段 8 学习记录：低 token 规则引擎

- 版本：v0.1.0
- 开发日期：2026-05-27
- 关联任务：阶段 8 - 低 token 规则引擎

## 本阶段目标

实现低 token 规则引擎，用固定规则处理高频、确定性强的客服问题，减少 LLM 调用。

这一阶段的核心思想是：不是所有客服问题都应该交给模型，很多问题用规则就能更快、更稳定、更便宜地回答。

## 本次完成内容

- 新增 `src/customer_service/rules/intents.py`。
- 新增 `src/customer_service/rules/replies.py`。
- 新增 `src/customer_service/rules/router.py`。
- 新增 `tests/test_rule_replies.py`。
- 同步新增 `learning-code/customer_service/rules/` 学习镜像。

## 涉及文件

- [src/customer_service/rules/intents.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/rules/intents.py)
- [src/customer_service/rules/replies.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/rules/replies.py)
- [src/customer_service/rules/router.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/rules/router.py)
- [tests/test_rule_replies.py](D:/coding/codex-project/Agents/CustomerService/tests/test_rule_replies.py)
- [learning-code/customer_service/rules/](D:/coding/codex-project/Agents/CustomerService/learning-code/customer_service/rules)

## Python 知识点

### 1. 路由结果模型

`RuleResult` 包含：

```python
intent: RuleIntent
answer: str
llm_used: bool
```

这样后续 Chat API 可以统一返回 `answer_mode`、`llm_used` 等字段。

### 2. Mapping 上下文

规则路由使用：

```python
context: Mapping[str, object]
```

这表示只需要读取上下文字段，不直接修改 context。

### 3. 小函数拆分

`_is_order_query`、`_is_shipping_query`、`_has_fields` 都是小函数。

好处是：

- 每个函数更容易理解。
- 测试失败时更容易定位。
- 后续扩展关键词更方便。

## 低 token 设计知识点

### 1. 为什么规则优先

LLM 适合处理开放式问题，但不适合浪费在确定性问题上。

例如：

```text
用户：谢谢
回复：不客气，很高兴为您服务。
```

这种场景没必要调用 LLM。

### 2. 规则和模板的关系

规则引擎适合做“是否应该直接回答”的快速判断。

模板系统适合做“带参数的标准话术”。

后续 Chat API 可以按这个顺序处理：

```text
规则引擎 -> 模板系统 -> 知识库 -> LLM
```

越靠前命中，token 消耗越低。

### 3. 不编造信息

当缺少订单号时，规则引擎不会猜订单，也不会调用 LLM 编造结果，而是追问：

```text
请提供订单号后我帮您查询。
```

这符合客服系统的数据安全要求。

## 调试命令

```powershell
python -m pytest -q tests/test_rule_replies.py
python -c "from src.customer_service.rules.router import RuleRouter; print(RuleRouter().route(message='你好', context={}))"
python -c "from src.customer_service.rules.router import RuleRouter; print(RuleRouter().route(message='订单状态', context={'is_logged_in': True, 'order_id':'A1001', 'order_status':'已发货'}))"
```

## 常见错误

### 1. 规则没有命中

检查：

- 用户消息是否包含关键词。
- 是否先命中了更靠前的规则。
- context 字段是否齐全。

### 2. 订单查询进入 LLM

检查：

- message 是否包含“订单”或 `order`。
- context 是否包含 `is_logged_in`。
- context 是否包含 `order_id`。
- context 是否包含 `order_status`。

### 3. 商品或物流没有直接回答

检查 `_has_fields` 所需字段是否都存在且非空。

## 排查思路

如果规则没有按预期工作，先判断是“关键词没命中”还是“字段不齐全”。不要先看 LLM，很多问题都发生在更前面的分流层。

## 验收结果

本阶段完成了低 token 规则引擎，后续 Chat API 可以把它放在最前面，减少大量不必要的模型调用。
