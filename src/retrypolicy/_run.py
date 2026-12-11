"""The bookkeeping of one decorated call: count attempts, pick waits, decide when to stop."""

from __future__ import annotations

import math
import random
import time
from collections.abc import Callable

from ._errors import Reason, RetryError, type_name
from ._event import RetryEvent
from ._policy import RetryPolicy


class Run:
    """State for a single call through the decorator; never shared between calls."""

    __slots__ = ("_clock", "_policy", "_start", "_waits", "attempt", "final")

    def __init__(
        self, policy: RetryPolicy, clock: Callable[[], float] | None, rng: random.Random | None
    ) -> None:
        self._policy = policy
        # Looked up for each call, so tools that patch time.monotonic still work.
        self._clock = time.monotonic if clock is None else clock
        self._start = self._now()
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
        # A clock that went backwards counts as no time elapsed.
        elapsed = max(0.0, self._now() - self._start)
        if policy.timeout is not None and elapsed + wait >= policy.timeout:
            self._give_up("timeout", error)
            return None
        return RetryEvent(self.attempt, error, wait, elapsed)

    def _now(self) -> float:
        # A NaN reading would make every budget comparison false and the timeout
        # silently unreachable, so a broken clock ends the call instead.
        value = self._clock()
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"clock must return seconds as an int or float, got {type_name(value)}")
        try:
            seconds = float(value)
        except OverflowError:
            seconds = math.inf
        if not math.isfinite(seconds):
            raise ValueError("clock must return a finite number of seconds")
        return seconds

    def _give_up(self, reason: Reason, error: Exception) -> None:
        if not self._policy.reraise:
            self.final = RetryError(self.attempt, reason, error)
