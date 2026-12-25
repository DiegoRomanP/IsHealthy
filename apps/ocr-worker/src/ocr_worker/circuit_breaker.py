from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from types import TracebackType
from typing import TypeVar

T = TypeVar("T")


class CircuitOpenError(RuntimeError):
    pass


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        if recovery_timeout_seconds < 0:
            raise ValueError("recovery_timeout_seconds must be >= 0")
        self._failure_threshold = failure_threshold
        self._recovery_timeout_seconds = recovery_timeout_seconds
        self._clock = clock
        self._state = "closed"
        self._failure_count = 0
        self._opened_at: float | None = None

    def _refresh_state(self) -> None:
        if (
            self._state == "open"
            and self._opened_at is not None
            and (self._clock() - self._opened_at) >= self._recovery_timeout_seconds
        ):
            self._state = "half_open"

    @property
    def state(self) -> str:
        self._refresh_state()
        return self._state

    def allow_request(self) -> bool:
        self._refresh_state()
        return self._state != "open"

    def record_success(self) -> None:
        self._state = "closed"
        self._failure_count = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._refresh_state()
        self._failure_count += 1
        if self._state == "half_open" or self._failure_count >= self._failure_threshold:
            self._state = "open"
            self._opened_at = self._clock()

    async def __aenter__(self) -> CircuitBreaker:
        if not self.allow_request():
            raise CircuitOpenError("circuit breaker is open")
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> bool:
        if exc_type is None:
            self.record_success()
        else:
            self.record_failure()
        return False

    async def call(self, operation: Callable[[], Awaitable[T]]) -> T:
        async with self:
            return await operation()
