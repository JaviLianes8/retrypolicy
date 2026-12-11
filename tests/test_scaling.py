"""Cost grows linearly with the number of attempts, and huge inputs stay cheap."""

from __future__ import annotations

import time
from collections.abc import Callable

from retrypolicy import RetryError, RetryPolicy, retry


def best_of(runs: int, job: Callable[[], object]) -> float:
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        job()
        times.append(time.perf_counter() - start)
    return min(times)


def failing_run(attempts: int) -> Callable[[], object]:
    policy = RetryPolicy(attempts=attempts, delay=0.0)

    @retry(policy, sleep=lambda _: None)
    def always() -> None:
        raise OSError

    def job() -> object:
        try:
            always()
        except RetryError as error:
            return error
        raise AssertionError("expected RetryError")

    return job


def test_retrying_is_linear_in_the_number_of_attempts() -> None:
    small = best_of(3, failing_run(2_000))
    large = best_of(3, failing_run(20_000))
    assert large < small * 25  # linear would be about 10


def test_waits_are_linear_even_when_the_formula_overflows() -> None:
    def waits(count: int) -> Callable[[], object]:
        policy = RetryPolicy(attempts=count, delay=1.0, backoff=10.0, jitter=1.0)
        return lambda: sum(policy.waits())

    assert best_of(3, waits(200_000)) < best_of(3, waits(20_000)) * 25


def test_a_million_waits_stay_finite_and_capped() -> None:
    policy = RetryPolicy(attempts=1_000_001, delay=0.5, backoff=3.0, max_delay=7.0)
    count = 0
    for wait in policy.waits():
        count += 1
        assert wait <= 7.0
    assert count == 1_000_000


def test_giving_up_does_not_keep_every_failure_alive() -> None:
    error = failing_run(5_000)()
    assert isinstance(error, RetryError)
    # Only the last failure is held; earlier ones are not chained to it.
    assert error.last.__context__ is None and error.last.__cause__ is None
