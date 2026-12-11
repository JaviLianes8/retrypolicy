# Contributing

Thanks for taking the time. This project keeps a small, predictable shape.

## Setup

```
pip install -r requirements-dev.txt
python scripts/fetch_sources.py   # optional: upstream copies for tests/test_sources.py
```

`scripts/oracle_fixture.py` regenerates `tests/fixtures/oracle_runs.json` by running
tenacity and backoff in a throwaway virtual environment. Never edit that file by hand.

## Before you open a pull request

- Keep public API in `src/retrypolicy/__init__.py`; internals live in `_`-prefixed modules.
- Add a test for the behaviour you change. Behaviour tests inject a fake sleep and
  clock and never wait for real; only the packaging tests build and install the wheel.
- Run `scripts/check.ps1` (format, lint, types, tests) and make sure it passes.
- One logical change per commit, imperative subject line.

Open an issue first if the change is large or shifts the public API.
