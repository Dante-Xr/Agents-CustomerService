# 阶段 1 学习记录：项目脚手架

- 版本：v0.1.0
- 开发日期：2026-05-26
- 关联任务：阶段 1 - 项目脚手架

## 本阶段目标

先搭建一个可以独立启动的 Python Web 服务骨架，为后续 LangChain 智能客服 Agent、知识库、模板回复和 SoloSales 接入做准备。

这一阶段的重点不是客服业务本身，而是先把项目最小运行形态搭起来，保证后续功能可以在一个稳定的入口上持续往前加。

## 本次完成内容

- 创建 `pyproject.toml`，声明运行依赖和开发依赖。
- 创建 `.env.example` 和 `config.yaml.example`，为后续配置系统预留结构。
- 创建 `src/customer_service/main.py`，提供 FastAPI 应用和 `/health` 健康检查。
- 创建 `app/main.py`，兼容早期 `uvicorn app.main:app --port 8001` 启动方式；后续正式入口已统一为 `src.customer_service.main:app`。
- 创建 `tests/test_health.py`，验证测试目录可被 pytest 发现。
- 创建 `learning-code/customer_service/`，作为学习镜像代码。

## 涉及文件

- [pyproject.toml](D:/coding/codex-project/Agents/CustomerService/pyproject.toml)
- [.env.example](D:/coding/codex-project/Agents/CustomerService/.env.example)
- [config.yaml.example](D:/coding/codex-project/Agents/CustomerService/config.yaml.example)
- [src/customer_service/main.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/main.py)
- [app/main.py](D:/coding/codex-project/Agents/CustomerService/app/main.py)
- [tests/test_health.py](D:/coding/codex-project/Agents/CustomerService/tests/test_health.py)
- [learning-code/customer_service/](D:/coding/codex-project/Agents/CustomerService/learning-code/customer_service)

## Python 知识点

### 1. `__init__.py` 的作用

`__init__.py` 表示当前目录可以作为 Python 包被导入。例如：

```python
from src.customer_service import SERVICE_VERSION
```

只要 `src/` 和 `src/customer_service/` 中存在 `__init__.py`，这些目录就可以按包的方式使用。

### 2. 模块级常量

`SERVICE_VERSION = "v0.1.0"` 是模块级常量。这样做的好处是：

- 版本号集中维护。
- 健康检查、日志、OpenAPI 文档可以复用同一个值。
- 后续升级版本时减少遗漏。

### 3. 类型标注

```python
def health_check() -> dict[str, str]:
```

`-> dict[str, str]` 表示这个函数返回一个键和值都是字符串的字典。类型标注不会直接改变运行结果，但能帮助编辑器、静态检查工具和开发者理解代码。

## FastAPI 知识点

### 1. 创建应用实例

```python
app = FastAPI(
    title="CustomerService Agent",
    version=SERVICE_VERSION,
    description="可插拔的电商独立站智能客服服务。",
)
```

`app` 是 ASGI 应用对象。`uvicorn` 启动服务时需要找到这个对象。

### 2. 注册路由

```python
@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}
```

`@app.get("/health")` 是装饰器，用来把一个普通 Python 函数绑定到 HTTP GET `/health` 请求。

### 3. 为什么保留 `app/main.py`

任务验收要求使用：

```bash
uvicorn src.customer_service.main:app --port 8001
```

所以项目根目录下需要存在 `app/main.py`。但为了符合“双代码规范”，真正的业务代码放在 `src/customer_service/main.py`，`app/main.py` 只负责导入并暴露 `app`。

## LangChain 知识点

阶段 1 尚未接入 LangChain，只在 `pyproject.toml` 中预留依赖：

- `langchain`
- `langchain-core`
- `langchain-openai`

后续阶段 3 会通过模型工厂统一创建 LangChain ChatModel。当前先把 Web 服务入口搭好，避免一开始就把 API、模型、知识库混在一起。

## 调试命令

```powershell
python -m uvicorn src.customer_service.main:app --port 8001
curl http://127.0.0.1:8001/health
python -m pytest
python -m ruff check src tests
python -m compileall app src tests
```

## 常见错误

### 1. `ModuleNotFoundError: No module named 'app'`

可能原因：没有在项目根目录启动命令。

排查方式：

```powershell
cd D:\coding\codex-project\Agents\CustomerService
python -m uvicorn src.customer_service.main:app --port 8001
```

### 2. `ModuleNotFoundError: No module named 'fastapi'`

可能原因：依赖未安装。

解决方式：

```powershell
python -m pip install -e .[dev]
```

### 3. 端口被占用

如果 `8001` 被占用，可以临时换端口：

```powershell
python -m uvicorn src.customer_service.main:app --port 8002
```

## 排查思路

如果服务启动失败，优先按以下顺序看：

1. 先确认工作目录是不是项目根目录。
2. 再确认 `fastapi`、`uvicorn` 等依赖是否安装。
3. 最后确认端口是否被占用。

## 验收结果

本阶段完成了项目的最小可启动骨架，并为后续配置系统、Agent 编排和测试体系打下基础。
