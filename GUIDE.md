# retrypolicy guide

Everything the library promises, with the exact rules. Every `pycon` and `python`
block here runs as a test. Coming from tenacity, backoff or stamina? See
[MIGRATING.md](https://github.com/JaviLianes8/retrypolicy/blob/main/MIGRATING.md).

## The policy

`RetryPolicy` is a frozen, keyword-only dataclass. It is checked when created and can
be stored at module level, compared, hashed, pickled (when its parts can be) and
shared between threads and tasks. Derive variants with `dataclasses.replace`:

```pycon
>>> import dataclasses
>>> from retrypolicy import RetryPolicy
>>> base = RetryPolicy(attempts=4, delay=0.2, exceptions=(TimeoutError, ConnectionError))
>>> patient = dataclasses.replace(base, attempts=8, timeout=30.0)
>>> patient.attempts, patient.timeout, patient.exceptions == base.exceptions
(8, 30.0, True)
```

| Field | Accepts | Otherwise |
|---|---|---|
| `attempts` | an `int` `>= 1` (not `bool`) | `TypeError` / `ValueError` |
| `delay`, `max_delay` | an `int` or `float` from `0` to `1_000_000` (seconds) | `TypeError` / `ValueError` |
| `backoff` | a finite `int` or `float` `>= 1` | `TypeError` / `ValueError` |
| `jitter` | a finite `int` or `float` from `0` to `1` | `TypeError` / `ValueError` |
| `timeout` | `None` or a finite `int` or `float` `> 0` | `TypeError` / `ValueError` |
| `exceptions` | one `Exception` subclass or a non-empty tuple of them | `TypeError` / `ValueError` |
| `retry_if` | `None` or a callable taking the error | `TypeError` |
| `reraise` | a `bool` | `TypeError` |

Numbers must be `int` or `float` (subclasses too, not `bool`): `Fraction`, `Decimal` and
other numeric types raise `TypeError`. They are stored as `float`, `exceptions` as a
typed tuple. The bound on waits is what `time.sleep` accepts on every platform. Error
messages name the field and the offending type, never the value's text.

## Waits

Wait `n` (the wait after failure `n + 1`) is `min(max_delay, delay * backoff ** n)`,
computed in closed form so it stays exact and finite however many attempts there are.
`backoff=1` gives a constant wait, `delay=0` none at all. A policy with `attempts=N` has
`N - 1` waits:

```pycon
>>> from retrypolicy import RetryPolicy
>>> list(RetryPolicy(attempts=6, delay=0.5, backoff=2.0, max_delay=4.0).waits())
[0.5, 1.0, 2.0, 4.0, 4.0]
```

`jitter` spreads clients that failed together so they do not retry in step. With
`jitter=j` a capped wait `w` becomes `w - w * j * r`, `r` from `random()`: a uniform draw
between `w * (1 - j)` and `w`, both ends included (the lower one by rounding; a tiny `w`
under full jitter can round to `0.0`). A `random.Random` subclass returning a value
outside `[0, 1)` gets the wait clamped to `[0, w]` (`w` for NaN). `jitter=1.0` is the AWS
Architecture Blog's "Full Jitter", cap first. Seed it to reproduce a run:

```pycon
>>> import random
>>> from retrypolicy import RetryPolicy
>>> policy = RetryPolicy(attempts=4, delay=1.0, jitter=1.0)
>>> list(policy.waits(random.Random(3))) == list(policy.waits(random.Random(3)))
True
>>> all(0.0 <= w <= cap for w, cap in zip(policy.waits(), [1.0, 2.0, 4.0]))
True
```

## The time budget

`timeout` is counted from the start of the first call, with the decorator's `clock`
(`time.monotonic`, looked up at each call, by default), and includes the time spent
inside the calls. After a retryable failure the policy gives up, with
`reason == "timeout"`, when the elapsed time plus the next wait reaches the budget. So no
retry starts at or past the deadline, but a started call is never interrupted: put a
timeout on the operation itself (a socket timeout, `asyncio.timeout`) for that.

```pycon
>>> from retrypolicy import RetryError, RetryPolicy, retry
>>> now = [0.0]
>>> def tick(seconds: float) -> None:
...     now[0] += seconds
>>> @retry(RetryPolicy(attempts=10, delay=1.0, timeout=10.0), sleep=tick, clock=lambda: now[0])
... def slow() -> None:
...     now[0] += 0.5  # every call takes half a second
...     raise TimeoutError
>>> try:
...     slow()
... except RetryError as error:
...     print(error.attempts, error.reason, now[0])
4 timeout 9.0
```

The calls end at 0.5, 2.0, 4.5 and 9.0 seconds; a fourth wait of 8 seconds would end at
17, past 10, so the policy stops. This is tenacity's `stop_before_delay` rule. The
`backoff` package instead shortens the last wait to the time left and tries once more. A
reading earlier than the start (a clock that went backwards) counts as no time elapsed.
One that is NaN or infinite raises `ValueError`, one that is not an `int` or `float`
`TypeError`, from the call: a broken clock never switches the budget off.

## What is retried

An error is retried when it is an instance of `exceptions` and `retry_if` (if set)
returns true for it. Everything else propagates at once, unchanged, with its own
traceback.

Errors that mean the code is wrong or the process is in trouble are retried only when
named: `TypeError`, `AttributeError`, `NameError`, `AssertionError`, `ImportError`,
`SyntaxError`, `NotImplementedError`, `RecursionError` and `MemoryError` (and their
subclasses). The exact rule: an entry of `exceptions` covers an error that is an instance
of it, unless the error is also one of these classes and that class derives from the
entry. So a broader class (`Exception`, `RuntimeError`) does not cover it: a bug fails at
once and an overflowing decorated recursion does not multiply its calls. Naming it (or a
subclass) retries it, and so does an unrelated entry the error also inherits:
`class Flaky(TimeoutError, AssertionError)` is retried with `exceptions=OSError`, but
not with the default:

```pycon
>>> from retrypolicy import RetryPolicy
>>> transient = RetryPolicy(exceptions=OSError, retry_if=lambda e: getattr(e, "errno", None) != 13)
>>> (
...     transient.is_retryable(ConnectionResetError(104, "reset")),
...     transient.is_retryable(PermissionError(13, "denied")),
... )
(True, False)
>>> transient.is_retryable(KeyboardInterrupt())
False
>>> RetryPolicy().is_retryable(AttributeError()), RetryPolicy().is_retryable(ValueError())
(False, True)
>>> RetryPolicy(exceptions=(OSError, ImportError)).is_retryable(ModuleNotFoundError())
True
```

`KeyboardInterrupt`, `SystemExit`, `GeneratorExit` and `asyncio.CancelledError` derive
from `BaseException`, not `Exception`, precisely so that generic handlers leave them
alone. retrypolicy never catches them, and refuses them in `exceptions` with `TypeError`.
A Ctrl+C or a task cancellation during a call or a wait ends the retrying.

## Giving up

When attempts run out (`reason == "attempts"`) or the budget would be crossed
(`reason == "timeout"`), the decorator raises `RetryError(attempts, reason, last)` from
the last failure. Its message names the count, the reason and the type of the last error,
never its text (which may hold a URL with a token). It pickles with its `__notes__` and
added attributes, also as a subclass with its own `__init__`. Built by hand it needs
`attempts >= 1`, `reason` `"attempts"` or `"timeout"` and `last` an exception instance.
`reraise=True` raises the last failure instead.

## Hooks and testing

`retry(policy, *, on_retry=None, sleep=None, clock=None, rng=None)`.
`on_retry` receives a `RetryEvent` (`attempt`, `error`, `wait`, `elapsed`) before
each wait, which is the place to log:

```python
import logging

from retrypolicy import RetryEvent, RetryPolicy, retry

log = logging.getLogger("payments")
slept: list[float] = []
failures = iter([ConnectionError(), None])


def warn(event: RetryEvent) -> None:
    name = type(event.error).__name__
    log.warning("attempt %d failed with %s, retrying in %.2fs", event.attempt, name, event.wait)


@retry(RetryPolicy(delay=0.5), on_retry=warn, sleep=slept.append)
def charge() -> str:
    if (error := next(failures)) is not None:
        raise error
    return "charged"


assert charge() == "charged" and slept == [0.5]
```

Replace `sleep` and `clock` in tests and nothing waits for real. In an `async def`
function the default wait is `asyncio.sleep`, and an awaitable returned by `sleep` or
`on_retry` is awaited; in a plain function nothing could await it, so it is refused with
`TypeError`. An exception raised by a hook ends the call.

## What the decorator keeps and refuses

The wrapper keeps the function's name, docstring, `__wrapped__`, signature and, for a
type checker, its exact type (parameters and return, coroutine or not). Each call starts
with a fresh count and budget, so one decorated function is safe to call from many
threads or tasks.

An `async def` function, a `functools.partial` of one and an object whose `__call__` is
`async def` are all retried as coroutines. A plain callable that returns an awaitable (a
lambda handing back a coroutine, say) cannot be retried: its call raises `TypeError`
asking for `@retry` on the `async def` function itself, rather than returning the
coroutine unretried. Generator functions (plain or async, and objects whose `__call__` is
one) are refused with `TypeError`: values already yielded cannot be taken back. Retry the
function that fetches the data instead.

On methods, put `@staticmethod` or `@classmethod` above `@retry()`. The other order
works too: the function inside is wrapped and the descriptor put back.
