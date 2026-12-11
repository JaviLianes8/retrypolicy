"""Programming errors, RecursionError and MemoryError are retried only when named."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from support import FakeTime, Script

from retrypolicy import RetryError, RetryPolicy, retry

NEVER_BY_DEFAULT = [
    AssertionError,
    AttributeError,
    ImportError,
    MemoryError,
    NameError,
    NotImplementedError,
    RecursionError,
    SyntaxError,
    TypeError,
]
SUBCLASSES = [ModuleNotFoundError, UnboundLocalError, IndentationError, TabError]


def run(policy: RetryPolicy, steps: list[object]) -> tuple[Script, FakeTime, Any]:
    fake = FakeTime()
    script = Script(steps, fake)
    try:
        outcome: Any = retry(policy, sleep=fake.sleep, clock=fake.clock)(script)()
    except BaseException as error:
        outcome = error
    return script, fake, outcome


@pytest.mark.parametrize("kind", NEVER_BY_DEFAULT + SUBCLASSES)
def test_the_default_policy_lets_them_propagate_on_the_first_attempt(kind: Any) -> None:
    error = kind("bug")
    script, fake, outcome = run(RetryPolicy(), [error, "never"])
    assert outcome is error and script.calls == 1 and fake.slept == []
    assert RetryPolicy().is_retryable(error) is False


@pytest.mark.parametrize("kind", NEVER_BY_DEFAULT)
@pytest.mark.parametrize("broad", [Exception, RuntimeError, LookupError, (OSError, Exception)])
def test_a_broader_class_does_not_cover_them(kind: Any, broad: Any) -> None:
    error = kind("bug")
    script, _, outcome = run(RetryPolicy(exceptions=broad), [error, "never"])
    assert outcome is error and script.calls == 1


@pytest.mark.parametrize("kind", NEVER_BY_DEFAULT)
def test_naming_one_in_exceptions_retries_it(kind: Any) -> None:
    script, fake, outcome = run(RetryPolicy(exceptions=(OSError, kind)), [kind(), kind(), "ok"])
    assert (outcome, script.calls, fake.slept) == ("ok", 3, [0.1, 0.2])
    _, _, outcome = run(RetryPolicy(exceptions=kind, attempts=2), [kind(), kind()])
    assert isinstance(outcome, RetryError) and outcome.attempts == 2


def test_naming_a_parent_or_a_subclass_covers_the_subclass_raised() -> None:
    script, _, outcome = run(RetryPolicy(exceptions=ImportError), [ModuleNotFoundError(), "ok"])
    assert (outcome, script.calls) == ("ok", 2)
    named = RetryPolicy(exceptions=ModuleNotFoundError)
    assert named.is_retryable(ModuleNotFoundError()) and not named.is_retryable(ImportError())


def test_an_error_that_is_also_a_named_transient_class_is_retried() -> None:
    class ConfusedError(TypeError, ConnectionError):
        pass

    script, _, outcome = run(RetryPolicy(exceptions=ConnectionError), [ConfusedError(), "ok"])
    assert (outcome, script.calls) == ("ok", 2)
    script, _, outcome = run(RetryPolicy(), [ConfusedError(), "ok"])
    assert isinstance(outcome, ConfusedError) and script.calls == 1


def test_ordinary_errors_are_still_retried_by_default() -> None:
    for error in (ValueError(), KeyError(), RuntimeError(), ConnectionError(), ZeroDivisionError()):
        assert RetryPolicy().is_retryable(error), error
    script, _, outcome = run(RetryPolicy(), [ValueError(), KeyError(), "ok"])
    assert (outcome, script.calls) == ("ok", 3)


def test_nested_decorated_recursion_stays_linear() -> None:
    # Each level used to retry the RecursionError of the level below: 2**16 calls here.
    calls = [0]

    @retry(RetryPolicy(attempts=2, delay=0.0))
    def descend(depth: int) -> int:
        calls[0] += 1
        if depth == 0:
            raise RecursionError("maximum recursion depth exceeded")
        return descend(depth - 1)

    with pytest.raises(RecursionError):
        descend(15)
    assert calls[0] == 16


def test_a_real_stack_overflow_propagates_after_one_call() -> None:
    calls = [0]

    def forever(n: int) -> int:
        return forever(n + 1) + 1

    @retry(RetryPolicy(attempts=5, delay=0.0))
    def entry() -> int:
        calls[0] += 1
        return forever(0)

    with pytest.raises(RecursionError):
        entry()
    assert calls[0] == 1


def test_async_functions_follow_the_same_rule() -> None:
    fake = FakeTime()
    script = Script([AttributeError("typo"), "never"], fake)
    wrapped = retry(RetryPolicy(), sleep=fake.asleep, clock=fake.clock)(script.acall)
    with pytest.raises(AttributeError):
        asyncio.run(wrapped())
    assert script.calls == 1
    named = Script([AttributeError("lazy"), "ok"], fake)
    policy = RetryPolicy(exceptions=AttributeError)
    assert asyncio.run(retry(policy, sleep=fake.asleep)(named.acall)()) == "ok"
    assert named.calls == 2
