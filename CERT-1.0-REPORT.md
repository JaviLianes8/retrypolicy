# retrypolicy 1.0.0 certification report

Progress:
- [x] Renamed from the unreleased prototype `reattempt` 0.1.0 (that PyPI name belongs to another project); repo `JaviLianes8/retrypolicy` created and `main` pushed
- [x] Branch `release/1.0.0` created from `main`
- [x] Baseline run on the 0.1.0 prototype
- [x] Upstream sources fetched and hashed, manifest tracked (item 7)
- [x] API review and 1.0.0 API (item 1)
- [x] Errors, typing, docstrings and doctests (items 2 to 5)
- [x] Contracts, model-based fuzz, scaling, tenacity and backoff oracle (items 6, 7, 9)
- [x] Docs: README, GUIDE, CHANGELOG (items 11, 12)
- [x] Packaging: wheel and sdist e2e, archive contents (items 8, 13, 14)
- [x] Author mutation round (item 18)
- [x] Interpreter matrix (item 10) and gates (item 15)
- [ ] Independent reviewer (item 16)
- [ ] PR merged and published (item 17): PR open; merge and the first PyPI upload left to the maintainer
- [ ] Five QA lenses (item 19)

## Scorecard (candidate, at the head of the PR)

| # | Item | Verdict | Evidence |
| --- | --- | --- | --- |
| 1 | API reviewed for stability | PASS | four names (`RetryPolicy`, `retry`, `RetryError`, `RetryEvent`); fields, defaults and order pinned in `test_contract`; every change from the prototype in CHANGELOG 1.0.0 |
| 2 | `__all__` exact | PASS | `test_contract::test_all_lists_exactly_the_public_api`; `test_docs` checks README and GUIDE import public names only |
| 3 | Docstrings with runnable examples, doctests pass | PASS | every public name, `RetryPolicy.waits`, `RetryPolicy.is_retryable` and the package docstring carry `>>>` examples; module doctests and every README/GUIDE `pycon` and `python` block run in `test_docs` |
| 4 | Typed end to end | PASS | `mypy --strict src tests` clean; `py.typed` shipped (contract and wheel e2e); `test_typing` runs mypy on a consumer: decorated sync and async functions keep their exact signature and return type, wrong calls are errors; no `Any` in the public signatures |
| 5 | Typed, documented, safe errors | PASS | `TypeError` for wrong types, `ValueError` for ranges (GUIDE table); messages name the field and the type, never the value or the failure text (a 17 kB secret is absent from `str` and `repr`), type names cut at 60 characters; `RetryError` pickles |
| 6 | Contract asserts the full promise | PASS | contract files per area (surface, policy, sync, async, arguments, limits) plus model, oracle and source tests: 1513 tests |
| 7 | Real ground truth | PASS | 14 upstream files pinned by commit and SHA-256 (tenacity 9.2.1, backoff 2.2.1, stamina 26.2.0, urllib3 2.8.0, CPython 3.14.2), fetched 2026-12-11; independent oracle: 602 scenarios run through tenacity and backoff for real, all identical to retrypolicy to the last bit |
| 8 | Real e2e | PASS | wheel built and installed in a throwaway venv, driven by an isolated consumer script (sync, async, give-up, pickling, refusal, metadata); no PyPI release exists yet, so no upgrade path to check |
| 9 | Seeded fuzz, no crash, hang or blow-up | PASS | 400 sync and 100 async seeded runs against a model written in the test, 200 seeded wait/jitter checks; linear time in attempts (2k vs 20k, 20k vs 200k waits), a million waits finite and capped, huge exponents and `10**400` inputs handled |
| 10 | Every interpreter on this PC | PASS | 3.10.19, 3.11.9, 3.12.12, 3.13.2, 3.13.17, 3.14.2 and 3.14.2t (free-threaded): 1513 passed each (3.10: 1512 passed, 1 skipped, needs `tomllib`); WSL Ubuntu 3.14.4 from a fresh GitHub clone: 1486 passed, 27 skipped (upstream copies absent); wheel e2e in every run |
| 11 | README | PASS | `twine check --strict` PASSED on wheel and sdist; absolute links tested; problem, verified why, install, quick start, GUIDE and CHANGELOG links |
| 12 | CHANGELOG dated 1.0.0 | PASS | `## [1.0.0] - 2026-12-11` (to be moved to the release day) |
| 13 | pyproject | PASS | 1.0.0, Production/Stable, 3.10 to 3.14, MIT, Homepage/Source/Issues/Changelog, keywords, `dependencies = []` (contract-tested) |
| 14 | sdist and wheel contents | PASS | wheel: seven modules, `py.typed`, LICENSE in dist-info (test); sdist: exact file list pinned by `test_e2e_sdist`, upstream copies excluded, only their manifest ships |
| 15 | Gates exit 0 alone | PASS | `ruff format --check .`, `ruff check .`, `mypy --strict src tests`, `pytest` |
| 16 | Independent reviewer | pending | independent review still to run |
| 17 | PR, trace guard | pending | PR open from `release/1.0.0`; guard, merge and upload by the maintainer |
| 18 | Mutation round | PASS | author round: 36 mutations (off-by-one, wrong exponent, min/max swap, jitter formula, overflow fallback, every bound, type checks, timeout comparison, reraise flip, wrong reason, dropped cause, skipped await, wrong defaults, dropped hooks), all killed, none equivalent |
| 19 | Five QA lenses | pending | the five QA lenses still to run |

## Baseline on the 0.1.0 prototype

`reattempt` 0.1.0 had `Retry`, `retry`, `call` and `RetryError` and 10 tests, all passing.
It had no jitter, no time budget, no async support, retried any class given (including
`BaseException`), wrapped generator functions silently, and let uncapped waits grow until
`time.sleep` overflowed.

## Ground truth (item 7)

`scripts/fetch_sources.py` fetches 14 files at pinned commits into `tests/sources/`
(git-ignored, excluded from the sdist); `tests/sources/MANIFEST.json` records URL, date, size,
SHA-256 and licence. `tests/test_sources.py` re-reads every fact the design and the README
rely on: Python documents `KeyboardInterrupt`, `SystemExit` and `GeneratorExit` as outside
`Exception`, and asyncio's `CancelledError` derives from `BaseException`; tenacity retries on
`Exception` by default, never stops and never waits unless configured, and its
`stop_before_delay` is the timeout rule used here; tenacity's `wait_exponential` and
backoff's `expo` are the closed form used here; backoff shortens the last wait to fit
`max_time` and defaults to full jitter and unlimited tries; stamina's defaults and its
re-running of generators; urllib3 adds jitter before its 120 second cap.

Oracle: `scripts/oracle_fixture.py` installs tenacity 9.2.1 and backoff 2.2.1 in a throwaway
venv and runs the 602 scenarios of `tests/oracle_cases.py` (attempt counts, delays, factors,
caps, failure counts, time budgets with a fake clock, non-retried errors and
`KeyboardInterrupt`). `tests/fixtures/oracle_runs.json` is that output; `test_oracle`
replays every scenario through retrypolicy and requires identical calls, sleeps and
outcome. The two oracles also agree with each other on every case both run.

## API review and 1.0.0 changes (items 1 to 5)

Settled for 1.0.0, each in CHANGELOG 1.0.0: policy renamed `RetryPolicy`, keyword-only
fields; `call` removed in favour of `retry(policy)(func)(...)`; a 30 second default cap so
waits stay finite; waits in closed form (bit-identical to tenacity and backoff); `jitter`
as a share of the wait, applied after the cap; `timeout` with tenacity's
`stop_before_delay` rule; `exceptions` limited to `Exception` subclasses; `retry_if`,
`reraise`, `RetryEvent` and `on_retry`; injectable `sleep`, `clock`, `rng`; async support;
generator functions refused; `RetryError(attempts, reason, last)` raised from the last
failure, with a message that never repeats the failure text.

## Author mutation round (item 18)

Each mutation was applied alone to a fresh copy of the branch (no `.git`, no caches), the
suite run with `-x`, `PYTHONDONTWRITEBYTECODE=1` and no pytest cache, on Python 3.14 on the
second build machine (the baseline was green there first). The wheel, sdist and mypy tests
were left out of the mutation runs for speed; they check packaging and types, not behaviour.
Code at commit 449490f. 36 mutations, all 36 killed on the first run, none equivalent.

| Id | Mutation | Result | Caught by |
| --- | --- | --- | --- |
| M01 | `_policy.py`: `for n in range(self.attempts - 1):` -> `for n in range(self.attempts):` | killed | `test_contract_async.py::test_async_give_up_raises_retry_error_from_the_last_failure` |
| M02 | `_policy.py`: `self.delay * self.backoff**n` -> `self.delay * self.backoff ** (n + 1)` | killed | `test_contract_async.py::test_async_failures_are_retried_with_the_policy_waits` |
| M03 | `_policy.py`: `return min(self.delay * self.backoff**n, self.max_delay)` -> `return max(self.delay * self.backoff**n, self.max_delay)` | killed | `test_contract_async.py::test_async_failures_are_retried_with_the_policy_waits` |
| M04 | `_policy.py`: `if self.delay == 0.0: return 0.0` -> `if self.delay == 0.0: return self.max_delay` | killed | suite hung on a real 30 s wait (timeout); `test_backoff_one_gives_constant_waits_and_delay_zero_gives_zeros` pins it directly |
| M05 | `_policy.py`: `wait - wait * jitter * draw()` -> `wait - jitter * draw()` | killed | `test_contract_policy.py::test_jitter_draws_from_the_half_open_interval_below_the_capped_wait` |
| M06 | `_policy.py`: `wait - wait * jitter * draw()` -> `wait - wait * draw()` | killed | `test_contract_policy.py::test_jitter_draws_from_the_half_open_interval_below_the_capped_wait` |
| M07 | `_policy.py`: `except OverflowError: return self.max_delay` -> `except OverflowError: return 0.0` | killed | `test_contract_policy.py::test_waits_stay_finite_and_capped_however_long_the_run` |
| M08 | `_policy.py`: `if self.jitter > 1.0:` -> `if self.jitter > 2.0:` | killed | `test_contract_policy.py::test_number_fields_refuse_values_out_of_range[jitter-1.0001-jitter must be <= 1]` |
| M09 | `_policy.py`: `low=0.0, allow_low=False)` -> `low=0.0, allow_low=True)` | killed | `test_contract_policy.py::test_number_fields_refuse_values_out_of_range[timeout-0-timeout must be > 0]` |
| M10 | `_policy.py`: `"backoff", self.backoff, low=1.0` -> `"backoff", self.backoff, low=0.0` | killed | `test_contract_policy.py::test_number_fields_refuse_values_out_of_range[backoff-0.999-backoff must be >= 1]` |
| M11 | `_validate.py`: `if isinstance(value, bool) or not isinstance(value, (int, float)):` -> `if not isinstance(value, (int, float)):` | killed | `test_contract_policy.py::test_number_fields_refuse_non_numbers_with_type_error[True-delay]` |
| M12 | `_validate.py`: `if value < low: raise ValueError(f"{name} must be at least` -> `if value < low - 1: raise ValueError(f"{name} must be at least` | killed | `test_contract_policy.py::test_attempts_must_be_a_plain_int_of_at_least_one` |
| M13 | `_validate.py`: `if not issubclass(item, Exception):` -> `if not issubclass(item, BaseException):` | killed | `test_contract_policy.py::test_exceptions_refuse_base_exceptions_that_must_never_be_retried[KeyboardInterrupt]` |
| M14 | `_validate.py`: `if not items:` -> `if not items and False:` | killed | `test_contract_policy.py::test_exceptions_refuse_an_empty_tuple` |
| M15 | `_policy.py`: `return self.retry_if is None or bool(self.retry_if(error))` -> `return self.retry_if is None and bool(self.retry_if(error))` | killed | `test_contract_arguments.py::test_a_sleep_that_returns_an_awaitable_is_refused_in_a_plain_function` |
| M16 | `_run.py`: `elapsed + wait >= policy.timeout` -> `elapsed + wait > policy.timeout` | killed | `test_contract_async.py::test_async_timeout_uses_the_clock` |
| M17 | `_run.py`: `elapsed + wait >= policy.timeout` -> `elapsed >= policy.timeout` | killed | `test_contract_async.py::test_async_timeout_uses_the_clock` |
| M18 | `_run.py`: `self.attempt += 1` -> `self.attempt += 2` | killed | `test_contract_async.py::test_async_give_up_raises_retry_error_from_the_last_failure` |
| M19 | `_run.py`: `if not self._policy.reraise:` -> `if self._policy.reraise:` | killed | `test_contract_async.py::test_async_give_up_raises_retry_error_from_the_last_failure` |
| M20 | `_run.py`: `self._give_up("timeout", error)` -> `self._give_up("attempts", error)` | killed | `test_contract_async.py::test_async_timeout_uses_the_clock` |
| M21 | `_retry.py`: `raise run.final from error` -> `raise run.final` | killed | `test_contract_retry.py::test_running_out_of_attempts_raises_retry_error_from_the_last_failure` |
| M22 | `_retry.py`: `raise run.final from error` -> `raise run.final` (async copy) | killed | `test_contract_async.py::test_async_give_up_raises_retry_error_from_the_last_failure` |
| M23 | `_retry.py`: `asyncio.sleep(event.wait) if sleep is None` -> `asyncio.sleep(0) if sleep is None` | killed | `test_contract_async.py::test_cancelling_the_task_during_a_wait_stops_the_retries` |
| M24 | `_retry.py`: `inspect.isgeneratorfunction(func) or inspect.isasyncgenfunction(func)` -> `inspect.isgeneratorfunction(func)` | killed | `test_contract_arguments.py::test_generator_functions_are_refused` |
| M25 | `_retry.py`: `_refuse_awaitable("sleep", pause(event.wait))` -> `pause(event.wait)` | killed | `test_contract_arguments.py::test_a_sleep_that_returns_an_awaitable_is_refused_in_a_plain_function` |
| M26 | `_retry.py`: `pause = time.sleep if sleep is None` -> `pause = (lambda s: None) if sleep is None` | killed | `test_contract_retry.py::test_default_policy_sleep_and_clock_are_real` |
| M27 | `_errors.py`: `noun = "attempt" if attempts == 1 else "attempts"` -> `noun = "attempt" if attempts == 0 else "attempts"` | killed | `test_contract_limits.py::test_the_message_names_counts_reason_and_type_but_never_the_error_text` |
| M28 | `_errors.py`: `def __reduce__(self)` -> `def _unused_reduce(self)` | killed | `test_contract_limits.py::test_retry_error_survives_pickling` |
| M29 | `_errors.py`: `return name if len(name) <= _NAME_LIMIT else` -> `return name if True else` | killed | `test_contract_limits.py::test_huge_type_names_are_cut_in_messages` |
| M30 | `_retry.py`: `await outcome` -> `pass` | killed | `test_contract_async.py::test_plain_and_awaitable_hooks_both_work_in_async_functions` |
| M31 | `_retry.py`: `clock: Callable[[], float] = time.monotonic,` -> `clock: Callable[[], float] = time.time,` | killed | `test_contract.py::test_retry_signature_is_stable` |
| M32 | `_policy.py`: `return self._waits(rng.random if rng is not None else random.random)` -> `return self._waits(random.random)` | killed | `test_contract_policy.py::test_jitter_is_reproducible_with_a_seeded_rng_and_uses_one_draw_per_wait` |
| M33 | `_retry.py`: `_refuse_awaitable("on_retry", on_retry(event))` -> `None` | killed | `test_contract_arguments.py::test_an_on_retry_that_returns_an_awaitable_is_refused_in_a_plain_function` |
| M34 | `_retry.py`: `if inspect.iscoroutinefunction(func):` -> `if False:` | killed | `test_contract_async.py::test_the_wrapper_is_a_coroutine_function_with_the_same_metadata` |
| M35 | `_run.py`: `if not policy.is_retryable(error): return None` -> `if not policy.is_retryable(error) and policy.reraise: return None` | killed | `test_contract_async.py::test_async_reraise_and_non_retryable_errors_propagate_unchanged` |
| M36 | `_validate.py`: `if not math.isfinite(result):` -> `if math.isnan(result):` | killed | `test_contract_policy.py::test_number_fields_refuse_non_finite_values[inf-delay]` |

## Interpreter matrix (item 10)

Full suite, wheel and sdist e2e and the mypy consumer test included, each interpreter in its
own fresh venv, at code commit 449490f:

| Interpreter | Result |
| --- | --- |
| 3.10.19 (uv) | 1512 passed, 1 skipped (`tomllib` needs 3.11) |
| 3.11.9 | 1513 passed |
| 3.12.12 (uv) | 1513 passed |
| 3.13.2 (`C:\Python313`) | 1513 passed |
| 3.13.17 | 1513 passed |
| 3.14.2 (uv) | 1513 passed |
| 3.14.2t free-threaded (uv), GIL off | 1513 passed |
| WSL Ubuntu 3.14.4, fresh clone of `release/1.0.0` | 1486 passed, 27 skipped (fetched upstream copies are not in git) |

No supported interpreter on this PC was left out.
