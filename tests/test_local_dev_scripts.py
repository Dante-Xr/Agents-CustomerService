from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = ROOT / "scripts" / "dev"
LOCAL_DEV_DOC = ROOT / "doc" / "documents" / "CustomerService-v0.2.1-local-dev-without-docker.md"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_local_dev_scripts_exist() -> None:
    expected = {
        "check_redis.ps1",
        "start_api.ps1",
        "start_worker.ps1",
        "start_local_dev.ps1",
        "smoke_chat.ps1",
    }
    assert {path.name for path in SCRIPT_DIR.glob("*.ps1")} >= expected


def test_check_redis_script_checks_cli_and_ping() -> None:
    content = read_text(SCRIPT_DIR / "check_redis.ps1")

    assert "redis-cli" in content
    assert "ping" in content.lower()
    assert "Redis is available" in content
    assert "concurrency.mode: disabled" in content


def test_start_api_uses_production_app_entry() -> None:
    content = read_text(SCRIPT_DIR / "start_api.ps1")
    command = (
        "python -m uvicorn src.customer_service.production:app "
        "--host 127.0.0.1 --port 8001 --reload"
    )

    assert "CUSTOMER_SERVICE_CONFIG_FILE" in content
    assert "CUSTOMER_SERVICE_REDIS_URL" in content
    assert command in content


def test_start_worker_uses_worker_module_entry() -> None:
    content = read_text(SCRIPT_DIR / "start_worker.ps1")

    assert "CUSTOMER_SERVICE_CONFIG_FILE" in content
    assert "CUSTOMER_SERVICE_REDIS_URL" in content
    assert "python -m src.customer_service.worker" in content


def test_start_local_dev_launches_api_and_worker_after_redis_check() -> None:
    content = read_text(SCRIPT_DIR / "start_local_dev.ps1")

    assert "check_redis.ps1" in content
    assert "Start-Process" in content
    assert "start_api.ps1" in content
    assert "start_worker.ps1" in content


def test_smoke_chat_checks_health_chat_and_metrics() -> None:
    content = read_text(SCRIPT_DIR / "smoke_chat.ps1")

    assert "/health" in content
    assert "/v1/chat" in content
    assert "/v1/metrics/concurrency" in content
    assert "queued" in content
    assert "queue_length" in content


def test_smoke_chat_uses_data_field_path() -> None:
    """v0.2.2: ?? smoke ??? { success, data } ????? .data ???????"""
    content = read_text(SCRIPT_DIR / "smoke_chat.ps1")

    assert ".data.answer_mode" in content
    assert ".data.queue_length" in content
    assert ".data" in content


def test_readme_documents_non_docker_local_startup() -> None:
    content = read_text(ROOT / "README.md")

    assert "本机 Python（开发推荐）" in content
    assert "pip install -e ." in content
    assert "python -m uvicorn src.customer_service.main:app" in content


def test_local_dev_document_explains_docker_is_optional() -> None:
    content = read_text(LOCAL_DEV_DOC)

    assert "Docker Desktop 不可用时继续开发" in content
    assert "pip install -e ." in content
    assert "pip install -e ." in content
    assert r".\scripts\dev\check_redis.ps1" in content
