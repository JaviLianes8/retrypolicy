# Coming to retrypolicy from other libraries

The settings of tenacity, backoff and stamina that have a direct equivalent here.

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

tenacity retries every `Exception` by default, a `TypeError` from a bug included. Here
programming errors, `RecursionError` and `MemoryError` are not covered by a broader class
such as `Exception`: name them in `exceptions` to retry them (the guide's "What is
retried" lists them and gives the exact rule).

For more delay shapes (linear, Fibonacci, decorrelated jitter), budgets that honour an
HTTP `Retry-After` header, or a schedule to drive your own loop, see the sibling
library [backoffs](https://pypi.org/project/backoffs/).
