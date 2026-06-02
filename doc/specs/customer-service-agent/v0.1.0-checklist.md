# CustomerService v0.1.0 检查清单

## 项目初始化
- [ ] 开发根目录固定为 `D:\coding\codex-project\Agents\CustomerService`。
- [ ] 文档根目录固定为 `doc`。
- [ ] 文档分类采用 `documents`、`plans`、`specs` 三类。
- [ ] 当前规格包目录为 `doc/specs/customer-service-agent`。
- [ ] 初始版本号为 `v0.1.0`。
- [ ] 规格包包含 `v0.1.0-checklist.md`、`v0.1.0-spec.md`、`v0.1.0-tasks.md`。
- [ ] 本阶段只整理规格和开发文档，不创建业务代码实现文件。

## 可插拔服务化
- [ ] 智能客服实现为独立 Python 服务，可单独启动、测试和 Docker 打包。
- [ ] 宿主站通过 HTTP API 接入，不需要复制客服服务源码。
- [ ] 宿主站只需配置服务地址、服务间密钥、知识库接口、字段映射和模型参数即可接入。
- [ ] 服务不直接访问宿主站数据库。
- [ ] 服务支持 `mock` adapter，无宿主站时也能运行演示。
- [ ] SoloSales 是首个官方宿主站适配目标。

## 多模型配置
- [ ] 支持 OpenAI。
- [ ] 支持 Gemini。
- [ ] 支持 DeepSeek。
- [ ] 支持 GLM。
- [ ] 支持 MiniMax。
- [ ] OpenAI 和 Gemini 使用 LangChain 官方 provider。
- [ ] DeepSeek、GLM、MiniMax 使用 OpenAI-compatible adapter。
- [ ] 切换模型只修改 `.env` 或 `config.yaml`，不修改业务代码。
- [ ] 模型超时、重试、max tokens、temperature 可配置。

## 数据安全
- [ ] 客服服务不保存宿主站完整用户隐私数据。
- [ ] 订单查询由宿主站完成身份和权限校验。
- [ ] 客服服务只接收脱敏后的最小必要上下文。
- [ ] 禁止发送完整邮箱、手机号、地址、支付流水、API key、token、内部备注给 LLM。
- [ ] 日志写入前执行敏感信息遮罩。
- [ ] 模板发布前执行字段 allowlist 校验。
- [ ] 模板运行时再次校验字段，避免绕过发布校验。
- [ ] 多租户场景下，知识库、模板、缓存和会话上下文必须按 tenant 隔离。

## SoloSales 兼容
- [ ] SoloSales 保留 `/api/chat` 作为前端兼容入口。
- [ ] SoloSales `/api/chat` 保持 `{ success, data }` 响应格式。
- [ ] SoloSales 使用 Better Auth 服务端 session 识别用户，不信任客户端传入的 `userId` 或 `userEmail`。
- [ ] SoloSales 负责订单、商品、知识库上下文查询和脱敏。
- [ ] Python 服务不可用时，SoloSales 可走本地 fallback 并提示转人工。
- [ ] CORS 从 `*` 调整为 `CHAT_ALLOWED_ORIGINS` 白名单。

## 服务自身知识库
- [ ] 支持知识分类管理。
- [ ] 支持知识条目创建、编辑、发布、归档。
- [ ] 支持版本历史记录。
- [ ] 只有已发布知识能被聊天检索。
- [ ] 知识条目带 tenant、locale、source 字段。
- [ ] 首版默认支持关键词检索。
- [ ] 预留向量索引和 reindex 能力。

## 宿主站知识库读取
- [ ] 支持通过 `HostKnowledgeAdapter` 读取宿主站知识库。
- [ ] 宿主站知识库接口必须是只读接口。
- [ ] 宿主站只返回已发布知识内容。
- [ ] 不读取草稿、历史版本、创建人、内部备注、管理员信息。
- [ ] 支持 live、cached、sync 三种读取模式。
- [ ] 默认使用 `live + short cache`。
- [ ] 宿主站知识库优先级高于服务自身知识库。

## 模板化回复
- [ ] 支持 `exact_reply` 模板，不调用 LLM。
- [ ] 支持 `guided_reply` 模板，可选调用 LLM 做短润色。
- [ ] 支持 `fallback_reply` 模板。
- [ ] 支持 mustache 风格字段，例如 `{{order.status_label}}`。
- [ ] 必需字段缺失时返回追问模板。
- [ ] 模板按 tenant、intent、locale、mode 匹配。
- [ ] 聊天响应返回 `answer_mode` 和 `llm_used`。

## 低 token 通用回复
- [ ] 问候、感谢、结束语不调用 LLM。
- [ ] 缺少订单号、未登录查订单、缺少商品名不调用 LLM。
- [ ] 商品库存、订单状态、物流状态字段齐全时使用模板直出。
- [ ] 常见政策命中单条高置信度知识时不调用 LLM。
- [ ] 只有模糊问题、多知识综合、连续追问或多语言自然表达时调用 LLM。
- [ ] LLM 上下文最多传最近 4 轮对话。
- [ ] 每条知识片段默认最多 500 字符。

## Docker 与测试验收
- [ ] 提供 `Dockerfile`。
- [ ] 提供 `.env.example`。
- [ ] 提供 `config.yaml.example`。
- [ ] `pytest` 全部通过。
- [ ] `ruff check .` 全部通过。
- [ ] `uvicorn app.main:app --port 8001` 可启动服务。
- [ ] Docker build/run 冒烟测试通过。
- [ ] Fake LLM 测试不依赖真实 API key。
