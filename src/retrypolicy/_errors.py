"""Exceptions raised by retrypolicy."""

from __future__ import annotations


class RetryError(Exception):
    """Raised when every attempt failed. The last failure is chained as the cause."""

    def __init__(self, attempts: int) -> None:
        super().__init__(f"failed after {attempts} attempts")
        self.attempts = attempts
