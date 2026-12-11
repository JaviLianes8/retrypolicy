# retrypolicy

A small retry decorator for flaky calls. One dataclass describes the policy, the
decorator applies it, and that is the whole library. Fully typed, no dependencies.

## Install

```
pip install retrypolicy
```

## Usage

```python
from retrypolicy import Retry, retry

@retry(Retry(attempts=5, delay=0.2, backoff=2.0))
def fetch(url: str) -> bytes:
    ...  # raises on a transient failure
```

The call is tried up to `attempts` times. Waits grow geometrically (`delay`, then
`delay * backoff`, ...), optionally capped with `max_delay`. When the attempts run
out, a `RetryError` is raised with the last failure chained as its cause.

Narrow what counts as retryable:

```python
@retry(Retry(attempts=3, exceptions=(TimeoutError, ConnectionError)))
def ping() -> None:
    ...
```

Prefer to drive the loop yourself? `call` does the same work without the decorator:

```python
from retrypolicy import Retry, call

call(fetch, Retry(attempts=3), "https://example.com")
```

## Why

The old `retrying` package is unmaintained, and the full-featured options bring more
surface than a lot of projects want. This is the version I keep rewriting in small
codebases: a plain policy object, a decorator, and tests you can read in a minute.

## License

MIT — see [LICENSE](LICENSE).
