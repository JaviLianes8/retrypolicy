import pytest

from retrypolicy import Retry, RetryError, retry


def test_returns_as_soon_as_the_call_succeeds() -> None:
    calls = []

    @retry(Retry(attempts=3, delay=0), sleep=lambda _: None)
    def flaky() -> str:
        calls.append(1)
        if len(calls) < 2:
            raise ValueError("not yet")
        return "ok"

    assert flaky() == "ok"
    assert len(calls) == 2


def test_gives_up_and_chains_the_last_error() -> None:
    @retry(Retry(attempts=2, delay=0), sleep=lambda _: None)
    def always_fails() -> None:
        raise ValueError("nope")

    with pytest.raises(RetryError) as caught:
        always_fails()

    assert caught.value.attempts == 2
    assert isinstance(caught.value.__cause__, ValueError)


def test_exceptions_outside_the_policy_are_not_retried() -> None:
    attempts = []

    @retry(Retry(attempts=3, delay=0, exceptions=(KeyError,)), sleep=lambda _: None)
    def wrong_error() -> None:
        attempts.append(1)
        raise ValueError("unhandled")

    with pytest.raises(ValueError):
        wrong_error()

    assert len(attempts) == 1


def test_it_waits_the_policy_durations_between_attempts() -> None:
    slept: list[float] = []

    @retry(Retry(attempts=3, delay=1.0, backoff=2.0), sleep=slept.append)
    def always_fails() -> None:
        raise RuntimeError("boom")

    with pytest.raises(RetryError):
        always_fails()

    assert slept == [1.0, 2.0]


def test_arguments_are_passed_through() -> None:
    @retry(Retry(attempts=1), sleep=lambda _: None)
    def add(a: int, b: int) -> int:
        return a + b

    assert add(2, 3) == 5
