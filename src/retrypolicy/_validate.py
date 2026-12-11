"""Argument checks shared by the policy and the decorator."""

from __future__ import annotations

import math

from ._errors import type_name

# The longest single wait accepted. time.sleep refuses more than 2**32 - 1 milliseconds
# (about 49.7 days) on Windows before Python 3.11, so a wait must stay well below that.
MAX_WAIT = 1_000_000.0


def number(
    name: str, value: object, *, low: float, allow_low: bool = True, high: float = math.inf
) -> float:
    """Return ``value`` as a float if it is a finite int or float from ``low`` to ``high``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be an int or float, got {type_name(value)}")
    try:
        result = float(value)
    except OverflowError:
        raise ValueError(f"{name} must be finite") from None
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    if result < low or (result == low and not allow_low):
        relation = ">=" if allow_low else ">"
        raise ValueError(f"{name} must be {relation} {low:g}")
    if result > high:
        raise ValueError(f"{name} must be <= {high:.15g}")
    return result


def count(name: str, value: object, *, low: int) -> int:
    """Return ``value`` if it is a plain int at or above ``low``."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an int, got {type_name(value)}")
    if value < low:
        raise ValueError(f"{name} must be at least {low}")
    return int(value)


def exception_types(value: object) -> tuple[type[Exception], ...]:
    """Normalise one exception class or a tuple of them; only ``Exception`` subclasses."""
    items = value if isinstance(value, tuple) else (value,)
    if not items:
        raise ValueError("exceptions must name at least one exception class")
    for item in items:
        if not isinstance(item, type):
            raise TypeError(f"exceptions must be exception classes, got {type_name(item)}")
        if not issubclass(item, Exception):
            # KeyboardInterrupt, SystemExit, GeneratorExit and asyncio.CancelledError
            # derive from BaseException precisely so that nothing retries them.
            name = item.__qualname__[:60]
            raise TypeError(f"exceptions must be Exception subclasses, got {name}")
    return tuple(items)


def callable_or_none(name: str, value: object) -> None:
    if value is not None and not callable(value):
        raise TypeError(f"{name} must be callable or None, got {type_name(value)}")
