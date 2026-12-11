"""Test doubles: a fake clock with its sleep, and functions that fail on a script."""

from __future__ import annotations

from collections.abc import Iterable


class FakeTime:
    """A clock that only moves when something sleeps or a call takes time."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start
        self.slept: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds

    async def asleep(self, seconds: float) -> None:
        self.sleep(seconds)


class Script:
    """Each call takes the next step: an exception instance is raised, anything else returned.

    ``cost`` seconds pass on the fake clock during every call.
    """

    def __init__(
        self, steps: Iterable[object], time: FakeTime | None = None, cost: float = 0.0
    ) -> None:
        self.steps = list(steps)
        self.calls = 0
        self.time = time
        self.cost = cost

    def __call__(self) -> object:
        step = self.steps[self.calls]
        self.calls += 1
        if self.time is not None:
            self.time.now += self.cost
        if isinstance(step, BaseException):
            raise step
        return step

    async def acall(self) -> object:
        return self()
