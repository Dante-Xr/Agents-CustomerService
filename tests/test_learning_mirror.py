"""
?????2026-05-31
????v0.2.0
??????? 26 - ?????????????
?????
1. ?? v0.2.0 ?????????????
2. ???????????????
3. ???????????????
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

V020_MODULES = [
    "customer_service/api/chat.py",
    "customer_service/api/metrics.py",
    "customer_service/api/tasks.py",
    "customer_service/concurrency/degradation.py",
    "customer_service/concurrency/limiters.py",
    "customer_service/concurrency/queue.py",
    "customer_service/concurrency/redis_client.py",
    "customer_service/concurrency/task_store.py",
    "customer_service/concurrency/tasks.py",
    "customer_service/concurrency/worker.py",
    "customer_service/core/config.py",
    "customer_service/schemas/chat.py",
    "customer_service/service/customer_agent.py",
    "customer_service/worker.py",
]


def test_v020_modules_have_learning_mirror_files() -> None:
    """v0.2.0 ???????????????????"""
    for relative_path in V020_MODULES:
        assert (ROOT / "learning-code" / relative_path).exists(), relative_path


def test_learning_mirror_contains_high_concurrency_explanations() -> None:
    """??????? async?Redis?queue?worker ? limiter?"""
    mirror_text = chr(10).join(
        (ROOT / "learning-code" / relative_path).read_text(encoding="utf-8")
        for relative_path in V020_MODULES
    )

    for keyword in ["async", "Redis", "queue", "worker", "limiter", "v0.2.0"]:
        assert keyword in mirror_text


def test_high_concurrency_learning_note_contains_debugging_and_common_errors() -> None:
    """?????????????????????"""
    note = (
        ROOT / "doc/documents/learning-notes/phase-14-high-concurrency-architecture.md"
    ).read_text(encoding="utf-8")

    for keyword in [
        "15",
        "25",
        "async",
        "Redis",
        "worker",
        "RATE_LIMITED",
        "pytest",
        "ruff",
        "100000 RPS",
        "local_queue_simulation.py",
    ]:
        assert keyword in note
