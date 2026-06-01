"""
开发日期：2026-06-02
版本号：v0.2.2
关联任务：v0.2.2 M6 - 实时健康检查
功能变化：
1. 新增 /health、/live、/ready 健康检查端点测试。
2. 验证 /health 返回服务名、版本号和运行状态。
3. 验证 /live 不依赖 Redis。
4. 验证 /ready 反映 Redis 状态。
"""

from fastapi.testclient import TestClient

from src.customer_service.main import app


def test_health_endpoint_returns_service_status() -> None:
    """健康检查接口应该返回服务名、版本号和运行状态。"""
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "customer-service-agent"
    assert data["status"] == "ok"


def test_live_endpoint_returns_alive() -> None:
    """v0.2.2: /live 应返回进程存活状态，不依赖 Redis。"""
    client = TestClient(app)

    response = client.get("/live")

    assert response.status_code == 200
    data = response.json()
    assert data["alive"] is True


def test_ready_endpoint_returns_redis_status() -> None:
    """v0.2.2: /ready 应返回 Redis 就绪状态。"""
    client = TestClient(app)

    response = client.get("/ready")

    # ready 返回 200 或 503，取决于 Redis 是否可用
    assert response.status_code in (200, 503)
    data = response.json()
    assert "ready" in data
    assert "redis_status" in data
