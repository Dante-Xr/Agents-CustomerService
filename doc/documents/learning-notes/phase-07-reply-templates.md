# 阶段 7 学习记录：回复模板系统

- 版本：v0.1.0
- 开发日期：2026-05-26
- 关联任务：阶段 7 - 回复模板系统

## 本阶段目标

实现客服回复模板系统，用于处理高确定性、高频、可参数化的回复场景，从而减少 LLM token 消耗。

这一阶段是项目里第一次把“标准话术”和“模型回答”分开，后续低 token 规则和知识库都建立在这个思路上。

## 本次完成内容

- 新增 `src/customer_service/templates/models.py`。
- 新增 `src/customer_service/templates/renderer.py`。
- 新增 `src/customer_service/templates/service.py`。
- 新增 `src/customer_service/api/admin_templates.py` 管理 API 骨架。
- 新增 `tests/test_templates.py`。
- 同步新增 `learning-code/customer_service/templates/` 学习镜像。

## 涉及文件

- [src/customer_service/templates/models.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/templates/models.py)
- [src/customer_service/templates/renderer.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/templates/renderer.py)
- [src/customer_service/templates/service.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/templates/service.py)
- [src/customer_service/api/admin_templates.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/api/admin_templates.py)
- [tests/test_templates.py](D:/coding/codex-project/Agents/CustomerService/tests/test_templates.py)
- [learning-code/customer_service/templates/](D:/coding/codex-project/Agents/CustomerService/learning-code/customer_service/templates)

## Python 知识点

### 1. 正则提取变量

模板变量格式：

```text
{{ order_id }}
```

渲染器使用正则提取变量：

```python
_VARIABLE_PATTERN = re.compile(r"{{\s*([A-Za-z_][A-Za-z0-9_]*)\s*}}")
```

这可以识别 `{{ order_id }}` 和 `{{customer_name}}` 这类变量。

### 2. `Mapping[str, object]`

`render_template` 的上下文使用 `Mapping[str, object]`，表示只需要读键值，不要求传入具体 `dict`。

### 3. set 字段集合

`required_fields`、`missing_fields` 使用 `set[str]`，便于做集合运算：

```python
missing_fields = required_fields - context.keys()
```

## 模板系统知识点

### 1. exact_reply

`exact_reply` 表示字段齐全时可以直接回答，不需要进入 LLM。

例如：

```text
您好 {{ customer_name }}，您的订单 {{ order_id }} 当前状态是 {{ order_status }}。
```

当上下文包含这些字段时，系统直接渲染。

### 2. fallback_content

当必需字段缺失时，不调用 LLM，而是返回追问模板。

例如缺少 `order_id` 时：

```text
请提供订单号后我帮您查询。
```

这能减少 token 消耗，也能让对话更稳定。

### 3. tenant 和 locale 匹配

模板匹配必须同时满足：

- tenant_id
- locale
- intent
- template_type
- status = published

这样不同独立站、不同语言的模板不会串用。

## 安全知识点

发布模板前必须校验字段：

```python
validate_template_fields(
    used_fields=used_fields,
    allowlist_fields=allowlist_fields,
    denylist_fields=denylist_fields,
)
```

如果模板引用 `api_key`、`password`、`payment_card` 等 denylist 字段，发布会失败。

## LangChain 关联知识点

本阶段没有调用 LangChain，但模板系统会影响后续 Agent 路由：

```text
用户问题 -> 规则引擎 -> 模板 exact_reply -> 知识库 -> LLM
```

模板能处理的问题越多，进入 LLM 的请求越少，整体成本越低、响应越快。

## 调试命令

```powershell
python -m pytest -q tests/test_templates.py
python -c "from src.customer_service.templates.renderer import extract_template_fields; print(extract_template_fields('订单 {{ order_id }} 状态 {{ order_status }}'))"
python -c "from src.customer_service.templates.renderer import render_template; print(render_template('订单 {{ order_id }}', {'order_id':'A1001'}))"
```

## 常见错误

### 1. 模板发布失败

检查是否引用了 denylist 字段，或者字段不在 allowlist 中。

### 2. 模板匹配不到

检查：

- tenant_id 是否一致。
- locale 是否一致。
- intent 是否一致。
- 模板是否已经发布。
- template_type 是否为 exact_reply。

### 3. 渲染结果为空

检查 context 是否包含模板变量需要的字段。

## 排查思路

如果模板没有按预期命中，先判断是“模板没发布”“字段缺失”还是“匹配条件不满足”。不要先怀疑渲染器，很多问题其实是上下文没给全。

## 验收结果

本阶段完成了模板发布、字段校验、渲染和追问兜底，为后续低 token 路由和知识库兜底打下了基础。
