"""Record what tenacity and backoff actually do, as an independent oracle for the tests.

Creates a throwaway venv (under the folder given as the first argument, or a temp
folder), installs pinned tenacity and backoff there, runs every scenario of
``tests/oracle_cases.py`` through both with recording sleeps and a fake clock, and
writes the observed sleeps, call counts and outcomes to
``tests/fixtures/oracle_runs.json``.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PINS = ["tenacity==9.2.1", "backoff==2.2.1"]

RUNNER = r"""
import json, sys, time
sys.path.insert(0, sys.argv[1])
import backoff, tenacity
from oracle_cases import CASES

clock = [0.0]
slept = []
time.monotonic = lambda: clock[0]
def nap(s):
    slept.append(s)
    clock[0] += s
time.sleep = nap

def make(case):
    calls = [0]
    kinds = {"os": OSError, "value": ValueError, "interrupt": KeyboardInterrupt}
    def func():
        calls[0] += 1
        clock[0] += case["cost"]
        if calls[0] <= case["failures"]:
            raise kinds[case["error"]]("x")
        return "ok"
    return func, calls

def outcome(run):
    try:
        return run()
    except BaseException as e:
        return type(e).__name__

results = {}
for name, case in CASES.items():
    row = {}
    for lib in ("tenacity", "backoff"):
        if lib == "backoff" and case["timeout"] is not None:
            continue  # backoff shortens the last wait instead; compared in the guide only
        clock[0] = 0.0
        slept.clear()
        func, calls = make(case)
        if lib == "tenacity":
            stop = tenacity.stop_after_attempt(case["attempts"])
            if case["timeout"] is not None:
                stop = stop | tenacity.stop_before_delay(case["timeout"])
            wrapped = tenacity.retry(
                stop=stop,
                wait=tenacity.wait_exponential(
                    multiplier=case["delay"], exp_base=case["backoff"], max=case["max_delay"]
                ),
                retry=tenacity.retry_if_exception_type(OSError),
                sleep=nap,
                reraise=True,
            )(func)
        else:
            wrapped = backoff.on_exception(
                backoff.expo, OSError, max_tries=case["attempts"], jitter=None,
                base=case["backoff"], factor=case["delay"], max_value=case["max_delay"],
                logger=None,
            )(func)
        result = outcome(wrapped)
        row[lib] = {"outcome": result, "calls": calls[0], "slept": list(slept)}
    results[name] = row
print(json.dumps(results))
"""


def main(argv: list[str]) -> int:
    base = Path(argv[0]) if argv else Path(tempfile.mkdtemp(prefix="retrypolicy-oracle-"))
    env_dir = base / "oracle-venv"
    venv.EnvBuilder(with_pip=True, clear=True).create(env_dir)
    bin_dir = env_dir / ("Scripts" if sys.platform == "win32" else "bin")
    python = bin_dir / ("python.exe" if sys.platform == "win32" else "python")
    subprocess.run([str(python), "-m", "pip", "install", "-q", *PINS], check=True)
    versions = subprocess.run(
        [str(python), "-m", "pip", "freeze"], capture_output=True, text=True, check=True
    ).stdout.split()
    runner = base / "oracle_runner.py"
    runner.write_text(RUNNER, encoding="utf-8")
    output = subprocess.run(
        [str(python), str(runner), str(ROOT / "tests")],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    payload = {
        "note": "Observed by scripts/oracle_fixture.py; regenerate, never edit by hand.",
        "python": subprocess.run(
            [str(python), "-c", "import sys; print(sys.version.split()[0])"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip(),
        "packages": sorted(v for v in versions if v.split("==")[0] in {"tenacity", "backoff"}),
        "runs": json.loads(output),
    }
    target = ROOT / "tests" / "fixtures" / "oracle_runs.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {target} ({len(payload['runs'])} cases)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
