"""Facts the design and the docs rely on, re-read from the fetched upstream sources.

The copies live in tests/sources/ (git-ignored, fetched by scripts/fetch_sources.py and
checked against MANIFEST.json); every test here skips when they are absent.
"""

from __future__ import annotations

import builtins
import hashlib
import json
import re
from pathlib import Path

import pytest

from retrypolicy import RetryPolicy

SOURCES = Path(__file__).parent / "sources"
MANIFEST = json.loads((SOURCES / "MANIFEST.json").read_text(encoding="utf-8"))["files"]


def text(name: str) -> str:
    path = SOURCES / name
    if not path.is_file():
        pytest.skip(f"{name} not fetched (run scripts/fetch_sources.py)")
    return path.read_text(encoding="utf-8")


def squash(source: str) -> str:
    return re.sub(r"\s+", " ", source)


def test_the_manifest_pins_every_source_by_commit_and_hash() -> None:
    assert len(MANIFEST) == 14
    for name, entry in MANIFEST.items():
        assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]), name
        assert re.search(r"/[0-9a-f]{40}/", entry["url"]), name
        assert entry["fetched"] and entry["licence"]


@pytest.mark.parametrize("name", sorted(MANIFEST))
def test_local_copies_match_the_manifest(name: str) -> None:
    path = SOURCES / name
    if not path.is_file():
        pytest.skip(f"{name} not fetched")
    data = path.read_bytes()
    assert (len(data), hashlib.sha256(data).hexdigest()) == (
        MANIFEST[name]["size"],
        MANIFEST[name]["sha256"],
    )


@pytest.mark.parametrize("name", ["KeyboardInterrupt", "SystemExit", "GeneratorExit"])
def test_python_documents_the_exits_as_outside_exception(name: str) -> None:
    rst = text("cpython_exceptions.rst")
    section = rst.split(f".. exception:: {name}", 1)[1].split(".. exception::", 1)[0]
    assert "BaseException" in section
    with pytest.raises(TypeError):
        RetryPolicy(exceptions=getattr(builtins, name))


def test_asyncio_cancellation_is_a_base_exception_upstream() -> None:
    assert "class CancelledError(BaseException):" in text("cpython_asyncio_exceptions.py.txt")


def test_tenacity_retries_on_exception_by_default_like_retrypolicy() -> None:
    retry_py = squash(text("tenacity_retry.py.txt"))
    assert "type[BaseException] | tuple[type[BaseException], ...] = Exception," in retry_py
    assert 'retry: "RetryBaseT" = retry_if_exception_type(),' in text("tenacity_init.py.txt")
    assert RetryPolicy().exceptions == (Exception,)


def test_tenacity_retries_forever_without_waiting_unless_configured() -> None:
    init = text("tenacity_init.py.txt")
    assert 'stop: "StopBaseT" = stop_never,' in init
    assert 'wait: "WaitBaseT" = wait_none(),' in init


def test_stamina_is_built_on_tenacity() -> None:
    assert "import tenacity as _t" in text("stamina_core.py.txt")


def test_tenacity_stop_before_delay_is_the_timeout_rule_used_here() -> None:
    stop = squash(text("tenacity_stop.py.txt"))
    rule = "retry_state.seconds_since_start + retry_state.upcoming_sleep >= self.max_delay"
    assert rule in stop


def test_tenacity_exponential_wait_is_multiplier_times_base_to_the_attempt() -> None:
    wait = text("tenacity_wait.py.txt")
    assert "exponent = retry_state.attempt_number - 1" in wait
    assert "result = self.multiplier * exp" in wait


def test_backoff_shortens_the_last_wait_instead_of_giving_up() -> None:
    common = text("backoff_common.py.txt")
    assert "seconds = min(seconds, max_time - elapsed)" in common
    sync = squash(text("backoff_sync.py.txt"))
    assert "elapsed >= max_time_value)" in sync


def test_backoff_defaults_to_full_jitter_and_unlimited_tries() -> None:
    decorator = squash(text("backoff_decorator.py.txt"))
    assert "jitter: Union[_Jitterer, None] = full_jitter," in decorator
    assert "max_tries: Optional[_MaybeCallable[int]] = None," in decorator
    assert "return random.uniform(0, value)" in text("backoff_jitter.py.txt")


def test_stamina_defaults_and_generator_handling() -> None:
    core = text("stamina_core.py.txt")
    for default in (
        "attempts: int | None = 10,",
        "timeout: float | dt.timedelta | None = 45.0,",
        "wait_initial: float | dt.timedelta = 0.1,",
        "wait_max: float | dt.timedelta = 5.0,",
        "wait_jitter: float | dt.timedelta = 1.0,",
    ):
        assert default in core
    # stamina re-runs a failed generator from the start; retrypolicy refuses generators.
    assert "return (yield from wrapped(*args, **kw))" in core


def test_urllib3_caps_after_adding_jitter_and_defaults_the_cap_to_120() -> None:
    retry_py = text("urllib3_retry.py.txt")
    assert "DEFAULT_BACKOFF_MAX = 120" in retry_py
    assert "backoff_value += random.random() * self.backoff_jitter" in retry_py
    assert "return float(max(0, min(self.backoff_max, backoff_value)))" in retry_py
