# 阶段 12 学习记录：测试验收与质量门禁

- 版本：v0.1.0
- 开发日期：2026-05-28
- 关联任务：阶段 12 - 测试验收

## 本阶段目标

不再新增业务功能，而是给首版项目建立最基本的质量门禁，确保代码可以重复验证。

这一阶段关注四件事：

- 代码规范
- 自动化测试
- 服务启动可用性
- Docker 环境检查

## 本次完成内容

- 运行 `ruff` 修复导入顺序、类型写法和超长行等问题。
- 运行 `pytest` 确认已有功能具备基础回归保护。
- 启动 FastAPI 服务并检查 `/health`。
- 检查 Docker CLI 和 Docker daemon 的实际可用性。

## 涉及文件

- [src/](D:/coding/codex-project/Agents/CustomerService/src)
- [tests/](D:/coding/codex-project/Agents/CustomerService/tests)
- [README.md](D:/coding/codex-project/Agents/CustomerService/README.md)

## Python 知识点

### 1. 为什么推荐 `python -m pytest`

```powershell
python -m pytest -q
```

比直接 `pytest -q` 更明确地绑定当前 Python 解释器环境，适合 Windows 本机开发。

### 2. 代码格式修复不应该改变业务逻辑

本阶段运行 `ruff` 的重点不是改写业务，而是规范导入顺序、清理格式问题、减少低级错误。

## 测试与验收知识点

### 1. 静态检查

```powershell
python -m ruff check src tests
```

作用是统一导入顺序、发现明显语法或风格问题。

### 2. 自动化测试

```powershell
python -m pytest -q
```

作用是验证已有行为没有被后续改动破坏。

### 3. 服务入口验收

```powershell
python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001
```

然后访问：

```text
http://127.0.0.1:8001/health
```

这能暴露 import 路径错误、入口 wiring 错误和配置依赖缺失。

### 4. Docker 环境检查

`docker --version` 只能说明 CLI 安装成功，不说明 daemon 正在运行。

## 调试命令

```powershell
python -m pytest -q
python -m ruff check src tests
python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001
docker --version
docker compose version
```

## 常见错误

### 1. `pytest` 通过，但服务启动失败

常见原因：

- `main.py` 导入链有问题。
- 启动时依赖未准备好。
- 路由挂载漏了。

### 2. `docker --version` 正常，但 `docker build` 失败

常见原因：

- Docker daemon 没启动。
- Docker Desktop 未安装。
- 没有连接到远程 Docker Engine。

### 3. 代码格式修复后测试失败

这通常说明本次提交不只是格式修复，可能顺手改了逻辑，或者原本测试本身就不稳定。

## 排查思路

先看错误发生在单元层还是集成层，再看是配置问题还是代码问题，最后判断是不是外部环境没满足。

## 验收结果

本阶段把项目从“能写”推进到了“能验收”，为后面的 Redis、worker、认证和高并发结构改造建立了质量门槛。
