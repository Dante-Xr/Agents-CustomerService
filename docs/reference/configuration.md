# 配置参考

配置结构定义于 `src/customer_service/core/config.py`，示例见根目录 `config.yaml.example`。密钥只应置于 `.env` 或进程环境变量，禁止写入 YAML。

| 区段 | 作用 |
| --- | --- |
| `service` | 服务名称、版本、监听地址与端口 |
| `llm` | provider、模型、base URL、超时与重试 |
| `knowledge` | 本地及宿主站知识库开关与 URL |
| `templates` | 默认语言与精确回复开关 |
| `content_storage` | 知识与模板使用内存或 PostgreSQL，以及数据库连接串的环境变量名 |
| `security` | Bearer/HMAC 环境变量名与字段 allow/deny list |
| `admin_ui` | 内置管理页及 API 的运行模式 |
| `redis` / `concurrency` | Redis 连接、队列容量、TTL 与 LLM 并发阈值 |
| `rate_limit` | 受保护路径、窗口和请求限额 |
| `observability` | Prometheus、trace、Langfuse 开关及环境变量名 |

必要环境变量：`CUSTOMER_SERVICE_API_TOKEN`、`CUSTOMER_SERVICE_HMAC_SECRET`。启用管理 API 还需要 `CUSTOMER_SERVICE_ADMIN_TOKEN`；Redis 模式需要 `CUSTOMER_SERVICE_REDIS_URL`。

知识与模板使用 PostgreSQL 时，还需 `CUSTOMER_SERVICE_DATABASE_URL`；首次使用须执行
`python -m src.customer_service.content_storage`。部署与权限说明见[本地开发](../how-to/local-development.md)。
