# 阶段 1 学习记录：项目脚手架

版本：v0.1.0  
开发日期：2026-05-26  
关联任务：阶段 1 - 项目脚手架

## 本阶段目标

本阶段先搭建一个可以独立启动的 Python Web 服务骨架，为后续 LangChain 智能客服 Agent、知识库、模板回复和 SoloSales 接入做准备。

当前阶段完成内容：

- 创建 `pyproject.toml`，声明运行依赖和开发依赖。
- 创建 `.env.example` 和 `config.yaml.example`，为后续配置系统预留结构。
- 创建 `src/customer_service/main.py`，提供 FastAPI 应用和 `/health` 健康检查。
- 创建 `app/main.py`，兼容 `uvicorn app.main:app --port 8001` 启动方式。
- 创建 `tests/test_health.py`，验证测试目录可被 pytest 发现。
- 创建 `learning-code/customer_service/`，作为学习镜像代码。

## 项目结构说明

```text
CustomerService
├── app/
│   └── main.py                  # uvicorn app.main:app 的兼容入口
├── src/
│   └── customer_service/
│       ├── __init__.py          # 运行版源码包初始化
│       └── main.py              # FastAPI 应用主入口
├── learning-code/
│   └── customer_service/
│       ├── __init__.py          # 学习镜像包初始化
│       └── main.py              # 学习镜像 FastAPI 入口
├── tests/
│   └── test_health.py           # 健康检查测试
├── pyproject.toml               # Python 项目和依赖声明
├── .env.example                 # 环境变量示例
└── config.yaml.example          # YAML 配置示例
```

## Python 知识点

### 1. `__init__.py` 的作用

`__init__.py` 表示当前目录可以作为 Python 包被导入。例如：

```python
from src.customer_service import SERVICE_VERSION
```

这行代码能够运行，是因为 `src/` 和 `src/customer_service/` 都有 `__init__.py`。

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
uvicorn app.main:app --port 8001
```

所以项目根目录下需要存在 `app/main.py`。但为了符合“双代码规范”，真正的业务代码放在 `src/customer_service/main.py`，`app/main.py` 只负责导入并暴露 `app`。

## LangChain 知识点

阶段 1 尚未接入 LangChain，只在 `pyproject.toml` 中预留依赖：

- `langchain`
- `langchain-core`
- `langchain-openai`

后续阶段 3 会通过模型工厂统一创建 LangChain ChatModel。当前先把 Web 服务入口搭好，避免一开始就把 API、模型、知识库混在一起。

## 调试命令

### 启动服务

```bash
uvicorn app.main:app --port 8001
```

### 访问健康检查

```bash
curl http://127.0.0.1:8001/health
```

### 运行测试

```bash
pytest
```

### 静态检查

```bash
ruff check src tests
```

### Python 编译检查

```bash
python -m compileall app src tests
```

## 当前环境记录

本阶段开发时，当前 Python 环境没有安装 `pytest`：

```text
No module named pytest
```

这说明测试文件已经创建，但需要先安装开发依赖后才能运行完整测试：

```bash
python -m pip install -e .[dev]
python -m pytest
```

如果网络环境受限，可以先用 `python -m compileall app src tests` 做基础语法检查。

## 常见错误与排查

### 1. `ModuleNotFoundError: No module named 'app'`

可能原因：没有在项目根目录启动命令。

排查方式：

```bash
cd D:\coding\codex-project\Agents\CustomerService
uvicorn app.main:app --port 8001
```

### 2. `ModuleNotFoundError: No module named 'fastapi'`

可能原因：依赖未安装。

解决方式：

```bash
python -m pip install -e .[dev]
```

### 3. 端口被占用

如果 `8001` 被占用，可以临时换端口：

```bash
uvicorn app.main:app --port 8002
```

## 日志样例

健康检查成功时，服务端通常会出现类似日志：

```text
INFO:     127.0.0.1:xxxxx - "GET /health HTTP/1.1" 200 OK
```

这个日志说明请求已经进入 FastAPI，且 `/health` 正常返回。
