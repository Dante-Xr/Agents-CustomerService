# CustomerService v0.1.0 任务计划


## 关联文档
- [开发计划](../../plans/CustomerService-v0.1.0-plan.md)
- [规格说明](./v0.1.0-spec.md)
- [学习记录索引](../../documents/learning-notes/README.md)
## 阶段 1：项目脚手架

目标：创建独立 Python 服务基础结构。

文件范围：

- `pyproject.toml`
- `.env.example`
- `config.yaml.example`
- `src/customer_service/main.py`
- `src/customer_service/__init__.py`
- `tests/`

验收点：

- [x] `python -m uvicorn src.customer_service.main:app --port 8001` 能启动。
- [x] `GET /health` 返回服务状态。
- [x] `pytest` 能发现测试目录。

## 阶段 2：配置系统

目标：实现 `.env` 和 `config.yaml` 配置读取。

文件范围：

- `src/customer_service/core/config.py`
- `src/customer_service/core/errors.py`
- `tests/test_config.py`

验收点：

- [x] 缺少必要服务 token 时启动失败。
- [x] 能读取 LLM provider、model、base_url、timeout、retry。
- [x] 能读取 knowledge、template、security 配置。

## 阶段 3：多模型工厂

目标：通过统一工厂创建 LangChain chat model。

文件范围：

- `src/customer_service/llm/factory.py`
- `src/customer_service/llm/base.py`
- `tests/test_llm_factory.py`

验收点：

- [x] OpenAI provider 映射正确。
- [x] Gemini provider 映射正确。
- [x] DeepSeek、GLM、MiniMax 使用 OpenAI-compatible base_url。
- [x] 测试使用 fake LLM，不依赖真实 API key。

## 阶段 4：安全与脱敏

目标：实现敏感字段遮罩、字段 allowlist、服务间认证。

文件范围：

- `src/customer_service/security/auth.py`
- `src/customer_service/security/redaction.py`
- `src/customer_service/security/field_policy.py`
- `tests/test_security.py`

验收点：

- [x] 缺少 bearer token 请求被拒绝。
- [x] HMAC 签名错误请求被拒绝。
- [x] 邮箱、手机号、地址、支付流水、API key 可被遮罩。
- [x] 模板使用 denylist 字段时发布失败。

## 阶段 5：本地知识库

目标：实现服务自身知识库管理和检索。

文件范围：

- `src/customer_service/knowledge/models.py`
- `src/customer_service/knowledge/repository.py`
- `src/customer_service/knowledge/service.py`
- `src/customer_service/api/admin_knowledge.py`
- `tests/test_local_knowledge.py`

验收点：

- [x] 可创建、编辑、发布、归档知识条目。
- [x] 未发布知识不会被聊天检索。
- [x] tenant 隔离生效。
- [x] 关键词检索可返回相关条目。

## 阶段 6：宿主站知识库 Adapter

目标：通过 HTTP 读取宿主站已发布知识库。

文件范围：

- `src/customer_service/adapters/knowledge_host.py`
- `src/customer_service/adapters/solosales.py`
- `tests/test_host_knowledge_adapter.py`

验收点：

- [x] 能按契约调用 `/api/ai/knowledge/search`。
- [x] token 错误时返回安全错误。
- [x] 宿主站超时时降级到本地知识库。
- [x] host 知识优先级高于 local 知识。

## 阶段 7：回复模板系统

目标：实现模板存储、发布、渲染和字段校验。

文件范围：

- `src/customer_service/templates/models.py`
- `src/customer_service/templates/renderer.py`
- `src/customer_service/templates/service.py`
- `src/customer_service/api/admin_templates.py`
- `tests/test_templates.py`

验收点：

- [x] `exact_reply` 字段齐全时直接返回。
- [x] 必需字段缺失时返回追问模板。
- [x] denylist 字段导致模板发布失败。
- [x] locale 和 tenant 匹配正确。

## 阶段 8：低 token 规则引擎

目标：对高频客服问题直接规则回复，减少 LLM 调用。

文件范围：

- `src/customer_service/rules/intents.py`
- `src/customer_service/rules/replies.py`
- `src/customer_service/rules/router.py`
- `tests/test_rule_replies.py`

验收点：

- [x] 问候、感谢、结束语不调用 LLM。
- [x] 缺少订单号、未登录查订单不调用 LLM。
- [x] 商品、订单、物流字段齐全时不调用 LLM。
- [x] 模糊问题才进入 LLM 流程。

## 阶段 9：Chat API

目标：实现主聊天接口，串联规则、模板、知识库、LLM。

文件范围：

- `src/customer_service/schemas/chat.py`
- `src/customer_service/service/customer_agent.py`
- `src/customer_service/api/chat.py`
- `src/customer_service/main.py`
- `tests/test_chat_api.py`

验收点：

- [x] `POST /v1/chat` 返回标准结构。
- [x] 响应包含 `answer_mode` 和 `llm_used`。
- [x] 上下文为空时不编造订单或退款结果。
- [x] LLM 超时时返回 fallback。

## 阶段 10：SoloSales 接入

目标：定义并实现 SoloSales 安全代理接入方案。

SoloSales 文件范围：

- `src/app/api/chat/route.ts`
- `src/server/services/chat-context-service.ts`
- `src/server/services/ai-customer-client.ts`
- `src/server/services/chat-redaction-service.ts`
- `src/server/config/ai-customer.ts`
- `src/app/api/ai/knowledge/search/route.ts`

验收点：

- [x] `/api/chat` 不信任客户端 `userId` 或 `userEmail`。
- [x] 已登录用户只能查询自己的订单。
- [x] 未登录用户只能查询公开商品和知识库。
- [x] 响应格式保持 `{ success, data }`。
- [x] Python 服务不可用时 fallback 生效。

## 阶段 11：Docker 打包

目标：提供可部署镜像和本地启动说明。

文件范围：

- `Dockerfile`
- `docker-compose.example.yml`
- [README.md](../../README.md)
- `.dockerignore`

验收点：

- [ ] Docker build 成功。
- [ ] Docker run 后 `/health` 正常。
- [x] `.env.example` 足以说明必要配置。
- [x] 本地和容器启动方式均有文档。

说明：Docker CLI 已安装（Docker.DockerCLI 29.5.2），但 Docker daemon 未运行；Docker Desktop 自动安装在当前会话中超时，docker build 失败于 npipe:////./pipe/docker_engine 不存在。项目 Docker 配置已完成静态测试，真实 build/run 需先安装并启动 Docker Desktop。


## 阶段 12：测试验收

目标：完成首版质量门禁。

验收命令：

```bash
python -m pytest -q
python -m ruff check src tests
python -m uvicorn src.customer_service.main:app --port 8001
```

Docker 冒烟测试：

```bash
docker build -t customer-service-agent:v0.1.0 .
docker run --rm -p 8001:8001 --env-file .env customer-service-agent:v0.1.0
```

验收点：

- [x] 单元测试通过。
- [x] API 测试通过。
- [x] 安全测试通过。
- [x] 模板和低 token 测试通过。
- [x] SoloSales adapter 契约测试通过。
- [x] 文档与实际配置一致。
## 阶段通用教学交付要求

以下要求适用于阶段 1 到阶段 12 的每一次开发：

- [x] 更新 `src/` 中的运行版代码。
- [x] 同步更新 `learning-code/` 中同路径学习镜像代码。
- [x] 运行版代码文件顶部写中文文件头，记录开发日期、版本号、关联任务和功能变化。
- [x] 学习镜像代码中为每个模块、类、函数补充详细中文解释注释。
- [x] 在 [learning-notes/README.md](../../documents/learning-notes/README.md) 中新增或更新本阶段学习记录。
- [x] 学习记录包含 Python 知识点、FastAPI/LangChain 知识点、调试命令、常见错误、日志样例和排查思路。
- [x] 测试命令只针对 `src/` 和 `tests/`，不得把 `learning-code/` 作为生产依赖。

## 阶段 13：项目结构说明与学习索引

目标：为整个项目补充结构解释和学习入口，方便后续按模块学习 Python、FastAPI 和 LangChain。

文件范围：

- [CustomerService-v0.1.0-code-comment-standard.md](../../documents/CustomerService-v0.1.0-code-comment-standard.md)
- [learning-notes/README.md](../../documents/learning-notes/README.md)
- [CustomerService-v0.1.0-release-acceptance.md](../../documents/CustomerService-v0.1.0-release-acceptance.md)
- [phase-*.md](../../documents/learning-notes/)

验收点：

- [x] 代码注释规范文档说明运行版和学习镜像的区别。
- [x] 学习笔记 README 解释学习记录如何命名、如何更新、如何排查问题。
- [x] 项目结构说明覆盖 `src`、`learning-code`、`tests`、`doc` 的职责。
- [x] 文档明确 `learning-code` 不参与 Docker、pytest 和生产运行。

