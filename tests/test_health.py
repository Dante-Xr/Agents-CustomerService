"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 1 - 项目脚手架
功能变化：
1. 新增健康检查接口测试。
2. 验证 app.main:app 入口可被导入。
3. 验证 pytest 能发现测试目录。
"""

from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint_returns_service_status() -> None:
    """健康检查接口应该返回服务名、版本号和运行状态。"""
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "service": "customer-service-agent",
        "version": "v0.1.0",
        "status": "ok",
    }
