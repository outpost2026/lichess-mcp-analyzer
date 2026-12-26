"""Provider health / negative cache (P0.3).

A provider that returned 401/402/403/404 is not retried for 10 minutes.
Transient failures (5xx, timeout, network) are retried after 60 seconds.
This keeps a dead cascade from costing 3 HTTP round-trips per coaching call.
"""

from __future__ import annotations

import threading
import time

HARD_TTL_S = 600.0
# D69 live test: a single transient timeout used to block the explicitly
# selected provider for 60 s, so an immediate retry (or the next deep job after
# a long engine phase) was skipped and fell back to deterministic. Keep the
# transient guard brief; hard 4xx/402/410 TTLs are unchanged.
SOFT_TTL_S = 15.0
# P1-6: 410 Gone means the endpoint was permanently removed — retrying every
# minute is pure waste. 402 means credits are exhausted; retrying within the
# hour cannot succeed without a human/top-up either.
PERMANENT_TTL_S = 86400.0
PAYMENT_TTL_S = 3600.0

_HARD_STATUSES = {401, 403, 404}
_PERMANENT_STATUSES = {410}
_PAYMENT_STATUSES = {402}

_STATUS_TTL = {
    **{code: HARD_TTL_S for code in _HARD_STATUSES},
    **{code: PERMANENT_TTL_S for code in _PERMANENT_STATUSES},
    **{code: PAYMENT_TTL_S for code in _PAYMENT_STATUSES},
}

_lock = threading.Lock()
_state: dict[str, dict] = {}


def _now() -> float:
    return time.monotonic()


def should_attempt(provider_name: str) -> bool:
    with _lock:
        entry = _state.get(provider_name)
        if not entry:
            return True
        return _now() >= entry["until"]


def is_soft_blocked(provider_name: str) -> bool:
    """True only for the short transient guard (not hard 4xx/402/410 TTLs).

    An explicitly selected provider bypasses this soft guard: one timeout must
    not make the next user-requested narrative fail as negative_cache (D70).
    """
    with _lock:
        entry = _state.get(provider_name)
        if not entry:
            return False
        return _now() < entry["until"] and entry.get("ttl_s") == SOFT_TTL_S


def record_result(
    provider_name: str,
    http_status: int | None = None,
    error: str | None = None,
) -> None:
    """Update health after a provider call.

    Success clears the entry; hard failures (auth/payment/not-found) are
    cached for 10 minutes, everything else for 60 seconds.
    """
    with _lock:
        if http_status is not None and 200 <= http_status < 300:
            _state.pop(provider_name, None)
            return
        ttl = _STATUS_TTL.get(http_status, SOFT_TTL_S) if http_status else SOFT_TTL_S
        _state[provider_name] = {
            "until": _now() + ttl,
            "http_status": http_status,
            "error": (error or "")[:200],
            "ttl_s": ttl,
        }


def mark_success(provider_name: str) -> None:
    with _lock:
        _state.pop(provider_name, None)


def snapshot() -> dict:
    with _lock:
        out = {}
        now = _now()
        for name, entry in _state.items():
            remaining = max(0.0, entry["until"] - now)
            out[name] = {
                "available": remaining == 0.0,
                "retry_in_s": round(remaining, 1),
                "http_status": entry.get("http_status"),
                "error": entry.get("error", ""),
            }
        return out


def reset() -> None:
    """Test helper: clear all health state."""
    with _lock:
        _state.clear()
