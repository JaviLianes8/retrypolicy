"""retry on async def functions: the same promise, awaited, with asyncio.sleep."""

from __future__ import annotations

import asyncio
import inspect
from typing import Any

import pytest
from support import FakeTime, Script

from retrypolicy import RetryError, RetryEvent, RetryPolicy, retry


def drive(policy: RetryPolicy, steps: list[object], **kw: Any) -> tuple[Script, FakeTime, Any]:
    fake = FakeTime()
    script = Script(steps, fake)
    kw.setdefault("sleep", fake.asleep)
    wrapped = retry(policy, clock=fake.clock, **kw)(script.acall)

    async def main() -> Any:
        try:
            return await wrapped()
        except BaseException as error:
            return error

    return script, fake, asyncio.run(main())


def test_the_wrapper_is_a_coroutine_function_with_the_same_metadata() -> None:
    async def fetch(url: str) -> bytes:
        """Fetch."""
        return b""

    wrapped = retry()(fetch)
    assert inspect.iscoroutinefunction(wrapped)
    assert wrapped.__name__ == "fetch" and wrapped.__doc__ == "Fetch."
    assert inspect.signature(wrapped) == inspect.signature(fetch)


def test_async_failures_are_retried_with_the_policy_waits() -> None:
    policy = RetryPolicy(attempts=4, delay=0.5)
    script, fake, outcome = drive(policy, [OSError(), OSError(), "ok"])
    assert (outcome, script.calls, fake.slept) == ("ok", 3, [0.5, 1.0])


def test_async_give_up_raises_retry_error_from_the_last_failure() -> None:
    errors = [OSError("1"), OSError("2")]
    _, _, outcome = drive(RetryPolicy(attempts=2), list(errors))
    assert isinstance(outcome, RetryError) and outcome.__cause__ is errors[1]
    assert (outcome.attempts, outcome.reason, outcome.last) == (2, "attempts", errors[1])


def test_async_reraise_and_non_retryable_errors_propagate_unchanged() -> None:
    error = OSError("last")
    _, _, outcome = drive(RetryPolicy(attempts=2, reraise=True), [OSError(), error])
    assert outcome is error
    bad = ValueError("no")
    script, _, outcome = drive(RetryPolicy(exceptions=OSError), [bad, "never"])
    assert outcome is bad and script.calls == 1


@pytest.mark.parametrize("fatal", [asyncio.CancelledError(), KeyboardInterrupt(), SystemExit()])
def test_cancellation_and_exit_are_never_retried(fatal: BaseException) -> None:
    script, fake, outcome = drive(RetryPolicy(attempts=5), [OSError(), fatal, "never"])
    assert outcome is fatal and script.calls == 2 and fake.slept == [0.1]


def test_cancelling_the_task_during_a_wait_stops_the_retries() -> None:
    calls = []

    @retry(RetryPolicy(attempts=10, delay=30.0))
    async def stuck() -> None:
        calls.append(1)
        raise OSError

    async def main() -> None:
        task = asyncio.ensure_future(stuck())
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(main())
    assert calls == [1]


def test_the_default_async_wait_is_asyncio_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    real = asyncio.sleep

    async def fake_sleep(seconds: float) -> None:
        slept.append(seconds)
        await real(0)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    script = Script([OSError(), OSError(), "ok"])
    result = asyncio.run(retry(RetryPolicy(delay=0.25))(script.acall)())
    assert (result, slept) == ("ok", [0.25, 0.5])


def test_plain_and_awaitable_hooks_both_work_in_async_functions() -> None:
    plain: list[float] = []
    events: list[RetryEvent] = []

    async def record(event: RetryEvent) -> None:
        events.append(event)

    _, _, outcome = drive(
        RetryPolicy(delay=1.0), [OSError(), OSError(), "ok"], sleep=plain.append, on_retry=record
    )
    assert outcome == "ok" and plain == [1.0, 2.0]
    assert [e.attempt for e in events] == [1, 2]


def test_concurrent_async_calls_keep_separate_budgets() -> None:
    attempts: dict[str, int] = {}

    @retry(RetryPolicy(attempts=3, delay=0.0))
    async def work(name: str) -> str:
        attempts[name] = attempts.get(name, 0) + 1
        await asyncio.sleep(0)
        if attempts[name] < 3:
            raise OSError(name)
        return name

    async def main() -> list[str]:
        return list(await asyncio.gather(*(work(str(i)) for i in range(20))))

    assert asyncio.run(main()) == [str(i) for i in range(20)]
    assert set(attempts.values()) == {3}


def test_async_timeout_uses_the_clock() -> None:
    fake = FakeTime()
    script = Script([OSError()] * 10, fake, cost=1.0)
    policy = RetryPolicy(attempts=10, delay=1.0, backoff=1.0, timeout=4.0)
    wrapped = retry(policy, sleep=fake.asleep, clock=fake.clock)(script.acall)
    with pytest.raises(RetryError) as caught:
        asyncio.run(wrapped())
    assert (caught.value.reason, script.calls, fake.slept) == ("timeout", 2, [1.0])
