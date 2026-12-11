"""The two wrappers that run a function under a policy: plain and coroutine."""

from __future__ import annotations

import asyncio
import functools
import inspect
import random
import time
from collections.abc import Callable
from typing import Any, ParamSpec, TypeVar

from ._event import RetryEvent
from ._policy import RetryPolicy
from ._run import Run

P = ParamSpec("P")
T = TypeVar("T")

Hook = Callable[[RetryEvent], object] | None
Sleep = Callable[[float], object] | None
Clock = Callable[[], float] | None

_NOT_AWAITED = (
    "the decorated function returned an awaitable, which a plain wrapper cannot await "
    "or retry; apply @retry to the async def function itself"
)
_IN_PLAIN = " inside a plain (not async) function"


def plain(
    func: Callable[P, T],
    policy: RetryPolicy,
    on_retry: Hook,
    sleep: Sleep,
    clock: Clock,
    rng: random.Random | None,
) -> Callable[P, T]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        run = Run(policy, clock, rng)
        while True:
            try:
                result = func(*args, **kwargs)
            except Exception as error:
                event = run.failed(error)
                if event is None:
                    if run.final is None:
                        raise
                    raise run.final from error
            else:
                # A coroutine handed back here would fail only when awaited, outside
                # the retries; returning it would silently drop the policy.
                refuse_awaitable(result, _NOT_AWAITED)
                return result
            if on_retry is not None:
                refuse_awaitable(on_retry(event), "on_retry returned an awaitable" + _IN_PLAIN)
            # time.sleep is looked up at each wait, so tools that patch it still work.
            pause = time.sleep if sleep is None else sleep
            refuse_awaitable(pause(event.wait), "sleep returned an awaitable" + _IN_PLAIN)

    return wrapper


def refuse_awaitable(result: object, message: str) -> None:
    if inspect.isawaitable(result):
        if inspect.iscoroutine(result):
            result.close()  # silence the "never awaited" warning
        raise TypeError(message)


def coroutine(
    func: Callable[..., Any],
    policy: RetryPolicy,
    on_retry: Hook,
    sleep: Sleep,
    clock: Clock,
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
