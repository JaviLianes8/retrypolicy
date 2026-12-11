"""Scenarios run through tenacity and backoff by scripts/oracle_fixture.py and through retrypolicy.

Plain data so the oracle venv can import it without retrypolicy installed. Each case is a
policy (attempts, delay, backoff, max_delay, timeout), a function that fails ``failures``
times with ``error`` then returns "ok", and the seconds each call takes on a fake clock.
"""

from __future__ import annotations

import itertools

CASES: dict[str, dict[str, object]] = {}

for attempts, delay, backoff, max_delay, failures in itertools.product(
    (1, 2, 5, 9),
    (0.1, 0.5, 1.0),
    (1.0, 1.5, 2.0, 3.0),
    (0.7, 4.0, 60.0),
    (0, 1, 4, 20),
):
    name = f"a{attempts}-d{delay}-b{backoff}-m{max_delay}-f{failures}"
    CASES[name] = {
        "attempts": attempts,
        "delay": delay,
        "backoff": backoff,
        "max_delay": max_delay,
        "timeout": None,
        "failures": failures,
        "error": "os",
        "cost": 0.0,
    }

for timeout, cost, backoff in itertools.product(
    (1.0, 3.0, 7.5, 20.0), (0.0, 0.25, 1.0), (1.0, 2.0)
):
    CASES[f"timeout{timeout}-c{cost}-b{backoff}"] = {
        "attempts": 50,
        "delay": 0.5,
        "backoff": backoff,
        "max_delay": 60.0,
        "timeout": timeout,
        "failures": 100,
        "error": "os",
        "cost": cost,
    }

for error in ("value", "interrupt"):
    CASES[f"not-retried-{error}"] = {
        "attempts": 5,
        "delay": 0.1,
        "backoff": 2.0,
        "max_delay": 60.0,
        "timeout": None,
        "failures": 3,
        "error": error,
        "cost": 0.0,
    }
