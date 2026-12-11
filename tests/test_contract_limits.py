"""The time budget, the error message, pickling and threads."""

from __future__ import annotations

import pickle
import threading

import pytest
from support import FakeTime, Script

from retrypolicy import RetryError, RetryPolicy, retry


def timed(policy: RetryPolicy, cost: float, failures: int = 50) -> tuple[Script, FakeTime, object]:
    fake = FakeTime()
    script = Script([OSError()] * failures + ["ok"], fake, cost=cost)
    try:
        outcome: object = retry(policy, sleep=fake.sleep, clock=fake.clock)(script)()
    except RetryError as error:
        outcome = error
    return script, fake, outcome


def test_no_retry_starts_at_or_past_the_budget() -> None:
    # Calls take no time: waits 1, 2, 4 sum to 7; the next (8) would end at 15 >= 10.
    policy = RetryPolicy(attempts=20, delay=1.0, timeout=10.0)
    script, fake, outcome = timed(policy, cost=0.0)
    assert isinstance(outcome, RetryError) and outcome.reason == "timeout"
    assert fake.slept == [1.0, 2.0, 4.0] and script.calls == 4
    assert outcome.attempts == 4


def test_a_retry_that_would_start_exactly_at_the_budget_is_not_made() -> None:
    policy = RetryPolicy(attempts=20, delay=1.0, backoff=1.0, timeout=3.0)
    script, fake, outcome = timed(policy, cost=0.0)
    assert fake.slept == [1.0, 1.0] and script.calls == 3
    assert isinstance(outcome, RetryError) and outcome.reason == "timeout"


def test_a_retry_just_inside_the_budget_is_made() -> None:
    policy = RetryPolicy(attempts=20, delay=1.0, backoff=1.0, timeout=3.0001)
    script, fake, _ = timed(policy, cost=0.0)
    assert fake.slept == [1.0, 1.0, 1.0] and script.calls == 4


def test_the_budget_counts_the_time_spent_inside_the_calls() -> None:
    policy = RetryPolicy(attempts=20, delay=0.5, backoff=1.0, timeout=5.0)
    script, fake, _ = timed(policy, cost=2.0)
    # call 1 ends at 2.0 (+0.5 = 2.5 < 5), call 2 ends at 4.5 (+0.5 = 5.0, stop).
    assert fake.slept == [0.5] and script.calls == 2


def test_a_first_call_slower_than_the_budget_is_not_retried() -> None:
    script, fake, outcome = timed(RetryPolicy(timeout=1.0), cost=5.0)
    assert script.calls == 1 and fake.slept == []
    assert isinstance(outcome, RetryError) and outcome.reason == "timeout"


def test_attempts_run_out_before_a_generous_budget() -> None:
    script, _, outcome = timed(RetryPolicy(attempts=3, timeout=1e9), cost=1.0)
    assert isinstance(outcome, RetryError) and outcome.reason == "attempts"
    assert script.calls == 3


def test_a_success_inside_the_budget_is_returned() -> None:
    policy = RetryPolicy(attempts=10, delay=1.0, timeout=100.0)
    script, _, outcome = timed(policy, cost=0.0, failures=3)
    assert outcome == "ok" and script.calls == 4


def test_reraise_also_applies_when_the_budget_runs_out() -> None:
    fake = FakeTime()
    last = OSError("late")
    script = Script([OSError(), last], fake, cost=3.0)
    policy = RetryPolicy(delay=1.0, timeout=5.0, reraise=True)
    with pytest.raises(OSError) as caught:
        retry(policy, sleep=fake.sleep, clock=fake.clock)(script)()
    assert caught.value is last


def test_the_message_names_counts_reason_and_type_but_never_the_error_text() -> None:
    secret = "password=hunter2 " * 1000
    error = RetryError(3, "attempts", ConnectionError(secret))
    assert str(error) == (
        "gave up after 3 attempts (attempts exhausted), last error: ConnectionError"
    )
    assert "hunter2" not in str(error) and "hunter2" not in repr(error)
    one = RetryError(1, "timeout", TimeoutError())
    assert str(one) == "gave up after 1 attempt (timeout reached), last error: TimeoutError"


def test_huge_type_names_are_cut_in_messages() -> None:
    huge = type("E" * 5000, (Exception,), {})
    message = str(RetryError(2, "attempts", huge()))
    assert len(message) < 150 and message.endswith("...")
    with pytest.raises(TypeError) as caught:
        RetryPolicy(delay=huge())
    assert len(str(caught.value)) < 120


def test_retry_error_survives_pickling() -> None:
    error = RetryError(4, "timeout", ConnectionError("x"))
    copy = pickle.loads(pickle.dumps(error))
    assert type(copy) is RetryError and str(copy) == str(error)
    assert (copy.attempts, copy.reason, type(copy.last)) == (4, "timeout", ConnectionError)


def test_a_policy_survives_pickling_when_its_parts_do() -> None:
    policy = RetryPolicy(attempts=4, exceptions=(OSError, ValueError), timeout=3.0)
    assert pickle.loads(pickle.dumps(policy)) == policy


def test_one_decorated_function_is_safe_to_call_from_many_threads() -> None:
    local = threading.local()
    results: list[int] = []

    @retry(RetryPolicy(attempts=4, delay=0.0))
    def work(n: int) -> int:
        local.calls = getattr(local, "calls", 0) + 1
        if local.calls % 4:
            raise OSError
        return n

    def worker(n: int) -> None:
        local.calls = 0
        for _ in range(50):
            results.append(work(n))

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == sorted(n for n in range(8) for _ in range(50))
