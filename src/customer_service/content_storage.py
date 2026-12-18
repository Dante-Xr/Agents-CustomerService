"""PostgreSQL 知识与模板仓库；迁移由部署步骤显式执行。"""

from __future__ import annotations

from src.customer_service.knowledge.models import KnowledgeEntry
from src.customer_service.templates.models import ReplyTemplate


def _connect(database_url: str):
    """按操作建立连接，避免 API 和 Worker 跨进程共享连接对象。"""
    import psycopg

    return psycopg.connect(database_url, connect_timeout=5)


def migrate_content_storage(database_url: str) -> None:
    """建立 P0 所需的独立内容表；不会修改或清理已有数据。"""
    with _connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """CREATE TABLE IF NOT EXISTS cs_knowledge_entries (
                    tenant_id TEXT NOT NULL,
                    id TEXT NOT NULL,
                    payload JSONB NOT NULL,
                    sequence BIGINT GENERATED ALWAYS AS IDENTITY,
                    PRIMARY KEY (tenant_id, id)
                )"""
            )
            cursor.execute(
                """CREATE TABLE IF NOT EXISTS cs_reply_templates (
                    id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    payload JSONB NOT NULL,
                    sequence BIGINT GENERATED ALWAYS AS IDENTITY
                )"""
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS cs_reply_templates_tenant_idx "
                "ON cs_reply_templates (tenant_id, sequence)"
            )
            cursor.execute(
                """CREATE TABLE IF NOT EXISTS cs_sync_idempotency (
                    identity_key TEXT PRIMARY KEY,
                    payload_hash TEXT NOT NULL,
                    response JSONB NOT NULL,
                    expires_at TIMESTAMPTZ NOT NULL
                )"""
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS cs_sync_idempotency_expiry_idx "
                "ON cs_sync_idempotency (expires_at)"
            )
            cursor.execute(
                "ALTER TABLE cs_sync_idempotency ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ"
            )
            # 旧记录保留空值，不猜测创建时间；无可靠时间时不能生成 30 天确认记录。
            cursor.execute(
                "ALTER TABLE cs_sync_idempotency ALTER COLUMN created_at "
                "SET DEFAULT clock_timestamp()"
            )
            cursor.execute(
                """CREATE TABLE IF NOT EXISTS cs_delivery_receipts (
                    identity_key TEXT PRIMARY KEY,
                    payload_hash TEXT NOT NULL,
                    task_id TEXT,
                    acknowledged_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
                    expires_at TIMESTAMPTZ NOT NULL
                )"""
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS cs_delivery_receipts_expiry_idx "
                "ON cs_delivery_receipts (expires_at)"
            )


class PostgresSyncIdempotency:
    """跨进程同步请求去重；调用者须在事务提交后才返回答案。"""

    def __init__(self, database_url: str, ttl_seconds: int = 3600) -> None:
        self._database_url = database_url
        self._ttl_seconds = ttl_seconds

    def execute(self, *, key: str, payload_hash: str, generate):
        """同标识串行运行；不同载荷返回冲突，不泄露已有结果。"""
        from src.customer_service.schemas.chat import ChatAnswer

        data, conflict = self._coordinate(
            key=key, payload_hash=payload_hash, mode="sync",
            generate=lambda: generate().model_dump(mode="json"),
        )
        return (None, True) if conflict else (ChatAnswer.model_validate(data), False)

    def execute_queue(self, *, key: str, payload_hash: str, generate, reconcile=None,
                      candidate_mode: bool = False):
        """入队前持久记录意图；恢复只能复用有证据的原任务。"""
        from dataclasses import asdict

        from src.customer_service.concurrency.queue import QueueDecision, QueueStatus

        def lookup(candidate):
            result = reconcile(candidate) if candidate_mode else reconcile()
            return asdict(result) if result is not None else None

        data, conflict = self._coordinate(
            key=key, payload_hash=payload_hash, mode="queue",
            generate=lambda candidate: asdict(
                generate(candidate) if candidate_mode else generate()
            ),
            reconcile=lookup if reconcile is not None else None,
            candidate_mode=candidate_mode,
        )
        if conflict:
            return QueueDecision.conflict()
        data["status"] = QueueStatus(data["status"])
        return QueueDecision(**data)

    def _coordinate(self, *, key: str, payload_hash: str, mode: str, generate, reconcile=None,
                    candidate_mode: bool = False):
        """以会话锁跨提交保护意图；不确定入队结果时禁止切到同步模式。"""
        from psycopg.types.json import Jsonb

        with _connect(self._database_url) as connection:
            connection.execute("SET lock_timeout = '30s'")
            connection.execute("SELECT pg_advisory_lock(hashtextextended(%s, 0))", (key,))
            connection.commit()
            connection.execute(
                "DELETE FROM cs_sync_idempotency WHERE identity_key = %s "
                "AND expires_at <= clock_timestamp() "
                "AND NOT (COALESCE(response->>'_p0_mode', '') = 'queue' "
                "AND COALESCE(response->>'state', '') = 'pending')",
                (key,),
            )
            row = connection.execute(
                "SELECT payload_hash, response FROM cs_sync_idempotency WHERE identity_key = %s",
                (key,),
            ).fetchone()
            receipt = connection.execute(
                "SELECT payload_hash FROM cs_delivery_receipts "
                "WHERE identity_key = %s AND expires_at > clock_timestamp()", (key,)
            ).fetchone()
            if receipt and receipt[0] != payload_hash:
                return None, True
            if receipt and not row:
                # 已确认结果的短期缓存已过期；不能重新生成同一消息。
                raise RuntimeError("delivered result is no longer available")
            if row and row[0] != payload_hash:
                return None, True
            record = row[1] if row else None
            # 兼容此前直接存储的同步 ChatAnswer。
            if record is not None and "_p0_mode" not in record:
                record = {"_p0_mode": "sync", "state": "complete", "data": record}
            if (
                record and record["_p0_mode"] == "queue" and record["state"] == "pending"
            ):
                # Redis 可能在期限内被清空或淘汰；不能根据意图时间推断映射仍存在。
                recovered = (
                    reconcile(record.get("candidate_task_id"))
                    if mode == "queue" and reconcile is not None else None
                )
                if (
                    recovered is None or recovered.get("status") != "accepted"
                    or not recovered.get("task_id")
                ):
                    raise RuntimeError("queue intent requires reconciliation")
                connection.execute(
                    """UPDATE cs_sync_idempotency SET response = %s,
                       expires_at = clock_timestamp() + make_interval(secs => %s)
                       WHERE identity_key = %s""",
                    (Jsonb({"_p0_mode": "queue", "state": "complete", "data": recovered}),
                     self._ttl_seconds, key),
                )
                connection.commit()
                return recovered, False
            if record and record["_p0_mode"] != mode:
                if record["state"] == "complete" and record["_p0_mode"] == "sync":
                    # 同步结果已提交时，队列模式可以直接复用该答案。
                    return {"status": "accepted", "task_id": None, "queue_position": 0,
                            "reason": None, "retry_after_seconds": None,
                            "direct_reply": record["data"]}, False
                if record["state"] == "complete" and record["_p0_mode"] == "queue":
                    direct = record["data"].get("direct_reply")
                    if direct is not None:
                        return direct, False
                # 未确认入队或已有排队任务时，不可用另一模式重复生成。
                raise RuntimeError("message is bound to another processing mode")
            if record and record["state"] == "complete":
                return record["data"], False
            if not record:
                pending = {"_p0_mode": mode, "state": "pending"}
                if candidate_mode:
                    from uuid import uuid4

                    pending["candidate_task_id"] = f"task_{uuid4().hex}"
                connection.execute(
                    """INSERT INTO cs_sync_idempotency
                       (identity_key, payload_hash, response, expires_at)
                       VALUES (%s, %s, %s, clock_timestamp() + make_interval(secs => %s))""",
                    (key, payload_hash, Jsonb(pending), self._ttl_seconds),
                )
                record = pending
            # 入队前提交意图：即使 Redis 已写入后连接丢失，也不能切模式重做。
            connection.commit()
            data = generate(record.get("candidate_task_id")) if mode == "queue" else generate()
            if (
                mode == "queue" and data["status"] == "rejected"
                and data.get("reason") in {"global queue is full", "tenant queue is full"}
            ):
                # 仅原子容量拒绝能证明本次未入队；冲突和任务缺失仍需对账。
                connection.execute(
                    "DELETE FROM cs_sync_idempotency WHERE identity_key = %s", (key,)
                )
            elif mode == "queue" and data["status"] != "accepted":
                # 保留 pending，防止切换同步模式后绕过已有 Redis 映射。
                pass
            else:
                result = connection.execute(
                    """UPDATE cs_sync_idempotency SET response = %s,
                       expires_at = clock_timestamp() + make_interval(secs => %s)
                       WHERE identity_key = %s""",
                    (Jsonb({"_p0_mode": mode, "state": "complete", "data": data}),
                     self._ttl_seconds, key),
                )
                if result.rowcount != 1:
                    raise RuntimeError("message intent expired before completion")
            connection.commit()
            return data, False

    def cleanup_expired(self) -> int:
        """删除过期结果；限制执行时间，故障时由后台任务下轮重试。"""
        with _connect(self._database_url) as connection:
            connection.execute("SET LOCAL statement_timeout = '5s'")
            result = connection.execute(
                """DELETE FROM cs_sync_idempotency WHERE expires_at <= clock_timestamp()
                   AND NOT (COALESCE(response->>'_p0_mode', '') = 'queue'
                            AND COALESCE(response->>'state', '') = 'pending')
                   AND pg_try_advisory_xact_lock(hashtextextended(identity_key, 0))"""
            )
            connection.execute(
                """DELETE FROM cs_delivery_receipts WHERE expires_at <= clock_timestamp()
                   AND pg_try_advisory_xact_lock(hashtextextended(identity_key, 0))"""
            )
            return result.rowcount

    def pending_queue_summary(self) -> dict:
        """统计待对账意图，不读取顾客身份、消息正文或载荷摘要。"""
        with _connect(self._database_url) as connection:
            connection.execute("SET LOCAL statement_timeout = '5s'")
            row = connection.execute(
                """SELECT count(*),
                          count(*) FILTER (WHERE expires_at <= clock_timestamp()),
                          count(*) FILTER (WHERE created_at IS NULL),
                          min(created_at)
                   FROM cs_sync_idempotency
                   WHERE response->>'_p0_mode' = 'queue'
                     AND response->>'state' = 'pending'"""
            ).fetchone()
            return {
                "pending": row[0], "expired": row[1], "unknown_created_at": row[2],
                "oldest_created_at": row[3].isoformat() if row[3] is not None else None,
            }

    def acknowledge_delivery(self, *, key: str, task_id: str | None, verify_task) -> str:
        """由可信宿主确认已持久交付；重复确认可安全重试。"""
        with _connect(self._database_url) as connection:
            connection.execute("SET LOCAL lock_timeout = '30s'")
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))
            receipt = connection.execute(
                "SELECT task_id FROM cs_delivery_receipts "
                "WHERE identity_key = %s AND expires_at > clock_timestamp()", (key,)
            ).fetchone()
            if receipt:
                return "already_acknowledged" if receipt[0] == task_id else "conflict"
            row = connection.execute(
                """SELECT payload_hash, response, created_at FROM cs_sync_idempotency
                   WHERE identity_key = %s AND expires_at > clock_timestamp()""", (key,)
            ).fetchone()
            if row is None:
                return "not_found"
            if row[2] is None:
                return "expired"
            record = row[1]
            if "_p0_mode" not in record:
                record = {"_p0_mode": "sync", "state": "complete", "data": record}
            if record["state"] != "complete":
                return "not_ready"
            data = record["data"]
            expected_task = (
                data.get("task_id")
                if record["_p0_mode"] == "queue" and data.get("direct_reply") is None
                else None
            )
            if (
                record["_p0_mode"] == "queue" and data.get("direct_reply") is None
                and not expected_task
            ):
                return "not_ready"
            if task_id != expected_task:
                return "conflict"
            if expected_task is not None and not verify_task(expected_task):
                return "not_ready"
            inserted = connection.execute(
                """INSERT INTO cs_delivery_receipts
                   (identity_key, payload_hash, task_id, expires_at)
                   SELECT %s, %s, %s, %s + interval '30 days'
                   WHERE %s + interval '30 days' > clock_timestamp()
                   ON CONFLICT (identity_key) DO UPDATE SET payload_hash = EXCLUDED.payload_hash,
                       task_id = EXCLUDED.task_id, acknowledged_at = clock_timestamp(),
                       expires_at = EXCLUDED.expires_at
                   WHERE cs_delivery_receipts.expires_at <= clock_timestamp()
                   RETURNING identity_key""",
                (key, row[0], task_id, row[2], row[2]),
            ).fetchone()
            return "acknowledged" if inserted else "expired"


class PostgresKnowledgeRepository:
    """按租户隔离的持久知识条目。"""

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def save(self, entry: KnowledgeEntry) -> KnowledgeEntry:
        from psycopg.types.json import Jsonb

        with _connect(self._database_url) as connection:
            connection.execute(
                """INSERT INTO cs_knowledge_entries (tenant_id, id, payload)
                   VALUES (%s, %s, %s)
                   ON CONFLICT (tenant_id, id) DO UPDATE SET payload = EXCLUDED.payload""",
                (entry.tenant_id, entry.id, Jsonb(entry.model_dump(mode="json"))),
            )
        return entry

    def get(self, tenant_id: str, entry_id: str) -> KnowledgeEntry | None:
        with _connect(self._database_url) as connection:
            row = connection.execute(
                "SELECT payload FROM cs_knowledge_entries WHERE tenant_id = %s AND id = %s",
                (tenant_id, entry_id),
            ).fetchone()
        return KnowledgeEntry.model_validate(row[0]) if row else None

    def list_by_tenant(self, tenant_id: str) -> list[KnowledgeEntry]:
        with _connect(self._database_url) as connection:
            rows = connection.execute(
                "SELECT payload FROM cs_knowledge_entries WHERE tenant_id = %s ORDER BY sequence",
                (tenant_id,),
            ).fetchall()
        return [KnowledgeEntry.model_validate(row[0]) for row in rows]


class PostgresTemplateRepository:
    """可跨进程读取的模板仓库；更新时不允许改变租户归属。"""

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def save(self, template: ReplyTemplate) -> ReplyTemplate:
        from psycopg.types.json import Jsonb

        with _connect(self._database_url) as connection:
            result = connection.execute(
                """INSERT INTO cs_reply_templates (id, tenant_id, payload)
                   VALUES (%s, %s, %s)
                   ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload
                   WHERE cs_reply_templates.tenant_id = EXCLUDED.tenant_id
                   RETURNING id""",
                (template.id, template.tenant_id, Jsonb(template.model_dump(mode="json"))),
            ).fetchone()
            if result is None:
                raise ValueError("template tenant cannot be changed")
        return template

    def get(self, template_id: str) -> ReplyTemplate | None:
        with _connect(self._database_url) as connection:
            row = connection.execute(
                "SELECT payload FROM cs_reply_templates WHERE id = %s", (template_id,)
            ).fetchone()
        return ReplyTemplate.model_validate(row[0]) if row else None

    def list_by_tenant(self, tenant_id: str) -> list[ReplyTemplate]:
        with _connect(self._database_url) as connection:
            rows = connection.execute(
                "SELECT payload FROM cs_reply_templates WHERE tenant_id = %s ORDER BY sequence",
                (tenant_id,),
            ).fetchall()
        return [ReplyTemplate.model_validate(row[0]) for row in rows]


def main() -> None:
    """从项目配置读取受保护地址，供部署时执行一次迁移。"""
    from src.customer_service.core.config import load_config

    config = load_config()
    if config.content_storage.backend != "postgres" or config.content_database_url is None:
        raise RuntimeError("content storage must be configured for PostgreSQL")
    migrate_content_storage(config.content_database_url.get_secret_value())


if __name__ == "__main__":
    main()
