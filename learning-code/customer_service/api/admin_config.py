"""
开发日期：2026-06-10
版本号：v0.2.3
关联任务：v0.2.3 M3 - 配置 API
功能变化：
1. 新增 GET /v1/admin/config 脱敏读取配置。
2. 新增 PUT /v1/admin/config 安全保存配置。
3. host_managed 模式下禁止本项目写入宿主站配置。
4. 新增 Admin 配置审计日志，只记录动作和结果，不记录 token 或配置明文。
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.customer_service.admin.config_service import (
    ConfigSaveError,
    build_config_view,
    save_config,
)
from src.customer_service.core.config import AppConfig
from src.customer_service.core.errors import ConfigError
from src.customer_service.security.context import SecurityContext, require_admin_auth

ADMIN_AUDIT_LOGGER = logging.getLogger("customer_service.admin.audit")


class AdminConfigSaveRequest(BaseModel):
    """保存配置请求体。"""

    config: dict[str, Any] = Field(default_factory=dict)


def build_admin_config_router(config: AppConfig, *, read_only: bool = False) -> APIRouter:
    """构建管理配置 API router。"""
    router = APIRouter(
        prefix="/v1/admin",
        tags=["admin-config"],
        dependencies=[Depends(require_admin_auth)],
    )

    @router.get("/config")
    def get_config(ctx: SecurityContext = Depends(require_admin_auth)) -> dict[str, Any]:  # noqa: B008
        """读取脱敏配置。"""
        _audit_admin_config(
            action="read",
            result="success",
            subject=ctx.subject,
            mode=config.admin_ui.mode,
            read_only=read_only,
        )
        return build_config_view(config)

    @router.put("/config")
    def update_config(
        request: AdminConfigSaveRequest,
        ctx: SecurityContext = Depends(require_admin_auth),  # noqa: B008
    ) -> dict[str, Any]:
        """保存配置；host_managed 模式下只允许只读。"""
        if read_only:
            _audit_admin_config(
                action="update",
                result="rejected_read_only",
                subject=ctx.subject,
                mode=config.admin_ui.mode,
                read_only=read_only,
            )
            raise HTTPException(status_code=403, detail="admin config is read-only in this mode")
        try:
            result = save_config(config, {"config": request.config})
            _audit_admin_config(
                action="update",
                result="success",
                subject=ctx.subject,
                mode=config.admin_ui.mode,
                read_only=read_only,
            )
            return result
        except ConfigSaveError as exc:
            _audit_admin_config(
                action="update",
                result="invalid",
                subject=ctx.subject,
                mode=config.admin_ui.mode,
                read_only=read_only,
            )
            raise HTTPException(status_code=400, detail=exc.details or str(exc)) from exc
        except ConfigError as exc:
            _audit_admin_config(
                action="update",
                result="invalid",
                subject=ctx.subject,
                mode=config.admin_ui.mode,
                read_only=read_only,
            )
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router


def _audit_admin_config(
    *,
    action: str,
    result: str,
    subject: str,
    mode: str,
    read_only: bool,
) -> None:
    """写入 Admin 配置审计日志，避免记录配置正文或 secret。"""
    ADMIN_AUDIT_LOGGER.info(
        "action=admin_config.%s result=%s subject=%s mode=%s read_only=%s",
        action,
        result,
        subject,
        mode,
        str(read_only).lower(),
    )
