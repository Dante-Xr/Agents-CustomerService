"""P0：真实 PostgreSQL 跨进程共享知识及模板的集成测试。"""

from __future__ import annotations

import os
import subprocess
import sys
from unittest.mock import patch
from uuid import uuid4

import pytest
from pydantic import SecretStr

from src.customer_service.content_storage import (
    PostgresKnowledgeRepository,
    PostgresTemplateRepository,
    migrate_content_storage,
)
from src.customer_service.core.config import AppConfig, ContentStorageConfig
from src.customer_service.runtime import build_customer_agent


@pytest.mark.integration
def test_shared_postgres_content_visible_across_processes_and_tenants() -> None:
    """独立写入进程发布与归档内容后，两个运行时及租户边界立即生效。"""
    database_url = os.getenv("CUSTOMER_SERVICE_TEST_DATABASE_URL")
    redis_url = os.getenv("CUSTOMER_SERVICE_TEST_REDIS_URL")
    if not database_url or not redis_url:
        pytest.skip("显式测试数据库和 Redis 未配置")
    psycopg = pytest.importorskip("psycopg")
    redis = pytest.importorskip("redis")
    tenant = f"p0-content-{uuid4().hex}"
    migrate_content_storage(database_url)
    migrate_content_storage(database_url)  # 重复迁移不能破坏已有数据。
    config = AppConfig(
        service_token="test", hmac_secret="test",
        content_storage=ContentStorageConfig(backend="postgres"),
        content_database_url=SecretStr(database_url),
    )
    api_agent = build_customer_agent(config=config)
    worker_agent = build_customer_agent(config=config)
    redis_client = redis.Redis.from_url(redis_url)
    script = """
import os
from src.customer_service.content_storage import PostgresKnowledgeRepository
from src.customer_service.knowledge.service import KnowledgeService
s = KnowledgeService(PostgresKnowledgeRepository(os.environ['P0_TEST_DSN']))
entry = s.create_entry(tenant_id=os.environ['P0_TEST_TENANT'],
                       title='brand story', content='shared knowledge')
s.publish_entry(tenant_id=entry.tenant_id, entry_id=entry.id)
"""
    try:
        subprocess.run(
            [sys.executable, "-c", script], check=True,
            env={**os.environ, "P0_TEST_DSN": database_url, "P0_TEST_TENANT": tenant},
            capture_output=True,
        )
        for agent in (api_agent, worker_agent):
            result = agent.chat(tenant_id=tenant, message="brand story")
            assert result.answer_mode.value == "knowledge"
            assert result.answer == "shared knowledge"
        other_result = worker_agent.chat(tenant_id=tenant + "-other", message="brand story")
        assert other_result.answer_mode.value == "llm"

        # 使用真实 API 和 Redis Worker 装配路径读取跨进程写入的知识。
        from fastapi.testclient import TestClient

        from src.customer_service.main import create_app
        from src.customer_service.worker import build_worker

        response = TestClient(create_app(config=config)).post(
            "/v1/chat", headers={"Authorization": "Bearer test"},
            json={"tenant_id": tenant, "message": "brand story"},
        )
        assert response.status_code == 200
        assert response.json()["data"]["answer"] == "shared knowledge"
        worker = build_worker(config=config, redis=redis_client)
        worker.queue.queue_key = f"{tenant}:queue"
        worker.queue.processing_queue_key = f"{tenant}:processing"
        worker.queue.dead_letter_key = f"{tenant}:dead"
        decision = worker.queue.enqueue(
            tenant_id=tenant, message="brand story", context={}, idempotency_key=tenant,
        )
        assert worker.run_once().value == "processed"
        result = worker.store.get_result(tenant_id=tenant, task_id=decision.task_id)
        assert result.answer == "shared knowledge"

        # 新建运行时直接发布模板，已启动的两个实例必须读取最新状态。
        service = build_customer_agent(config=config).template_service
        from src.customer_service.templates.models import TemplateType

        template = service.create_template(
            tenant_id=tenant, locale="zh-CN", intent="llm_required",
            template_type=TemplateType.EXACT_REPLY, content="shared template",
            required_fields=set(), fallback_content="fallback",
        )
        service.publish_template(template.id)
        for agent in (api_agent, worker_agent):
            assert agent.chat(tenant_id=tenant, message="brand story").answer == "shared template"
        service.archive_template(template.id)
        archived_result = worker_agent.chat(tenant_id=tenant, message="brand story")
        assert archived_result.answer == "shared knowledge"
        with patch("src.customer_service.content_storage._connect", side_effect=OSError):
            with pytest.raises(OSError):
                api_agent.chat(tenant_id=tenant, message="brand story")

        knowledge = PostgresKnowledgeRepository(database_url)
        entry = knowledge.list_by_tenant(tenant)[0]
        assert knowledge.get(tenant + "-other", entry.id) is None
        templates = PostgresTemplateRepository(database_url)
        with pytest.raises(ValueError, match="tenant"):
            templates.save(template.model_copy(update={"tenant_id": tenant + "-other"}))
    finally:
        keys = list(redis_client.scan_iter(match=f"*{tenant}*"))
        if keys:
            redis_client.delete(*keys)
        with psycopg.connect(database_url) as connection:
            connection.execute("DELETE FROM cs_knowledge_entries WHERE tenant_id = %s", (tenant,))
            connection.execute("DELETE FROM cs_reply_templates WHERE tenant_id = %s", (tenant,))
