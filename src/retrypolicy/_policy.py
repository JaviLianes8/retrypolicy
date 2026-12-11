"""The retry policy: what to retry, how many times, how long to wait and for how long."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from . import _validate


@dataclass(frozen=True, kw_only=True)
class RetryPolicy:
    """An immutable, reusable description of how to retry a call.

    * ``attempts``: total calls allowed, the first one included (``>= 1``).
    * ``delay``: the wait before the first retry, in seconds (``>= 0``).
    * ``backoff``: each wait is the previous one times this factor (``>= 1``).
    * ``max_delay``: cap on a single wait, applied before jitter (``>= 0``).
    * ``jitter``: fraction of each wait drawn at random, from ``0`` (none) to
      ``1`` (anywhere between zero and the capped wait). A wait ``w`` becomes a
      uniform draw from ``(w * (1 - jitter), w]``.
    * ``timeout``: total time budget in seconds, counted from the start of the
      first call, or ``None``. No retry starts at or past it: the policy gives up
      when the elapsed time plus the next wait reaches ``timeout``.
    * ``exceptions``: the classes that count as transient. One class or a
      tuple; stored as a tuple. Only ``Exception`` subclasses are accepted, so
      ``KeyboardInterrupt``, ``SystemExit`` and ``asyncio.CancelledError`` are
      never retried.
    * ``retry_if``: optional predicate on a matching error; ``False`` means give
      up at once and let that error propagate unchanged.
    * ``reraise``: when the policy gives up, raise the last error itself instead
      of :class:`RetryError`.

    Arguments are keyword-only and checked on creation (``TypeError`` for a wrong
    type, ``ValueError`` for a value out of range). Derive variants with
    :func:`dataclasses.replace`.

    >>> from retrypolicy import RetryPolicy
    >>> policy = RetryPolicy(attempts=5, delay=0.5, backoff=2.0, max_delay=3.0)
    >>> list(policy.waits())
    [0.5, 1.0, 2.0, 3.0]
    >>> RetryPolicy(exceptions=TimeoutError).exceptions
    (<class 'TimeoutError'>,)
    """

    attempts: int = 3
    delay: float = 0.1
    backoff: float = 2.0
    max_delay: float = 30.0
    jitter: float = 0.0
    timeout: float | None = None
    exceptions: type[Exception] | tuple[type[Exception], ...] = (Exception,)
    retry_if: Callable[[Exception], bool] | None = None
    reraise: bool = False

    def __post_init__(self) -> None:
        fix = object.__setattr__
        fix(self, "attempts", _validate.count("attempts", self.attempts, low=1))
        fix(self, "delay", _validate.number("delay", self.delay, low=0.0))
        fix(self, "backoff", _validate.number("backoff", self.backoff, low=1.0))
        fix(self, "max_delay", _validate.number("max_delay", self.max_delay, low=0.0))
        fix(self, "jitter", _validate.number("jitter", self.jitter, low=0.0))
        if self.jitter > 1.0:
            raise ValueError("jitter must be <= 1")
        if self.timeout is not None:
            timeout = _validate.number("timeout", self.timeout, low=0.0, allow_low=False)
            fix(self, "timeout", timeout)
        fix(self, "exceptions", _validate.exception_types(self.exceptions))
        _validate.callable_or_none("retry_if", self.retry_if)
        if not isinstance(self.reraise, bool):
            raise TypeError(f"reraise must be a bool, got {_validate.type_name(self.reraise)}")

    def waits(self, rng: random.Random | None = None) -> Iterator[float]:
        """Yield the wait before each retry: ``attempts - 1`` values.

        Wait ``n`` (from 0) is ``min(max_delay, delay * backoff ** n)``, then
        jittered. Draws come from ``rng`` when given (seed it for reproducible
        waits), otherwise from the :mod:`random` module. Without jitter nothing is
        drawn. A wrong ``rng`` raises ``TypeError`` at the call. The time budget
        is not applied here: it depends on how long the calls themselves take.

        >>> import random
        >>> from retrypolicy import RetryPolicy
        >>> list(RetryPolicy(attempts=4, delay=1.0, backoff=3.0).waits())
        [1.0, 3.0, 9.0]
        >>> jittered = RetryPolicy(attempts=4, delay=1.0, jitter=0.5)
        >>> waits = list(jittered.waits(random.Random(7)))
        >>> [round(w, 3) for w in waits]
        [0.838, 1.849, 2.698]
        """
        if rng is not None and not isinstance(rng, random.Random):
            raise TypeError(f"rng must be a random.Random, got {_validate.type_name(rng)}")
        return self._waits(rng.random if rng is not None else random.random)

    def _waits(self, draw: Callable[[], float]) -> Iterator[float]:
        jitter = self.jitter
        for n in range(self.attempts - 1):
            wait = self._capped(n)
            yield wait - wait * jitter * draw() if jitter else wait

    def _capped(self, n: int) -> float:
        # The closed form, not a running product, so wait n is exactly the documented
        # value and agrees with other libraries to the last bit.
        if self.delay == 0.0:
            return 0.0
        try:
            return min(self.delay * self.backoff**n, self.max_delay)
        except OverflowError:
            return self.max_delay

    def is_retryable(self, error: BaseException) -> bool:
        """Tell whether ``error`` is one this policy retries.

        True when it is an instance of ``exceptions`` and ``retry_if`` (if set)
        returns true for it.

        >>> from retrypolicy import RetryPolicy
        >>> policy = RetryPolicy(exceptions=OSError, retry_if=lambda e: e.errno != 2)
        >>> policy.is_retryable(TimeoutError()), policy.is_retryable(ValueError())
        (True, False)
        >>> policy.is_retryable(FileNotFoundError(2, "missing"))
        False
        """
        if not isinstance(error, self.exceptions):
            return False
        return self.retry_if is None or bool(self.retry_if(error))
