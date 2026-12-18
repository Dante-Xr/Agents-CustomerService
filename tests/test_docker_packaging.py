"""
开发日期：2026-05-30
版本号：v0.2.0
关联任务：阶段 14 - 修正运行入口和 Docker 文档遗留
功能变化：
1. 更新 Docker 静态测试，要求容器入口使用 src.customer_service.main:app。
2. 更新 README 启动命令测试，避免继续引用 app.main:app。
3. 保留 Docker build、compose 和 pyproject 静态检查。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_text(relative_path: str) -> str:
    """读取项目根目录下的文本文件。"""
    return (ROOT / relative_path).read_text(encoding="utf-8-sig")


def test_dockerfile_runs_customer_service_with_src_uvicorn_entry() -> None:
    """Dockerfile 应使用 src.customer_service.main:app 作为生产入口。"""
    dockerfile = read_text("Dockerfile")

    assert "python:3.11-slim" in dockerfile
    assert "pip install" in dockerfile
    assert "uvicorn" in dockerfile
    assert "src.customer_service.production:app" in dockerfile
    assert "app.main:app" not in dockerfile
    assert "8001" in dockerfile


def test_dockerignore_excludes_learning_and_local_files() -> None:
    """Docker build context 不应包含学习镜像和本地敏感文件。"""
    dockerignore = read_text(".dockerignore")

    assert "learning-code/" in dockerignore
    assert "__pycache__/" in dockerignore
    assert ".env" in dockerignore
    assert ".git/" in dockerignore


def test_docker_compose_example_documents_service_port_and_env() -> None:
    """docker-compose ????? Redis?API?worker ??? Redis ???"""
    compose = read_text("docker-compose.example.yml")

    assert "redis:" in compose
    assert "api:" in compose
    assert "worker:" in compose
    assert "8001:8001" in compose
    assert ".env" in compose
    assert "CUSTOMER_SERVICE_CONFIG_FILE" in compose
    assert "CUSTOMER_SERVICE_REDIS_URL: redis://:${REDIS_PASSWORD" in compose
    assert "ports:" not in compose.split("  api:", maxsplit=1)[0]
    assert "python -m src.customer_service.worker" in compose


def test_readme_contains_src_entry_and_docker_start_commands() -> None:
    """README 应使用 src 入口，并保留 Docker 启动说明。"""
    readme = read_text("README.md")

    assert "python -m uvicorn src.customer_service.production:app" in readme
    assert "uvicorn app.main:app --port 8001" not in readme
    assert "docker build -t customer-service-agent" in readme
    assert "docker compose -f docker-compose.example.yml up" in readme


def test_pyproject_declares_build_backend_for_container_install() -> None:
    """pyproject 应声明构建后端，保证容器内 pip install . 可用。"""
    pyproject = read_text("pyproject.toml")

    assert "[build-system]" in pyproject
    assert "setuptools.build_meta" in pyproject
