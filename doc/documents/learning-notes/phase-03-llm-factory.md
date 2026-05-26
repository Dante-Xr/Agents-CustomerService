# 阶段 3 学习记录：多模型工厂

版本：v0.1.0  
开发日期：2026-05-26  
关联任务：阶段 3 - 多模型工厂

## 本阶段目标

本阶段实现统一的 LLM 模型创建入口，让客服业务代码不直接依赖某一个模型供应商。

完成内容：

- 新增 `src/customer_service/llm/base.py`。
- 新增 `src/customer_service/llm/factory.py`。
- 新增 `tests/test_llm_factory.py`。
- 同步新增 `learning-code/customer_service/llm/` 学习镜像。
- 支持 `fake`、`openai`、`gemini`、`deepseek`、`glm`、`minimax` provider 映射。
- `fake` 模型不访问网络、不需要真实 API key，专门用于测试。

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
- 自动生成调试友好的字符串表示。
- `frozen=True` 防止运行期意外修改 provider 映射。

### 3. 延迟导入

真实模型依赖只在创建真实 provider 时导入：

```python
module = importlib.import_module(spec.package)
```

这样做的好处：

- 没有安装 LangChain 依赖时，`fake` 测试仍可运行。
- 不同供应商的依赖不会在服务启动时全部加载。
- 依赖缺失时可以抛出更清晰的 `LLMProviderError`。

## LangChain 知识点

### 1. ChatModel

LangChain 的聊天模型通常提供类似 `invoke(...)` 的接口。后续客服 Agent 会把用户消息、知识库片段、模板上下文组装成 prompt，再调用 ChatModel 获取回答。

### 2. OpenAI-compatible

DeepSeek、GLM、MiniMax 都可以通过 OpenAI 兼容协议接入，因此可以复用 `langchain_openai.ChatOpenAI`，只需要替换：

- `model`
- `api_key`
- `base_url`

这也是为什么 provider 映射中它们的 `class_name` 都是 `ChatOpenAI`。

### 3. Gemini

Gemini 使用独立 LangChain 集成包 `langchain_google_genai`，类名是 `ChatGoogleGenerativeAI`。它的 API key 参数名通常是 `google_api_key`，所以工厂里单独处理了 Gemini 参数。

## fake LLM 的作用

`FakeChatModel` 是本项目测试和教学用的模型。

它的特点：

- 不访问网络。
- 不需要真实 API key。
- 每次返回固定中文测试回复。
- 会记录调用输入，方便排查业务流程是否真的调用了模型。

测试示例：

```python
model = create_chat_model(LLMConfig(provider="fake", model="fake-chat-model"))
assert model.invoke("你好") == "这是 fake-chat-model 的测试回复。"
```

## 配置方式

`config.yaml.example` 中的 LLM 配置：

```yaml
llm:
  provider: fake
  model: fake-chat-model
  base_url: null
  api_key_env: CUSTOMER_SERVICE_LLM_API_KEY
  timeout_seconds: 20
  max_retries: 2
```

真实模型的 API key 不写入 YAML，而是通过 `api_key_env` 指定环境变量名。

## 调试命令

### 查看 provider 映射

```bash
python -c "from src.customer_service.llm.factory import get_provider_spec; print(get_provider_spec('deepseek'))"
```

### 创建 fake 模型

```bash
python -c "from src.customer_service.core.config import LLMConfig; from src.customer_service.llm.factory import create_chat_model; m=create_chat_model(LLMConfig(provider='fake', model='fake-chat-model')); print(m.invoke('你好'))"
```

### 测试缺失真实模型 API key

```bash
python -c "from src.customer_service.core.config import LLMConfig; from src.customer_service.llm.factory import create_chat_model; create_chat_model(LLMConfig(provider='openai', model='gpt-4o-mini'), environ={})"
```

预期会抛出：

```text
LLMProviderError: missing llm api key env: CUSTOMER_SERVICE_LLM_API_KEY
```

## 常见错误与排查

### 1. `unsupported llm provider`

原因：`provider` 拼写错误，或尚未在 `_PROVIDER_SPECS` 中注册。

排查：

```bash
python -c "from src.customer_service.llm.factory import get_provider_spec; print(get_provider_spec('deepseek'))"
```

### 2. `missing dependency for provider`

原因：未安装对应 LangChain 集成包。

例如 OpenAI-compatible provider 需要：

```bash
python -m pip install langchain-openai
```

Gemini 需要：

```bash
python -m pip install langchain-google-genai
```

### 3. `missing llm api key env`

原因：真实模型需要 API key，但环境变量不存在。

解决：

```bash
set CUSTOMER_SERVICE_LLM_API_KEY=your-key
```

PowerShell：

```powershell
$env:CUSTOMER_SERVICE_LLM_API_KEY="your-key"
```

## 日志样例

后续接入日志后，模型创建成功可以输出：

```text
INFO llm provider=deepseek model=deepseek-chat openai_compatible=true
```

模型配置失败可以输出：

```text
ERROR llm failed reason="missing llm api key env: CUSTOMER_SERVICE_LLM_API_KEY"
```