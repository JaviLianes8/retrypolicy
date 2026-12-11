import pytest

from retrypolicy import Retry


def test_waits_follow_the_backoff_curve() -> None:
    policy = Retry(attempts=4, delay=1.0, backoff=2.0)
    assert list(policy.waits()) == [1.0, 2.0, 4.0]


def test_waits_are_capped_by_max_delay() -> None:
    policy = Retry(attempts=4, delay=1.0, backoff=3.0, max_delay=2.0)
    assert list(policy.waits()) == [1.0, 2.0, 2.0]


def test_a_single_attempt_never_waits() -> None:
    assert list(Retry(attempts=1).waits()) == []


def test_attempts_below_one_are_rejected() -> None:
    with pytest.raises(ValueError):
        Retry(attempts=0)


def test_backoff_below_one_is_rejected() -> None:
    with pytest.raises(ValueError):
        Retry(backoff=0.5)
