# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-12-11

First public release, and the API is now stable: the names, signatures, defaults and
error types below only change in a new major version.

### Stable API

- `RetryPolicy`: frozen, keyword-only dataclass with `attempts`, `delay`, `backoff`,
  `max_delay`, `jitter`, `timeout`, `exceptions`, `retry_if` and `reraise`, validated
  on creation (`TypeError` for a wrong type, `ValueError` for a value out of range;
  numeric fields take an `int` or `float`, not a `bool`, `Fraction` or `Decimal`);
  `waits(rng=None)` and `is_retryable(error)`.
- `retry(policy=None, *, on_retry=None, sleep=None, clock=None, rng=None)`: decorator
  for plain and `async def` functions that keeps the function's exact type; `clock`
  defaults to `time.monotonic`, looked up at each call.
- `RetryError(attempts, reason, last)`, raised from the last failure; `attempts` must
  be an int `>= 1`, `reason` `"attempts"` or `"timeout"` and `last` an exception
  instance. It pickles with its `__notes__` and added attributes, subclasses included.
- `RetryEvent(attempt, error, wait, elapsed)`, passed to `on_retry`.

### Behaviour

- Waits are `min(max_delay, delay * backoff ** n)` in closed form, then jittered
  between `w * (1 - jitter)` and `w` and kept within `[0, w]` whatever the generator
  returns; without jitter they match tenacity's `wait_exponential` and backoff's
  `expo`, except that tenacity returns `max_delay` itself for a wait within a few
  units in the last place of it. `delay` and `max_delay` are at most 1,000,000
  seconds, which `time.sleep` accepts on every platform.
- No retry starts at or past `timeout`; the budget includes time spent in the calls.
  A clock reading that is not a finite `int` or `float` raises, one that goes backwards
  counts as no time elapsed.
- Only `Exception` subclasses are retried; `KeyboardInterrupt`, `SystemExit`,
  `GeneratorExit` and `asyncio.CancelledError` are refused in `exceptions` and always
  propagate. Errors outside the policy propagate unchanged.
- `TypeError`, `AttributeError`, `NameError`, `AssertionError`, `ImportError`,
  `SyntaxError`, `NotImplementedError`, `RecursionError` and `MemoryError` are retried
  only when named in `exceptions`: a broader entry such as the default `(Exception,)`
  does not cover them, while an unrelated entry the error also inherits does
  (`class Flaky(TimeoutError, AssertionError)` is retried with `exceptions=OSError`).
- Generator functions are refused; `async def` functions, partials of them and objects
  with an `async def` `__call__` are awaited and wait with `asyncio.sleep`. A plain
  callable that returns an awaitable raises `TypeError` at the call.
- `@retry` works above or below `@staticmethod` and `@classmethod`.
- Error messages name types, never the text of the failure.

### Changed since the 0.1.0 prototype (developed as reattempt, never released)

- Renamed the distribution and package to `retrypolicy`, and the policy class from
  `Retry` to `RetryPolicy`; its fields are keyword-only.
- `call(func, policy, ...)` removed: use `retry(policy)(func)(...)`.
- `max_delay` defaults to 30 seconds instead of no cap, so waits stay finite.
- Added `jitter`, `timeout`, `retry_if`, `reraise`, `RetryEvent`, `on_retry`,
  `clock`, `rng` and async support.
- `RetryError` now carries `reason` and `last` and is raised for every give-up,
  unless `reraise=True` asks for the last error itself.

[Unreleased]: https://github.com/JaviLianes8/retrypolicy/compare/v1.0.0...main
[1.0.0]: https://github.com/JaviLianes8/retrypolicy/releases/tag/v1.0.0
