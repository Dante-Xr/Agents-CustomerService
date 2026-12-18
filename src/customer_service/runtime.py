"""生产运行时依赖装配，供 API 与 Worker 共用。"""

from __future__ import annotations

from src.customer_service.content_storage import (
    PostgresKnowledgeRepository,
    PostgresTemplateRepository,
)
from src.customer_service.core.config import AppConfig
from src.customer_service.knowledge.repository import InMemoryKnowledgeRepository
from src.customer_service.knowledge.service import KnowledgeService
from src.customer_service.llm.factory import create_chat_model
from src.customer_service.service.customer_agent import CustomerAgent
from src.customer_service.templates.service import InMemoryTemplateRepository, TemplateService


def build_customer_agent(*, config: AppConfig) -> CustomerAgent:
    """从同一份应用配置装配对话编排依赖。

    PostgreSQL 模式使用相同的持久化仓库；内存模式仅适合单进程开发。
    """
    database_url = None
    if config.content_storage.backend == "postgres":
        if (
            config.content_database_url is None
            or not config.content_database_url.get_secret_value().strip()
        ):
            raise ValueError("PostgreSQL content storage requires a database URL")
        database_url = config.content_database_url.get_secret_value()

    template_service = None
    if config.templates.exact_reply_enabled:
        template_service = TemplateService(
            repository=(
                PostgresTemplateRepository(database_url)
                if database_url is not None
                else InMemoryTemplateRepository()
            ),
            allowlist_fields=set(config.security.allowlist_fields),
            denylist_fields=set(config.security.denylist_fields),
        )

    knowledge_service = None
    if config.knowledge.local_enabled:
        knowledge_service = KnowledgeService(
            repository=(
                PostgresKnowledgeRepository(database_url)
                if database_url is not None
                else InMemoryKnowledgeRepository()
            )
        )

    return CustomerAgent(
        # API 和 Worker 均使用配置加载器解析的项目密钥，不修改全局环境。
        llm=create_chat_model(
            config.llm,
            api_key=config.llm_api_key.get_secret_value() if config.llm_api_key else None,
        ),
        template_service=template_service,
        knowledge_service=knowledge_service,
    )
