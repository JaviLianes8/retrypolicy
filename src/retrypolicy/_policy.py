"""The retry policy: what to retry, how many times, how long to wait and for how long."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from . import _match, _validate


@dataclass(frozen=True, kw_only=True, init=False)
class RetryPolicy:
    """An immutable, reusable description of how to retry a call.

    * ``attempts``: total calls allowed, the first one included (``>= 1``).
    * ``delay``: the wait before the first retry, in seconds (``0`` to
      ``1_000_000``, a bound every platform's sleep accepts).
    * ``backoff``: each wait is the previous one times this factor (``>= 1``).
    * ``max_delay``: cap on a single wait, applied before jitter (``0`` to
      ``1_000_000``).
    * ``jitter``: fraction of each wait drawn at random, from ``0`` (none) to
      ``1`` (anywhere between zero and the capped wait). A wait ``w`` becomes a
      uniform draw between ``w * (1 - jitter)`` and ``w``, never below zero.
    * ``timeout``: total time budget in seconds, counted from the start of the
      first call, or ``None``. No retry starts at or past it: the policy gives up
      when the elapsed time plus the next wait reaches ``timeout``.
    * ``exceptions``: the classes that count as transient. One class or a
      tuple; stored as a tuple. Only ``Exception`` subclasses are accepted, so
      ``KeyboardInterrupt``, ``SystemExit`` and ``asyncio.CancelledError`` are
      never retried. Programming errors (``TypeError``, ``AttributeError``,
      ``NameError``, ``AssertionError``, ``ImportError``, ``SyntaxError``,
      ``NotImplementedError``) and ``RecursionError`` and ``MemoryError`` are
      retried only when named here (or a subclass is); a broader class such as
      ``Exception`` does not cover them, while an unrelated class the error also
      inherits does (``OSError`` covers ``class Flaky(TimeoutError, AssertionError)``).
    * ``retry_if``: optional predicate on a matching error; ``False`` means give
      up at once and let that error propagate unchanged.
    * ``reraise``: when the policy gives up, raise the last error itself instead
      of :class:`RetryError`.

    Arguments are keyword-only and checked on creation (``TypeError`` for a wrong
    type, ``ValueError`` for a value out of range); numbers must be an ``int`` or
    ``float``, not a ``bool``, ``Fraction`` or ``Decimal``. Derive variants with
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
    exceptions: tuple[type[Exception], ...] = (Exception,)
    retry_if: Callable[[Exception], bool] | None = None
    reraise: bool = False

    def __init__(
        self,
        *,
        attempts: int = 3,
        delay: float = 0.1,
        backoff: float = 2.0,
        max_delay: float = 30.0,
        jitter: float = 0.0,
        timeout: float | None = None,
        exceptions: type[Exception] | tuple[type[Exception], ...] = (Exception,),
        retry_if: Callable[[Exception], bool] | None = None,
        reraise: bool = False,
    ) -> None:
        # Written out (not generated) so ``exceptions`` accepts one class but is typed
        # and stored as the tuple it becomes.
        fix = object.__setattr__
        top = _validate.MAX_WAIT
        fix(self, "attempts", _validate.count("attempts", attempts, low=1))
        fix(self, "delay", _validate.number("delay", delay, low=0.0, high=top))
        fix(self, "backoff", _validate.number("backoff", backoff, low=1.0))
        fix(self, "max_delay", _validate.number("max_delay", max_delay, low=0.0, high=top))
        fix(self, "jitter", _validate.number("jitter", jitter, low=0.0, high=1.0))
        if timeout is not None:
            timeout = _validate.number("timeout", timeout, low=0.0, allow_low=False)
        fix(self, "timeout", timeout)
        fix(self, "exceptions", _validate.exception_types(exceptions))
        _validate.callable_or_none("retry_if", retry_if)
        fix(self, "retry_if", retry_if)
        if not isinstance(reraise, bool):
            raise TypeError(f"reraise must be a bool, got {_validate.type_name(reraise)}")
        fix(self, "reraise", reraise)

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
            if jitter:
                drawn = wait - wait * jitter * draw()
                # A generator whose random() strays outside [0, 1) must not give a
                # negative, NaN or uncapped wait.
                wait = drawn if 0.0 <= drawn <= wait else (0.0 if drawn < 0.0 else wait)
            yield wait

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

        True when an entry of ``exceptions`` covers it (a programming error,
        ``RecursionError`` or ``MemoryError`` only when named) and ``retry_if``
        (if set) returns true for it.

        >>> from retrypolicy import RetryPolicy
        >>> policy = RetryPolicy(exceptions=OSError, retry_if=lambda e: e.errno != 2)
        >>> policy.is_retryable(TimeoutError()), policy.is_retryable(ValueError())
        (True, False)
        >>> policy.is_retryable(FileNotFoundError(2, "missing"))
        False
        >>> RetryPolicy().is_retryable(TypeError("bug"))
        False
        >>> RetryPolicy(exceptions=TypeError).is_retryable(TypeError("named"))
        True
        """
        if not _match.covers(error, self.exceptions):
            return False
        return self.retry_if is None or bool(self.retry_if(error))
