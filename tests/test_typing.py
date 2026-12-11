"""The decorator keeps a function's exact type for a type checker (checked with mypy --strict)."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

SNIPPET = """
from __future__ import annotations
import asyncio
from retrypolicy import RetryError, RetryEvent, RetryPolicy, retry

@retry(RetryPolicy(attempts=2))
def fetch(url: str, *, timeout: float = 1.0) -> bytes:
    return b""

@retry()
async def afetch(url: str) -> list[int]:
    return []

def log(event: RetryEvent) -> None:
    print(event.attempt, event.error, event.wait, event.elapsed)

reveal_type(fetch)
reveal_type(afetch)
reveal_type(fetch("u", timeout=2.0))
reveal_type(asyncio.run(afetch("u")))
reveal_type(RetryPolicy().waits())
reveal_type(RetryError(1, "attempts", OSError()).last)
reveal_type(RetryError(1, "attempts", OSError()).reason)
reveal_type(RetryPolicy(exceptions=OSError).exceptions)
retry(on_retry=log, sleep=print, clock=lambda: 0.0)
retry(clock=None)
"""

BAD = """
from retrypolicy import RetryPolicy, retry

@retry()
def fetch(url: str) -> bytes:
    return b""

fetch(3)
fetch("u", extra=1)
RetryPolicy(attempts="3")
RetryPolicy(3)
retry(sleep=5)
"""


def check(tmp_path: Path, source: str) -> list[str]:
    api = pytest.importorskip("mypy.api")
    path = tmp_path / "consumer.py"
    path.write_text(textwrap.dedent(source), encoding="utf-8")
    args = ["--strict", "--no-incremental", "--python-version", "3.10", str(path)]
    stdout, _, _ = api.run(args)
    # Older mypy releases spell builtins with their module; compare without it.
    lines = [line.split(": ", 1)[1] for line in stdout.splitlines() if ": " in line]
    return [line.replace("builtins.", "") for line in lines]


@pytest.fixture(autouse=True)
def _source_on_mypy_path(monkeypatch: pytest.MonkeyPatch) -> None:
    src = Path(__file__).resolve().parents[1] / "src"
    if (src / "retrypolicy").is_dir():
        monkeypatch.setenv("MYPYPATH", str(src))


def test_signatures_and_return_types_survive_decoration(tmp_path: Path) -> None:
    lines = check(tmp_path, SNIPPET)
    notes = [line for line in lines if line.startswith("note: Revealed type")]
    assert [line for line in lines if line.startswith("error")] == []
    assert notes == [
        'note: Revealed type is "def (url: str, *, timeout: float =) -> bytes"',
        'note: Revealed type is "def (url: str) -> typing.Coroutine[Any, Any, list[int]]"',
        'note: Revealed type is "bytes"',
        'note: Revealed type is "list[int]"',
        'note: Revealed type is "typing.Iterator[float]"',
        'note: Revealed type is "Exception"',
        "note: Revealed type is \"Literal['attempts'] | Literal['timeout']\"",
        'note: Revealed type is "tuple[type[Exception], ...]"',
    ]


def test_wrong_calls_are_type_errors(tmp_path: Path) -> None:
    errors = [line for line in check(tmp_path, BAD) if line.startswith("error")]
    assert len(errors) == 5, errors
