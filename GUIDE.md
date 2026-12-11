# retrypolicy guide

Everything the library promises, with the exact rules. Every `pycon` and `python`
block here runs as a test.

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
| `delay`, `max_delay` | a finite number `>= 0` | `TypeError` / `ValueError` |
| `backoff` | a finite number `>= 1` | `TypeError` / `ValueError` |
| `jitter` | a finite number from `0` to `1` | `TypeError` / `ValueError` |
| `timeout` | `None` or a finite number `> 0` | `TypeError` / `ValueError` |
| `exceptions` | one `Exception` subclass or a non-empty tuple of them | `TypeError` / `ValueError` |
| `retry_if` | `None` or a callable taking the error | `TypeError` |
| `reraise` | a `bool` | `TypeError` |

Numbers are stored as `float` and `exceptions` as a tuple. Error messages name the
field and the offending type, never the value's text.

## Waits

Wait `n` (the wait after failure `n + 1`) is `min(max_delay, delay * backoff ** n)`,
computed in closed form so it stays exact and finite however many attempts there are.
`backoff=1` gives a constant wait, `delay=0` none at all. A policy with `attempts=N`
has `N - 1` waits:

```pycon
>>> from retrypolicy import RetryPolicy
>>> list(RetryPolicy(attempts=6, delay=0.5, backoff=2.0, max_delay=4.0).waits())
[0.5, 1.0, 2.0, 4.0, 4.0]
>>> list(RetryPolicy(attempts=4, delay=1.0, backoff=1.0).waits())
[1.0, 1.0, 1.0]

```

`jitter` spreads clients that failed together so they do not retry in step. With
`jitter=j` a capped wait `w` becomes `w - w * j * r`, with `r` from `random()`, which
is uniform over `(w * (1 - j), w]`. `jitter=1.0` is the "Full Jitter" of the AWS
Architecture Blog (the cap is applied first, as there). Pass a seeded
`random.Random` to reproduce a run:

```pycon
>>> import random
>>> from retrypolicy import RetryPolicy
>>> policy = RetryPolicy(attempts=4, delay=1.0, jitter=1.0)
>>> list(policy.waits(random.Random(3))) == list(policy.waits(random.Random(3)))
True
>>> all(0.0 < w <= cap for w, cap in zip(policy.waits(), [1.0, 2.0, 4.0]))
True

```

## The time budget

`timeout` is counted from the start of the first call, with the decorator's `clock`
(`time.monotonic` by default), and includes the time spent inside the calls. After a
retryable failure the policy gives up, with `reason == "timeout"`, when the elapsed
time plus the next wait reaches the budget. So no retry ever starts at or past the
deadline, but a call that has started is never interrupted: put a timeout on the
operation itself (a socket timeout, `asyncio.timeout`) to bound a single call.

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

The calls end at 0.5, 2.0, 4.5 and 9.0 seconds; a fourth wait of 8 seconds would end
at 17, past 10, so the policy stops. This is tenacity's `stop_before_delay` rule. The
`backoff` package instead shortens the last wait to the time left and tries once more.

## What is retried

An error is retried when it is an instance of `exceptions` and `retry_if` (if set)
returns true for it. Everything else propagates at once, unchanged, with its own
traceback: a bug in your code is not hidden behind retries.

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

```

`KeyboardInterrupt`, `SystemExit`, `GeneratorExit` and `asyncio.CancelledError`
derive from `BaseException`, not `Exception`, precisely so that generic handlers leave
them alone. retrypolicy never catches them, and refuses them in `exceptions` with
`TypeError`. A Ctrl+C or a task cancellation during a call or a wait ends the retrying.

## Giving up

When attempts run out (`reason == "attempts"`) or the budget would be crossed
(`reason == "timeout"`), the decorator raises `RetryError(attempts, reason, last)`
from the last failure. Its message names the count, the reason and the type of the
last error, never the error's text (which may hold a URL with a token). It pickles.
With `reraise=True` the last failure itself is raised instead, which suits callers
that already catch the original type.

## Hooks and testing

`retry(policy, *, on_retry=None, sleep=None, clock=time.monotonic, rng=None)`.
`on_retry` receives a `RetryEvent` (`attempt`, `error`, `wait`, `elapsed`) before
each wait, which is the place to log:

```python
import logging

from retrypolicy import RetryEvent, RetryPolicy, retry

log = logging.getLogger("payments")


def warn(event: RetryEvent) -> None:
    log.warning(
        "attempt %d failed with %s, retrying in %.2fs",
        event.attempt,
        type(event.error).__name__,
        event.wait,
    )


slept: list[float] = []
failures = iter([ConnectionError(), None])


@retry(RetryPolicy(delay=0.5), on_retry=warn, sleep=slept.append)
def charge() -> str:
    error = next(failures)
    if error is not None:
        raise error
    return "charged"


assert charge() == "charged" and slept == [0.5]
```

Replace `sleep` and `clock` in tests and nothing waits for real. In an `async def`
function the default wait is `asyncio.sleep`; a replacement `sleep` or `on_retry` may
be plain or return an awaitable, which is then awaited. In a plain function a `sleep`
or `on_retry` that returns an awaitable is refused with `TypeError`, because nothing
would await it. An exception raised by a hook ends the call.

## What the decorator keeps and refuses

The wrapper keeps the function's name, docstring, `__wrapped__`, signature and, for a
type checker, its exact type (parameters and return, coroutine or not). Each call
starts with a fresh count and budget, so one decorated function can be called from
many threads or tasks at once.

Generator functions (plain or async) are refused with `TypeError`: values already
handed to the consumer cannot be taken back, so retrying would repeat them. Retry the
function that fetches the data and iterate over its result. A plain object whose
`__call__` is `async def` is treated as a plain function; decorate the coroutine
function itself instead.

## Coming from other libraries

| You wrote | With retrypolicy |
|---|---|
| tenacity `stop_after_attempt(5)` | `attempts=5` |
| tenacity `stop_before_delay(30)` | `timeout=30.0` |
| tenacity `wait_exponential(multiplier=0.5, max=10)` | `delay=0.5, backoff=2.0, max_delay=10.0` |
| tenacity `retry_if_exception_type(OSError)` | `exceptions=OSError` |
| tenacity `reraise=True` | `reraise=True` |
| backoff `on_exception(expo, OSError, max_tries=5, jitter=None)` | `exceptions=OSError, attempts=5, delay=1.0` |
| backoff `giveup=is_permanent` | `retry_if=lambda e: not is_permanent(e)` |
| stamina `retry(on=OSError, attempts=10, timeout=45)` | `exceptions=OSError, attempts=10, timeout=45.0, max_delay=5.0, jitter=1.0` |

stamina adds up to one second of jitter on top of each wait; here `jitter` is a share
of the wait, so the two spread retries differently.

For more delay shapes (linear, Fibonacci, decorrelated jitter), budgets that honour an
HTTP `Retry-After` header, or a schedule to drive your own loop, see the sibling
library [backoffs](https://pypi.org/project/backoffs/).
