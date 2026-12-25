from __future__ import annotations

import pytest

from ocr_worker.circuit_breaker import CircuitBreaker, CircuitOpenError


class FakeClock:
    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_circuit_breaker_starts_closed_and_allows_requests() -> None:
    breaker = CircuitBreaker(failure_threshold=3, recovery_timeout_seconds=10.0)
    assert breaker.state == "closed"
    assert breaker.allow_request() is True


def test_circuit_breaker_opens_after_reaching_failure_threshold() -> None:
    clock = FakeClock()
    breaker = CircuitBreaker(failure_threshold=3, recovery_timeout_seconds=10.0, clock=clock)

    breaker.record_failure()
    breaker.record_failure()
    assert breaker.state == "closed"
    assert breaker.allow_request() is True

    breaker.record_failure()
    assert breaker.state == "open"
    assert breaker.allow_request() is False


def test_circuit_breaker_transitions_to_half_open_and_closes_on_success() -> None:
    clock = FakeClock()
    breaker = CircuitBreaker(failure_threshold=2, recovery_timeout_seconds=15.0, clock=clock)

    breaker.record_failure()
    breaker.record_failure()
    assert breaker.state == "open"

    clock.advance(14.9)
    assert breaker.allow_request() is False
    assert breaker.state == "open"

    clock.advance(0.1)
    assert breaker.allow_request() is True
    assert breaker.state == "half_open"

    breaker.record_success()
    assert breaker.state == "closed"
    assert breaker.allow_request() is True


def test_circuit_breaker_reopens_on_failure_in_half_open() -> None:
    clock = FakeClock()
    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout_seconds=5.0, clock=clock)

    breaker.record_failure()
    assert breaker.state == "open"

    clock.advance(5.0)
    assert breaker.state == "half_open"

    breaker.record_failure()
    assert breaker.state == "open"
    assert breaker.allow_request() is False

    clock.advance(4.9)
    assert breaker.allow_request() is False


def test_circuit_breaker_success_resets_failure_count() -> None:
    breaker = CircuitBreaker(failure_threshold=3, recovery_timeout_seconds=10.0)
    breaker.record_failure()
    breaker.record_failure()
    breaker.record_success()
    breaker.record_failure()
    assert breaker.state == "closed"


async def test_circuit_breaker_async_context_manager_records_and_blocks() -> None:
    clock = FakeClock()
    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout_seconds=10.0, clock=clock)

    with pytest.raises(RuntimeError, match="boom"):
        async with breaker:
            raise RuntimeError("boom")

    assert breaker.state == "open"

    with pytest.raises(CircuitOpenError):
        async with breaker:
            pass

    clock.advance(10.0)
    async with breaker:
        pass
    assert breaker.state == "closed"


async def test_circuit_breaker_call_helper_executes_and_returns_value() -> None:
    breaker = CircuitBreaker(failure_threshold=2, recovery_timeout_seconds=10.0)

    async def ok() -> str:
        return "value"

    result = await breaker.call(ok)
    assert result == "value"
    assert breaker.state == "closed"


def test_circuit_breaker_rejects_invalid_configuration() -> None:
    with pytest.raises(ValueError):
        CircuitBreaker(failure_threshold=0)
    with pytest.raises(ValueError):
        CircuitBreaker(recovery_timeout_seconds=-1.0)
