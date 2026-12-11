"""The error raised when a policy gives up."""

from __future__ import annotations

import copyreg
from typing import Literal

Reason = Literal["attempts", "timeout"]

_NAME_LIMIT = 60


def type_name(obj: object) -> str:
    """Name an object's type for an error message, cut so a message stays short."""
    name = type(obj).__qualname__
    return name if len(name) <= _NAME_LIMIT else name[: _NAME_LIMIT - 3] + "..."


class RetryError(Exception):
    """Every allowed attempt failed with a retryable error.

    ``attempts`` is how many times the function was called, ``reason`` says why
    the policy stopped (``"attempts"`` when they ran out, ``"timeout"`` when the
    next retry would have started at or past the time budget) and ``last`` is
    the final failure, also chained as ``__cause__``. The message names only the
    type of that failure, never its text, so secrets in it are not repeated.
    ``attempts`` must be an int ``>= 1``, ``reason`` one of the two names and
    ``last`` an exception instance.

    >>> from retrypolicy import RetryError, RetryPolicy, retry
    >>> @retry(RetryPolicy(attempts=2, delay=0.0))
    ... def down() -> None:
    ...     raise ConnectionError("refused")
    >>> try:
    ...     down()
    ... except RetryError as error:
    ...     print(error)
    ...     print(error.attempts, error.reason, repr(error.last))
    gave up after 2 attempts (attempts exhausted), last error: ConnectionError
    2 attempts ConnectionError('refused')
    """

    def __init__(self, attempts: int, reason: Reason, last: Exception) -> None:
        if isinstance(attempts, bool) or not isinstance(attempts, int):
            raise TypeError(f"attempts must be an int, got {type_name(attempts)}")
        if attempts < 1:
            raise ValueError("attempts must be at least 1")
        if not isinstance(reason, str) or reason not in ("attempts", "timeout"):
            raise ValueError("reason must be 'attempts' or 'timeout'")
        if not isinstance(last, BaseException):
            raise TypeError(f"last must be an exception instance, got {type_name(last)}")
        why = "attempts exhausted" if reason == "attempts" else "timeout reached"
        noun = "attempt" if attempts == 1 else "attempts"
        super().__init__(f"gave up after {attempts} {noun} ({why}), last error: {type_name(last)}")
        self.attempts = attempts
        self.reason: Reason = reason
        self.last = last

    def __reduce__(self) -> tuple[object, tuple[object, ...], dict[str, object]]:
        # The default would call __init__ with the message alone and fail to unpickle.
        # Rebuilding through __new__ keeps the message and also works for a subclass
        # with its own __init__; the instance dict carries the fields, __notes__ and
        # any attribute a handler added.
        rebuild = copyreg.__newobj__  # type: ignore[attr-defined]
        return (rebuild, (type(self), *self.args), dict(vars(self)))
