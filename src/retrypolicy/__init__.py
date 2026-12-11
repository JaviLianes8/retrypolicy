"""Retry a flaky call under one small, typed, immutable policy.

A :class:`RetryPolicy` says which errors are transient, how many calls are
allowed, how long to wait between them and the total time budget; the
:func:`retry` decorator applies it to a plain or ``async def`` function.

>>> from retrypolicy import RetryPolicy, retry
>>> attempts = []
>>> @retry(RetryPolicy(attempts=3, delay=0.0, exceptions=ConnectionError))
... def fetch() -> str:
...     attempts.append(1)
...     if len(attempts) < 3:
...         raise ConnectionError("reset by peer")
...     return "payload"
>>> fetch(), len(attempts)
('payload', 3)
"""

from __future__ import annotations

from ._errors import RetryError
from ._event import RetryEvent
from ._policy import RetryPolicy
from ._retry import retry

__all__ = ["RetryError", "RetryEvent", "RetryPolicy", "retry"]
__version__ = "1.0.0"
