"""The ``retry`` decorator, for plain and ``async def`` functions."""

from __future__ import annotations

import asyncio
import functools
import inspect
import random
import time
from collections.abc import Callable
from typing import Any, ParamSpec, TypeVar, cast

from . import _validate
from ._errors import type_name
from ._event import RetryEvent
from ._policy import RetryPolicy
from ._run import Run

P = ParamSpec("P")
T = TypeVar("T")


def retry(
    policy: RetryPolicy | None = None,
    *,
    on_retry: Callable[[RetryEvent], object] | None = None,
    sleep: Callable[[float], object] | None = None,
    clock: Callable[[], float] = time.monotonic,
    rng: random.Random | None = None,
) -> Callable[[Callable[P, T]], Callable[P, T]]:
    """Make a function retry under ``policy`` (``RetryPolicy()`` when omitted).

    The decorated function keeps its name, docstring, signature and type. A call
    runs it until it returns; an error the policy retries is followed by a wait,
    then another call, until the policy gives up and raises :class:`RetryError`
    (or the last error itself with ``reraise=True``). Any other error, and every
    ``BaseException`` that is not an ``Exception``, propagates at once, unchanged.

    ``async def`` functions are awaited and wait with :func:`asyncio.sleep`;
    plain functions wait with :func:`time.sleep`. Generator functions are
    refused with ``TypeError``: values already yielded cannot be taken back, so
    retry the function that produces the data instead.

    ``on_retry`` is called with a :class:`RetryEvent` before each wait.
    ``sleep``, ``clock`` (seconds, for ``timeout``) and ``rng`` (for jitter) can
    be replaced, for tests or to share a random generator. In an ``async def``
    function, an awaitable returned by ``sleep`` or ``on_retry`` is awaited.
    Errors raised by the hooks propagate and end the call.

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
    if not callable(clock):
        raise TypeError(f"clock must be callable, got {type_name(clock)}")
    if rng is not None and not isinstance(rng, random.Random):
        raise TypeError(f"rng must be a random.Random, got {type_name(rng)}")
    resolved = RetryPolicy() if policy is None else policy

    def decorate(func: Callable[P, T]) -> Callable[P, T]:
        if not callable(func):
            raise TypeError(f"retry can only decorate a callable, got {type_name(func)}")
        if inspect.isgeneratorfunction(func) or inspect.isasyncgenfunction(func):
            raise TypeError("retry cannot decorate a generator function")
        if inspect.iscoroutinefunction(func):
            wrapped = _async(
                cast("Callable[..., Any]", func), resolved, on_retry, sleep, clock, rng
            )
            return cast("Callable[P, T]", wrapped)
        return _sync(func, resolved, on_retry, sleep, clock, rng)

    return decorate


def _sync(
    func: Callable[P, T],
    policy: RetryPolicy,
    on_retry: Callable[[RetryEvent], object] | None,
    sleep: Callable[[float], object] | None,
    clock: Callable[[], float],
    rng: random.Random | None,
) -> Callable[P, T]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        run = Run(policy, clock, rng)
        while True:
            try:
                return func(*args, **kwargs)
            except Exception as error:
                event = run.failed(error)
                if event is None:
                    if run.final is None:
                        raise
                    raise run.final from error
            if on_retry is not None:
                _refuse_awaitable("on_retry", on_retry(event))
            # time.sleep is looked up at each wait, so tools that patch it still work.
            pause = time.sleep if sleep is None else sleep
            _refuse_awaitable("sleep", pause(event.wait))

    return wrapper


def _refuse_awaitable(name: str, result: object) -> None:
    if inspect.isawaitable(result):
        if inspect.iscoroutine(result):
            result.close()  # silence the "never awaited" warning
        raise TypeError(f"{name} returned an awaitable inside a plain (not async) function")


def _async(
    func: Callable[..., Any],
    policy: RetryPolicy,
    on_retry: Callable[[RetryEvent], object] | None,
    sleep: Callable[[float], object] | None,
    clock: Callable[[], float],
    rng: random.Random | None,
) -> Callable[..., Any]:
    @functools.wraps(func)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        run = Run(policy, clock, rng)
        while True:
            try:
                return await func(*args, **kwargs)
            except Exception as error:
                event = run.failed(error)
                if event is None:
                    if run.final is None:
                        raise
                    raise run.final from error
            if on_retry is not None:
                outcome = on_retry(event)
                if inspect.isawaitable(outcome):
                    await outcome
            pause = asyncio.sleep(event.wait) if sleep is None else sleep(event.wait)
            if inspect.isawaitable(pause):
                await pause

    return wrapper
