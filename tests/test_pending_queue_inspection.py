"""待对账意图运维检查的输出和错误处理。"""

from types import SimpleNamespace

from pydantic import SecretStr

from scripts.dev import check_pending_queue_intents


def test_pending_inspection_reports_counts_without_secrets(monkeypatch, capsys) -> None:
    """只输出汇总结果；数据库异常不能泄露连接串。"""
    config = SimpleNamespace(
        content_storage=SimpleNamespace(backend="postgres"),
        content_database_url=SecretStr("postgresql://private-secret"),
    )
    monkeypatch.setattr(check_pending_queue_intents, "load_config", lambda: config)

    class Registry:
        def __init__(self, url):
            assert url == "postgresql://private-secret"

        def pending_queue_summary(self):
            return {"pending": 2, "expired": 1, "unknown_created_at": 0,
                    "oldest_created_at": None}

    monkeypatch.setattr(check_pending_queue_intents, "PostgresSyncIdempotency", Registry)
    assert check_pending_queue_intents.main() == 0
    output = capsys.readouterr()
    assert '"pending": 2' in output.out
    assert "private-secret" not in output.out + output.err

    def fail(_url):
        raise RuntimeError("postgresql://private-secret")

    monkeypatch.setattr(check_pending_queue_intents, "PostgresSyncIdempotency", fail)
    assert check_pending_queue_intents.main() == 1
    output = capsys.readouterr()
    assert "private-secret" not in output.out + output.err
