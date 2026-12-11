"""What the README, GUIDE, MIGRATING and CHANGELOG claim matches the library, and stays short."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import retrypolicy
from retrypolicy import RetryPolicy

ROOT = Path(__file__).resolve().parents[1]
MARKDOWN = ["README.md", "GUIDE.md", "MIGRATING.md", "CHANGELOG.md", "CONTRIBUTING.md"]
NEVER_BY_DEFAULT = [
    "TypeError",
    "AttributeError",
    "NameError",
    "AssertionError",
    "ImportError",
    "SyntaxError",
    "NotImplementedError",
    "RecursionError",
    "MemoryError",
]


def read(name: str) -> str:
    path = ROOT / name
    if not path.is_file():
        pytest.skip(f"{name} is not shipped here")
    return path.read_text(encoding="utf-8")


def prose(name: str) -> str:
    return " ".join(read(name).split())


@pytest.mark.parametrize("name", MARKDOWN)
def test_every_markdown_document_stays_within_two_hundred_lines(name: str) -> None:
    assert len(read(name).splitlines()) <= 200


def test_every_changelog_version_has_a_link_definition() -> None:
    text = read("CHANGELOG.md")
    versions = re.findall(r"^## \[([^\]]+)\]", text, re.M)
    assert versions[:2] == ["Unreleased", retrypolicy.__version__]
    for version in versions:
        assert re.search(rf"^\[{re.escape(version)}\]: https://github\.com/", text, re.M)


def test_the_changelog_says_reraise_skips_retry_error() -> None:
    text = prose("CHANGELOG.md")
    assert "raised for every give-up, unless `reraise=True`" in text


def test_the_readme_says_when_a_policy_pickles() -> None:
    assert "pickle (when its `retry_if` and exception classes can be pickled)" in prose("README.md")


@pytest.mark.parametrize("name", ["README.md", "CHANGELOG.md"])
def test_no_document_claims_waits_identical_to_tenacity_at_the_cap(name: str) -> None:
    text = prose(name)
    assert "to the last bit" not in text and "identical to tenacity" not in text
    assert "returns the cap itself" in text or "returns `max_delay` itself" in text


def test_the_documented_tie_with_tenacity_at_the_cap_is_real() -> None:
    # tenacity returns the cap here; the closed form gives the product, one unit below it.
    policy = RetryPolicy(attempts=7, delay=0.3, backoff=10.0, max_delay=30000.000000000004)
    assert list(policy.waits())[5] == 30000.0 < policy.max_delay


@pytest.mark.parametrize("name", ["README.md", "GUIDE.md", "CHANGELOG.md"])
def test_the_jitter_interval_is_never_written_half_open(name: str) -> None:
    assert "(w * (1 -" not in read(name)
    assert "between `w * (1 - j" in prose(name)


def test_the_policy_docstring_states_the_closed_jitter_interval_and_the_bound() -> None:
    doc = " ".join((RetryPolicy.__doc__ or "").split())
    assert "(w * (1 -" not in doc and "never below zero" in doc
    assert "``1_000_000``" in doc


@pytest.mark.parametrize("name", ["GUIDE.md", "CHANGELOG.md"])
def test_the_errors_never_retried_by_default_are_listed(name: str) -> None:
    text = prose(name)
    for error in NEVER_BY_DEFAULT:
        assert f"`{error}`" in text, error
    assert "a bug in your code is not hidden behind retries" not in text


def test_the_guide_states_the_decorator_order_on_methods_and_async_callables() -> None:
    text = prose("GUIDE.md")
    assert "put `@staticmethod` or `@classmethod` above `@retry()`" in text
    assert "an object whose `__call__` is `async def` are all retried as coroutines" in text
    assert "clock=None, rng=None)`" in text
    assert "a broken clock never switches the budget off" in text
