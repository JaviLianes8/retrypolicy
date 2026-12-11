"""Download the third-party sources the ground-truth tests read, and check their hashes.

The copies land in ``tests/sources/`` and are never committed (third-party code and text);
``tests/sources/MANIFEST.json`` records what was fetched: URL, date, size, SHA-256 and
licence. Run ``python scripts/fetch_sources.py`` to fetch and verify, or with
``--record`` to (re)write the manifest after a deliberate update.
"""

from __future__ import annotations

import datetime
import hashlib
import http.client
import json
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "tests" / "sources"
MANIFEST = HERE / "MANIFEST.json"
RAW = "https://raw.githubusercontent.com/"
TENACITY = RAW + "jd/tenacity/4410996dd9a96864a2733ce0778bcaa112b72811/tenacity/"  # 9.2.1
BACKOFF = RAW + "litl/backoff/d9d80a92d5a4483373acdaf9faa4068c85b3d268/backoff/"  # v2.2.1
STAMINA = RAW + "hynek/stamina/bb4685e3b1555897d31d525d7dc564ba68927b5d/src/stamina/"  # 26.2.0
URLLIB3 = RAW + "urllib3/urllib3/b1d30ab61fe0db8f11092805e8c5ac43e091064a/src/urllib3/"  # 2.8.0
CPYTHON = RAW + "python/cpython/df793163d5821791d4e7caf88885a2c11a107986/"  # v3.14.2
SOURCES = {
    "tenacity_init.py.txt": (TENACITY + "__init__.py", "Apache-2.0"),
    "tenacity_retry.py.txt": (TENACITY + "retry.py", "Apache-2.0"),
    "tenacity_stop.py.txt": (TENACITY + "stop.py", "Apache-2.0"),
    "tenacity_wait.py.txt": (TENACITY + "wait.py", "Apache-2.0"),
    "backoff_sync.py.txt": (BACKOFF + "_sync.py", "MIT"),
    "backoff_async.py.txt": (BACKOFF + "_async.py", "MIT"),
    "backoff_common.py.txt": (BACKOFF + "_common.py", "MIT"),
    "backoff_jitter.py.txt": (BACKOFF + "_jitter.py", "MIT"),
    "backoff_wait_gen.py.txt": (BACKOFF + "_wait_gen.py", "MIT"),
    "backoff_decorator.py.txt": (BACKOFF + "_decorator.py", "MIT"),
    "stamina_core.py.txt": (STAMINA + "_core.py", "MIT"),
    "urllib3_retry.py.txt": (URLLIB3 + "util/retry.py", "MIT"),
    "cpython_exceptions.rst": (CPYTHON + "Doc/library/exceptions.rst", "PSF-2.0"),
    "cpython_asyncio_exceptions.py.txt": (CPYTHON + "Lib/asyncio/exceptions.py", "PSF-2.0"),
}


def fetch(url: str, tries: int = 4) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "retrypolicy-tests"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                data: bytes = response.read()
            return data
        except (OSError, http.client.HTTPException):
            if attempt == tries - 1:
                raise
            time.sleep(2.0 * 2**attempt)
    raise AssertionError("unreachable")


def main(argv: list[str]) -> int:
    record = "--record" in argv
    HERE.mkdir(parents=True, exist_ok=True)
    known = {} if record else json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]
    entries, failures = {}, 0
    for name, (url, licence) in SOURCES.items():
        data = fetch(url)
        digest = hashlib.sha256(data).hexdigest()
        if not record and known.get(name, {}).get("sha256") != digest:
            print(f"{name}: SHA-256 differs from the manifest; not saved", file=sys.stderr)
            failures += 1
            continue
        (HERE / name).write_bytes(data)
        fetched = known.get(name, {}).get("fetched") or datetime.date.today().isoformat()
        entries[name] = {
            "url": url,
            "fetched": fetched,
            "size": len(data),
            "sha256": digest,
            "licence": licence,
        }
        print(f"{name}: {len(data)} bytes, ok")
    if record:
        payload = {
            "note": "Copies are git-ignored; this file only identifies them.",
            "files": entries,
        }
        MANIFEST.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
