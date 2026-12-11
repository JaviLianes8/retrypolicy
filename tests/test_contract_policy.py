"""RetryPolicy: what it accepts, what it refuses, and the waits it yields."""

from __future__ import annotations

import asyncio
import math
import random
from typing import Any

import pytest

from retrypolicy import RetryPolicy


def make(**fields: Any) -> RetryPolicy:
    return RetryPolicy(**fields)


NUMBERS = ["delay", "backoff", "max_delay", "jitter", "timeout"]


@pytest.mark.parametrize("name", NUMBERS)
@pytest.mark.parametrize("bad", ["1", None, True, [1.0], 1j])
def test_number_fields_refuse_non_numbers_with_type_error(name: str, bad: Any) -> None:
    if name == "timeout" and bad is None:
        return  # None means "no budget"
    with pytest.raises(TypeError, match=name):
        make(**{name: bad})


@pytest.mark.parametrize("name", NUMBERS)
@pytest.mark.parametrize("bad", [math.inf, -math.inf, math.nan, 10**400])
def test_number_fields_refuse_non_finite_values(name: str, bad: Any) -> None:
    with pytest.raises(ValueError, match=f"{name} must be finite"):
        make(**{name: bad})


@pytest.mark.parametrize(
    ("name", "bad", "message"),
    [
        ("delay", -0.001, "delay must be >= 0"),
        ("backoff", 0.999, "backoff must be >= 1"),
        ("max_delay", -1, "max_delay must be >= 0"),
        ("jitter", -0.1, "jitter must be >= 0"),
        ("jitter", 1.0001, "jitter must be <= 1"),
        ("timeout", 0, "timeout must be > 0"),
        ("timeout", -5.0, "timeout must be > 0"),
    ],
)
def test_number_fields_refuse_values_out_of_range(name: str, bad: float, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        make(**{name: bad})


@pytest.mark.parametrize(
    ("name", "edge"),
    [("delay", 0), ("backoff", 1), ("max_delay", 0), ("jitter", 0), ("jitter", 1)],
)
def test_number_fields_accept_their_edges_and_store_floats(name: str, edge: int) -> None:
    value = getattr(make(**{name: edge}), name)
    assert value == edge and type(value) is float


def test_timeout_is_stored_as_float_or_none() -> None:
    assert RetryPolicy(timeout=2).timeout == 2.0
    assert type(RetryPolicy(timeout=2).timeout) is float
    assert RetryPolicy().timeout is None


def test_attempts_must_be_a_plain_int_of_at_least_one() -> None:
    assert RetryPolicy(attempts=1).attempts == 1
    for bad in (1.0, "3", True, None):
        with pytest.raises(TypeError, match="attempts must be an int"):
            RetryPolicy(attempts=bad)  # type: ignore[arg-type]
    for low in (0, -1, -(10**5000)):
        with pytest.raises(ValueError, match="attempts must be at least 1"):
            RetryPolicy(attempts=low)


def test_exceptions_accept_one_class_or_a_tuple_and_store_a_tuple() -> None:
    assert RetryPolicy(exceptions=OSError).exceptions == (OSError,)
    both = (OSError, ValueError)
    assert RetryPolicy(exceptions=both).exceptions == both


@pytest.mark.parametrize(
    "bad",
    [KeyboardInterrupt, SystemExit, GeneratorExit, BaseException, asyncio.CancelledError],
)
def test_exceptions_refuse_base_exceptions_that_must_never_be_retried(bad: Any) -> None:
    with pytest.raises(TypeError, match="Exception subclasses"):
        RetryPolicy(exceptions=bad)
    with pytest.raises(TypeError, match="Exception subclasses"):
        RetryPolicy(exceptions=(OSError, bad))


@pytest.mark.parametrize("bad", [ValueError("x"), "OSError", int, [OSError], None])
def test_exceptions_refuse_anything_but_exception_classes(bad: Any) -> None:
    with pytest.raises(TypeError, match="exceptions must be"):
        RetryPolicy(exceptions=bad)


def test_exceptions_refuse_an_empty_tuple() -> None:
    with pytest.raises(ValueError, match="at least one"):
        RetryPolicy(exceptions=())


def test_retry_if_must_be_callable_and_reraise_a_bool() -> None:
    with pytest.raises(TypeError, match="retry_if must be callable"):
        RetryPolicy(retry_if=True)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="reraise must be a bool"):
        RetryPolicy(reraise=1)  # type: ignore[arg-type]


def test_waits_follow_the_capped_geometric_formula() -> None:
    policy = RetryPolicy(attempts=7, delay=0.5, backoff=2.0, max_delay=5.0)
    assert list(policy.waits()) == [0.5, 1.0, 2.0, 4.0, 5.0, 5.0]


def test_waits_count_is_attempts_minus_one() -> None:
    assert list(RetryPolicy(attempts=1).waits()) == []
    assert len(list(RetryPolicy(attempts=10).waits())) == 9


def test_a_delay_above_the_cap_is_capped_from_the_first_wait() -> None:
    assert list(RetryPolicy(attempts=3, delay=9.0, max_delay=2.0).waits()) == [2.0, 2.0]


def test_backoff_one_gives_constant_waits_and_delay_zero_gives_zeros() -> None:
    assert list(RetryPolicy(attempts=4, delay=0.3, backoff=1.0).waits()) == [0.3] * 3
    assert list(RetryPolicy(attempts=4, delay=0.0, backoff=9.0).waits()) == [0.0] * 3


def test_waits_stay_finite_and_capped_however_long_the_run() -> None:
    policy = RetryPolicy(attempts=5000, delay=1.0, backoff=1e300, max_delay=1e308)
    waits = list(policy.waits())
    assert all(math.isfinite(w) and w <= 1e308 for w in waits)
    assert waits[-1] == 1e308


def test_jitter_draws_from_the_half_open_interval_below_the_capped_wait() -> None:
    policy = RetryPolicy(attempts=2001, delay=4.0, backoff=1.0, jitter=0.25)
    waits = list(policy.waits(random.Random(1)))
    assert all(3.0 < w <= 4.0 for w in waits)
    assert min(waits) < 3.01 and max(waits) > 3.99


def test_full_jitter_spans_zero_to_the_wait_and_is_applied_after_the_cap() -> None:
    policy = RetryPolicy(attempts=2001, delay=50.0, max_delay=2.0, jitter=1.0)
    waits = list(policy.waits(random.Random(2)))
    assert all(0.0 < w <= 2.0 for w in waits)
    assert min(waits) < 0.01 and max(waits) > 1.99


def test_jitter_is_reproducible_with_a_seeded_rng_and_uses_one_draw_per_wait() -> None:
    policy = RetryPolicy(attempts=6, delay=1.0, jitter=0.5)
    first, second = random.Random(9), random.Random(9)
    assert list(policy.waits(first)) == list(policy.waits(second))
    reference = random.Random(9)
    expected = [w * (1 - 0.5 * reference.random()) for w in (1.0, 2.0, 4.0, 8.0, 16.0)]
    assert list(policy.waits(random.Random(9))) == pytest.approx(expected, rel=1e-15)


def test_no_jitter_draws_nothing_from_the_rng() -> None:
    rng = random.Random(3)
    state = rng.getstate()
    list(RetryPolicy(attempts=5).waits(rng))
    assert rng.getstate() == state


def test_waits_refuse_a_wrong_rng_at_the_call() -> None:
    with pytest.raises(TypeError, match=r"rng must be a random.Random"):
        RetryPolicy().waits(42)  # type: ignore[arg-type]


def test_waits_without_rng_use_the_random_module(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(random, "random", lambda: 0.5)
    assert list(RetryPolicy(attempts=3, delay=2.0, jitter=1.0).waits()) == [1.0, 2.0]


def test_each_waits_call_starts_over() -> None:
    policy = RetryPolicy(attempts=4, delay=1.0)
    assert list(policy.waits()) == list(policy.waits()) == [1.0, 2.0, 4.0]


def test_is_retryable_needs_a_matching_class_and_a_true_predicate() -> None:
    policy = RetryPolicy(exceptions=OSError, retry_if=lambda e: "busy" in str(e))
    assert policy.is_retryable(OSError("busy"))
    assert policy.is_retryable(ConnectionError("busy"))
    assert not policy.is_retryable(OSError("gone"))
    assert not policy.is_retryable(ValueError("busy"))
    assert not policy.is_retryable(KeyboardInterrupt())
    truthy = RetryPolicy(retry_if=lambda e: 1)  # type: ignore[arg-type,return-value]
    assert truthy.is_retryable(ValueError()) is True
