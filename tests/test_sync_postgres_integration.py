"""P0 同步请求 PostgreSQL 幂等与跨实例并发验证。"""

from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from src.customer_service.content_storage import migrate_content_storage
from src.customer_service.core.config import AppConfig, ContentStorageConfig
from src.customer_service.main import create_app
from src.customer_service.security.idempotency import make_idempotency_key


@pytest.mark.integration
@pytest.mark.parametrize("direct", [False, True])
def test_recovery_uses_persisted_candidate_when_redis_mapping_is_lost(monkeypatch, direct) -> None:
    """映射丢失时只复用可验证的原任务，原任务丢失时继续拒绝。"""
    from src.customer_service.concurrency.coordinated_queue import CoordinatedQueue
    from src.customer_service.concurrency.queue import RedisTaskQueue
    from src.customer_service.concurrency.redis_store import RedisTaskStore
    from src.customer_service.content_storage import PostgresSyncIdempotency

    url = os.getenv("CUSTOMER_SERVICE_TEST_DATABASE_URL")
    redis_url = os.getenv("CUSTOMER_SERVICE_TEST_REDIS_URL")
    if not url or not redis_url:
        pytest.skip("未配置隔离 PostgreSQL 和 Redis 测试服务")
    psycopg = pytest.importorskip("psycopg")
    redis = pytest.importorskip("redis")
    migrate_content_storage(url)
    tenant = f"candidate-{uuid4().hex}"
    key = uuid4().hex
    client = redis.Redis.from_url(redis_url)
    queue = RedisTaskQueue(
        redis=client, store=RedisTaskStore(redis=client, task_ttl_seconds=60),
        max_global_queue_size=10, max_tenant_queue_size=10,
        queue_key=f"{tenant}:queue", processing_queue_key=f"{tenant}:processing",
        dead_letter_key=f"{tenant}:dead",
    )
    registry = PostgresSyncIdempotency(url)
    args = dict(tenant_id=tenant, idempotency_key=key, message="brand story", context={},
                locale="zh-CN")
    method = "reserve_direct" if direct else "enqueue"
    if direct:
        args["direct_reply"] = {"answer": "fictional"}
    original = getattr(queue, method)

    def enqueue_and_lose_response(**kwargs):
        original(**kwargs)
        raise ConnectionError("lost response")

    try:
        monkeypatch.setattr(queue, method, enqueue_and_lose_response)
        with pytest.raises(ConnectionError):
            getattr(CoordinatedQueue(queue, registry), method)(**args)
        monkeypatch.setattr(queue, method, original)
        with psycopg.connect(url) as connection:
            row = connection.execute(
                "SELECT response FROM cs_sync_idempotency WHERE identity_key = %s", (key,)
            ).fetchone()
        candidate = row[0]["candidate_task_id"]
        client.setex(queue._idempotency_key(tenant, key), 60, "task_wrong")
        with pytest.raises(RuntimeError, match="does not match"):
            getattr(CoordinatedQueue(queue, registry), method)(**args)
        client.delete(queue._idempotency_key(tenant, key))
        recovered = getattr(CoordinatedQueue(queue, registry), method)(**args)
        assert recovered.task_id == candidate
        assert queue.queue_length() == (0 if direct else 1)
        assert recovered.direct_reply == (args.get("direct_reply") if direct else None)
        assert queue.store.get_task(tenant_id=tenant, task_id=candidate) is not None
        assert queue.store.get_task(tenant_id=tenant + "-other", task_id=candidate) is None
        from psycopg.types.json import Jsonb

        with psycopg.connect(url) as connection:
            connection.execute(
                "UPDATE cs_sync_idempotency SET response = %s, "
                "expires_at = now() - interval '1 second' WHERE identity_key = %s",
                (Jsonb(row[0]), key),
            )
        client.delete(queue.store._task_key(tenant_id=tenant, task_id=candidate))
        registry.cleanup_expired()
        with psycopg.connect(url) as connection:
            assert connection.execute(
                "SELECT 1 FROM cs_sync_idempotency WHERE identity_key = %s", (key,)
            ).fetchone() is not None
        with pytest.raises(RuntimeError, match="reconciliation"):
            getattr(CoordinatedQueue(queue, registry), method)(**args)
        assert queue.queue_length() == (0 if direct else 1)
    finally:
        with psycopg.connect(url) as connection:
            connection.execute("DELETE FROM cs_sync_idempotency WHERE identity_key = %s", (key,))
        keys = list(client.scan_iter(match=f"*{tenant}*"))
        if keys:
            client.delete(*keys)


@pytest.mark.integration
def test_pending_queue_summary_counts_without_exposing_payload() -> None:
    """统计只包含待确认队列意图，并区分过期和未知创建时间。"""
    from psycopg.types.json import Jsonb

    from src.customer_service.content_storage import PostgresSyncIdempotency

    url = os.getenv("CUSTOMER_SERVICE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("未配置隔离 PostgreSQL 测试数据库")
    psycopg = pytest.importorskip("psycopg")
    migrate_content_storage(url)
    registry = PostgresSyncIdempotency(url)
    baseline = registry.pending_queue_summary()
    keys = [uuid4().hex for _ in range(4)]
    try:
        with psycopg.connect(url) as connection:
            for index, key in enumerate(keys):
                response = {"_p0_mode": "sync" if index == 3 else "queue",
                            "state": "complete" if index == 2 else "pending",
                            "message": "private test payload"}
                connection.execute(
                    """INSERT INTO cs_sync_idempotency
                       (identity_key, payload_hash, response, expires_at, created_at)
                       VALUES (%s, %s, %s, now() + make_interval(secs => %s),
                               CASE WHEN %s THEN NULL ELSE now() END)""",
                    (key, "hash", Jsonb(response), -10 if index == 1 else 60, index == 1),
                )
        summary = registry.pending_queue_summary()
        assert summary["pending"] == baseline["pending"] + 2
        assert summary["expired"] == baseline["expired"] + 1
        assert summary["unknown_created_at"] == baseline["unknown_created_at"] + 1
        assert "private test payload" not in str(summary)
        assert all(key not in str(summary) for key in keys)
    finally:
        with psycopg.connect(url) as connection:
            connection.execute(
                "DELETE FROM cs_sync_idempotency WHERE identity_key = ANY(%s)", (keys,)
            )


@pytest.mark.integration
def test_sync_postgres_reuses_result_across_instances_and_rejects_conflicts(monkeypatch) -> None:
    """同身份并发只生成一次，重建应用后复用；不同载荷冲突、不同顾客隔离。"""
    url = os.getenv("CUSTOMER_SERVICE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("未配置隔离 PostgreSQL 测试数据库")
    psycopg = pytest.importorskip("psycopg")
    migrate_content_storage(url)
    tenant = f"sync-{uuid4().hex}"
    config = AppConfig(
        service_token="test-token", hmac_secret="test-secret",
        content_storage=ContentStorageConfig(backend="postgres"),
        content_database_url=SecretStr(url),
    )

    class Model:
        """统计实际生成次数，放大并发重复提交的竞争窗口。"""
        calls = 0
        lock = threading.Lock()

        def invoke(self, payload):
            with self.lock:
                self.calls += 1
            time.sleep(0.1)
            return "fictional answer"

    model = Model()
    monkeypatch.setattr("src.customer_service.runtime.create_chat_model", lambda *a, **kw: model)
    clients = [TestClient(create_app(config=config)) for _ in range(2)]
    body = {
        "tenant_id": tenant, "customer_id": "buyer", "conversation_id": "conversation",
        "message_id": "message", "message": "brand story",
    }
    headers = {"Authorization": "Bearer test-token"}

    def send(index):
        return clients[index % 2].post("/v1/chat", json=body, headers=headers)

    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            responses = list(pool.map(send, range(6)))
        assert all(item.status_code == 200 for item in responses)
        assert all(item.json()["data"]["answer"] == "fictional answer" for item in responses)
        assert model.calls == 1
        assert TestClient(create_app(config=config)).post(
            "/v1/chat", json=body, headers=headers
        ).status_code == 200
        assert model.calls == 1
        assert clients[0].post(
            "/v1/chat", json={**body, "message": "different"}, headers=headers
        ).status_code == 409
        assert clients[0].post(
            "/v1/chat", json={**body, "customer_id": "another"}, headers=headers
        ).status_code == 200
        assert model.calls == 2
        with monkeypatch.context() as failed_store:
            def unavailable(_url):
                raise OSError("database-secret-must-not-leak")

            failed_store.setattr("src.customer_service.content_storage._connect", unavailable)
            unavailable_response = clients[0].post("/v1/chat", json=body, headers=headers)
            assert unavailable_response.status_code == 503
            assert "database-secret" not in unavailable_response.text
            assert model.calls == 2
        key = make_idempotency_key(
            tenant_id=tenant, message="", locale="",
            extra_fields={"customer_id": "buyer", "conversation_id": "conversation",
                          "message_id": "message"},
        )
        with psycopg.connect(url) as connection:
            connection.execute(
                "UPDATE cs_sync_idempotency SET expires_at = now() WHERE identity_key = %s", (key,)
            )
        assert clients[0].post("/v1/chat", json=body, headers=headers).status_code == 200
        assert model.calls == 3
    finally:
        keys = [
            make_idempotency_key(
                tenant_id=tenant, message="", locale="",
                extra_fields={"customer_id": customer, "conversation_id": "conversation",
                              "message_id": "message"},
            )
            for customer in ("buyer", "another")
        ]
        with psycopg.connect(url) as connection:
            connection.execute(
                "DELETE FROM cs_sync_idempotency WHERE identity_key = ANY(%s)", (keys,)
            )


@pytest.mark.integration
def test_expired_sync_results_are_cleaned_without_requests_and_retry_after_failure(
    monkeypatch, caplog
) -> None:
    """服务空闲时自动清理过期记录，失败后重试且不泄露错误内容。"""
    from src.customer_service.content_storage import PostgresSyncIdempotency

    url = os.getenv("CUSTOMER_SERVICE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("未配置隔离 PostgreSQL 测试数据库")
    psycopg = pytest.importorskip("psycopg")
    migrate_content_storage(url)
    expired, live = f"expired-{uuid4().hex}", f"live-{uuid4().hex}"
    config = AppConfig(
        service_token="test-token", hmac_secret="test-secret",
        content_storage=ContentStorageConfig(backend="postgres", cleanup_interval_seconds=1),
        content_database_url=SecretStr(url),
    )
    with psycopg.connect(url) as connection:
        connection.execute(
            """INSERT INTO cs_sync_idempotency (identity_key, payload_hash, response, expires_at)
               VALUES (%s, 'hash', '{}'::jsonb, now() - interval '1 second'),
                      (%s, 'hash', '{}'::jsonb, now() + interval '1 hour')""",
            (expired, live),
        )
    original = PostgresSyncIdempotency.cleanup_expired
    calls = []

    def fail_once(self):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("private-connection-info")
        return original(self)

    monkeypatch.setattr(PostgresSyncIdempotency, "cleanup_expired", fail_once)
    try:
        with TestClient(create_app(config=config)):
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                with psycopg.connect(url) as connection:
                    rows = connection.execute(
                        "SELECT identity_key FROM cs_sync_idempotency WHERE identity_key = ANY(%s)",
                        ([expired, live],),
                    ).fetchall()
                if {row[0] for row in rows} == {live}:
                    break
                time.sleep(0.1)
            assert {row[0] for row in rows} == {live}
            assert len(calls) >= 2
            assert "private-connection-info" not in caplog.text
    finally:
        with psycopg.connect(url) as connection:
            connection.execute(
                "DELETE FROM cs_sync_idempotency WHERE identity_key = ANY(%s)", ([expired, live],)
            )


@pytest.mark.integration
def test_sync_request_recovers_after_process_exits_during_generation(monkeypatch) -> None:
    """同步服务进程中途退出后，数据库事务和锁释放，同消息可以安全重试。"""
    import subprocess
    import sys

    url = os.getenv("CUSTOMER_SERVICE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("未配置隔离 PostgreSQL 测试数据库")
    psycopg = pytest.importorskip("psycopg")
    migrate_content_storage(url)
    tenant = f"sync-crash-{uuid4().hex}"
    body = {
        "tenant_id": tenant, "customer_id": "buyer", "conversation_id": "conversation",
        "message_id": "message", "message": "brand story",
    }
    key = make_idempotency_key(
        tenant_id=tenant, message="", locale="",
        extra_fields={"customer_id": "buyer", "conversation_id": "conversation",
                      "message_id": "message"},
    )
    script = """
import json, os
from fastapi.testclient import TestClient
from pydantic import SecretStr
from src.customer_service.core.config import AppConfig, ContentStorageConfig
from src.customer_service.main import create_app
import src.customer_service.runtime as runtime
class ExitModel:
    def invoke(self, payload):
        os._exit(23)
runtime.create_chat_model = lambda *args, **kwargs: ExitModel()
config = AppConfig(service_token='test-token', hmac_secret='test-secret',
    content_storage=ContentStorageConfig(backend='postgres'),
    content_database_url=SecretStr(os.environ['P0_TEST_DATABASE_URL']))
TestClient(create_app(config=config)).post('/v1/chat',
    json=json.loads(os.environ['P0_TEST_BODY']),
    headers={'Authorization':'Bearer test-token'})
os._exit(1)
"""
    try:
        import json

        child = subprocess.run(
            [sys.executable, "-c", script],
            env={**os.environ, "P0_TEST_DATABASE_URL": url, "P0_TEST_BODY": json.dumps(body)},
            capture_output=True, timeout=15,
        )
        assert child.returncode == 23
        with psycopg.connect(url) as connection:
            row = connection.execute(
                "SELECT response FROM cs_sync_idempotency WHERE identity_key = %s", (key,)
            ).fetchone()
        assert row[0]["state"] == "pending"
        assert row[0]["_p0_mode"] == "sync"

        class Model:
            def invoke(self, payload):
                return "recovered answer"

        monkeypatch.setattr(
            "src.customer_service.runtime.create_chat_model", lambda *a, **k: Model()
        )
        config = AppConfig(
            service_token="test-token", hmac_secret="test-secret",
            content_storage=ContentStorageConfig(backend="postgres"),
            content_database_url=SecretStr(url),
        )
        response = TestClient(create_app(config=config)).post(
            "/v1/chat", json=body, headers={"Authorization": "Bearer test-token"}
        )
        assert response.status_code == 200
        assert response.json()["data"]["answer"] == "recovered answer"
    finally:
        with psycopg.connect(url) as connection:
            connection.execute("DELETE FROM cs_sync_idempotency WHERE identity_key = %s", (key,))


@pytest.mark.integration
def test_redis_worker_cleans_expired_postgres_records_when_api_is_stopped() -> None:
    """单独运行真实 Redis Worker 时也能清理真实 PostgreSQL 过期记录。"""
    from src.customer_service.content_storage import PostgresSyncIdempotency
    from src.customer_service.worker import build_worker, run_worker_loop

    url = os.getenv("CUSTOMER_SERVICE_TEST_DATABASE_URL")
    redis_url = os.getenv("CUSTOMER_SERVICE_TEST_REDIS_URL")
    if not url or not redis_url:
        pytest.skip("未配置隔离 PostgreSQL 和 Redis 测试服务")
    psycopg = pytest.importorskip("psycopg")
    redis = pytest.importorskip("redis")
    migrate_content_storage(url)
    key = f"worker-clean-{uuid4().hex}"
    config = AppConfig(
        service_token="test-token", hmac_secret="test-secret",
        content_storage=ContentStorageConfig(backend="postgres"),
        content_database_url=SecretStr(url),
    )
    client = redis.Redis.from_url(redis_url)
    worker = build_worker(config=config, redis=client)
    worker.queue.queue_key = f"{key}:queue"
    worker.queue.processing_queue_key = f"{key}:processing"
    worker.queue.dead_letter_key = f"{key}:dead"
    with psycopg.connect(url) as connection:
        connection.execute(
            """INSERT INTO cs_sync_idempotency (identity_key, payload_hash, response, expires_at)
               VALUES (%s, 'hash', '{}'::jsonb, now() - interval '1 second')""", (key,)
        )
    try:
        run_worker_loop(
            worker=worker, stop_after=1, sleep=lambda _: None,
            cleanup_expired=PostgresSyncIdempotency(url).cleanup_expired,
        )
        with psycopg.connect(url) as connection:
            assert connection.execute(
                "SELECT 1 FROM cs_sync_idempotency WHERE identity_key = %s", (key,)
            ).fetchone() is None
    finally:
        with psycopg.connect(url) as connection:
            connection.execute("DELETE FROM cs_sync_idempotency WHERE identity_key = %s", (key,))
        keys = list(client.scan_iter(match=f"*{key}*"))
        if keys:
            client.delete(*keys)


@pytest.mark.integration
def test_cross_mode_uses_shared_identity_and_recovers_uncertain_enqueue() -> None:
    """真实 PostgreSQL 与 Redis 在切模式和入队响应丢失时不重复生成。"""
    from src.customer_service.concurrency.coordinated_queue import CoordinatedQueue
    from src.customer_service.concurrency.queue import RedisTaskQueue
    from src.customer_service.concurrency.redis_store import RedisTaskStore
    from src.customer_service.concurrency.tasks import task_payload_fingerprint
    from src.customer_service.content_storage import PostgresSyncIdempotency
    from src.customer_service.core.config import ConcurrencyConfig, RedisConfig
    from src.customer_service.schemas.chat import AnswerMode, ChatAnswer

    url = os.getenv("CUSTOMER_SERVICE_TEST_DATABASE_URL")
    redis_url = os.getenv("CUSTOMER_SERVICE_TEST_REDIS_URL")
    if not url or not redis_url:
        pytest.skip("未配置隔离 PostgreSQL 和 Redis 测试服务")
    psycopg = pytest.importorskip("psycopg")
    redis = pytest.importorskip("redis")
    migrate_content_storage(url)
    tenant = f"cross-mode-{uuid4().hex}"
    db = PostgresSyncIdempotency(url)
    client = redis.Redis.from_url(redis_url)
    body = {
        "tenant_id": tenant, "customer_id": "buyer", "conversation_id": "conversation",
        "message_id": "message", "message": "brand story",
    }
    key = make_idempotency_key(
        tenant_id=tenant, message="", locale="",
        extra_fields={"customer_id": "buyer", "conversation_id": "conversation",
                      "message_id": "message"},
    )
    fingerprint = task_payload_fingerprint("brand story", {}, "zh-CN")
    store = RedisTaskStore(redis=client, task_ttl_seconds=60)
    queue = RedisTaskQueue(
        redis=client, store=store, max_global_queue_size=10, max_tenant_queue_size=10,
        queue_key=f"{tenant}:queue", processing_queue_key=f"{tenant}:processing",
        dead_letter_key=f"{tenant}:dead",
    )
    args = dict(tenant_id=tenant, message="brand story", context={}, locale="zh-CN",
                idempotency_key=key)
    saved_task = []
    missing_key = make_idempotency_key(
        tenant_id=tenant, message="", locale="",
        extra_fields={"customer_id": "buyer", "conversation_id": "conversation",
                      "message_id": "missing"},
    )

    def enqueue_then_lose_response():
        saved_task.append(queue.enqueue(**args).task_id)
        raise ConnectionError("simulated response loss")

    try:
        with pytest.raises(ConnectionError):
            db.execute_queue(key=key, payload_hash=fingerprint, generate=enqueue_then_lose_response)
        # 模拟入队成功后 Redis 映射提前丢失，重试必须停止而非创建第二个任务。
        mapping_key = queue._idempotency_key(tenant, key)
        client.delete(mapping_key)
        with pytest.raises(RuntimeError, match="reconciliation"):
            CoordinatedQueue(queue, db).enqueue(**args)
        assert queue.queue_length() == 1
        # 测试用恢复证据，以继续验证只读对账路径。
        client.setex(mapping_key, 60, saved_task[0])
        with psycopg.connect(url) as connection:
            connection.execute(
                "UPDATE cs_sync_idempotency SET expires_at = now() - interval '1 second' "
                "WHERE identity_key = %s", (key,)
            )
        db.cleanup_expired()
        with psycopg.connect(url) as connection:
            assert connection.execute(
                "SELECT 1 FROM cs_sync_idempotency WHERE identity_key = %s", (key,)
            ).fetchone() is not None
        with pytest.raises(RuntimeError, match="reconciliation"):
            db.execute_queue(key=key, payload_hash=fingerprint,
                             generate=lambda: queue.enqueue(**args))
        with pytest.raises(RuntimeError):
            db.execute(key=key, payload_hash=fingerprint,
                       generate=lambda: ChatAnswer(answer="duplicate", answer_mode=AnswerMode.LLM,
                                                   llm_used=True))
        with pytest.raises(RuntimeError, match="payload mismatch"):
            queue.lookup_existing(**{**args, "message": "different"})
        recovered = CoordinatedQueue(queue, db).enqueue(**args)
        assert recovered.task_id == saved_task[0]
        assert queue.queue_length() == 1

        # 没有 Redis 映射不能证明从未入队，不能创建新任务。
        def fail_before_enqueue():
            raise ConnectionError("unknown enqueue state")

        with pytest.raises(ConnectionError):
            db.execute_queue(
                key=missing_key, payload_hash=fingerprint, generate=fail_before_enqueue
            )
        # 未到登记过期时间时，Redis 映射也可能丢失；仍不能创建新任务。
        missing_args = {**args, "idempotency_key": missing_key}
        with pytest.raises(RuntimeError, match="reconciliation"):
            CoordinatedQueue(queue, db).enqueue(**missing_args)
        assert queue.queue_length() == 1
        with psycopg.connect(url) as connection:
            connection.execute(
                "UPDATE cs_sync_idempotency SET expires_at = now() - interval '1 second' "
                "WHERE identity_key = %s", (missing_key,)
            )
        with pytest.raises(RuntimeError, match="reconciliation"):
            CoordinatedQueue(queue, db).enqueue(**missing_args)
        client.setex(queue._idempotency_key(tenant, missing_key), 60, "task_missing")
        with pytest.raises(RuntimeError, match="reconciliation"):
            CoordinatedQueue(queue, db).enqueue(**missing_args)
        assert queue.queue_length() == 1

        # 实际应用装配的两个入口也不能跨模式重复处理同一个消息。
        config = AppConfig(
            service_token="test-token", hmac_secret="test-secret",
            content_storage=ContentStorageConfig(backend="postgres"),
            content_database_url=SecretStr(url),
        )
        sync = TestClient(create_app(config=config))
        headers = {"Authorization": "Bearer test-token"}
        assert sync.post("/v1/chat", json=body, headers=headers).status_code == 503
        assert sync.post("/v1/chat", json={**body, "message": "different"},
                         headers=headers).status_code == 409

        # 另一条同步消息完成后，队列模式直接复用原结果。
        body2 = {**body, "message_id": "message-2"}
        sync_answer = sync.post("/v1/chat", json=body2, headers=headers)
        queue_config = config.model_copy(update={
            "concurrency": ConcurrencyConfig(mode="redis_queue"),
            "redis": RedisConfig(url=redis_url),
        })
        queued_app = TestClient(create_app(config=queue_config, redis=client))
        replay = queued_app.post("/v1/chat", json=body2, headers=headers)
        assert replay.status_code == 200
        assert replay.json()["data"]["answer"] == sync_answer.json()["data"]["answer"]
        assert replay.json()["data"]["answer_mode"] == sync_answer.json()["data"]["answer_mode"]

        # 队列先接收时，重试复用任务；切换同步模式不会重复生成。
        body3 = {**body, "message_id": "message-3"}
        first_queue = queued_app.post("/v1/chat", json=body3, headers=headers)
        second_queue = queued_app.post("/v1/chat", json=body3, headers=headers)
        assert first_queue.status_code == second_queue.status_code == 200
        assert first_queue.json()["data"]["answer_mode"] == "queued"
        assert first_queue.json()["data"]["task_id"] == second_queue.json()["data"]["task_id"]
        assert sync.post("/v1/chat", json=body3, headers=headers).status_code == 503
        from src.customer_service.worker import build_worker

        assert build_worker(config=queue_config, redis=client).run_once().value == "processed"
    finally:
        other_keys = [
            make_idempotency_key(
                tenant_id=tenant, message="", locale="",
                extra_fields={"customer_id": "buyer", "conversation_id": "conversation",
                              "message_id": message_id},
            )
            for message_id in ("message-2", "message-3")
        ]
        with psycopg.connect(url) as connection:
            connection.execute("DELETE FROM cs_sync_idempotency WHERE identity_key = ANY(%s)",
                               ([key, missing_key, *other_keys],))
        keys = list(client.scan_iter(match=f"*{tenant}*"))
        if keys:
            client.delete(*keys)


@pytest.mark.integration
def test_queue_rejection_only_releases_intent_when_no_task_is_possible() -> None:
    """任务缺失或载荷冲突须保留意图；明确的队列容量拒绝才允许其他模式重试。"""
    from src.customer_service.concurrency.coordinated_queue import CoordinatedQueue
    from src.customer_service.concurrency.queue import RedisTaskQueue
    from src.customer_service.concurrency.redis_store import RedisTaskStore
    from src.customer_service.concurrency.tasks import task_payload_fingerprint
    from src.customer_service.content_storage import PostgresSyncIdempotency
    from src.customer_service.schemas.chat import AnswerMode, ChatAnswer

    url = os.getenv("CUSTOMER_SERVICE_TEST_DATABASE_URL")
    redis_url = os.getenv("CUSTOMER_SERVICE_TEST_REDIS_URL")
    if not url or not redis_url:
        pytest.skip("未配置隔离 PostgreSQL 和 Redis 测试服务")
    psycopg = pytest.importorskip("psycopg")
    redis = pytest.importorskip("redis")
    migrate_content_storage(url)
    tenant = f"reject-{uuid4().hex}"
    client = redis.Redis.from_url(redis_url)
    store = RedisTaskStore(redis=client, task_ttl_seconds=60)
    queue = RedisTaskQueue(
        redis=client, store=store, max_global_queue_size=1, max_tenant_queue_size=1,
        queue_key=f"{tenant}:queue", processing_queue_key=f"{tenant}:processing",
        dead_letter_key=f"{tenant}:dead",
    )
    registry = PostgresSyncIdempotency(url)
    coordinated = CoordinatedQueue(queue, registry)
    keys = {name: make_idempotency_key(
        tenant_id=tenant, message="", locale="",
        extra_fields={"customer_id": "buyer", "conversation_id": "conversation",
                      "message_id": name},
    ) for name in ("missing", "conflict", "capacity")}
    fingerprint = task_payload_fingerprint("brand story", {}, "zh-CN")

    def payload(name):
        return dict(tenant_id=tenant, message="brand story", context={}, locale="zh-CN",
                    idempotency_key=keys[name])

    def generated():
        return ChatAnswer(answer="answer", answer_mode=AnswerMode.LLM, llm_used=True)

    try:
        client.setex(queue._idempotency_key(tenant, keys["missing"]), 60, "task_missing")
        assert coordinated.enqueue(**payload("missing")).status.value == "rejected"
        with pytest.raises(RuntimeError):
            registry.execute(key=keys["missing"], payload_hash=fingerprint, generate=generated)

        original = {**payload("conflict"), "message": "different message"}
        assert queue.enqueue(**original).status.value == "accepted"
        assert coordinated.enqueue(**payload("conflict")).status.value == "conflict"
        with pytest.raises(RuntimeError):
            registry.execute(key=keys["conflict"], payload_hash=fingerprint, generate=generated)

        rejection = coordinated.enqueue(**payload("capacity"))
        assert rejection.status.value == "rejected"
        assert rejection.reason == "global queue is full"
        answer, conflict = registry.execute(
            key=keys["capacity"], payload_hash=fingerprint, generate=generated
        )
        assert not conflict and answer.answer == "answer"
    finally:
        with psycopg.connect(url) as connection:
            connection.execute(
                "DELETE FROM cs_sync_idempotency WHERE identity_key = ANY(%s)",
                (list(keys.values()),),
            )
        redis_keys = list(client.scan_iter(match=f"*{tenant}*"))
        if redis_keys:
            client.delete(*redis_keys)


@pytest.mark.integration
def test_trusted_host_delivery_acknowledgement_is_durable_and_idempotent() -> None:
    """同步及排队结果须成功才能确认，重复确认和过期缓存不造成重复交付。"""
    from src.customer_service.core.config import ConcurrencyConfig, RedisConfig
    from src.customer_service.worker import build_worker

    url = os.getenv("CUSTOMER_SERVICE_TEST_DATABASE_URL")
    redis_url = os.getenv("CUSTOMER_SERVICE_TEST_REDIS_URL")
    if not url or not redis_url:
        pytest.skip("未配置隔离 PostgreSQL 和 Redis 测试服务")
    psycopg = pytest.importorskip("psycopg")
    redis = pytest.importorskip("redis")
    migrate_content_storage(url)
    tenant = f"delivery-{uuid4().hex}"
    config = AppConfig(
        service_token="test-token", hmac_secret="test-secret",
        content_storage=ContentStorageConfig(backend="postgres"),
        content_database_url=SecretStr(url), redis=RedisConfig(url=redis_url),
    )
    redis_client = redis.Redis.from_url(redis_url)
    sync = TestClient(create_app(config=config, redis=redis_client))
    queued_config = config.model_copy(update={"concurrency": ConcurrencyConfig(mode="redis_queue")})
    queued = TestClient(create_app(config=queued_config, redis=redis_client))
    headers = {"Authorization": "Bearer test-token"}
    identity = {"tenant_id": tenant, "customer_id": "buyer", "conversation_id": "conversation"}
    sync_body = {**identity, "message_id": "sync", "message": "brand story"}
    queue_body = {**identity, "message_id": "queue", "message": "brand story"}
    ids = ("sync", "queue", "cancel", "legacy")
    keys = [make_idempotency_key(
        tenant_id=tenant, message="", locale="",
        extra_fields={"customer_id": "buyer", "conversation_id": "conversation", "message_id": mid},
    ) for mid in ids]
    try:
        assert sync.post("/v1/chat", json=sync_body, headers=headers).status_code == 200
        sync_ack = {**identity, "message_id": "sync"}
        assert sync.post("/v1/delivery/ack", json=sync_ack).status_code == 401
        assert sync.post("/v1/delivery/ack", json={**sync_ack, "customer_id": "other"},
                         headers=headers).status_code == 404
        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(
                lambda _: sync.post("/v1/delivery/ack", json=sync_ack, headers=headers), range(4)
            ))
        assert all(item.status_code == 200 for item in responses)
        statuses = [item.json()["data"]["status"] for item in responses]
        assert statuses.count("acknowledged") == 1
        assert statuses.count("already_acknowledged") == 3
        with psycopg.connect(url) as connection:
            receipt = connection.execute(
                """SELECT r.expires_at <= s.created_at + interval '30 days'
                   FROM cs_delivery_receipts r JOIN cs_sync_idempotency s USING (identity_key)
                   WHERE r.identity_key = %s""", (keys[0],)
            ).fetchone()
            assert receipt[0] is True
            connection.execute(
                "DELETE FROM cs_sync_idempotency WHERE identity_key = %s", (keys[0],)
            )
        # 结果短期缓存消失后，确认记录仍阻止再次生成。
        assert sync.post("/v1/chat", json=sync_body, headers=headers).status_code == 503
        assert sync.post("/v1/delivery/ack", json=sync_ack, headers=headers).json()["data"][
            "status"
        ] == "already_acknowledged"
        assert sync.post("/v1/chat", json={**sync_body, "message": "different"},
                         headers=headers).status_code == 409

        response = queued.post("/v1/chat", json=queue_body, headers=headers)
        task_id = response.json()["data"]["task_id"]
        queue_ack = {**identity, "message_id": "queue", "task_id": task_id}
        assert queued.post("/v1/delivery/ack", json=queue_ack, headers=headers).status_code == 409
        assert queued.post("/v1/delivery/ack", json={**queue_ack, "task_id": "other"},
                           headers=headers).status_code == 409
        worker = build_worker(config=queued_config, redis=redis_client)
        assert worker.run_once().value == "processed"
        assert queued.post("/v1/delivery/ack", json=queue_ack, headers=headers).json()["data"][
            "status"
        ] == "acknowledged"
        assert queued.post("/v1/delivery/ack", json=queue_ack, headers=headers).json()["data"][
            "status"
        ] == "already_acknowledged"
        assert queued.post("/v1/delivery/ack", json={**queue_ack, "task_id": "other"},
                           headers=headers).status_code == 409

        # 已取消的任务不能被宿主确认交付。
        cancelled_body = {**identity, "message_id": "cancel", "message": "brand story"}
        cancelled = queued.post("/v1/chat", json=cancelled_body, headers=headers)
        cancelled_id = cancelled.json()["data"]["task_id"]
        cancelled_ack = {**identity, "message_id": "cancel", "task_id": cancelled_id}
        assert queued.post(
            f"/v1/tasks/{cancelled_id}/cancel", params={"tenant_id": tenant}, headers=headers
        ).json()["data"]["status"] == "cancelled"
        cancelled_response = queued.post("/v1/delivery/ack", json=cancelled_ack, headers=headers)
        assert cancelled_response.status_code == 409
        cancelled_worker = build_worker(config=queued_config, redis=redis_client)
        assert cancelled_worker.run_once().value == "cancelled"

        # 旧数据缺少可证明的创建时间时，不能猜测 30 天保留期限。
        legacy_body = {**identity, "message_id": "legacy", "message": "brand story"}
        assert sync.post("/v1/chat", json=legacy_body, headers=headers).status_code == 200
        with psycopg.connect(url) as connection:
            connection.execute(
                "UPDATE cs_sync_idempotency SET created_at = NULL WHERE identity_key = %s",
                (keys[3],),
            )
            connection.execute(
                "UPDATE cs_delivery_receipts SET expires_at = now() - interval '1 second' "
                "WHERE identity_key = %s", (keys[0],)
            )
        legacy_ack = {**identity, "message_id": "legacy"}
        assert sync.post("/v1/delivery/ack", json=legacy_ack, headers=headers).status_code == 410
        from src.customer_service.content_storage import PostgresSyncIdempotency

        PostgresSyncIdempotency(url).cleanup_expired()
        with psycopg.connect(url) as connection:
            remaining = connection.execute(
                "SELECT identity_key FROM cs_delivery_receipts WHERE identity_key = ANY(%s)",
                (keys,),
            ).fetchall()
        assert {row[0] for row in remaining} == {keys[1]}
    finally:
        with psycopg.connect(url) as connection:
            connection.execute(
                "DELETE FROM cs_delivery_receipts WHERE identity_key = ANY(%s)", (keys,)
            )
            connection.execute(
                "DELETE FROM cs_sync_idempotency WHERE identity_key = ANY(%s)", (keys,)
            )
        redis_keys = list(redis_client.scan_iter(match=f"*{tenant}*"))
        if redis_keys:
            redis_client.delete(*redis_keys)
