"""Callables that are not plain functions: async objects, partials, methods, awaitables."""

from __future__ import annotations

import asyncio
import functools
import inspect
from typing import Any

import pytest
from support import FakeTime, Script, no_unawaited_coroutine

from retrypolicy import RetryPolicy, retry

POLICY = RetryPolicy(attempts=3, delay=1.0)


class AsyncCallable:
    """An object whose ``__call__`` is ``async def``, failing on a script."""

    def __init__(self, steps: list[object]) -> None:
        self.script = Script(steps)

    async def __call__(self, suffix: str = "") -> object:
        return f"{self.script()}{suffix}"


def run_async(wrapped: Any, *args: Any) -> Any:
    return asyncio.run(wrapped(*args))


def test_an_object_with_an_async_call_is_retried_as_a_coroutine() -> None:
    fake = FakeTime()
    target = AsyncCallable([ConnectionError(), ConnectionError(), "ok"])
    wrapped = retry(POLICY, sleep=fake.asleep)(target)
    assert inspect.iscoroutinefunction(wrapped)
    assert run_async(wrapped, "!") == "ok!"
    assert target.script.calls == 3 and fake.slept == [1.0, 2.0]


def test_partials_of_async_functions_and_objects_are_retried_as_coroutines() -> None:
    script = Script([OSError(), "done"])

    async def fetch(prefix: str) -> str:
        return f"{prefix}{script()}"

    fake = FakeTime()
    wrapped = retry(POLICY, sleep=fake.asleep)(functools.partial(fetch, ">"))
    assert inspect.iscoroutinefunction(wrapped)
    assert run_async(wrapped) == ">done" and script.calls == 2
    target = AsyncCallable([OSError(), "ok"])
    nested = functools.partial(functools.partial(target, "?"))
    assert run_async(retry(POLICY, sleep=fake.asleep)(nested)) == "ok?"
    assert target.script.calls == 2


def test_a_partial_of_a_partial_that_is_not_flattened_is_still_retried_as_a_coroutine() -> None:
    target = AsyncCallable([OSError(), "ok"])
    inner = functools.partial(target, "1")
    inner.tag = 1  # type: ignore[attr-defined]  # an attribute stops partial flattening
    outer = functools.partial(inner)
    assert outer.func is inner
    wrapped = retry(POLICY, sleep=FakeTime().asleep)(outer)
    assert inspect.iscoroutinefunction(wrapped)
    assert run_async(wrapped) == "ok1" and target.script.calls == 2


@pytest.mark.parametrize("make", ["lambda", "sync_def", "future"])
def test_a_plain_callable_returning_an_awaitable_is_refused_at_the_call(make: str) -> None:
    calls: list[int] = []

    async def work() -> str:
        return "never awaited"

    def produce() -> Any:
        calls.append(1)
        if make == "future":
            return asyncio.Future(loop=loop)
        return work()

    loop = asyncio.new_event_loop()
    func = (lambda: produce()) if make == "lambda" else produce
    wrapped = retry(POLICY, sleep=lambda _: None)(func)
    assert not inspect.iscoroutinefunction(wrapped)

    def call() -> None:
        with pytest.raises(TypeError, match="apply @retry to the async def function"):
            wrapped()

    try:
        no_unawaited_coroutine(call)
    finally:
        loop.close()
    assert calls == [1]


def test_generator_call_methods_are_refused_like_generator_functions() -> None:
    class Numbers:
        def __call__(self) -> Any:
            yield 1

    class AsyncNumbers:
        async def __call__(self) -> Any:
            yield 1

    for target in (Numbers(), AsyncNumbers(), functools.partial(Numbers())):
        with pytest.raises(TypeError, match="generator function"):
            retry()(target)


def make_service() -> Any:
    """A fresh class with methods decorated in both orders, plain and async."""
    calls: list[str] = []
    fails = {"static": 1, "cls": 1, "astatic": 1, "acls": 1, "below": 1, "abelow": 1}

    def step(name: str) -> None:
        calls.append(name)
        if fails[name] > 0:
            fails[name] -= 1
            raise ConnectionError(name)

    class Service:
        log = calls

        @retry(RetryPolicy(delay=0.0))
        @staticmethod
        def static(value: int) -> int:
            step("static")
            return value * 2

        @retry(RetryPolicy(delay=0.0))
        @classmethod
        def cls(cls, value: int) -> str:
            step("cls")
            return f"{cls.__name__}:{value}"

        @retry(RetryPolicy(delay=0.0))
        @staticmethod
        async def astatic(value: int) -> int:
            step("astatic")
            return value + 1

        @retry(RetryPolicy(delay=0.0))
        @classmethod
        async def acls(cls) -> str:
            step("acls")
            return cls.__name__

        @staticmethod
        @retry(RetryPolicy(delay=0.0))
        def below(value: int) -> int:
            step("below")
            return value

        @classmethod
        @retry(RetryPolicy(delay=0.0))
        async def abelow(cls) -> str:
            step("abelow")
            return cls.__name__

    return Service


def test_retry_above_staticmethod_and_classmethod_keeps_the_binding_and_retries() -> None:
    service_class = make_service()
    service = service_class()
    assert isinstance(inspect.getattr_static(service_class, "static"), staticmethod)
    assert isinstance(inspect.getattr_static(service_class, "cls"), classmethod)
    assert service.static(4) == 8 and service_class.static(5) == 10
    assert service.cls(1) == "Service:1" and service_class.cls(2) == "Service:2"
    assert asyncio.run(service.astatic(1)) == 2
    assert asyncio.run(service_class.acls()) == "Service"
    assert inspect.iscoroutinefunction(service_class.astatic)
    assert inspect.iscoroutinefunction(service_class.acls)
    # One failure and one retry on the first call of each, later calls succeed at once.
    log = service_class.log
    assert [log.count(n) for n in ("static", "cls", "astatic", "acls")] == [3, 3, 2, 2]


def test_the_documented_order_below_staticmethod_and_classmethod_works() -> None:
    service_class = make_service()
    assert service_class().below(7) == 7
    assert asyncio.run(service_class().abelow()) == "Service"
    assert [service_class.log.count(n) for n in ("below", "abelow")] == [2, 2]
