# CustomerService v0.1.0 项目结构说明

## 总览

CustomerService 是一个独立的 Python 智能客服服务，使用 FastAPI 提供 HTTP API，使用 LangChain 统一接入多种 LLM provider，并通过 Adapter 接入宿主站知识库。

根目录结构：

```text
CustomerService/
├── src/
│   └── customer_service/
├── learning-code/
│   └── customer_service/
├── tests/
├── doc/
│   ├── documents/
│   ├── plans/
│   └── specs/
├── Dockerfile
├── docker-compose.example.yml
├── pyproject.toml
├── config.yaml.example
└── .env.example
```

## src：运行版源码

`src/customer_service/` 是项目唯一生产源码目录。主要模块包括：`main.py`、`core/`、`llm/`、`security/`、`knowledge/`、`adapters/`、`templates/`、`rules/`、`schemas/`、`service/` 和 `api/`。

运行命令：`python -m uvicorn src.customer_service.main:app --port 8001`。

## learning-code：学习镜像代码

`learning-code/customer_service/` 与 `src/customer_service/` 保持结构对应，用于解释模块责任、类和函数的输入输出、Python 类型注解、异常处理、依赖注入、LangChain provider 工厂和 Fake LLM 的测试价值。

注意：`learning-code/` 不参与运行、测试和 Docker 打包。

## tests：测试目录

测试目录验证运行版代码行为。常用命令：

```bash
python -m pytest -q
python -m ruff check src tests
```

测试覆盖配置系统、多模型工厂、安全认证和脱敏、本地知识库、宿主站知识库 Adapter、回复模板、低 token 规则、Chat API、SoloSales 接入契约和 Docker 配置静态检查。

## doc：文档目录

文档按三类组织：`documents` 放项目介绍、学习笔记、结构说明和注释规范；`plans` 放开发计划；`specs` 放功能规格包。

## 学习重点

Python 重点：包结构、`src` layout、`dataclass`、Pydantic、类型注解、pytest、Fake 对象、`python -m` 命令习惯和 Windows UTF-8 文件读写。

FastAPI 重点：路由层只做请求响应转换，业务逻辑放在 service 层，依赖项通过构造函数或 router factory 注入，方便测试。

LangChain 重点：不要在业务代码里写死某个模型供应商；测试中使用 Fake LLM，不依赖真实 API key；高频客服问题优先走规则和模板，只有模糊问题才交给 LLM。

## 调试顺序建议

1. `python -m ruff check src tests`：先确认语法风格和导入问题。
2. `python -m pytest -q`：确认业务行为是否回归。
3. `python -m uvicorn src.customer_service.main:app --port 8001`：确认服务能启动。
4. 请求 `/health`：确认服务入口正常。
5. 查看具体模块测试，例如 `python -m pytest -q tests/test_chat_api.py`。
6. 如果是宿主站接入问题，先确认 SoloSales 代理接口，再确认 Python 服务接口。

## 生产边界

生产部署只应依赖 `src/`、配置示例、`pyproject.toml`、`Dockerfile` 和 `docker-compose.example.yml`。`learning-code/`、`doc/`、`tests/` 不应作为生产运行依赖。
