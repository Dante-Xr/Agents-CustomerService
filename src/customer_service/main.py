"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 1 - 项目脚手架
功能变化：
1. 新增 FastAPI 应用实例。
2. 新增 GET /health 健康检查接口。
3. 为后续 Chat API、管理 API 和知识库 API 预留统一应用入口。
"""

from fastapi import FastAPI

from src.customer_service import SERVICE_VERSION
from src.customer_service.api.chat import build_chat_router
from src.customer_service.service.customer_agent import CustomerAgent

SERVICE_NAME = "customer-service-agent"

app = FastAPI(
    title="CustomerService Agent",
    version=SERVICE_VERSION,
    description="可插拔的电商独立站智能客服服务。",
)

app.include_router(build_chat_router(CustomerAgent()))


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """返回服务健康状态，供本地开发、Docker 和宿主站探活使用。"""
    return {
        "service": SERVICE_NAME,
        "version": SERVICE_VERSION,
        "status": "ok",
    }
