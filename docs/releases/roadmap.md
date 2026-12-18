# 发布路线图

| 版本 | 状态 | 目标 | 依赖 |
| --- | --- | --- | --- |
| v0.2.4 | `needs_release_verification` | Redis 队列可靠性、安全、限流与可观测性加固 | 代码已存在；包版本与 tag 待核对 |
| v0.2.5 | `planned` | LLM Provider 抽象 | v0.2.4 当前规格、真实 Issue |
| v0.2.6 | `planned` | LiteLLM 内嵌集成与多模型 fallback | v0.2.5 Provider 边界 |
| v0.2.7 | `planned` | LiteLLM Proxy、灰度与运维监控 | v0.2.6 |
| v0.2.8 | `planned` | 成本、路由、性能与运维优化 | v0.2.7 运行数据 |
| v0.3.0 | `planned` | 语义路由与混合检索 | v0.2.8 性能基线 |
| v0.3.1 | `planned` | SoloSales 首期 MCP 客服客户端与两端预览验收 | [规划号](../changes/v0.3.1/README.md)，依赖 SoloSales 工具与授权契约 |

S2分为S2-A隔离预览自动客服和S2-B人工工作台及真实业务试点。先核验v0.2.4基线，再固定MCP/聊天契约，独立实现与测试后完成双端HTTPS验收。S2-A暂用v0.3.1协调号，S2-B发布号待定。人工审核B与逐场景自动回复C归S2-B，S2-A预览通过不代表生产放量获批。需求、依赖与门禁见 [S2需求](../changes/backlog/S2-solosales-support-requirements.md) 和 [交付计划](../changes/backlog/S2-solosales-support-plan.md)。Provider/多模型接口先对齐，Proxy与语义检索可独立推进，不阻塞首期MCP预览。

v0.2.5–v0.3.0 来自旧规划资料，均为可调整的规划号，尚无真实 GitHub Issue、实现提交或发布 tag。实际软件版本号按发布顺序，在核对包版本、运行时版本和 tag 后分配；若 S2 先发布，须重排未发布的规划号。详见各版本 README。
