# 跨境电商客服 Agent 交付差距

评估日期：2026-11-23。范围为 CustomerService 当前工作区，对照 Shopify Inbox、Gorgias、Intercom Fin for Ecommerce 和 Zendesk 的官方资料。产品文档说明公开能力，本报告据此提出工程判断和试点范围；未实测这些竞品或接入实际商家系统。

## 结论

当前项目已经有 FastAPI、规则路由、模板、知识检索接口、Redis 任务队列和认证基础，适合继续作为独立站客服后端演进。距离 Gorgias 或 Fin 一类可独立销售的客服产品还有明显差距。即使把商家范围收窄到一个独立站，现有仓库也尚未证明能完成「识别客户 → 核验并查询订单 → 回复真实状态 → 异常转人工 → 确认处理结果」。最值得优先交付的是这条链路。[现行规格](../specs/current.md) · [Intercom 商家接入流程](https://www.intercom.com/help/en/articles/14420740-set-up-fin-for-ecommerce-on-a-shopify-store) · [Gorgias AI Agent 能力](https://docs.gorgias.com/en-US/ai-agent-explained-497772)

## 能力对照

| 维度 | 可观察到的产品基线 | 本项目现状与影响 |
| --- | --- | --- |
| 订单与物流事实 | Shopify Inbox 提供订单追踪和身份确认。Gorgias 从 Shopify 同步订单事件，订单管理入口支持 OTP。Shopify 的履约模型允许一单多次履约和多条物流记录。[Shopify Inbox](https://help.shopify.com/en/manual/inbox/chat-settings-and-appearance/instant-answers) · [Gorgias Order Management](https://docs.gorgias.com/en-US/order-management-101-81861) · [Shopify Fulfillment](https://shopify.dev/docs/api/admin-graphql/latest/objects/fulfillment) | 规则从 `context` 读取登录状态、订单状态和物流单号。SoloSales 适配器只提供知识检索，仓库内未找到生产订单查询或订单归属核验。若由宿主负责，需明确由其服务端验证并生成可信输入，在联调中证明边界有效。[规则路由](../../src/customer_service/rules/router.py#L46) · [SoloSales 适配器](../../src/customer_service/adapters/solosales.py#L31) |
| 会话与人工接管 | Fin 支持将现有会话升级至人工收件箱，Intercom Helpdesk 可带会话摘要。Gorgias 可按场景和渠道配置交接。[Fin Agent API](https://developers.intercom.com/docs/guides/fin-agent-api) · [Gorgias 交接设置](https://docs.gorgias.com/en-US/customize-how-ai-agent-hands-over-to-your-team-6008591) | Chat 契约以单条消息和自由结构上下文为主，缺少持久会话、会话归属、工单回执和 AI/人工接管状态。`HumanApprovalRequest` 是预留模型，管理页用于配置和测试。现有入队按租户、文本、语言去重，客户与会话未纳入，存在同店不同客户的问题合并风险。[Chat 契约](../../src/customer_service/schemas/chat.py#L30) · [入队](../../src/customer_service/api/chat.py#L145) · [任务查询](../../src/customer_service/api/tasks.py#L47) · [预留审批契约](../../src/customer_service/service/graph_contracts.py#L61) |
| 商家知识与运行一致性 | Shopify Inbox 可使用商品目录、店铺政策和已发布内容。Gorgias 支持预览、发布、版本恢复和按意图复盘。[Shopify Inbox](https://help.shopify.com/en/manual/inbox) · [Gorgias 测试发布流程](https://docs.gorgias.com/en-US/how-ai-agent-improves-over-time-1993179) | 正式装配使用进程内知识库和模板，未接入已有的宿主知识适配器。同步编排会尝试模板和知识，Redis 路径规则未命中即入队，Worker 直接调用 LLM。现有模型调用传入顶层字典，与 LangChain 聊天模型公开输入契约不匹配，需统一输入输出适配并联调。[运行装配](../../src/customer_service/runtime.py#L13) · [同步编排](../../src/customer_service/service/customer_agent.py#L49) · [Worker](../../src/customer_service/concurrency/worker.py#L105) · [LangChain 输入契约](https://reference.langchain.com/python/langchain-core/language_models/chat_models/BaseChatModel) |
| 跨境本地化 | Gorgias 可跟随客户语言或固定回复语言。Shopify Markets 区分市场、币种、翻译、跨境运输与税费设置。[Gorgias 语言设置](https://docs.gorgias.com/en-US/set-the-language-ai-agent-replies-in-5414440) · [Shopify Markets](https://help.shopify.com/en/manual/international) | `locale` 已存在，核心规则回复仍固定为中文。试点要按目标市场验证语言、币种、政策与物流状态的一致性。没有权威数据时不承诺税费、送达日期或退款资格。[请求结构](../../src/customer_service/schemas/chat.py#L30) · [固定回复](../../src/customer_service/rules/replies.py#L15) |
| 数据保护与售后动作 | Shopify 订单数据和受保护客户字段有各自的访问要求。Gorgias 的 Order Management 可提交退款或取消申请，这条入口由人工执行。Fin 支持通过 Procedures 配置售后流程。[Shopify 数据权限](https://shopify.dev/docs/apps/launch/protected-customer-data) · [Gorgias Order Management](https://docs.gorgias.com/en-US/order-management-101-81861) · [Fin 售后流程](https://www.intercom.com/help/en/articles/14420740-set-up-fin-for-ecommerce-on-a-shopify-store) | 认证基础覆盖服务调用和租户，仓库内未看到经验证的客户级订单授权链路。Redis 任务保存消息与上下文，模型调用也接收上下文；追踪脱敏不会自动覆盖这些路径。试点需定义字段最小化与留存。涉及退款、取消、改址的自动写操作后续应独立验收权限、审批、幂等和审计。[任务存储](../../src/customer_service/concurrency/redis_store.py#L120) · [模型输入](../../src/customer_service/service/customer_agent.py#L207) · [追踪脱敏](../../src/customer_service/service/llm_tracing.py#L66) |
| 质量与运营 | Gorgias 和 Fin 区分自动解决与人工交接，支持按意图或渠道分析。Zendesk 也将自动处理与验证解决区分。[Gorgias 指标定义](https://docs.gorgias.com/en-US/how-metrics-are-calculated-ai-and-automation-5666070) · [Fin 报表](https://www.intercom.com/help/en/articles/7837533-fin-ai-agent-reporting) · [Zendesk 报表](https://support.zendesk.com/hc/en-us/articles/10677925692698-Announcing-changes-to-AI-agent-reporting) | 现有指标能观察队列和技术故障，仍需把订单事实正确性、人工接管、复开、延迟及每解决一单的成本与真实会话关联。Redis 多 Worker 的恢复和正式部署仍需验收。[运行指标](../../src/customer_service/concurrency/runtime_metrics.py) · [任务恢复](../../src/customer_service/concurrency/queue.py#L337) · [发布路线图](../releases/roadmap.md) |

## 第一个商家试点

1. 选一个商家和一个站内聊天渠道。能联调就优先用已有 SoloSales 宿主；目标首客是 Shopify 商家时，改选一个 Shopify 店铺。宿主负责登录、订单归属和权限；客服后端只读获取必要字段，返回最新可核验的物流状态。首版语言跟随试点商家的客群。
2. 保存稳定的会话与渠道消息标识。身份未核验、查不到订单、上游不可用、信息冲突或客户要求人工时，把同一个会话及必要摘要送到商家现有工单系统。以收到工单回执为准，人工接管后停止自动发消息。
3. 先用脱敏历史会话和测试店订单回放，再小范围开给客户。验收覆盖登录和访客边界、无权查单、拆包、未发货、物流超时、重复消息、Worker 重启和人工接管。逐条记录事实是否正确、是否误答、是否实际接管、后续是否复开。解决率、接管率、响应延迟和每解决一单成本以试点基线设门槛，回放中出现错发订单数据或重复自动操作应阻断放量。

推荐把这条商家流程排在 LiteLLM Proxy、多模型切换、混合检索和自建客服工作台之前。初期沿用规则优先，接通一个真实模型，统一同步和 Worker 的策略；渠道、工单界面和身份系统能由宿主或现有工具提供时，优先集成。多店安装与权限管理、自助配置、更多语言与渠道、受控售后动作是后续商业化范围。[当前版本路线图](../releases/roadmap.md#发布路线图)

## 验证范围

`py -3.12 -B -m pytest -q -p no:cacheprovider -m 'not integration'` 结果为 188 项通过，1 项集成测试被排除。这次未运行真实 Redis、真实模型请求、商家联调或人工接管。能力判断依据官方产品文档、仓库代码和上述回归结果。
