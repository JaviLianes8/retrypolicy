"""The public surface of retrypolicy, pinned: names, signatures, defaults and packaging."""

from __future__ import annotations

import dataclasses
import importlib.resources
import inspect
import re
import sys
import time
from pathlib import Path

import pytest

import retrypolicy
from retrypolicy import RetryError, RetryEvent, RetryPolicy, retry

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    tomllib = None

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_API = ["RetryError", "RetryEvent", "RetryPolicy", "retry"]


def test_all_lists_exactly_the_public_api() -> None:
    assert sorted(retrypolicy.__all__) == PUBLIC_API
    # "annotations" is the __future__ feature flag, not an export.
    public = {n for n in vars(retrypolicy) if not n.startswith("_")} - {"annotations"}
    assert public == set(PUBLIC_API)


def test_every_public_name_is_presented_as_part_of_the_package() -> None:
    for name in PUBLIC_API:
        obj = getattr(retrypolicy, name)
        assert obj.__module__.startswith("retrypolicy.")
        assert obj.__doc__ and ">>> " in obj.__doc__


def test_version_is_one_zero_zero_and_matches_pyproject() -> None:
    assert retrypolicy.__version__ == "1.0.0"
    assert re.fullmatch(r"\d+\.\d+\.\d+", retrypolicy.__version__)
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "1.0.0"' in text


def test_py_typed_ships_with_the_package() -> None:
    assert importlib.resources.files("retrypolicy").joinpath("py.typed").is_file()


@pytest.mark.skipif(tomllib is None, reason="tomllib needs Python 3.11")
def test_pyproject_metadata_is_what_a_stable_release_promises() -> None:
    assert tomllib is not None
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["name"] == "retrypolicy"
    assert project["dependencies"] == []
    assert project["requires-python"] == ">=3.10"
    assert project["license"] == "MIT"
    classifiers = project["classifiers"]
    assert "Development Status :: 5 - Production/Stable" in classifiers
    assert "Typing :: Typed" in classifiers
    versions = {c.rsplit(" ", 1)[1] for c in classifiers if re.search(r":: 3\.\d+$", c)}
    assert versions == {"3.10", "3.11", "3.12", "3.13", "3.14"}
    assert set(project["urls"]) >= {"Homepage", "Source", "Issues", "Changelog"}
    assert project["keywords"]


def test_policy_fields_defaults_and_order_are_stable() -> None:
    fields = [(f.name, f.default) for f in dataclasses.fields(RetryPolicy)]
    assert fields == [
        ("attempts", 3),
        ("delay", 0.1),
        ("backoff", 2.0),
        ("max_delay", 30.0),
        ("jitter", 0.0),
        ("timeout", None),
        ("exceptions", (Exception,)),
        ("retry_if", None),
        ("reraise", False),
    ]


def test_policy_is_frozen_keyword_only_hashable_and_comparable() -> None:
    policy = RetryPolicy(attempts=2)
    with pytest.raises(dataclasses.FrozenInstanceError):
        policy.attempts = 5  # type: ignore[misc]
    with pytest.raises(TypeError):
        RetryPolicy(2)  # type: ignore[call-arg]
    assert policy == RetryPolicy(attempts=2)
    assert hash(policy) == hash(RetryPolicy(attempts=2))
    assert dataclasses.replace(policy, delay=1.0).delay == 1.0


def test_retry_signature_is_stable() -> None:
    params = inspect.signature(retry).parameters
    assert list(params) == ["policy", "on_retry", "sleep", "clock", "rng"]
    assert params["policy"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    assert all(params[n].kind is inspect.Parameter.KEYWORD_ONLY for n in list(params)[1:])
    assert params["policy"].default is None
    assert params["on_retry"].default is None
    assert params["sleep"].default is None
    assert params["clock"].default is time.monotonic
    assert params["rng"].default is None


def test_event_fields_are_stable() -> None:
    names = [f.name for f in dataclasses.fields(RetryEvent)]
    assert names == ["attempt", "error", "wait", "elapsed"]
    event = RetryEvent(1, OSError(), 0.5, 0.0)
    with pytest.raises(dataclasses.FrozenInstanceError):
        event.wait = 1.0  # type: ignore[misc]


def test_retry_error_is_an_exception_with_its_attributes() -> None:
    last = TimeoutError("t")
    error = RetryError(3, "timeout", last)
    assert isinstance(error, Exception)
    assert (error.attempts, error.reason, error.last) == (3, "timeout", last)


def test_the_package_has_no_runtime_dependencies_in_its_imports() -> None:
    allowed = {"asyncio", "collections", "dataclasses", "functools", "inspect", "math"}
    allowed |= {"random", "time", "typing", "__future__"}
    pattern = re.compile(r"^(?:from|import) (\w+)", re.M)
    for path in (ROOT / "src" / "retrypolicy").glob("*.py"):
        for module in pattern.findall(path.read_text(encoding="utf-8")):
            assert module in allowed, (path.name, module)


def test_every_source_file_stays_under_two_hundred_lines() -> None:
    files = [*(ROOT / "src").rglob("*.py"), *(ROOT / "tests").glob("*.py")]
    files += [*(ROOT / "scripts").glob("*.py")]
    for path in files:
        assert len(path.read_text(encoding="utf-8").splitlines()) <= 200, path.name
