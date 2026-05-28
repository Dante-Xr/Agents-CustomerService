# CustomerService 学习记录索引

## 阅读方式

建议按阶段顺序阅读学习记录。每个阶段对应一次功能建设或质量验收，重点记录“做了什么、为什么这样做、如何调试”。

## 阶段索引

1. `phase-01-project-scaffold.md`：项目脚手架、Python 包结构、FastAPI 最小服务。
2. `phase-02-config-system.md`：配置系统、环境变量、YAML 配置读取。
3. `phase-03-llm-factory.md`：LangChain 多模型工厂、Fake LLM、provider 抽象。
4. `phase-04-security-redaction.md`：认证、HMAC、敏感信息脱敏、字段策略。
5. `phase-05-local-knowledge.md`：服务自身知识库、tenant 隔离、关键词检索。
6. `phase-06-host-knowledge-adapter.md`：宿主站知识库 Adapter、HTTP 契约、降级策略。
7. `phase-07-reply-templates.md`：回复模板、字段校验、模板渲染。
8. `phase-08-low-token-rules.md`：低 token 规则引擎、高频客服问题直答。
9. `phase-09-chat-api.md`：Chat API、Agent 编排、fallback。
10. `phase-10-solosales-integration.md`：SoloSales 接入、安全代理、宿主站上下文。
11. `phase-11-docker-packaging.md`：Dockerfile、Compose、容器启动说明。
12. `phase-12-test-acceptance.md`：pytest、ruff、健康检查、Docker 环境检查。

## 每篇学习记录应包含什么

每篇学习记录建议包含：本阶段目标、本次完成内容、涉及文件、Python 知识点、FastAPI 或 LangChain 知识点、调试命令、常见错误、排查思路和验收结果。

## 常用调试命令

```bash
python -m ruff check src tests
python -m pytest -q
python -m pytest -q tests/test_chat_api.py
python -m uvicorn src.customer_service.main:app --port 8001
```

健康检查：`curl http://127.0.0.1:8001/health`。

Docker 环境检查：

```bash
docker --version
docker compose version
```

## 学习代码与运行代码的关系

运行版代码位于 `src/customer_service/`，学习镜像代码位于 `learning-code/customer_service/`。二者应保持同路径、同函数、同行为，但只有 `src/` 参与测试、Docker 和生产部署。

## 后续维护规则

后续每新增一个开发阶段，都需要同步完成：更新 `src/` 运行版源码；如有行为变化，同步更新 `learning-code/` 学习镜像；新增或更新本目录下对应阶段学习记录；运行 `python -m pytest -q` 和 `python -m ruff check src tests`。
