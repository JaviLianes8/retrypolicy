"""Run a callable under a retry policy."""

from __future__ import annotations

import functools
import time
from collections.abc import Callable
from typing import TypeVar

from retrypolicy._errors import RetryError
from retrypolicy._policy import Retry

T = TypeVar("T")
Sleep = Callable[[float], None]


def call(
    func: Callable[..., T],
    policy: Retry,
    *args: object,
    sleep: Sleep = time.sleep,
    **kwargs: object,
) -> T:
    """Call ``func`` under ``policy``, retrying only on the policy's exceptions.

    Returns the first successful result. Raises :class:`RetryError` once the attempts
    are spent, with the final failure chained as its cause. ``sleep`` is injectable so
    tests can run without real delays.
    """
    waits = policy.waits()
    attempt = 0
    while True:
        attempt += 1
        try:
            return func(*args, **kwargs)
        except policy.exceptions as error:
            wait = next(waits, None)
            if wait is None:
                raise RetryError(attempt) from error
            sleep(wait)


def retry(
    policy: Retry | None = None,
    *,
    sleep: Sleep = time.sleep,
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Wrap a function so it retries according to ``policy`` (the default if omitted)."""
    resolved = policy if policy is not None else Retry()

    def decorate(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args: object, **kwargs: object) -> T:
            return call(func, resolved, *args, sleep=sleep, **kwargs)

        return wrapper

    return decorate
