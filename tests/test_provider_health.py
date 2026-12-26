"""P1-6: permanent provider states get a realistic negative-cache TTL."""

from lichess_analyzer_mcp.services import provider_health


def test_permanent_and_payment_statuses_are_not_retried_every_minute():
    provider_health.reset()
    try:
        provider_health.record_result("provider-a", 410, "Gone")
        provider_health.record_result("provider-b", 402, "Insufficient credits")
        provider_health.record_result("provider-c", 500, "Server error")
        snap = provider_health.snapshot()
        assert snap["provider-a"]["retry_in_s"] >= 86000  # 24 h, not 35-58 s
        assert snap["provider-b"]["retry_in_s"] >= 3500  # 1 h
        assert snap["provider-c"]["retry_in_s"] <= 15  # transient stays short (D69)
        assert provider_health.is_soft_blocked("provider-c") is True
        assert provider_health.is_soft_blocked("provider-a") is False
        assert provider_health.is_soft_blocked("provider-b") is False
    finally:
        provider_health.reset()
