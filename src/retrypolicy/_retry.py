"""The ``retry`` decorator, for plain and ``async def`` functions."""

from __future__ import annotations

import functools
import inspect
import random
from collections.abc import Callable
from typing import Any, ParamSpec, TypeVar, cast

from . import _validate, _wrap
from ._errors import type_name
from ._event import RetryEvent
from ._policy import RetryPolicy

P = ParamSpec("P")
T = TypeVar("T")


def retry(
    policy: RetryPolicy | None = None,
    *,
    on_retry: Callable[[RetryEvent], object] | None = None,
    sleep: Callable[[float], object] | None = None,
    clock: Callable[[], float] | None = None,
    rng: random.Random | None = None,
) -> Callable[[Callable[P, T]], Callable[P, T]]:
    """Make a function retry under ``policy`` (``RetryPolicy()`` when omitted).

    The decorated function keeps its name, docstring, signature and type. A call
    runs it until it returns; an error the policy retries is followed by a wait,
    then another call, until the policy gives up and raises :class:`RetryError`
    (or the last error itself with ``reraise=True``). Any other error, and every
    ``BaseException`` that is not an ``Exception``, propagates at once, unchanged.

    ``async def`` functions are awaited and wait with :func:`asyncio.sleep`;
    so are a :func:`functools.partial` of one and an object whose ``__call__``
    is ``async def``. Plain functions wait with :func:`time.sleep`; if one
    returns an awaitable (a lambda handing back a coroutine, say), the call
    raises ``TypeError`` instead of returning it unretried. Generator functions
    are refused with ``TypeError``: values already yielded cannot be taken back,
    so retry the function that produces the data instead. ``@retry`` may sit
    above or below ``@staticmethod`` and ``@classmethod``.

    ``on_retry`` is called with a :class:`RetryEvent` before each wait.
    ``sleep``, ``clock`` (seconds, for ``timeout``; :func:`time.monotonic`,
    looked up at each call, when omitted) and ``rng`` (for jitter) can be
    replaced, for tests or to share a random generator. In an ``async def``
    function, an awaitable returned by ``sleep`` or ``on_retry`` is awaited.
    Errors raised by the hooks propagate and end the call. A clock reading that
    is not a finite number raises ``ValueError`` (``TypeError`` if it is not a
    number at all); one earlier than the call's start counts as no time elapsed.

    >>> from retrypolicy import RetryPolicy, retry
    >>> slept: list[float] = []
    >>> calls = []
    >>> @retry(RetryPolicy(attempts=4, delay=0.5), sleep=slept.append)
    ... def connect(host: str) -> str:
    ...     calls.append(host)
    ...     if len(calls) < 3:
    ...         raise ConnectionError("refused")
    ...     return f"connected to {host}"
    >>> connect("db")
    'connected to db'
    >>> slept
    [0.5, 1.0]
    """
    if policy is not None and not isinstance(policy, RetryPolicy):
        hint = " (write @retry() with parentheses)" if callable(policy) else ""
        raise TypeError(f"retry() takes a RetryPolicy or None, got {type_name(policy)}{hint}")
    _validate.callable_or_none("on_retry", on_retry)
    _validate.callable_or_none("sleep", sleep)
    _validate.callable_or_none("clock", clock)
    if rng is not None and not isinstance(rng, random.Random):
        raise TypeError(f"rng must be a random.Random, got {type_name(rng)}")
    resolved = RetryPolicy() if policy is None else policy

    def decorate(func: Callable[P, T]) -> Callable[P, T]:
        if isinstance(func, (staticmethod, classmethod)):
            # Above @staticmethod or @classmethod: wrap the function inside and put the
            # descriptor back, so the method binds exactly as it was written.
            method: Any = type(func)(decorate(func.__func__))
            return cast("Callable[P, T]", method)
        if not callable(func):
            raise TypeError(f"retry can only decorate a callable, got {type_name(func)}")
        target = _target(func)
        if any(check(t) for t in (func, target) for check in _GENERATORS):
            raise TypeError("retry cannot decorate a generator function")
        if inspect.iscoroutinefunction(func) or inspect.iscoroutinefunction(target):
            wrapped = _wrap.coroutine(
                cast("Callable[..., Any]", func), resolved, on_retry, sleep, clock, rng
            )
            return cast("Callable[P, T]", wrapped)
        return _wrap.plain(func, resolved, on_retry, sleep, clock, rng)

    return decorate


_GENERATORS = (inspect.isgeneratorfunction, inspect.isasyncgenfunction)


def _target(func: object) -> object:
    """The function a call to ``func`` runs, through partials and ``__call__``."""
    while isinstance(func, functools.partial):
        func = func.func
    if inspect.isroutine(func) or isinstance(func, type):
        return func
    kind: Any = type(func)
    return kind.__call__
