# CustomerService v0.2.2 工程加固检查清单

版本：v0.2.2
检查日期：2026-06-01

## 架构检查

- [ ] Redis queue 入队逻辑具备原子性。
- [ ] Redis limiter 获取 LLM token 具备原子性。
- [ ] async API 不直接执行高延迟同步 Redis 操作，或已明确使用线程池隔离。
- [ ] worker 执行前重新读取任务状态。
- [ ] 取消任务不会继续执行 LLM。
- [ ] 生产链路不默认使用 FakeChatModel。
- [ ] 宿主站知识库 adapter 已进入 Agent 检索链路。

## 安全检查

- [ ] `/v1/chat` 已接入认证 dependency。
- [ ] `/v1/tasks/*` 已接入认证 dependency。
- [ ] `/v1/metrics/*` 已接入认证 dependency。
- [ ] 已引入 `SecurityContext`。
- [ ] 请求 tenant 与认证 tenant 不一致时拒绝。
- [ ] Redis idempotency key 不包含原始 message。
- [ ] Redis key 不包含邮箱、手机号、订单号、token。
- [ ] 写入 Redis 前已做必要脱敏和字段过滤。
- [ ] 调用 LLM 前已做必要脱敏和字段过滤。
- [ ] HMAC 校验包含时间窗口和防重放设计。

## SRE 检查

- [ ] `/live` 已实现。
- [ ] `/ready` 已实现，并实时检查 Redis。
- [ ] Redis 运行中断连时 API 有统一 fallback、rejected 或 503 行为。
- [ ] worker 有顶层异常保护。
- [ ] worker 有优雅停止设计。
- [ ] worker 有 heartbeat。
- [ ] 队列有 processing queue 或等价可靠消费机制。
- [ ] 队列有 retry 和 dead letter queue。
- [ ] metrics 包含队列长度、LLM token 使用、拒绝数、失败数、降级数。
- [ ] 本机 `smoke_chat.ps1` 正确读取 `{ success, data }` 响应。

## 文档和学习检查

- [ ] v0.2.2 计划文档已更新。
- [ ] v0.2.2 评审文档已更新。
- [ ] 每个开发阶段有 learning-notes。
- [ ] 运行版代码有中文文件头。
- [ ] learning-code 同步对应实现。
- [ ] README 与启动脚本保持一致。
- [ ] 版本号在 `pyproject.toml`、配置示例、Docker tag、README 中保持一致。

## 验收命令

```powershell
python -m pytest -q
python -m ruff check src tests scripts
git diff --check
```

真实 Redis 可用时追加：

```powershell
python -m pytest -q -m integration
.\scripts\dev\smoke_chat.ps1
```
