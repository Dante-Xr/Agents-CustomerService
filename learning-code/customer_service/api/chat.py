"""
开发日期：2026-05-27
版本号：v0.1.0
关联任务：阶段 9 - Chat API
功能变化：
1. 新增 Chat API 学习镜像。
2. 解释 FastAPI router 和依赖注入测试方式。
"""

from __future__ import annotations

from fastapi import APIRouter, FastAPI

from src.customer_service.schemas.chat import ChatRequest, ChatResponse
from src.customer_service.service.customer_agent import CustomerAgent


def create_chat_router(agent: CustomerAgent | None = None):
    """
    创建包含 /v1/chat 的 FastAPI 应用，便于单独测试。

    学习说明：
    测试时可以传入自定义 CustomerAgent，例如注入 EchoLLM 或 TimeoutLLM。
    这样测试不依赖真实大模型。
    """
    app = FastAPI(title="CustomerService Chat API")
    app.include_router(build_chat_router(agent or CustomerAgent()))
    return app


def build_chat_router(agent: CustomerAgent) -> APIRouter:
    """
    构建 Chat API router。

    参数：
        agent: 负责业务编排的 CustomerAgent。

    返回：
        APIRouter：可挂载到主 FastAPI app。
    """
    router = APIRouter(prefix="/v1", tags=["chat"])

    @router.post("/chat", response_model=ChatResponse)
    def chat(request: ChatRequest) -> ChatResponse:
        """处理客服聊天请求。"""
        answer = agent.chat(
            tenant_id=request.tenant_id,
            message=request.message,
            context=request.context,
            locale=request.locale,
        )
        return ChatResponse(success=True, data=answer)

    return router