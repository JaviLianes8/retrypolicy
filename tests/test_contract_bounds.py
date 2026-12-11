"""Edges: the longest wait, a misbehaving rng or clock, and what RetryError accepts and keeps."""

from __future__ import annotations

import dataclasses
import inspect
import math
import pickle
import random
import time
from collections.abc import Iterator
from typing import Any

import pytest
from support import FakeTime, Script

from retrypolicy import RetryError, RetryPolicy, retry

MAX_WAIT = 1_000_000.0


def make(**fields: Any) -> RetryPolicy:
    return RetryPolicy(**fields)


@pytest.mark.parametrize("name", ["delay", "max_delay"])
def test_waits_longer_than_every_platform_sleep_accepts_are_refused(name: str) -> None:
    for bad in (MAX_WAIT + 1, 4294968.0, 1e300):
        with pytest.raises(ValueError, match=f"{name} must be <= 1000000$"):
            make(**{name: bad})
    assert getattr(make(**{name: MAX_WAIT}), name) == MAX_WAIT
    assert getattr(make(**{name: 10**6}), name) == MAX_WAIT


class Stray(random.Random):
    """A generator whose random() returns whatever it is told."""

    values: Iterator[float] = iter(())

    def random(self) -> float:
        return next(self.values)


def stray(values: list[float]) -> Stray:
    # Python 3.10 seeds a Random subclass with its first constructor argument, so the
    # values are set afterwards.
    rng = Stray(0)
    rng.values = iter(values)
    return rng


@pytest.mark.parametrize(
    ("draw", "expected"),
    [(1.5, 0.0), (-0.5, 4.0), (math.nan, 4.0), (math.inf, 0.0), (-math.inf, 4.0), (1e300, 0.0)],
)
def test_a_stray_rng_cannot_push_a_wait_outside_zero_and_the_cap(
    draw: float, expected: float
) -> None:
    policy = RetryPolicy(attempts=2, delay=4.0, max_delay=4.0, jitter=1.0)
    assert list(policy.waits(stray([draw]))) == [expected]
    fake = FakeTime()
    script = Script([OSError(), "ok"], fake)
    retry(policy, sleep=fake.sleep, clock=fake.clock, rng=stray([draw]))(script)()
    assert fake.slept == [expected]


def test_jittered_waits_lie_between_both_ends_inclusive() -> None:
    # The lower end w * (1 - jitter) is reached by rounding: 4 - (1 - 2**-53) is 3.0.
    policy = RetryPolicy(attempts=3, delay=4.0, backoff=1.0, jitter=0.25)
    assert list(policy.waits(stray([1 - 2**-53, 0.0]))) == [3.0, 4.0]
    # A subnormal delay with full jitter can round all the way down to zero.
    tiny = RetryPolicy(attempts=2, delay=5e-324, jitter=1.0)
    assert list(tiny.waits(stray([0.9]))) == [0.0]


def test_the_default_clock_is_looked_up_at_each_call(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeTime(start=0.0)
    script = Script([OSError(), OSError(), "ok"], fake, cost=10.0)
    wrapped = retry(RetryPolicy(attempts=5, delay=1.0, timeout=12.0), sleep=fake.sleep)(script)
    monkeypatch.setattr(time, "monotonic", fake.clock)
    with pytest.raises(RetryError) as caught:
        wrapped()
    assert caught.value.reason == "timeout" and script.calls == 2


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, 10**400])
@pytest.mark.parametrize("when", ["start", "failure"])
def test_a_clock_that_reads_a_non_finite_time_raises_instead_of_ignoring_the_budget(
    bad: float, when: str
) -> None:
    readings = iter([bad] if when == "start" else [0.0, bad])
    script = Script([OSError(), "ok"])
    policy = RetryPolicy(delay=5.0, timeout=1.0)
    wrapped = retry(policy, sleep=lambda _: None, clock=lambda: next(readings))(script)
    with pytest.raises(ValueError, match="clock must return a finite number of seconds"):
        wrapped()
    assert script.calls == (0 if when == "start" else 1)


@pytest.mark.parametrize("bad", ["12.0", None, True, [1.0]])
def test_a_clock_that_reads_no_number_raises_type_error(bad: Any) -> None:
    wrapped = retry(clock=lambda: bad)(Script(["ok"]))
    with pytest.raises(TypeError, match="clock must return seconds as an int or float"):
        wrapped()


def test_a_clock_that_goes_backwards_counts_as_no_time_and_keeps_the_budget() -> None:
    readings = iter([100.0, 40.0, 103.5])
    events: list[float] = []
    script = Script([OSError(), OSError(), "never"])
    policy = RetryPolicy(attempts=5, delay=1.0, backoff=1.0, timeout=4.0)
    wrapped = retry(
        policy,
        sleep=lambda _: None,
        clock=lambda: next(readings),
        on_retry=lambda e: events.append(e.elapsed),
    )(script)
    with pytest.raises(RetryError) as caught:
        wrapped()
    # Backwards: elapsed 0, retried; then 3.5 + 1 >= 4 ends it on time.
    assert events == [0.0] and caught.value.reason == "timeout" and script.calls == 2


def test_retry_error_pickling_keeps_notes_and_added_attributes() -> None:
    error = RetryError(2, "attempts", OSError("x"))
    vars(error)["__notes__"] = ["while syncing"]  # what add_note does on 3.11+
    error.request_id = "r-17"  # type: ignore[attr-defined]
    copy = pickle.loads(pickle.dumps(error))
    assert copy.__notes__ == ["while syncing"]
    assert copy.request_id == "r-17"
    assert (copy.attempts, copy.reason, str(copy)) == (2, "attempts", str(error))


@pytest.mark.parametrize("reason", ["bogus", "Attempts", "", None, 1])
def test_retry_error_refuses_an_unknown_reason(reason: Any) -> None:
    with pytest.raises(ValueError, match="reason must be 'attempts' or 'timeout'"):
        RetryError(1, reason, OSError())


def test_retry_error_refuses_a_count_below_one_or_not_an_int() -> None:
    for low in (0, -3):
        with pytest.raises(ValueError, match="attempts must be at least 1"):
            RetryError(low, "attempts", OSError())
    for bad in (True, 1.0, "2"):
        with pytest.raises(TypeError, match="attempts must be an int"):
            RetryError(bad, "attempts", OSError())  # type: ignore[arg-type]


def test_type_names_of_exactly_sixty_characters_are_kept_and_longer_ones_cut() -> None:
    sixty = type("E" * 60, (Exception,), {})
    assert str(RetryError(1, "attempts", sixty())).endswith(": " + "E" * 60)
    longer = type("F" * 61, (Exception,), {})
    assert str(RetryError(1, "attempts", longer())).endswith(": " + "F" * 57 + "...")


def test_the_constructor_takes_one_class_but_stores_and_types_a_tuple() -> None:
    params = inspect.signature(RetryPolicy).parameters
    fields = {f.name: f.default for f in dataclasses.fields(RetryPolicy)}
    assert list(params) == list(fields)
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in params.values())
    assert {n: p.default for n, p in params.items()} == fields
    hints = inspect.get_annotations(RetryPolicy)
    assert hints["exceptions"] == "tuple[type[Exception], ...]"
    assert RetryPolicy(exceptions=OSError).exceptions == (OSError,)
