"""Deterministic-I/O replay, no accounts or network.

Run with --scripts pointing to a directory containing a baseline or candidate.
Only metadata and media transport are simulated. The production scheduler,
selection, atomic writes and library publishing run on an empty temporary cache.
"""

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch


def trial():
    from contextlib import ExitStack

    with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
        os.environ["YUXI_HOME"] = td
        import manage, media, sources, waves

        names = ["Testbird " + chr(ord("a") + i) for i in range(24)]
        sources.write(
            manage.PRIVATE / "courses.json",
            dict(seen=[], areas=[dict(name="Test", id="test", rows=[dict(name=b, sci=b) for b in names])]),
        )

        def options(service, sci, enhance=False):
            i = names.index(sci)
            time.sleep(0.004)
            sizes = ["male", "female"] if service == "in" else ["song", "call"]
            return [
                dict(
                    id=i * 2 + j,
                    kind=kind,
                    sex=kind,
                    author="test",
                    obs=j,
                    score=1,
                    remote=f"https://mock/{service}/{i * 2 + j}/large.jpg",
                )
                for j, kind in enumerate(sizes)
            ]

        def fetch(url, path, timeout):
            _, service, idx, _ = url.rsplit("/", 3)
            # Fixed, deterministic simulated transfer times in seconds.
            delay = (
                (0.010 if "/medium." in url else 0.018)
                if service == "in"
                else (0.095 if int(idx) % 8 == 0 else 0.045)
            )
            time.sleep(delay)
            path.write_bytes(b"\xff\xd8" if service == "in" else b"ID3")

        stack.enter_context(patch.object(media, "candidates", options))
        stack.enter_context(patch.object(media, "fetch", fetch))
        stack.enter_context(patch.object(manage, "key", return_value=True))
        stack.enter_context(patch.object(waves, "waveform", return_value=[]))
        start = time.monotonic()
        manage.start_download("test")
        marks = {}
        while True:
            job = manage.JOB.copy()
            current = manage.LIBRARY["library"]["details"]
            count = sum(bool(current[k]["photos"]) for k in names[:5])
            if job["ready"] and count:
                marks.setdefault("first", time.monotonic() - start)
            if job["ready"] and count == 5:
                marks.setdefault("five", time.monotonic() - start)
            if not job["running"]:
                break
            if time.monotonic() - start > 25:
                raise TimeoutError()
            time.sleep(0.001)
        marks["all"] = time.monotonic() - start
        assert job["done"] == 24 and not job["failed"]
        assert all(len(d["photos"]) == len(d["sounds"]) == 2 for d in current.values())
        return {k: round(v, 4) for k, v in marks.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scripts", type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    sys.path.insert(0, str(args.scripts.resolve()))
    with contextlib.redirect_stdout(io.StringIO()):
        result = trial()
    print(json.dumps(result))
