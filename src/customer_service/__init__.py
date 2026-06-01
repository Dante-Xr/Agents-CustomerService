"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 工程加固
功能变化：
1. 修复本机 smoke 脚本 .data 字段路径。
2. 公开 API 接入认证 dependency。
3. 引入 SecurityContext + tenant 绑定。
4. Redis idempotency key SHA-256 hash 化。
5. Redis queue 原子入队 (Lua script)。
6. 拆分 /live 和 /ready 健康检查。
7. Worker 可靠消费 (processing queue/ack/retry/DLQ)。
"""

SERVICE_VERSION = "v0.2.2"
