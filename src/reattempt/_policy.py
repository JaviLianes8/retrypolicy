"""The retry policy: how many attempts, and how long to wait between them."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Retry:
    """An immutable retry policy.

    Waits grow geometrically: ``delay``, ``delay * backoff``, and so on, each capped
    at ``max_delay`` when one is set. A policy with a single attempt never waits.
    """

    attempts: int = 3
    delay: float = 0.1
    backoff: float = 2.0
    max_delay: float | None = None
    exceptions: tuple[type[BaseException], ...] = field(default=(Exception,))

    def __post_init__(self) -> None:
        if self.attempts < 1:
            raise ValueError("attempts must be at least 1")
        if self.delay < 0:
            raise ValueError("delay must not be negative")
        if self.backoff < 1:
            raise ValueError("backoff must be at least 1")

    def waits(self) -> Iterator[float]:
        """Yield the wait before each retry (one fewer than ``attempts``)."""
        wait = self.delay
        for _ in range(self.attempts - 1):
            yield wait if self.max_delay is None else min(wait, self.max_delay)
            wait *= self.backoff
