"""Seeded property tests: random policies and failure scripts against a model written here.

The model restates the documented promise from scratch (closed-form waits, the budget
rule, the give-up rules) so a bug shared by the library's own helpers cannot hide.
"""

from __future__ import annotations

import asyncio
import math
import random
from typing import Any

import pytest
from support import FakeTime, Script

from retrypolicy import RetryError, RetryEvent, RetryPolicy, retry

SEEDS = range(400)


def closed_form_wait(policy: RetryPolicy, n: int) -> float:
    if policy.delay == 0.0:
        return 0.0
    try:
        raw = policy.delay * policy.backoff**n
    except OverflowError:
        raw = math.inf
    return min(raw, policy.max_delay)


def model(policy: RetryPolicy, steps: list[object], cost: float) -> dict[str, Any]:
    now = 0.0
    slept: list[float] = []
    events: list[tuple[int, BaseException, float, float]] = []
    for index, step in enumerate(steps):
        now += cost
        if not isinstance(step, BaseException):
            return {"outcome": step, "calls": index + 1, "slept": slept, "events": events}
        retryable = isinstance(step, Exception) and isinstance(step, policy.exceptions)
        if isinstance(step, TypeError):
            # A programming error is retried only when its class is named.
            retryable = TypeError in policy.exceptions
        if retryable and isinstance(step, Exception) and policy.retry_if is not None:
            retryable = bool(policy.retry_if(step))
        if not retryable:
            return {"outcome": step, "calls": index + 1, "slept": slept, "events": events}
        reason = None
        if index + 1 >= policy.attempts:
            reason = "attempts"
        else:
            wait = closed_form_wait(policy, index)
            if policy.timeout is not None and now + wait >= policy.timeout:
                reason = "timeout"
        if reason is not None:
            outcome = step if policy.reraise else ("RetryError", index + 1, reason, step)
            return {"outcome": outcome, "calls": index + 1, "slept": slept, "events": events}
        events.append((index + 1, step, wait, now))
        slept.append(wait)
        now += wait
    raise AssertionError("script too short")


def random_policy(rng: random.Random) -> RetryPolicy:
    return RetryPolicy(
        attempts=rng.randint(1, 12),
        delay=rng.choice([0.0, 0.01, 0.5, 1.0, 3.0]),
        backoff=rng.choice([1.0, 1.5, 2.0, 10.0, 1e200]),
        max_delay=rng.choice([0.0, 0.2, 5.0, 60.0, 1e6]),
        timeout=rng.choice([None, None, 0.5, 4.0, 30.0]),
        exceptions=rng.choice([(Exception,), (OSError,), (OSError, KeyError), (TypeError,)]),
        retry_if=rng.choice([None, lambda e: "fatal" not in str(e)]),
        reraise=rng.random() < 0.3,
    )


def random_steps(rng: random.Random, count: int) -> list[object]:
    pool: list[Any] = [
        lambda: OSError("busy"),
        lambda: ConnectionError("reset"),
        lambda: KeyError("k"),
        lambda: ValueError("v"),
        lambda: OSError("fatal"),
        lambda: TypeError("bug"),
        lambda: KeyboardInterrupt(),
    ]
    steps: list[object] = []
    for _ in range(count):
        if rng.random() < 0.15:
            steps.append(f"ok-{len(steps)}")
        else:
            weights = [30, 20, 10, 5, 3, 3, 1]
            steps.append(rng.choices(pool, weights)[0]())
    return [*steps, "done"]


def normalise(outcome: object) -> object:
    if isinstance(outcome, RetryError):
        assert outcome.__cause__ is outcome.last
        return ("RetryError", outcome.attempts, outcome.reason, outcome.last)
    return outcome


@pytest.mark.parametrize("seed", SEEDS)
def test_sync_runs_match_the_model(seed: int) -> None:
    rng = random.Random(seed)
    policy, steps, cost = random_policy(rng), random_steps(rng, 14), rng.choice([0.0, 0.3, 2.0])
    expected = model(policy, steps, cost)
    fake = FakeTime(start=0.0)
    script = Script(steps, fake, cost)
    events: list[RetryEvent] = []
    wrapped = retry(policy, on_retry=events.append, sleep=fake.sleep, clock=fake.clock)(script)
    try:
        outcome: object = wrapped()
    except BaseException as error:
        outcome = error
    assert normalise(outcome) == expected["outcome"]
    assert script.calls == expected["calls"]
    assert fake.slept == expected["slept"]
    assert [(e.attempt, e.error, e.wait, e.elapsed) for e in events] == expected["events"]


@pytest.mark.parametrize("seed", range(0, 400, 4))
def test_async_runs_match_the_model(seed: int) -> None:
    rng = random.Random(seed)
    policy, steps, cost = random_policy(rng), random_steps(rng, 14), rng.choice([0.0, 0.3, 2.0])
    expected = model(policy, steps, cost)
    fake = FakeTime(start=0.0)
    script = Script(steps, fake, cost)
    wrapped = retry(policy, sleep=fake.asleep, clock=fake.clock)(script.acall)

    async def main() -> object:
        try:
            return await wrapped()
        except BaseException as error:
            return error

    assert normalise(asyncio.run(main())) == expected["outcome"]
    assert (script.calls, fake.slept) == (expected["calls"], expected["slept"])


@pytest.mark.parametrize("seed", range(200))
def test_waits_match_the_closed_form_and_jitter_stays_in_bounds(seed: int) -> None:
    rng = random.Random(seed)
    policy = RetryPolicy(
        attempts=rng.randint(1, 3000),
        delay=rng.uniform(0, 10) if rng.random() < 0.8 else 10.0 ** rng.randint(-300, 6),
        backoff=rng.choice([1.0, rng.uniform(1, 3), 10.0 ** rng.randint(0, 300)]),
        max_delay=rng.choice([rng.uniform(0, 100), 1e6, 0.0]),
        jitter=rng.choice([0.0, 1.0, rng.random()]),
    )
    waits = list(policy.waits(random.Random(seed)))
    assert len(waits) == policy.attempts - 1
    for n, wait in enumerate(waits):
        cap = closed_form_wait(policy, n)
        assert math.isfinite(wait)
        if policy.jitter == 0.0:
            assert wait == cap
        else:
            assert cap * (1 - policy.jitter) - 1e-9 * cap <= wait <= cap
