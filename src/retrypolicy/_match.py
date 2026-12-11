"""Which errors a policy's exception classes cover."""

from __future__ import annotations

from typing import TypeGuard

# Errors that say the code is wrong or the process is in trouble, not that something
# outside hiccuped. Retrying them repeats the bug, and retrying RecursionError at every
# level of a decorated recursion multiplies the calls level by level.
NEVER_BY_DEFAULT: tuple[type[Exception], ...] = (
    AssertionError,
    AttributeError,
    ImportError,
    MemoryError,
    NameError,
    NotImplementedError,
    RecursionError,
    SyntaxError,
    TypeError,
)


def covers(error: BaseException, exceptions: tuple[type[Exception], ...]) -> TypeGuard[Exception]:
    """Tell whether an entry of ``exceptions`` covers ``error``.

    An entry covers the errors that are instances of it, except that a class broader
    than one of ``NEVER_BY_DEFAULT`` (``Exception``, ``RuntimeError``) does not cover
    that one: only naming it, or a subclass of it, does.
    """
    guarded = [kind for kind in NEVER_BY_DEFAULT if isinstance(error, kind)]
    for entry in exceptions:
        if isinstance(error, entry) and not any(
            kind is not entry and issubclass(kind, entry) for kind in guarded
        ):
            return True
    return False
