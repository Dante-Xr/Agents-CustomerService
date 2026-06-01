"""v0.2.2 M3: tenant 不一致拒绝测试。"""

import pytest

from src.customer_service.security.context import SecurityContext


class TestSecurityContext:
    """SecurityContext 数据模型测试。"""

    def test_security_context_defaults(self) -> None:
        """默认构造的 SecurityContext 应有合理的匿名值。"""
        ctx = SecurityContext(tenant_id="tenant-a")
        assert ctx.tenant_id == "tenant-a"
        assert ctx.subject == "anonymous"
        assert ctx.roles == []
        assert ctx.auth_scheme == "none"

    def test_security_context_with_roles(self) -> None:
        """SecurityContext 应支持角色列表。"""
        ctx = SecurityContext(
            tenant_id="tenant-a",
            subject="service-account",
            roles=["service", "admin"],
            auth_scheme="bearer_token",
        )
        assert "service" in ctx.roles
        assert "admin" in ctx.roles
        assert ctx.auth_scheme == "bearer_token"

    def test_security_context_is_immutable(self) -> None:
        """SecurityContext 应是不可变数据对象。"""
        ctx = SecurityContext(tenant_id="tenant-a")
        with pytest.raises(AttributeError):
            ctx.tenant_id = "tenant-b"  # type: ignore[misc]
