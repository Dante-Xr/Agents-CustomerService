# 本地开发

## 安装

```powershell
pip install -e .
pip install -e .[dev]
copy config.yaml.example config.yaml
copy .env.example .env
```

在 `.env` 中设置 `CUSTOMER_SERVICE_API_TOKEN` 和 `CUSTOMER_SERVICE_HMAC_SECRET`。需要 Redis 队列时，另设 `CUSTOMER_SERVICE_REDIS_URL`。

真实模型的密钥填写到项目根目录 `.env` 的 `CUSTOMER_SERVICE_LLM_API_KEY`，
`config.yaml` 的 `llm.api_key_env` 填写该变量名。API 和 Worker 都通过
配置加载器读取 `.env`；进程环境中已有同名变量时优先使用进程环境。
修改后重启相应服务。迁移时通过安全渠道复制 `.env` 和 `config.yaml`，
Git 只保存 `.env.example` 与配置示例。Compose 会注入 `.env` 并只读挂载项目配置。

### 共享知识与模板

默认 `content_storage.backend: memory` 用于单进程开发，重启后数据消失。
需要让 API 和 Worker 共享内容时，在 `config.yaml` 中将该值改为 `postgres`，
在项目 `.env` 设置 `CUSTOMER_SERVICE_DATABASE_URL`（使用 CustomerService 自己的
数据库和账号），两个进程须连接同一个数据库。不要把真实连接串提交到 Git。

首次启动或部署升级前，在已安装项目依赖的环境中执行：

```powershell
python -m src.customer_service.content_storage
```

该命令从项目配置读取连接串并建立知识、模板表；执行账号需要建表权限。
应用账号应只获得必要的数据访问权限，并按部署环境配置备份、连接安全和恢复。
连接串缺失时配置加载失败；数据库不可用或未迁移时，依赖内容的请求不会静默
切回空内存数据。当前管理路由尚未接入生产装配，审批与内容管理流程仍需实现；
这两张表不存储会话历史，也不能代替后续 PostgreSQL 消息存储。

PostgreSQL 内容模式下，非队列同步请求若提供完整顾客、会话及消息标识，会使用
`cs_sync_idempotency` 暂存同步结果，保留时长为任务 TTL 与 1 小时中的较小值。
相同标识不同内容返回 409；数据库故障返回 503。过期记录在后续此类请求时清理，
API 和 Worker 运行时还会定期清理已完成的过期记录，默认每 60 秒检查一次，可通过
`content_storage.cleanup_interval_seconds` 调整；清理失败会记录异常类型并重试。
所有进程停机或数据库不可用期间无法清理，恢复后才重试；Worker 正忙时清理也可能
延后。启用相同 PostgreSQL 的同步和 Redis 队列模式共享消息意图：同步结果可在队列
模式复用；队列结果未确定时不能切到同步模式重复生成。入队结果不确定的意图即使
过期也不会自动删除。新版本在入队前记录随机候选任务号。原队列模式重试时，若 Redis
中的身份映射和任务匹配，可只读对账并恢复原任务；即使映射丢失，候选任务仍存在且
租户和载荷匹配时也可复用。映射指向其他任务、候选任务缺失或旧记录没有候选号时，
无法证明结果，仍返回 503，不能手动删除后直接重试。
当映射和候选任务均不可用，或旧记录没有候选任务号时，按已确认的保留策略保留该
未知记录，不设自动删除期限，也不重新生成。只读统计可用于发现积压。待宿主提供可
验证的消息期限或交付证据后，再确定对应记录的处理与清理方式。该策略有记录持续
增长的运维成本，停机及备份恢复后的实际保留仍须验证；记录不代表最终交付确认。

消息去重保障取决于实际配置和请求身份：

| 运行方式 | 完整可信消息身份 | 保障范围 |
| --- | --- | --- |
| PostgreSQL 同步 | 有 | 跨进程复用暂存结果，交付确认需宿主持久保存并确认 |
| PostgreSQL 与 Redis 队列 | 有 | 跨模式共享意图；入队不确定时保留并阻止盲目重试 |
| 内存同步 | 有或无 | 不提供跨进程、重启后的持久去重保障 |
| Redis 客户端缺失且配置 PostgreSQL | 有 | 返回 503，不能绕过协调记录进行规则直答 |
| Redis 降级或内存同步 | 无完整身份 | 不提供重试去重保障 |
| 任一模式 | 无完整身份 | 不提供同一消息重试去重保障 |

以上保障均要求宿主在可信服务端生成稳定身份并核验顾客授权；身份字段本身不构成授权。
切换配置时，先停止旧版本流量和 Worker，处理旧任务和未完成重试，避免新旧版本混跑。
历史队列缺少新协调记录，不能推定已具备跨模式保护；实际部署升级演练仍待完成。

可在已配置 PostgreSQL 的项目环境中运行只读检查：

```powershell
python -m scripts.dev.check_pending_queue_intents
```

输出待对账总数、已过期数量、创建时间未知数量及最早已知创建时间。该命令不输出
消息内容或身份，不会清理记录、触发重试或证明已经交付；数量不为零时须保留记录并
结合原请求重试和队列证据排查。Redis 证据缺失时仍需后续制定可靠的处理与保留方案。

### 宿主交付确认

启用 PostgreSQL 并执行迁移后，可信宿主在核验顾客及会话归属、**将结果持久保存**后，
可通过 `POST /v1/delivery/ack` 提交 `tenant_id`、`customer_id`、`conversation_id`、
`message_id`，排队结果还须提交 `task_id`；请求使用现有服务认证。首次确认返回
`acknowledged`，同一确认重试返回 `already_acknowledged`。排队任务必须是成功状态且
结果仍可读取；已取消或尚未完成的任务不能确认。确认记录按消息创建时间最多保留
30 天，过期后由后台清理；旧记录没有可靠创建时间时不生成确认记录。

确认表示宿主声明已完成持久交付，并不证明买家已阅读。宿主必须对消息身份建立
持久唯一约束并在确认前重验当前授权；当前 SoloSales 尚未接入该接口，因此本接口
仍是待联调能力，不能作为双端最终交付验收。待对账意图及无证据时的保留期问题
在宿主提供可验证证据前按上述未知记录策略保留，生产启用前还需完成双端交付和
恢复验证。

## 启动

```powershell
.\scripts\dev\check_redis.ps1
.\scripts\dev\start_api.ps1
.\scripts\dev\start_worker.ps1
```

或以最小默认配置运行：

```powershell
python -m uvicorn src.customer_service.main:app --host 127.0.0.1 --port 8001 --reload
```

默认模块级 app 使用 `local-dev-token`；它不会自动加载 `CUSTOMER_SERVICE_CONFIG_FILE` 指向的完整配置。需要完整配置时，通过 `create_app(config=load_config(...))` 入口构建应用。

## 验证

```powershell
pytest -q
python -m ruff check .
```

真实 Redis 集成测试依赖本机 Redis；其余测试使用隔离的 fake/内存依赖。
