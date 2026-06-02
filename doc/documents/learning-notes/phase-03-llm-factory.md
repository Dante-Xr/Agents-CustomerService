# 阶段 3 学习记录：多模型工厂

- 版本：v0.1.0
- 开发日期：2026-05-26
- 关联任务：阶段 3 - 多模型工厂

## 本阶段目标

实现统一的 LLM 模型创建入口，让业务代码不直接依赖某一个模型供应商。

这样做的意义是：后续如果要在 OpenAI、Gemini、DeepSeek、GLM、MiniMax 之间切换，不需要改业务编排逻辑，只需要改配置和工厂映射。

## 本次完成内容

- 新增 `src/customer_service/llm/base.py`。
- 新增 `src/customer_service/llm/factory.py`。
- 新增 `tests/test_llm_factory.py`。
- 同步新增 `learning-code/customer_service/llm/` 学习镜像。
- 支持 `fake`、`openai`、`gemini`、`deepseek`、`glm`、`minimax` provider 映射。
- `fake` 模型不访问网络、不需要真实 API key，专门用于测试。

## 涉及文件

- [src/customer_service/llm/base.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/llm/base.py)
- [src/customer_service/llm/factory.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/llm/factory.py)
- [tests/test_llm_factory.py](D:/coding/codex-project/Agents/CustomerService/tests/test_llm_factory.py)
- [learning-code/customer_service/llm/](D:/coding/codex-project/Agents/CustomerService/learning-code/customer_service/llm)

## Python 知识点

### 1. 工厂模式

工厂模式的核心思想是：调用方不直接创建具体类，而是把配置交给统一入口。

```python
model = create_chat_model(config)
```

这样业务代码不需要知道底层到底是 `ChatOpenAI`、`ChatGoogleGenerativeAI`，还是测试用的 `FakeChatModel`。

### 2. `dataclass(frozen=True)`

`ProviderSpec` 使用 `@dataclass(frozen=True)` 定义 provider 描述对象。

优点：

- 自动生成初始化方法。
- 自动生成可调试的字符串表示。
- `frozen=True` 防止运行期意外修改 provider 映射。

### 3. 延迟导入

真实模型依赖只在创建具体 provider 时导入：

```python
module = importlib.import_module(spec.package)
```

这样可以避免：

- 没装某个 provider 包时整个服务都启动失败
- 所有 provider 依赖在启动时一次性加载

## LangChain 知识点

### 1. ChatModel

LangChain 的聊天模型通常提供类似 `invoke(...)` 的接口。后续客服 Agent 会把用户消息、知识库片段、模板上下文组装成 prompt，再调用 ChatModel 获取回答。

### 2. OpenAI-compatible

DeepSeek、GLM、MiniMax 等模型可以通过 OpenAI 兼容协议接入，所以工厂里可以复用同一类模型包装器，只需区分：

- `model`
- `api_key`
- `base_url`

### 3. Gemini

Gemini 使用独立的 LangChain 集成包，API key 参数名通常不同，需要在工厂里单独处理。

## fake LLM 的作用

`FakeChatModel` 是本项目测试和教学用的模型。

它的特点是：

- 不访问网络。
- 不需要真实 API key。
- 每次返回固定中文测试回复。
- 便于观察业务流程是否真的调用了模型。

## 调试命令

```powershell
python -c "from src.customer_service.llm.factory import get_provider_spec; print(get_provider_spec('deepseek'))"
python -c "from src.customer_service.core.config import LLMConfig; from src.customer_service.llm.factory import create_chat_model; m=create_chat_model(LLMConfig(provider='fake', model='fake-chat-model')); print(m.invoke('你好'))"
python -m pytest -q tests/test_llm_factory.py
```

## 常见错误

### 1. `unsupported llm provider`

原因：`provider` 拼写错误，或者还没有在 provider 映射表中注册。

### 2. `missing dependency for provider`

原因：没有安装对应的 LangChain 集成包。

例如 OpenAI-compatible provider 可能需要：

```powershell
python -m pip install langchain-openai
```

Gemini 可能需要：

```powershell
python -m pip install langchain-google-genai
```

### 3. `missing llm api key env`

原因：真实模型需要 API key，但环境变量不存在。

## 排查思路

遇到模型创建失败，先按这个顺序排查：

1. provider 名称是否拼写正确。
2. 对应依赖包是否安装。
3. API key 环境变量是否存在。
4. `base_url` 和模型名是否写对。

## 验收结果

本阶段完成了 LLM 创建入口统一化，为后续 Agent 编排、规则优先、模板兜底和多模型切换建立了基础。
