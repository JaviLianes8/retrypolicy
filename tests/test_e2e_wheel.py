"""Build the real wheel, install it into a throwaway venv and use it as an outside consumer."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import textwrap
import venv
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

CONSUMER = textwrap.dedent(
    """
    import asyncio, importlib.metadata, inspect, json, pathlib, pickle, sys
    import retrypolicy
    from retrypolicy import RetryError, RetryPolicy, retry

    calls = []

    @retry(RetryPolicy(attempts=4, delay=0.01, exceptions=ConnectionError))
    def flaky(n: int) -> int:
        calls.append(n)
        if len(calls) < 3:
            raise ConnectionError("reset")
        return n * 2

    @retry(RetryPolicy(attempts=2, delay=0.0))
    async def down() -> None:
        raise TimeoutError("late")

    try:
        asyncio.run(down())
    except RetryError as error:
        gave_up = [error.attempts, error.reason, type(error.last).__name__]
        pickled = str(pickle.loads(pickle.dumps(error))) == str(error)

    try:
        RetryPolicy(exceptions=KeyboardInterrupt)
        refused = False
    except TypeError:
        refused = True

    class Pinger:
        tries = 0

        async def __call__(self) -> str:
            Pinger.tries += 1
            if Pinger.tries < 2:
                raise ConnectionError("reset")
            return "pong"

    pong = asyncio.run(retry(RetryPolicy(delay=0.0))(Pinger())())
    bugs = []

    @retry(RetryPolicy(delay=0.0))
    def buggy() -> None:
        bugs.append(1)
        raise TypeError("bug")

    try:
        buggy()
    except TypeError:
        pass

    package = pathlib.Path(retrypolicy.__file__).parent
    print(json.dumps({
        "pong": [pong, Pinger.tries],
        "bug_calls": len(bugs),
        "result": flaky(21),
        "calls": len(calls),
        "gave_up": gave_up,
        "pickled": pickled,
        "refused": refused,
        "coroutine": inspect.iscoroutinefunction(down),
        "version": retrypolicy.__version__,
        "metadata": importlib.metadata.version("retrypolicy"),
        "requires": importlib.metadata.requires("retrypolicy"),
        "py_typed": (package / "py.typed").is_file(),
        "location": str(package),
    }))
    """
)


@pytest.fixture(scope="module")
def environment(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Path, Path]]:
    """Yield (python of a fresh venv with the wheel installed, the wheel)."""
    if not (ROOT / "src" / "retrypolicy").is_dir():
        pytest.skip("not a source checkout: the installed package is already under test")
    work = tmp_path_factory.mktemp("e2e")
    wheels = work / "wheels"
    # Use a local build backend when there is one, so the test also runs offline.
    isolation = ["--no-build-isolation"] if importlib.util.find_spec("hatchling") else []
    command = [sys.executable, "-m", "pip", "wheel", "--no-deps", "-q", *isolation]
    subprocess.run([*command, "-w", str(wheels), str(ROOT)], check=True)
    (wheel,) = wheels.glob("retrypolicy-*.whl")
    env_dir = work / "venv"
    venv.EnvBuilder(with_pip=True).create(env_dir)
    bin_dir = env_dir / ("Scripts" if os.name == "nt" else "bin")
    python = bin_dir / ("python.exe" if os.name == "nt" else "python")
    subprocess.run([str(python), "-m", "pip", "install", "-q", str(wheel)], check=True)
    yield python, wheel


def test_the_installed_wheel_works_for_an_outside_consumer(
    environment: tuple[Path, Path], tmp_path: Path
) -> None:
    python, _ = environment
    script = tmp_path / "consumer.py"
    script.write_text(CONSUMER, encoding="utf-8")
    # Run from an empty folder with isolated mode so the checkout cannot leak in.
    result = subprocess.run(
        [str(python), "-I", str(script)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["result"] == 42 and report["calls"] == 3
    assert report["gave_up"] == [2, "attempts", "TimeoutError"]
    assert report["pickled"] and report["refused"] and report["coroutine"]
    assert report["version"] == report["metadata"] == "1.0.0"
    assert report["pong"] == ["pong", 2] and report["bug_calls"] == 1
    assert all("extra == " in req for req in report["requires"] or [])  # no runtime deps
    assert report["py_typed"]
    assert "site-packages" in report["location"]


def test_the_wheel_holds_only_the_package_and_its_licence(environment: tuple[Path, Path]) -> None:
    _, wheel = environment
    names = zipfile.ZipFile(wheel).namelist()
    package = sorted(n for n in names if n.startswith("retrypolicy/"))
    assert package == [
        "retrypolicy/__init__.py",
        "retrypolicy/_errors.py",
        "retrypolicy/_event.py",
        "retrypolicy/_match.py",
        "retrypolicy/_policy.py",
        "retrypolicy/_retry.py",
        "retrypolicy/_run.py",
        "retrypolicy/_validate.py",
        "retrypolicy/_wrap.py",
        "retrypolicy/py.typed",
    ]
    others = {n for n in names if not n.startswith("retrypolicy/")}
    assert all(n.startswith("retrypolicy-1.0.0.dist-info/") for n in others)
    assert "retrypolicy-1.0.0.dist-info/licenses/LICENSE" in others
