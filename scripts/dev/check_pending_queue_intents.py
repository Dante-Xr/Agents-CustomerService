"""只读检查未确认入队意图；不输出连接串、身份或聊天内容。"""

from __future__ import annotations

import json
import sys

from src.customer_service.content_storage import PostgresSyncIdempotency
from src.customer_service.core.config import load_config


def main() -> int:
    """通过现有项目配置连接数据库，输出可用于运维检查的聚合统计。"""
    try:
        config = load_config()
        if config.content_storage.backend != "postgres" or config.content_database_url is None:
            print("需要配置 PostgreSQL 内容存储。", file=sys.stderr)
            return 2
        registry = PostgresSyncIdempotency(config.content_database_url.get_secret_value())
        print(json.dumps(registry.pending_queue_summary(), ensure_ascii=False))
        return 0
    except Exception:
        # 数据库错误可能含连接串，不输出异常文本。
        print("待对账意图检查失败，请检查数据库连接和迁移。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
