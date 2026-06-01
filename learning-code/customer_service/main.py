"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 M2 - API 认证基线 / M6 - 实时健康检查
功能变化：
1. 新增 create_app 工厂函数用于构建 FastAPI 应用。
2. redis_queue 启用时注入 Chat、Tasks、Metrics 路由和 Redis queue/store/limiter。
3. /health 含 redis_status，兼容 Docker 健康检查。
4. v0.2.2: 新增 app.state 存储认证配置，供 require_auth dependency 使用。
5. v0.2.2: 新增 /live 和 /ready 端点。
"""

from __future__ import annotations

from fastapi import FastAPI, Response

from src.customer_service import SERVICE_VERSION
from src.customer_service.api.chat import build_chat_router
from src.customer_service.api.metrics import build_metrics_router
from src.customer_service.api.tasks import build_tasks_router
from src.customer_service.concurrency.degradation import DegradationPolicy
from src.customer_service.concurrency.limiters import RedisConcurrencyLimiter
from src.customer_service.concurrency.queue import RedisTaskQueue
from src.customer_service.concurrency.redis_client import (
    RedisClient,
    RedisHealthStatus,
    create_redis_client,
)
from src.customer_service.concurrency.redis_store import RedisTaskStore
from src.customer_service.core.config import AppConfig, ConcurrencyConfig, RedisConfig
from src.customer_service.service.customer_agent import CustomerAgent

SERVICE_NAME = "customer-service-agent"


def create_app(*, config: AppConfig | None = None, redis=None) -> FastAPI:
    """构建 CustomerService FastAPI 应用。"""
    resolved_config = config or _default_disabled_config()
    redis_client = _build_redis_client(config=resolved_config, redis=redis)
    redis_health = redis_client.health()

    app = FastAPI(
        title="CustomerService Agent",
        version=SERVICE_VERSION,
        description="多租户客服对话代理。",
    )

    # v0.2.2: 将认证配置写入 app.state，供 require_auth dependency 读取
    app.state.service_token = resolved_config.service_token
    app.state.hmac_secret = resolved_config.hmac_secret

    agent = CustomerAgent()
    if _redis_queue_enabled(config=resolved_config, redis_client=redis_client):
        store = RedisTaskStore(
            redis=redis_client.redis,
            task_ttl_seconds=resolved_config.concurrency.task_ttl_seconds,
        )
        queue = RedisTaskQueue(
            redis=redis_client.redis,
            store=store,
            max_global_queue_size=resolved_config.concurrency.max_global_queue_size,
            max_tenant_queue_size=resolved_config.concurrency.max_tenant_queue_size,
        )
        limiter = RedisConcurrencyLimiter(
            redis=redis_client.redis,
            max_global_llm_concurrency=resolved_config.concurrency.max_global_llm_concurrency,
            max_tenant_llm_concurrency=resolved_config.concurrency.max_tenant_llm_concurrency,
            token_ttl_seconds=resolved_config.concurrency.task_ttl_seconds,
        )
        app.include_router(build_chat_router(agent, task_queue=queue))
        app.include_router(build_tasks_router(store=store))
        app.include_router(build_metrics_router(queue=queue, limiter=limiter))
    elif resolved_config.concurrency.mode == "redis_queue":
        app.include_router(
            build_chat_router(
                agent,
                degradation_policy=DegradationPolicy(),
                redis_health=redis_health,
            )
        )
    else:
        app.include_router(build_chat_router(agent))

    @app.get("/health", tags=["system"])
    def health_check() -> dict:
        """综合健康检查端点，兼容 Docker 健康检查。"""
        return {
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "status": "ok",
            "redis_status": redis_health.status.value,
        }

    # v0.2.2: /live — 只表示进程存活，不依赖外部服务
    @app.get("/live", tags=["system"])
    def live_check() -> dict:
        """存活检查（liveness）：只验证进程是否仍在运行。"""
        return {
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "alive": True,
        }

    # v0.2.2: /ready — 实时检查 Redis 和关键依赖是否就绪
    @app.get("/ready", tags=["system"])
    def ready_check(response: Response) -> dict:
        """就绪检查（readiness）：实时检查 Redis 等关键依赖是否可用。"""
        current_health = redis_client.health()
        ready_status = current_health.status == RedisHealthStatus.AVAILABLE
        if not ready_status:
            response.status_code = 503
        return {
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "ready": str(ready_status).lower(),
            "redis_status": current_health.status.value,
        }

    return app


def _build_redis_client(*, config: AppConfig, redis) -> RedisClient:
    if redis is not None:
        return RedisClient(redis=redis, url=config.redis.url)
    return create_redis_client(
        url=config.redis.url,
        socket_timeout_seconds=config.redis.socket_timeout_seconds,
    )


def _redis_queue_enabled(*, config: AppConfig, redis_client: RedisClient) -> bool:
    return (
        config.concurrency.mode == "redis_queue"
        and redis_client.url is not None
        and redis_client.redis is not None
        and redis_client.health().status == RedisHealthStatus.AVAILABLE
    )


def _default_disabled_config() -> AppConfig:
    return AppConfig(
        redis=RedisConfig(url=None),
        concurrency=ConcurrencyConfig(mode="disabled"),
        service_token="local-dev-token",
        hmac_secret="local-dev-secret",
    )


app = create_app()
