"""
开发日期：2026-06-10
版本号：v0.2.3
关联任务：v0.2.3 M3 - 配置 API
功能变化：
1. 新增 GET /v1/admin/config 脱敏读取配置。
2. 新增 PUT /v1/admin/config 安全保存配置。
3. host_managed 模式下禁止本项目写入宿主站配置。
4. 新增 Admin 配置审计日志，只记录动作和结果，不记录 token 或配置明文。
5. v0.2.4: 审计日志补充 request_id、tenant_id、task_id 和 config hash。
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from src.customer_service.admin.config_service import (
    ConfigLockError,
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
    def get_config(
        request: Request,
        ctx: SecurityContext = Depends(require_admin_auth),  # noqa: B008
    ) -> dict[str, Any]:
        """读取脱敏配置。"""
        _audit_admin_config(
            action="read",
            result="success",
            subject=ctx.subject,
            mode=config.admin_ui.mode,
            read_only=read_only,
            request_id=_request_id(request),
            tenant_id=_tenant_id(request),
            task_id=_task_id(request),
            config_sha256="-",
        )
        return build_config_view(config)

    @router.put("/config")
    def update_config(
        request_scope: Request,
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
                request_id=_request_id(request_scope),
                tenant_id=_tenant_id(request_scope),
                task_id=_task_id(request_scope),
                config_sha256="-",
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
                request_id=_request_id(request_scope),
                tenant_id=_tenant_id(request_scope),
                task_id=_task_id(request_scope),
                config_sha256=str(result.get("config_sha256", "-")),
            )
            return result
        except ConfigLockError as exc:
            _audit_admin_config(
                action="update",
                result="locked",
                subject=ctx.subject,
                mode=config.admin_ui.mode,
                read_only=read_only,
                request_id=_request_id(request_scope),
                tenant_id=_tenant_id(request_scope),
                task_id=_task_id(request_scope),
                config_sha256="-",
            )
            raise HTTPException(status_code=423, detail=str(exc)) from exc
        except ConfigSaveError as exc:
            _audit_admin_config(
                action="update",
                result="invalid",
                subject=ctx.subject,
                mode=config.admin_ui.mode,
                read_only=read_only,
                request_id=_request_id(request_scope),
                tenant_id=_tenant_id(request_scope),
                task_id=_task_id(request_scope),
                config_sha256="-",
            )
            raise HTTPException(status_code=400, detail=exc.details or str(exc)) from exc
        except ConfigError as exc:
            _audit_admin_config(
                action="update",
                result="invalid",
                subject=ctx.subject,
                mode=config.admin_ui.mode,
                read_only=read_only,
                request_id=_request_id(request_scope),
                tenant_id=_tenant_id(request_scope),
                task_id=_task_id(request_scope),
                config_sha256="-",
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
    request_id: str,
    tenant_id: str,
    task_id: str,
    config_sha256: str,
) -> None:
    """
    写入 Admin 配置审计日志，避免记录配置正文或 secret。

    学习说明：
    config_sha256 可以帮助定位“保存了哪一版配置”，但不会把配置内容写进日志。
    request_id / tenant_id / task_id 用于把管理操作和请求链路、租户、任务关联起来。
    """
    ADMIN_AUDIT_LOGGER.info(
        (
            "action=admin_config.%s result=%s subject=%s mode=%s read_only=%s "
            "request_id=%s tenant_id=%s task_id=%s config_sha256=%s"
        ),
        action,
        result,
        subject,
        mode,
        str(read_only).lower(),
        request_id,
        tenant_id,
        task_id,
        config_sha256,
    )


def _request_id(request: Request) -> str:
    """读取请求 id；没有显式 header 时尝试复用 trace middleware 写入的 trace_id。"""
    return request.headers.get("X-Request-Id") or getattr(request.state, "trace_id", "-")


def _tenant_id(request: Request) -> str:
    """读取管理操作关联的 tenant，缺省使用 -。"""
    return request.headers.get("X-Tenant-Id", "-")


def _task_id(request: Request) -> str:
    """读取管理操作关联的 task_id，配置保存通常没有任务，所以默认 -。"""
    return request.headers.get("X-Task-Id", "-")
