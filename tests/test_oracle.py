"""retrypolicy agrees with what tenacity 9.2.1 and backoff 2.2.1 were observed to do.

The observations come from tests/fixtures/oracle_runs.json, written by running both
libraries for real (scripts/oracle_fixture.py). The cases are in tests/oracle_cases.py.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from oracle_cases import CASES
from support import FakeTime, Script

from retrypolicy import RetryError, RetryPolicy, retry

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "oracle_runs.json").read_text(encoding="utf-8")
)
RUNS: dict[str, dict[str, Any]] = FIXTURE["runs"]
KINDS: dict[str, type[BaseException]] = {
    "os": OSError,
    "value": ValueError,
    "interrupt": KeyboardInterrupt,
}


def ours(case: dict[str, Any]) -> dict[str, Any]:
    fake = FakeTime(start=0.0)
    error = KINDS[case["error"]]
    steps: list[object] = [error("x") for _ in range(case["failures"])] + ["ok"]
    script = Script(steps, fake, cost=case["cost"])
    policy = RetryPolicy(
        attempts=case["attempts"],
        delay=case["delay"],
        backoff=case["backoff"],
        max_delay=case["max_delay"],
        timeout=case["timeout"],
        exceptions=OSError,
        reraise=True,  # both oracles raise the last error itself
    )
    try:
        outcome: object = retry(policy, sleep=fake.sleep, clock=fake.clock)(script)()
    except BaseException as caught:
        assert not isinstance(caught, RetryError)
        outcome = type(caught).__name__
    return {"outcome": outcome, "calls": script.calls, "slept": fake.slept}


def test_the_fixture_covers_every_case_and_both_libraries() -> None:
    assert set(RUNS) == set(CASES)
    assert FIXTURE["packages"] == ["backoff==2.2.1", "tenacity==9.2.1"]
    with_backoff = [name for name, row in RUNS.items() if "backoff" in row]
    assert len(with_backoff) == len(RUNS) - sum(1 for c in CASES.values() if c["timeout"])
    assert len(RUNS) >= 600


@pytest.mark.parametrize("name", sorted(CASES))
def test_calls_waits_and_outcome_match_both_oracles(name: str) -> None:
    observed = ours(CASES[name])
    for library, expected in RUNS[name].items():
        assert observed == expected, library


def test_the_oracles_disagree_with_each_other_nowhere_we_compare() -> None:
    for name, row in RUNS.items():
        if len(row) == 2:
            assert row["tenacity"] == row["backoff"], name
