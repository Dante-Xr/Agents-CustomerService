"""
开发日期：2026-06-10
版本号：v0.2.3
关联任务：v0.2.2 M2 - API 认证基线 / v0.2.3 M1-M5 - 管理配置页
功能变化：
1. 新增 create_app 工厂函数用于构建 FastAPI 应用。
2. redis_queue 启用时注入 Chat、Tasks、Metrics 路由和 Redis queue/store/limiter。
3. /health 含 redis_status，兼容 Docker 健康检查。
4. v0.2.2: 新增 app.state 存储认证配置，供 require_auth dependency 使用。
5. v0.2.2: 新增 /live 和 /ready 端点。
6. v0.2.3: 根据 admin_ui.mode 挂载 /admin 和 /v1/admin/config。
7. v0.2.4: 根据 rate_limit 配置挂载请求级限流 middleware。
8. v0.2.4: 根据 observability 配置挂载 Prometheus /metrics。
9. v0.2.4: 根据 observability 配置挂载 trace middleware。
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Response
from fastapi.responses import HTMLResponse

from src.customer_service import SERVICE_VERSION
from src.customer_service.api.admin_config import build_admin_config_router
from src.customer_service.api.chat import build_chat_router
from src.customer_service.api.delivery import build_delivery_router
from src.customer_service.api.metrics import build_metrics_router
from src.customer_service.api.tasks import build_tasks_router
from src.customer_service.concurrency.degradation import DegradationPolicy
from src.customer_service.concurrency.heartbeat import read_worker_heartbeat
from src.customer_service.concurrency.limiters import ConcurrencySnapshot, RedisConcurrencyLimiter
from src.customer_service.concurrency.queue import RedisTaskQueue
from src.customer_service.concurrency.redis_client import (
    RedisClient,
    RedisHealthStatus,
    create_redis_client,
)
from src.customer_service.concurrency.redis_store import RedisTaskStore
from src.customer_service.concurrency.runtime_metrics import (
    InMemoryRuntimeMetrics,
    RedisRuntimeMetrics,
)
from src.customer_service.content_storage import PostgresSyncIdempotency
from src.customer_service.core.config import AppConfig, ConcurrencyConfig, RedisConfig
from src.customer_service.observability.prometheus import (
    PrometheusMetricsMiddleware,
    PrometheusMetricsRegistry,
)
from src.customer_service.observability.tracing import TraceContextMiddleware
from src.customer_service.runtime import build_customer_agent
from src.customer_service.security.context import require_auth
from src.customer_service.security.rate_limit import InMemoryRateLimitMiddleware

SERVICE_NAME = "customer-service-agent"
LOGGER = logging.getLogger("customer_service.maintenance")


def create_app(*, config: AppConfig | None = None, redis=None) -> FastAPI:
    """构建 CustomerService FastAPI 应用。"""
    resolved_config = config or _default_disabled_config()
    redis_client = _build_redis_client(config=resolved_config, redis=redis)
    redis_health = redis_client.health()
    sync_idempotency = (
        PostgresSyncIdempotency(
            resolved_config.content_database_url.get_secret_value(),
            ttl_seconds=min(3600, resolved_config.concurrency.task_ttl_seconds),
        )
        if resolved_config.content_storage.backend == "postgres"
        and resolved_config.content_database_url is not None
        else None
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        """运行期间定期清理过期结果，关闭时等待清理线程退出。"""
        stop = asyncio.Event()

        async def maintain() -> None:
            while not stop.is_set():
                try:
                    await asyncio.to_thread(sync_idempotency.cleanup_expired)
                except Exception as exc:
                    # 连接异常可能包含凭据；只记录异常类型并在下轮重试。
                    LOGGER.warning("Expired result cleanup failed: %s", type(exc).__name__)
                try:
                    await asyncio.wait_for(
                        stop.wait(),
                        timeout=resolved_config.content_storage.cleanup_interval_seconds,
                    )
                except TimeoutError:
                    pass

        task = asyncio.create_task(maintain()) if sync_idempotency is not None else None
        try:
            yield
        finally:
            stop.set()
            if task is not None:
                await task

    app = FastAPI(
        title="CustomerService Agent",
        version=SERVICE_VERSION,
        description="多租户客服对话代理。",
        lifespan=lifespan,
    )
    _mount_prometheus_metrics(app=app, config=resolved_config)
    _mount_trace_context(app=app, config=resolved_config)
    _mount_rate_limit(app=app, config=resolved_config)

    # v0.2.2: 将认证配置写入 app.state，供 require_auth dependency 读取
    app.state.service_token = resolved_config.service_token
    app.state.hmac_secret = resolved_config.hmac_secret
    app.state.admin_token = resolved_config.admin_token
    app.state.tenant_tokens = _resolve_tenant_tokens(config=resolved_config)
    app.state.require_tenant_token_mapping = resolved_config.security.require_tenant_token_mapping
    app.state.hmac_require_nonce = resolved_config.security.hmac_require_nonce
    app.state.hmac_replay_redis = redis_client.redis

    _mount_admin_surface(app=app, config=resolved_config)

    agent = build_customer_agent(config=resolved_config)
    if _redis_queue_enabled(config=resolved_config, redis_client=redis_client):
        runtime_metrics = RedisRuntimeMetrics(
            redis=redis_client.redis,
            ttl_seconds=resolved_config.concurrency.task_ttl_seconds,
        )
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
        app.include_router(
            build_chat_router(
                agent,
                task_queue=queue,
                metrics=runtime_metrics,
                redis_health_check=redis_client.health,
                sync_idempotency=sync_idempotency,
            )
        )
        app.include_router(build_tasks_router(store=store))
        app.include_router(
            build_metrics_router(
                queue=queue,
                limiter=limiter,
                worker_heartbeat_reader=lambda: read_worker_heartbeat(
                    redis=redis_client.redis,
                ),
                runtime_metrics=runtime_metrics,
            )
        )
    elif resolved_config.concurrency.mode == "redis_queue":
        runtime_metrics = InMemoryRuntimeMetrics()
        app.include_router(
            build_chat_router(
                agent,
                degradation_policy=DegradationPolicy(),
                redis_health=redis_health,
                metrics=runtime_metrics,
                sync_idempotency=sync_idempotency,
            )
        )
        app.include_router(
            build_metrics_router(
                queue=_EmptyQueueMetrics(),
                limiter=_EmptyLimiterMetrics(),
                runtime_metrics=runtime_metrics,
            )
        )
    else:
        app.include_router(build_chat_router(agent, sync_idempotency=sync_idempotency))

    if sync_idempotency is not None:
        delivery_store = (
            RedisTaskStore(redis=redis_client.redis,
                           task_ttl_seconds=resolved_config.concurrency.task_ttl_seconds)
            if redis_client.redis is not None and redis_client.url is not None else None
        )
        app.include_router(
            build_delivery_router(registry=sync_idempotency, task_store=delivery_store)
        )

    @app.get("/health", tags=["system"])
    def health_check() -> dict:
        """综合健康检查端点，兼容 Docker 健康检查。"""
        return {
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "status": "ok",
            "redis_status": redis_client.health().status.value,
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
        redis_required = resolved_config.concurrency.mode == "redis_queue"
        ready_status = not redis_required or current_health.status == RedisHealthStatus.AVAILABLE
        worker_heartbeat = None
        if resolved_config.concurrency.mode == "redis_queue" and redis_client.redis is not None:
            heartbeat_status = read_worker_heartbeat(redis=redis_client.redis)
            worker_heartbeat = heartbeat_status.as_dict()
            ready_status = ready_status and heartbeat_status.alive
        if not ready_status:
            response.status_code = 503
        return {
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "ready": str(ready_status).lower(),
            "redis_status": current_health.status.value,
            "worker_heartbeat": worker_heartbeat,
        }

    return app


def _mount_prometheus_metrics(*, app: FastAPI, config: AppConfig) -> None:
    """按配置挂载 Prometheus 标准指标端点。"""
    if not config.observability.prometheus_enabled:
        return

    registry = PrometheusMetricsRegistry()
    app.add_middleware(PrometheusMetricsMiddleware, registry=registry)

    @app.get("/metrics", include_in_schema=False, dependencies=[Depends(require_auth)])
    def prometheus_metrics() -> Response:
        return Response(content=registry.render(), media_type="text/plain; version=0.0.4")


def _mount_trace_context(*, app: FastAPI, config: AppConfig) -> None:
    """按配置挂载基础 trace 上下文 middleware。"""
    if not config.observability.trace_enabled:
        return
    app.add_middleware(TraceContextMiddleware)


def _mount_rate_limit(*, app: FastAPI, config: AppConfig) -> None:
    """按配置挂载请求级限流 middleware。"""
    if not config.rate_limit.enabled:
        return
    app.add_middleware(
        InMemoryRateLimitMiddleware,
        max_requests=config.rate_limit.max_requests,
        window_seconds=config.rate_limit.window_seconds,
        protected_path_prefixes=config.rate_limit.protected_path_prefixes,
    )


def _mount_admin_surface(*, app: FastAPI, config: AppConfig) -> None:
    """按 admin_ui.mode 挂载管理页面和配置 API。"""
    mode = config.admin_ui.mode
    if not config.admin_ui.enabled or mode == "disabled":
        return

    if mode in {"standalone_admin", "headless_admin_api"}:
        app.include_router(build_admin_config_router(config=config))
    elif mode == "host_managed":
        app.include_router(build_admin_config_router(config=config, read_only=True))

    if mode == "standalone_admin":

        @app.get("/admin", response_class=HTMLResponse, tags=["admin"])
        def admin_page() -> HTMLResponse:
            """返回最小内置管理页面。"""
            return HTMLResponse(
                content=_admin_page_html(),
                headers=_admin_security_headers(),
            )

        @app.get("/admin/static/admin.js", tags=["admin"])
        def admin_script() -> Response:
            """返回内置管理页脚本。"""
            return Response(
                content=_admin_script_js(),
                media_type="application/javascript",
                headers=_admin_security_headers(),
            )


def _admin_page_html() -> str:
    return """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>CustomerService Admin</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 32px; color: #111827; }
    main { max-width: 960px; margin: 0 auto; }
    label { display: block; margin: 12px 0 6px; font-weight: 600; }
    input, textarea, button, select { font: inherit; padding: 8px; }
    textarea { width: 100%; min-height: 120px; }
    pre { background: #f3f4f6; padding: 12px; overflow: auto; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }
    .actions { display: flex; gap: 8px; margin: 12px 0; flex-wrap: wrap; }
    fieldset { border: 1px solid #d1d5db; margin: 16px 0; padding: 12px; }
    legend { font-weight: 700; padding: 0 4px; }
  </style>
</head>
<body>
  <main>
    <h1>CustomerService 管理控制台</h1>
    <p>用于读取基础配置，并测试智能客服问答。保存配置后需要重启 API 和 worker。</p>
    <div class="grid">
      <div>
        <label for="admin-token">Admin Token</label>
        <input id="admin-token" type="password" autocomplete="off">
      </div>
      <div>
        <label for="service-token">Service Token</label>
        <input id="service-token" type="password" autocomplete="off">
      </div>
      <div>
        <label for="admin-mode">Admin UI 模式</label>
        <select id="admin-mode">
          <option value="standalone_admin">standalone_admin</option>
          <option value="headless_admin_api">headless_admin_api</option>
          <option value="host_managed">host_managed</option>
          <option value="disabled">disabled</option>
        </select>
      </div>
      <div>
        <label for="service-port">服务端口</label>
        <input id="service-port" type="number" min="1" max="65535">
      </div>
    </div>
    <div class="actions">
      <button id="load-config" type="button">读取配置</button>
      <button id="save-config" type="button">保存配置</button>
    </div>
    <label for="config-editor">配置 JSON</label>
    <textarea id="config-editor" spellcheck="false"></textarea>
    <fieldset>
      <legend>服务配置</legend>
      <p>服务名、版本、监听地址和端口。</p>
    </fieldset>
    <fieldset>
      <legend>LLM 配置</legend>
      <p>模型供应商、模型名、base_url、超时和重试次数。</p>
    </fieldset>
    <fieldset>
      <legend>知识库配置</legend>
      <p>本项目知识库和宿主站知识库读取开关。</p>
    </fieldset>
    <fieldset>
      <legend>模板配置</legend>
      <p>默认语言和低 token 精确回复开关。</p>
    </fieldset>
    <fieldset>
      <legend>安全字段</legend>
      <p>字段 allowlist / denylist 和认证环境变量名。</p>
    </fieldset>
    <fieldset>
      <legend>Redis 配置</legend>
      <p>Redis URL 环境变量名、超时和健康检查间隔。</p>
    </fieldset>
    <fieldset>
      <legend>并发配置</legend>
      <p>队列容量、租户限制、LLM 并发和任务 TTL。</p>
    </fieldset>
    <pre id="config-output">等待读取配置...</pre>
    <div class="grid">
      <div>
        <label for="tenant-id">Tenant ID</label>
        <input id="tenant-id" value="tenant-a">
      </div>
      <div>
        <label for="chat-locale">Locale</label>
        <input id="chat-locale" value="zh-CN">
      </div>
    </div>
    <label for="chat-message">测试消息</label>
    <textarea id="chat-message">你好</textarea>
    <label for="chat-context">Context JSON</label>
    <textarea id="chat-context" spellcheck="false">{}</textarea>
    <div class="actions">
      <button id="send-chat" type="button">发送测试消息</button>
      <button id="stop-polling" type="button">停止轮询</button>
    </div>
    <pre id="chat-output">等待发送...</pre>
  </main>
  <script src="/admin/static/admin.js"></script>
</body>
</html>
"""


def _admin_security_headers() -> dict[str, str]:
    return {
        "Content-Security-Policy": (
            "default-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "object-src 'none'; "
            "base-uri 'none'; "
            "form-action 'none'; "
            "frame-ancestors 'none'"
        ),
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    }


def _admin_script_js() -> str:
    return """
const tokenInput = document.querySelector("#admin-token");
const serviceTokenInput = document.querySelector("#service-token");
const configOutput = document.querySelector("#config-output");
const chatOutput = document.querySelector("#chat-output");
const configEditor = document.querySelector("#config-editor");
const adminModeInput = document.querySelector("#admin-mode");
const servicePortInput = document.querySelector("#service-port");
const tenantInput = document.querySelector("#tenant-id");
const localeInput = document.querySelector("#chat-locale");
const contextInput = document.querySelector("#chat-context");
let pollTimer = null;

function adminHeaders() {
  return {
    "Authorization": `Bearer ${tokenInput.value}`,
    "Content-Type": "application/json"
  };
}

function serviceHeaders() {
  return {
    "Authorization": `Bearer ${serviceTokenInput.value}`,
    "Content-Type": "application/json"
  };
}

async function readJson(response) {
  const text = await response.text();
  try {
    return JSON.parse(text);
  } catch {
    return { status: response.status, body: text };
  }
}

function formatFieldErrors(data) {
  const detail = data.detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => {
      const path = Array.isArray(item.loc) ? item.loc.join(".") : "unknown";
      return `${path}: ${item.msg || "字段校验失败"}`;
    }).join("\\n");
  }
  if (typeof detail === "string") {
    return detail;
  }
  return JSON.stringify(data, null, 2);
}

function showConfig(payload) {
  const config = payload.config || {};
  configEditor.value = JSON.stringify(config, null, 2);
  if (config.admin_ui && config.admin_ui.mode) {
    adminModeInput.value = config.admin_ui.mode;
  }
  if (config.service && config.service.port) {
    servicePortInput.value = String(config.service.port);
  }
}

function configFromEditor() {
  const config = JSON.parse(configEditor.value || "{}");
  config.admin_ui = config.admin_ui || {};
  config.service = config.service || {};
  config.admin_ui.mode = adminModeInput.value;
  if (servicePortInput.value) {
    config.service.port = Number(servicePortInput.value);
  }
  return config;
}

document.querySelector("#load-config").addEventListener("click", async () => {
  const response = await fetch("/v1/admin/config", { headers: adminHeaders() });
  const data = await readJson(response);
  if (response.ok) {
    showConfig(data);
  }
  configOutput.textContent = JSON.stringify(data, null, 2);
});

document.querySelector("#save-config").addEventListener("click", async () => {
  try {
    if (!confirm("保存配置后需要重启 API 和 worker，确认继续吗？")) {
      configOutput.textContent = "已取消保存。";
      return;
    }
    const response = await fetch("/v1/admin/config", {
      method: "PUT",
      headers: adminHeaders(),
      body: JSON.stringify({ config: configFromEditor() })
    });
    const data = await readJson(response);
    configOutput.textContent = response.ok
      ? JSON.stringify(data, null, 2)
      : formatFieldErrors(data);
  } catch (error) {
    configOutput.textContent = `配置保存失败：${error}`;
  }
});

async function pollTask(taskId, tenantId, attempt = 1) {
  const response = await fetch(
    "/v1/tasks/" + encodeURIComponent(taskId) + "?tenant_id=" + encodeURIComponent(tenantId),
    { headers: serviceHeaders() }
  );
  const data = await readJson(response);
  chatOutput.textContent = JSON.stringify(data, null, 2);
  const status = data.data && data.data.status;
  if ((status === "queued" || status === "running") && attempt < 20) {
    pollTimer = setTimeout(() => pollTask(taskId, tenantId, attempt + 1), 1000);
  }
}

document.querySelector("#stop-polling").addEventListener("click", () => {
  if (pollTimer !== null) {
    clearTimeout(pollTimer);
    pollTimer = null;
    chatOutput.textContent = "已停止 queued 任务轮询。";
  }
});

document.querySelector("#send-chat").addEventListener("click", async () => {
  const tenantId = tenantInput.value || "tenant-a";
  let context = {};
  try {
    context = JSON.parse(contextInput.value || "{}");
  } catch {
    chatOutput.textContent = "context JSON 格式错误，请输入 JSON object。";
    return;
  }
  if (context === null || Array.isArray(context) || typeof context !== "object") {
    chatOutput.textContent = "context JSON 格式错误，请输入 JSON object。";
    return;
  }
  const response = await fetch("/v1/chat", {
    method: "POST",
    headers: serviceHeaders(),
    body: JSON.stringify({
      tenant_id: tenantId,
      locale: localeInput.value || "zh-CN",
      message: document.querySelector("#chat-message").value,
      context
    })
  });
  const data = await readJson(response);
  chatOutput.textContent = JSON.stringify(data, null, 2);
  if (data.data && data.data.answer_mode === "queued" && data.data.task_id) {
    pollTask(data.data.task_id, tenantId);
  }
});
"""


def _build_redis_client(*, config: AppConfig, redis) -> RedisClient:
    if redis is not None:
        return RedisClient(redis=redis, url=config.redis.url)
    return create_redis_client(
        url=config.redis.url,
        socket_timeout_seconds=config.redis.socket_timeout_seconds,
    )


def _redis_queue_enabled(*, config: AppConfig, redis_client: RedisClient) -> bool:
    # 持有连接客户端即可注册队列；后续故障和恢复由请求时健康检查处理。
    return (
        config.concurrency.mode == "redis_queue"
        and redis_client.url is not None
        and redis_client.redis is not None
    )


def _default_disabled_config() -> AppConfig:
    return AppConfig(
        redis=RedisConfig(url=None),
        concurrency=ConcurrencyConfig(mode="disabled"),
        service_token="local-dev-token",
        hmac_secret="local-dev-secret",
        admin_token="local-dev-admin-token",
    )


def _resolve_tenant_tokens(*, config: AppConfig) -> dict[str, str]:
    """从配置声明的环境变量中解析每租户 service token。"""
    import os

    resolved: dict[str, str] = {}
    for tenant_id, env_name in config.security.tenant_token_envs.items():
        value = os.environ.get(env_name, "").strip()
        if value:
            resolved[tenant_id] = value
    if config.security.require_tenant_token_mapping and not resolved:
        raise RuntimeError("production security requires configured tenant token mappings")
    return resolved


class _EmptyQueueMetrics:
    """Redis 不可用时提供 0 队列长度，避免 metrics endpoint 缺失。"""

    def queue_length(self) -> int:
        """返回空队列长度。"""
        return 0


class _EmptyLimiterMetrics:
    """Redis 不可用时提供空 LLM 并发快照。"""

    def snapshot(self) -> ConcurrencySnapshot:
        """返回 0 并发快照。"""
        return ConcurrencySnapshot(global_llm_in_use=0, tenant_llm_in_use={})


app = create_app()
