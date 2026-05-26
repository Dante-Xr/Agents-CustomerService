# CustomerService v0.1.0 代码注释规范

## 1. 规范目标

本项目同时服务两个目标：

1. 构建可运行、可测试、可部署的智能客服服务。
2. 作为学习 Python、FastAPI、LangChain 的示范项目。

因此项目采用两份代码：

- `src/`：运行版源码。
- `learning-code/`：学习镜像代码。

两者逻辑必须一致，但注释密度不同。

## 2. 运行版源码规范

运行版源码位于 `src/customer_service/`，是唯一用于生产运行、测试和 Docker 打包的代码。

### 文件头要求

每个运行版代码文件必须以中文文件头开头：

```python
"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：任务 3 - LLM 模型工厂
功能变化：
1. 新增统一模型创建入口。
2. 支持 OpenAI、Gemini、DeepSeek、GLM、MiniMax 的 provider 配置。
3. 为测试预留 fake LLM。
"""
```

### 注释要求

- 必须写必要的中文 docstring。
- 复杂逻辑需要中文注释说明设计原因。
- 简单赋值、简单返回不需要机械解释。
- 不写大段学习分析，避免影响运行版代码可读性。

## 3. 学习镜像代码规范

学习镜像位于 `learning-code/customer_service/`，与 `src/customer_service/` 保持同路径、同函数、同行为。

学习镜像不参与：

- pytest。
- Docker 构建。
- 服务启动。
- 生产部署。

### 函数注释要求

每个函数必须有详细中文 docstring：

```python
def create_chat_model(config: LLMConfig) -> BaseChatModel:
    """
    根据配置创建 LangChain 聊天模型实例。

    学习说明：
    这个函数体现了“工厂模式”：业务代码不直接关心具体模型供应商，
    只把配置交给统一入口，由这里决定创建哪一种 ChatModel。

    参数：
        config: LLM 配置，包含 provider、model、api_key、base_url 等。

    返回：
        LangChain ChatModel 实例。

    可能异常：
        UnsupportedProviderError: provider 不在支持列表中。
        ConfigurationError: 必需配置缺失。

    调试建议：
        如果模型初始化失败，优先检查 provider、base_url、API key 和模型名。
    """
```

## 4. 学习文档规范

学习文档位于 `doc/documents/learning-notes/`。

每个开发阶段至少记录：

- 本阶段实现了什么。
- 本阶段涉及哪些 Python 知识点。
- 本阶段涉及哪些 FastAPI 或 LangChain 知识点。
- 使用了哪些调试命令。
- 出现过哪些错误或可能出现哪些错误。
- 如何通过日志和测试定位问题。
- 下一阶段学习重点。

## 5. 同步要求

每次开发完成前必须检查：

- `src/` 是否更新。
- `learning-code/` 是否同步。
- 运行版文件头是否更新日期、版本号和功能变化。
- 学习镜像是否补充详细中文注释。
- 学习文档是否记录本阶段调试和知识点。
- 测试是否只引用 `src/`。
