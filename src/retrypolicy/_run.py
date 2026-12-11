"""The bookkeeping of one decorated call: count attempts, pick waits, decide when to stop."""

from __future__ import annotations

import random
from collections.abc import Callable

from ._errors import Reason, RetryError
from ._event import RetryEvent
from ._policy import RetryPolicy


class Run:
    """State for a single call through the decorator; never shared between calls."""

    __slots__ = ("_clock", "_policy", "_start", "_waits", "attempt", "final")

    def __init__(
        self, policy: RetryPolicy, clock: Callable[[], float], rng: random.Random | None
    ) -> None:
        self._policy = policy
        self._clock = clock
        self._start = clock()
        self._waits = policy.waits(rng)
        self.attempt = 0
        self.final: RetryError | None = None

    def failed(self, error: Exception) -> RetryEvent | None:
        """Record a failure; return the retry to make, or ``None`` to stop.

        On ``None`` the caller re-raises ``error`` itself when ``final`` is
        ``None`` (not retryable, or ``reraise`` is set) and ``final`` otherwise.
        """
        self.attempt += 1
        policy = self._policy
        if not policy.is_retryable(error):
            return None
        wait = next(self._waits, None)
        if wait is None:
            self._give_up("attempts", error)
            return None
        elapsed = self._clock() - self._start
        if policy.timeout is not None and elapsed + wait >= policy.timeout:
            self._give_up("timeout", error)
            return None
        return RetryEvent(self.attempt, error, wait, elapsed)

    def _give_up(self, reason: Reason, error: Exception) -> None:
        if not self._policy.reraise:
            self.final = RetryError(self.attempt, reason, error)
