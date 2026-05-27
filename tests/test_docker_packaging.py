"""
?????2026-05-27
????v0.1.0
??????? 11 - Docker ??
?????
1. ?? Dockerfile ???????
2. ?? docker-compose.example.yml ???????
3. ?? .dockerignore ? README ???????????
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_text(relative_path: str) -> str:
    """??????????????"""
    return (ROOT / relative_path).read_text(encoding="utf-8-sig")


def test_dockerfile_runs_customer_service_with_uvicorn() -> None:
    """Dockerfile ???????????? app.main:app?"""
    dockerfile = read_text("Dockerfile")

    assert "python:3.11-slim" in dockerfile
    assert "pip install" in dockerfile
    assert "uvicorn" in dockerfile
    assert "app.main:app" in dockerfile
    assert "8001" in dockerfile


def test_dockerignore_excludes_learning_and_local_files() -> None:
    """Docker ???????????????????????"""
    dockerignore = read_text(".dockerignore")

    assert "learning-code/" in dockerignore
    assert "__pycache__/" in dockerignore
    assert ".env" in dockerignore
    assert ".git/" in dockerignore


def test_docker_compose_example_documents_service_port_and_env() -> None:
    """docker-compose ?????? 8001 ??????????"""
    compose = read_text("docker-compose.example.yml")

    assert "customer-service-agent" in compose
    assert "8001:8001" in compose
    assert ".env" in compose
    assert "CUSTOMER_SERVICE_CONFIG_FILE" in compose


def test_readme_contains_local_and_docker_start_commands() -> None:
    """README ??????? Docker ?????"""
    readme = read_text("README.md")

    assert "uvicorn app.main:app --port 8001" in readme
    assert "docker build -t customer-service-agent:v0.1.0 ." in readme
    assert "docker compose -f docker-compose.example.yml up" in readme


def test_pyproject_declares_build_backend_for_container_install() -> None:
    """pyproject ?????????????? pip install . ???"""
    pyproject = read_text("pyproject.toml")

    assert "[build-system]" in pyproject
    assert "setuptools.build_meta" in pyproject
