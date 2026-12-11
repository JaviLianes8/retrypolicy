"""Every example in the docstrings, README.md and GUIDE.md runs and shows what it says."""

from __future__ import annotations

import doctest
import importlib
import pkgutil
import re
from pathlib import Path

import pytest

import retrypolicy

ROOT = Path(__file__).resolve().parents[1]
DOCS = ["README.md", "GUIDE.md"]
FENCE = re.compile(r"^```(\w*)\n(.*?)^```", re.M | re.S)
MODULES = ["retrypolicy"] + [
    f"retrypolicy.{m.name}" for m in pkgutil.iter_modules(retrypolicy.__path__)
]


def blocks(name: str, language: str) -> list[str]:
    path = ROOT / name
    if not path.is_file():
        pytest.skip(f"{name} is not shipped here")
    found = FENCE.findall(path.read_text(encoding="utf-8"))
    return [body for lang, body in found if lang == language]


def run_doctest(source: str, name: str) -> doctest.TestResults:
    runner = doctest.DocTestRunner(optionflags=doctest.ELLIPSIS)
    runner.run(doctest.DocTestParser().get_doctest(source, {}, name, None, 0))
    return runner.summarize(verbose=False)


@pytest.mark.parametrize("module", MODULES)
def test_module_doctests_pass(module: str) -> None:
    results = doctest.testmod(importlib.import_module(module), optionflags=doctest.ELLIPSIS)
    assert results.failed == 0


def test_every_public_name_and_method_has_a_runnable_example() -> None:
    docs = {name: getattr(retrypolicy, name).__doc__ or "" for name in retrypolicy.__all__}
    docs["RetryPolicy.waits"] = retrypolicy.RetryPolicy.waits.__doc__ or ""
    docs["RetryPolicy.is_retryable"] = retrypolicy.RetryPolicy.is_retryable.__doc__ or ""
    docs["package"] = retrypolicy.__doc__ or ""
    parser = doctest.DocTestParser()
    for name, doc in docs.items():
        assert parser.get_examples(doc), name
        assert run_doctest(doc, name).failed == 0, name


@pytest.mark.parametrize("name", DOCS)
def test_pycon_examples_run_and_print_what_they_show(name: str) -> None:
    examples = blocks(name, "pycon")
    assert examples
    for index, body in enumerate(examples):
        assert run_doctest(body, f"{name}[{index}]").failed == 0, index


@pytest.mark.parametrize("name", DOCS)
def test_python_examples_run(name: str) -> None:
    examples = blocks(name, "python")
    assert examples
    for body in examples:
        exec(compile(body, name, "exec"), {"__name__": "docs_example"})


@pytest.mark.parametrize("name", [*DOCS, "MIGRATING.md"])
def test_examples_use_only_public_names(name: str) -> None:
    text = (ROOT / name).read_text(encoding="utf-8") if (ROOT / name).is_file() else ""
    assert "from retrypolicy._" not in text and "retrypolicy._" not in text
    for imported in re.findall(r"from retrypolicy import ([\w, ]+)", text):
        for item in imported.split(","):
            assert item.strip() in retrypolicy.__all__, item


def test_readme_links_are_absolute_and_point_at_the_repository() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)]+)\)", text)
    assert links
    for link in links:
        assert link.startswith("https://"), link
    for target in ("GUIDE.md", "MIGRATING.md", "CHANGELOG.md"):
        assert f"https://github.com/JaviLianes8/retrypolicy/blob/main/{target}" in text


def test_docs_and_sources_never_use_long_dashes() -> None:
    files = [ROOT / n for n in (*DOCS, "MIGRATING.md", "CHANGELOG.md", "CONTRIBUTING.md")]
    files += [*(ROOT / "src").rglob("*.py"), *(ROOT / "tests").glob("*.py")]
    for path in files:
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert chr(0x2014) not in text and chr(0x2013) not in text, path.name


def test_changelog_has_a_dated_entry_for_this_version() -> None:
    path = ROOT / "CHANGELOG.md"
    text = path.read_text(encoding="utf-8")
    pattern = rf"^## \[{re.escape(retrypolicy.__version__)}\] - \d{{4}}-\d{{2}}-\d{{2}}$"
    assert re.search(pattern, text, re.M)
