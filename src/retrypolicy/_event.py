"""What the ``on_retry`` hook is told before each wait."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RetryEvent:
    """One failed attempt that is about to be retried.

    ``attempt`` is the number of the call that just failed (1 for the first),
    ``error`` its exception, ``wait`` the seconds about to be slept and
    ``elapsed`` the seconds since the first call started, measured with the
    decorator's clock when the failure was handled.

    >>> from retrypolicy import RetryEvent, RetryPolicy, retry
    >>> seen: list[RetryEvent] = []
    >>> calls = []
    >>> @retry(RetryPolicy(delay=0.25), on_retry=seen.append, sleep=lambda s: None)
    ... def flaky() -> str:
    ...     calls.append(1)
    ...     if len(calls) < 2:
    ...         raise TimeoutError("slow")
    ...     return "done"
    >>> flaky()
    'done'
    >>> event = seen[0]
    >>> event.attempt, type(event.error).__name__, event.wait
    (1, 'TimeoutError', 0.25)
    """

    attempt: int
    error: Exception
    wait: float
    elapsed: float
