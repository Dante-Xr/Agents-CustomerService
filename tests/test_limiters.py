"""
?????2026-05-31
????v0.2.0
??????? 21 - ??????????????
?????
1. ???? LLM ???????
2. ????? LLM ???????
3. ???? TTL ?????
"""

from src.customer_service.concurrency.limiters import InMemoryConcurrencyLimiter


def test_global_llm_concurrency_rejects_when_limit_is_reached() -> None:
    """?? LLM ??????????????????"""
    limiter = InMemoryConcurrencyLimiter(
        max_global_llm_concurrency=1,
        max_tenant_llm_concurrency=10,
        token_ttl_seconds=30,
        clock=lambda: 100.0,
    )

    first = limiter.acquire_llm(tenant_id="tenant-a", token_id="task-1")
    second = limiter.acquire_llm(tenant_id="tenant-b", token_id="task-2")

    assert first.allowed is True
    assert second.allowed is False
    assert second.reason == "global llm concurrency limit reached"


def test_single_tenant_limit_does_not_block_other_tenants() -> None:
    """????????????????????????"""
    limiter = InMemoryConcurrencyLimiter(
        max_global_llm_concurrency=10,
        max_tenant_llm_concurrency=1,
        token_ttl_seconds=30,
        clock=lambda: 100.0,
    )

    tenant_a_first = limiter.acquire_llm(tenant_id="tenant-a", token_id="task-1")
    tenant_a_second = limiter.acquire_llm(tenant_id="tenant-a", token_id="task-2")
    tenant_b_first = limiter.acquire_llm(tenant_id="tenant-b", token_id="task-3")

    assert tenant_a_first.allowed is True
    assert tenant_a_second.allowed is False
    assert tenant_a_second.reason == "tenant llm concurrency limit reached"
    assert tenant_b_first.allowed is True


def test_release_frees_global_and_tenant_tokens() -> None:
    """?? release ?????????????"""
    limiter = InMemoryConcurrencyLimiter(
        max_global_llm_concurrency=1,
        max_tenant_llm_concurrency=1,
        token_ttl_seconds=30,
        clock=lambda: 100.0,
    )

    assert limiter.acquire_llm(tenant_id="tenant-a", token_id="task-1").allowed is True
    limiter.release_llm(tenant_id="tenant-a", token_id="task-1")

    assert limiter.acquire_llm(tenant_id="tenant-a", token_id="task-2").allowed is True


def test_expired_tokens_are_pruned_when_release_was_not_called() -> None:
    """release ????TTL ????????????"""
    now = 100.0

    def clock() -> float:
        return now

    limiter = InMemoryConcurrencyLimiter(
        max_global_llm_concurrency=1,
        max_tenant_llm_concurrency=1,
        token_ttl_seconds=10,
        clock=clock,
    )

    assert limiter.acquire_llm(tenant_id="tenant-a", token_id="task-1").allowed is True
    now = 111.0

    assert limiter.acquire_llm(tenant_id="tenant-a", token_id="task-2").allowed is True
    assert limiter.snapshot().global_llm_in_use == 1
    assert limiter.snapshot().tenant_llm_in_use["tenant-a"] == 1
