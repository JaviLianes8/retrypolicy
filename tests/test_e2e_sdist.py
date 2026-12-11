"""The source distribution holds the code, its tests and docs, and nothing else."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_the_sdist_lists_exactly_the_shipped_files(tmp_path: Path) -> None:
    if not (ROOT / "src" / "retrypolicy").is_dir() or not (ROOT / ".gitignore").is_file():
        pytest.skip("needs a source checkout")
    if importlib.util.find_spec("build") is None:
        pytest.skip("needs the build package")
    # Reuse a local build backend when there is one, so the test also runs offline.
    isolation = ["--no-isolation"] if importlib.util.find_spec("hatchling") else []
    command = [sys.executable, "-m", "build", "--sdist", *isolation, "-o", str(tmp_path)]
    subprocess.run([*command, str(ROOT)], check=True, capture_output=True)
    (archive,) = tmp_path.glob("retrypolicy-*.tar.gz")
    with tarfile.open(archive) as sdist:
        names = {name.split("/", 1)[1] for name in sdist.getnames() if "/" in name}
    tests = {p.relative_to(ROOT).as_posix() for p in (ROOT / "tests").glob("*.py")}
    expected = {
        ".gitignore",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "GUIDE.md",
        "LICENSE",
        "MIGRATING.md",
        "PKG-INFO",
        "README.md",
        "pyproject.toml",
        "requirements-dev.txt",
        "scripts/fetch_sources.py",
        "scripts/oracle_fixture.py",
        "tests/fixtures/oracle_runs.json",
        "tests/sources/MANIFEST.json",
        *tests,
    }
    expected |= {p.relative_to(ROOT).as_posix() for p in (ROOT / "src").rglob("*.py")}
    expected.add("src/retrypolicy/py.typed")
    assert names == expected
    # The fetched third-party copies stay out, only their manifest ships.
    assert not any(n.startswith("tests/sources/") and n.endswith(".txt") for n in names)
