"""retry on plain functions: calls, waits, giving up, and what is never retried."""

from __future__ import annotations

import inspect
import random
import time
from typing import Any

import pytest
from support import FakeTime, Script

from retrypolicy import RetryError, RetryEvent, RetryPolicy, retry


def run(policy: RetryPolicy, steps: list[object], **kw: Any) -> tuple[Script, FakeTime, Any]:
    fake = FakeTime()
    script = Script(steps, fake)
    wrapped = retry(policy, sleep=fake.sleep, clock=fake.clock, **kw)(script)
    try:
        outcome: Any = wrapped()
    except BaseException as error:
        outcome = error
    return script, fake, outcome


def test_a_first_success_returns_at_once_without_waiting() -> None:
    script, fake, outcome = run(RetryPolicy(), ["ok"])
    assert (outcome, script.calls, fake.slept) == ("ok", 1, [])


def test_failures_are_retried_with_the_policy_waits_until_success() -> None:
    policy = RetryPolicy(attempts=5, delay=1.0, backoff=3.0)
    script, fake, outcome = run(policy, [OSError(), OSError(), OSError(), "ok"])
    assert (outcome, script.calls, fake.slept) == ("ok", 4, [1.0, 3.0, 9.0])


def test_running_out_of_attempts_raises_retry_error_from_the_last_failure() -> None:
    errors = [OSError("1"), OSError("2"), OSError("3")]
    script, fake, outcome = run(RetryPolicy(attempts=3, delay=1.0), list(errors))
    assert isinstance(outcome, RetryError)
    assert (outcome.attempts, outcome.reason, script.calls) == (3, "attempts", 3)
    assert outcome.last is errors[2] and outcome.__cause__ is errors[2]
    assert fake.slept == [1.0, 2.0]


def test_a_single_attempt_policy_never_waits_and_wraps_the_failure() -> None:
    script, fake, outcome = run(RetryPolicy(attempts=1), [OSError()])
    assert isinstance(outcome, RetryError) and outcome.attempts == 1
    assert (script.calls, fake.slept) == (1, [])


def test_reraise_raises_the_last_failure_itself() -> None:
    errors = [OSError("1"), OSError("2")]
    script, _, outcome = run(RetryPolicy(attempts=2, reraise=True), list(errors))
    assert outcome is errors[1] and script.calls == 2


def test_errors_outside_the_policy_propagate_unchanged_at_once() -> None:
    error = ValueError("bad input")
    policy = RetryPolicy(exceptions=OSError)
    script, fake, outcome = run(policy, [OSError(), error, "never"])
    assert outcome is error and script.calls == 2 and fake.slept == [0.1]
    assert outcome.__cause__ is None


def test_retry_if_false_stops_at_once_with_the_error_unchanged() -> None:
    error = OSError("permanent")
    policy = RetryPolicy(retry_if=lambda e: "permanent" not in str(e))
    script, _, outcome = run(policy, [OSError("busy"), error, "never"])
    assert outcome is error and script.calls == 2


@pytest.mark.parametrize(
    "fatal", [KeyboardInterrupt(), SystemExit(3), GeneratorExit(), BaseException()]
)
def test_base_exceptions_are_never_retried_even_by_the_widest_policy(
    fatal: BaseException,
) -> None:
    script, fake, outcome = run(RetryPolicy(attempts=10), [OSError(), fatal, "never"])
    assert outcome is fatal and script.calls == 2 and fake.slept == [0.1]


def test_an_error_raised_while_sleeping_propagates() -> None:
    def interrupted(_: float) -> None:
        raise KeyboardInterrupt

    calls = []

    @retry(RetryPolicy(), sleep=interrupted)
    def fails() -> None:
        calls.append(1)
        raise OSError

    with pytest.raises(KeyboardInterrupt):
        fails()
    assert calls == [1]


def test_on_retry_sees_every_retry_before_its_wait() -> None:
    events: list[RetryEvent] = []
    fake = FakeTime()
    errors = [OSError("a"), TimeoutError("b")]
    script = Script([*errors, "ok"], fake, cost=0.5)

    def hook(event: RetryEvent) -> None:
        assert len(fake.slept) == event.attempt - 1  # called before the wait
        events.append(event)

    wrapped = retry(RetryPolicy(delay=2.0), on_retry=hook, sleep=fake.sleep, clock=fake.clock)
    assert wrapped(script)() == "ok"
    assert [(e.attempt, e.error, e.wait, e.elapsed) for e in events] == [
        (1, errors[0], 2.0, 0.5),
        (2, errors[1], 4.0, 3.0),
    ]


def test_on_retry_is_not_called_when_giving_up_or_on_success() -> None:
    events: list[RetryEvent] = []
    run(RetryPolicy(attempts=2), [OSError(), OSError()], on_retry=events.append)
    assert len(events) == 1
    run(RetryPolicy(attempts=2), ["ok"], on_retry=events.append)
    assert len(events) == 1


def test_an_error_in_a_hook_ends_the_call() -> None:
    def broken(_: RetryEvent) -> None:
        raise RuntimeError("hook")

    script, fake, outcome = run(RetryPolicy(), [OSError(), "ok"], on_retry=broken)
    assert isinstance(outcome, RuntimeError) and script.calls == 1 and fake.slept == []


def test_arguments_and_return_value_pass_through() -> None:
    seen = []

    @retry(RetryPolicy(delay=0.0))
    def add(a: int, b: int = 0, *rest: int, scale: int = 1) -> int:
        seen.append((a, b, rest, scale))
        if len(seen) == 1:
            raise OSError
        return (a + b + sum(rest)) * scale

    assert add(1, 2, 3, scale=10) == 60
    assert seen == [(1, 2, (3,), 10)] * 2


def test_the_wrapper_keeps_name_doc_signature_and_wrapped() -> None:
    def fetch(url: str, *, timeout: float = 1.0) -> bytes:
        """Fetch a url."""
        return b""

    wrapped = retry()(fetch)
    assert wrapped.__name__ == "fetch" and wrapped.__doc__ == "Fetch a url."
    assert inspect.signature(wrapped) == inspect.signature(fetch)
    assert wrapped.__wrapped__ is fetch  # type: ignore[attr-defined]
    assert not inspect.iscoroutinefunction(wrapped)


def test_default_policy_sleep_and_clock_are_real(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    script = Script([OSError(), OSError(), OSError()])
    wrapped = retry()(script)
    monkeypatch.setattr(time, "sleep", slept.append)  # patched after decorating
    with pytest.raises(RetryError) as caught:
        wrapped()
    assert (caught.value.attempts, slept) == (3, [0.1, 0.2])


def test_every_call_starts_with_a_fresh_budget() -> None:
    fake = FakeTime()
    script = Script([OSError(), "a", OSError(), OSError(), "b"], fake)
    wrapped = retry(RetryPolicy(attempts=3), sleep=fake.sleep, clock=fake.clock)(script)
    assert (wrapped(), wrapped()) == ("a", "b")
    assert fake.slept == [0.1, 0.1, 0.2]


def test_the_rng_given_to_retry_drives_the_jitter() -> None:
    policy = RetryPolicy(attempts=4, delay=1.0, jitter=1.0)
    _, fake, _ = run(policy, [OSError()] * 4, rng=random.Random(5))
    assert fake.slept == list(policy.waits(random.Random(5)))
