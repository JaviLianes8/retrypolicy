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
  on creation (`TypeError` for a wrong type, `ValueError` for a value out of range);
  `waits(rng=None)` and `is_retryable(error)`.
- `retry(policy=None, *, on_retry=None, sleep=None, clock=time.monotonic, rng=None)`:
  decorator for plain and `async def` functions that keeps the function's exact type.
- `RetryError(attempts, reason, last)`, raised from the last failure; picklable.
- `RetryEvent(attempt, error, wait, elapsed)`, passed to `on_retry`.

### Behaviour

- Waits are `min(max_delay, delay * backoff ** n)` in closed form, then jittered over
  `(w * (1 - jitter), w]`; identical to tenacity's `wait_exponential` and backoff's
  `expo` when jitter is off.
- No retry starts at or past `timeout`; the budget includes time spent in the calls.
- Only `Exception` subclasses are retried; `KeyboardInterrupt`, `SystemExit`,
  `GeneratorExit` and `asyncio.CancelledError` are refused in `exceptions` and always
  propagate. Errors outside the policy propagate unchanged.
- Generator functions are refused; `async def` functions wait with `asyncio.sleep`.
- Error messages name types, never the text of the failure.

### Changed since the 0.1.0 prototype (developed as reattempt, never released)

- Renamed the distribution and package to `retrypolicy`, and the policy class from
  `Retry` to `RetryPolicy`; its fields are keyword-only.
- `call(func, policy, ...)` removed: use `retry(policy)(func)(...)`.
- `max_delay` defaults to 30 seconds instead of no cap, so waits stay finite.
- Added `jitter`, `timeout`, `retry_if`, `reraise`, `RetryEvent`, `on_retry`,
  `clock`, `rng` and async support.
- `RetryError` now carries `reason` and `last` and is raised for every give-up.
