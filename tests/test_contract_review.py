"""Second QA round: the exact retry rule, what RetryError and the numeric fields accept."""

from __future__ import annotations

import pickle
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from support import Script

from retrypolicy import RetryError, RetryPolicy, retry

ROOT = Path(__file__).resolve().parents[1]
NUMERIC = ["delay", "backoff", "max_delay", "jitter", "timeout"]


class Flaky(TimeoutError, AssertionError):
    pass


def prose(name: str) -> str:
    path = ROOT / name
    if not path.is_file():
        pytest.skip(f"{name} is not shipped here")
    return " ".join(path.read_text(encoding="utf-8").split())


def test_an_error_inheriting_a_named_unrelated_class_is_retried_but_not_by_default() -> None:
    script = Script([Flaky(), "ok"])
    assert retry(RetryPolicy(exceptions=OSError), sleep=lambda _: None)(script)() == "ok"
    assert script.calls == 2
    script = Script([Flaky(), "ok"])
    with pytest.raises(Flaky):
        retry(sleep=lambda _: None)(script)()
    assert script.calls == 1


@pytest.mark.parametrize("name", ["GUIDE.md", "CHANGELOG.md"])
def test_the_docs_state_the_exact_rule_with_the_mixed_inheritance_example(name: str) -> None:
    text = prose(name)
    assert "never retried unless named" not in text
    assert "`class Flaky(TimeoutError, AssertionError)` is retried with `exceptions=OSError`" in (
        text
    )


@pytest.mark.parametrize("last", ["str", None, 3, OSError, [OSError()]])
def test_retry_error_refuses_a_last_that_is_not_an_exception_instance(last: Any) -> None:
    with pytest.raises(TypeError, match="last must be an exception instance, got "):
        RetryError(1, "attempts", last)


def test_retry_error_accepts_any_exception_instance_as_last() -> None:
    for last in (OSError(), KeyboardInterrupt(), Flaky()):
        assert RetryError(1, "timeout", last).last is last  # type: ignore[arg-type]


class TaggedRetryError(RetryError):
    def __init__(self, tag: str) -> None:
        super().__init__(3, "timeout", ValueError("x"))
        self.tag = tag


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_a_retry_error_subclass_with_its_own_init_pickles(protocol: int) -> None:
    error = TaggedRetryError("t-1")
    copy = pickle.loads(pickle.dumps(error, protocol=protocol))
    assert type(copy) is TaggedRetryError and str(copy) == str(error)
    assert (copy.tag, copy.attempts, copy.reason, type(copy.last)) == (
        "t-1",
        3,
        "timeout",
        ValueError,
    )


@pytest.mark.parametrize("name", NUMERIC)
@pytest.mark.parametrize("bad", [Fraction(1, 2), Decimal("0.5"), True, "1", None])
def test_numeric_fields_take_only_int_or_float(name: str, bad: Any) -> None:
    if bad is None and name == "timeout":
        return
    with pytest.raises(TypeError, match=f"^{name} must be an int or float, got "):
        RetryPolicy(**{name: bad})


def test_int_and_float_subclasses_are_accepted() -> None:
    class Seconds(float):
        pass

    class Count(int):
        pass

    policy = RetryPolicy(delay=Seconds(0.5), backoff=Count(2), timeout=Seconds(3.0))
    assert (policy.delay, policy.backoff, policy.timeout) == (0.5, 2.0, 3.0)


@pytest.mark.parametrize("bad", [Fraction(1, 2), Decimal("1.5")])
def test_a_clock_reading_a_fraction_or_decimal_is_refused(bad: Any) -> None:
    wrapped = retry(clock=lambda: bad)(Script(["ok"]))
    with pytest.raises(TypeError, match=r"^clock must return seconds as an int or float, got "):
        wrapped()


def test_the_docs_say_int_or_float_where_they_said_a_number() -> None:
    text = prose("GUIDE.md")
    assert "| a number" not in text and "finite number `" not in text
    assert "Numbers must be `int` or `float` (subclasses too, not `bool`)" in text
    assert "`Fraction`, `Decimal` and other numeric types raise `TypeError`" in text
    assert "`last` an exception instance" in text
