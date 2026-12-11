"""Small, typed retry decorator with configurable backoff."""

from __future__ import annotations

from retrypolicy._errors import RetryError
from retrypolicy._policy import Retry
from retrypolicy._runner import call, retry

__all__ = ["Retry", "RetryError", "call", "retry"]
__version__ = "0.1.0"
