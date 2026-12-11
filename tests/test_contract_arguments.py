"""What retry refuses: wrong arguments, generator functions and async hooks in sync code."""

from __future__ import annotations

import functools
from typing import Any

import pytest
from support import Script, no_unawaited_coroutine

from retrypolicy import RetryEvent, RetryPolicy, retry


def test_generator_functions_are_refused() -> None:
    def numbers() -> Any:
        yield 1

    async def anumbers() -> Any:
        yield 1

    for func in (numbers, anumbers, functools.partial(numbers)):
        with pytest.raises(TypeError, match="generator function"):
            retry()(func)


@pytest.mark.parametrize("bad", [RetryPolicy, lambda: None, 3, "policy"])
def test_retry_refuses_anything_but_a_policy(bad: Any) -> None:
    with pytest.raises(TypeError, match="retry\\(\\) takes a RetryPolicy"):
        retry(bad)


def test_bare_decorator_use_gets_a_hint() -> None:
    with pytest.raises(TypeError, match="parentheses"):
        retry(lambda: None)  # type: ignore[arg-type]


@pytest.mark.parametrize("name", ["on_retry", "sleep", "clock"])
def test_hooks_must_be_callable_or_none(name: str) -> None:
    with pytest.raises(TypeError, match=f"{name} must be callable or None"):
        retry(**{name: 5})  # type: ignore[arg-type]
    retry(**{name: None})


def test_rng_must_be_a_random_instance_and_targets_must_be_callable() -> None:
    with pytest.raises(TypeError, match=r"rng must be a random.Random"):
        retry(rng=7)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="only decorate a callable"):
        retry()(5)  # type: ignore[arg-type]


def test_a_sleep_that_returns_an_awaitable_is_refused_in_a_plain_function() -> None:
    async def asleep(_: float) -> None:
        return None

    script = Script([OSError(), "ok"])

    def call() -> None:
        with pytest.raises(TypeError, match="sleep returned an awaitable"):
            retry(sleep=asleep)(script)()

    # The refused coroutine is closed, so nothing warns that it was never awaited.
    no_unawaited_coroutine(call)


def test_an_on_retry_that_returns_an_awaitable_is_refused_in_a_plain_function() -> None:
    async def hook(_: RetryEvent) -> None:
        return None

    slept: list[float] = []
    script = Script([OSError(), "ok"])

    def call() -> None:
        with pytest.raises(TypeError, match="on_retry returned an awaitable"):
            retry(on_retry=hook, sleep=slept.append)(script)()

    no_unawaited_coroutine(call)
    assert slept == []


def test_an_error_inside_retry_if_propagates_with_the_failure_as_context() -> None:
    def broken(_: Exception) -> bool:
        raise LookupError("predicate")

    failure = OSError("first")
    script = Script([failure, "ok"])
    with pytest.raises(LookupError) as caught:
        retry(RetryPolicy(retry_if=broken), sleep=lambda _: None)(script)()
    assert caught.value.__context__ is failure and script.calls == 1
