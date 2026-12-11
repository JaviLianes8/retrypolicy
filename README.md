# retrypolicy

[![Lianes8 Certified](https://lianes8studio.com/certified/lianes8-certified-badge.svg)](https://lianes8studio.com/certified)

Retry a flaky call under one small, typed, immutable policy. A frozen `RetryPolicy`
says which errors are transient, how many calls are allowed, how long to wait between
them and the total time budget; the `retry` decorator applies it to plain and
`async def` functions alike. Zero dependencies, Python 3.10 or newer.

## The problem

Network calls, locked files and busy databases fail now and then, and the fix is to
try again a little later. Writing that loop by hand is easy to get subtly wrong:
catching `BaseException` and retrying a Ctrl+C, retrying an `asyncio` cancellation,
sleeping past the caller's deadline, losing the original error, or decorating a
generator whose half-consumed output then repeats.

## Why this one

Facts below are read from each project's own source at the versions named (the
copies are fetched and hashed by `scripts/fetch_sources.py`, and `tests/test_sources.py`
checks every claim):

- **tenacity 9.2.1** is the most complete toolkit: composable stop, wait and retry
  objects, retrying on return values too. Its defaults retry forever with no wait
  (`stop=stop_never`, `wait=wait_none()`), so every use needs configuring.
- **backoff 2.2.1** defaults to no limit on tries (`max_tries=None`) and full jitter,
  and when a `max_time` budget is nearly spent it shortens the last wait to fit.
- **stamina 26.2.0** is built on tenacity with good production defaults (10 attempts,
  a 45 second budget, jitter) and logging and metrics hooks; it re-runs a failed
  generator from the start.

retrypolicy is the small one: a single frozen dataclass you can store in a module,
compare, share and pickle (when its `retry_if` and exception classes can be pickled),
and a decorator that keeps your function's exact type. It refuses `KeyboardInterrupt`,
`SystemExit`, `GeneratorExit` and `asyncio.CancelledError` as retry targets, does not
retry programming errors such as `TypeError` through a broad class like `Exception`
(name them to retry them; the guide gives the exact rule), refuses generator
functions, and never starts a retry that would cross the time budget. Its waits agree
with tenacity's `wait_exponential` and backoff's `expo` on all 602 scenarios run
through both; the one difference found is a wait within a few units in the last place
of `max_delay`, where tenacity returns the cap itself. If you need retrying on return
values or built-in metrics, use tenacity or stamina.

## Install

```
pip install retrypolicy
```

## Quick start

```python
from retrypolicy import RetryPolicy, retry

calls = []


@retry(RetryPolicy(attempts=5, delay=0.01, exceptions=ConnectionError))
def fetch(url: str) -> bytes:
    calls.append(url)
    if len(calls) < 3:
        raise ConnectionError("connection reset")
    return b"payload"


assert fetch("https://example.org") == b"payload"
assert len(calls) == 3
```

The same decorator works on coroutines, waiting with `asyncio.sleep`:

```python
import asyncio

from retrypolicy import RetryPolicy, retry

attempts = 0


@retry(RetryPolicy(attempts=3, delay=0.01, jitter=1.0, timeout=5.0))
async def ping() -> str:
    global attempts
    attempts += 1
    if attempts == 1:
        raise TimeoutError("no answer")
    return "pong"


assert asyncio.run(ping()) == "pong"
```

When the policy gives up, `RetryError` carries the count, the reason and the last
failure (also chained as `__cause__`); errors the policy does not retry propagate
unchanged:

```pycon
>>> from retrypolicy import RetryError, RetryPolicy, retry
>>> @retry(RetryPolicy(attempts=3, delay=0.0, exceptions=OSError))
... def read_config() -> str:
...     raise PermissionError("locked")
>>> try:
...     read_config()
... except RetryError as error:
...     print(error)
...     print(error.reason, repr(error.last))
gave up after 3 attempts (attempts exhausted), last error: PermissionError
attempts PermissionError('locked')

```

## The policy

| Field | Default | Meaning |
|---|---|---|
| `attempts` | `3` | total calls, the first included |
| `delay` | `0.1` | wait before the first retry, seconds (up to 1,000,000) |
| `backoff` | `2.0` | each wait is the previous times this |
| `max_delay` | `30.0` | cap on one wait, applied before jitter (up to 1,000,000) |
| `jitter` | `0.0` | random share of each wait, `0` to `1` |
| `timeout` | `None` | total budget from the first call, seconds |
| `exceptions` | `(Exception,)` | the transient error classes; a broad class does not cover programming errors |
| `retry_if` | `None` | predicate on a matching error; false stops |
| `reraise` | `False` | give up with the last error instead of `RetryError` |

Wait `n` (from 0) is `min(max_delay, delay * backoff ** n)`; with jitter `j` it is
drawn uniformly between `w * (1 - j)` and `w`. `policy.waits()` lists them without
sleeping.

The [guide](https://github.com/JaviLianes8/retrypolicy/blob/main/GUIDE.md) covers the
exact rules, hooks and testing without real sleeps;
[MIGRATING.md](https://github.com/JaviLianes8/retrypolicy/blob/main/MIGRATING.md) maps
tenacity, backoff and stamina settings; the [changelog](https://github.com/JaviLianes8/retrypolicy/blob/main/CHANGELOG.md) lists
every release.

## License

MIT, see [LICENSE](https://github.com/JaviLianes8/retrypolicy/blob/main/LICENSE).
