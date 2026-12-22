"""Exercise opt-in identification without contacting a model or a bird site."""

import json
import os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

import build
import identification as notes
import sources

URL = "https://ebird.org/species/y00475"
SCI = "Fulica americana"
REFS = [dict(id=1, url=URL, text="Summary based only on public information about this bird.")]
DATA = dict(identification="灰身、黑头，嘴白色。", habitat="水域。", comparison="", sources=[1])
FAKE_KEY = "test-bearer"
TAXA = [dict(sciName=SCI, comName="美洲骨顶", category="species", speciesCode="y00475")]


class Identification(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.private = self.base / ".local"
        self.root = self.base / "public"
        for p in (self.private, self.root, self.base / "data"):
            p.mkdir()
        for obj, k, v in [
            (notes, "PRIVATE", self.private),
            (notes, "STATUS", notes.STATUS.copy()),
            (notes, "CANCEL", threading.Event()),
            (build, "BASE", self.base),
            (build, "ROOT", self.root),
            (build, "PRIVATE", self.private),
            (build, "CACHE", self.private),
        ]:
            self.enterContext(patch.object(obj, k, v))
        self.enterContext(patch.object(notes, "taxonomy", return_value=TAXA))
        sources.write(
            self.private / "courses.json",
            dict(
                areas=[
                    dict(
                        id="a",
                        name="private-place",
                        rows=[dict(sci=SCI, name="private-input"), dict(sci="Fulica atra", name="白骨顶")],
                    )
                ],
                seen=[],
            ),
        )
        sources.write(self.base / "data/notes1.json", {"Fulica atra": ["原有手写笔记", "", "", URL]})

    def test_source_match_and_validation(self):
        html = (
            '<meta content="'
            + URL
            + '" property="og:url"><meta property="description" content="'
            + REFS[0]["text"]
            + '">'
        )
        with patch.object(notes, "http", return_value=html):
            self.assertEqual(notes.evidence("y00475"), REFS)
            with self.assertRaises(notes.MissingEvidence):
                notes.evidence("wrong")
        for d in [
            dict(sources=[2]),
            dict(sources=[True]),
            dict(sources=[]),
            dict(identification=""),
            dict(comparison="<script>"),
            dict(habitat="https://other.example"),
        ]:
            with self.assertRaises(notes.MissingEvidence):
                notes.parse_result(json.dumps({**DATA, **d}), REFS)
        self.assertEqual(
            notes.parse_result(json.dumps(DATA), REFS), [DATA["identification"], "", "水域。", URL]
        )

    def test_private_configuration(self):
        cfg = dict(provider="api", base="https://example.org/v1", model="m", key=FAKE_KEY)
        public = notes.configure(cfg)
        self.assertNotIn(FAKE_KEY, json.dumps(public))
        if os.name == "posix":
            self.assertEqual((self.private / "id-provider.json").stat().st_mode & 0o777, 0o600)
        notes.configure({**cfg, "key": ""})
        with self.assertRaises(notes.ProviderError):
            notes.configure({**cfg, "base": "https://other.example", "key": ""})
        for url in [
            "http://example.org",
            "file:///tmp/test",
            "https://user:pw@host",
            "https://example.org/?key=v",
            "https://example.org\r\nBad",
        ]:
            with self.assertRaises(notes.ProviderError):
                notes.configure({**cfg, "base": url})
        notes.configure({"forget": True})
        self.assertFalse(notes.public_settings()["hasKey"])

    def test_local_api_incremental_publish_and_export(self):
        received = []

        class Server(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                received.append((self.path, self.headers["Authorization"], body))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(
                    json.dumps(dict(choices=[dict(message=dict(content=json.dumps(DATA)))])).encode()
                )

        api = ThreadingHTTPServer(("127.0.0.1", 0), Server)
        self.addCleanup(api.server_close)
        self.addCleanup(api.shutdown)
        threading.Thread(target=api.serve_forever, daemon=True).start()
        notes.configure(
            dict(provider="api", base=f"http://127.0.0.1:{api.server_port}/v1", model="test", key=FAKE_KEY)
        )
        self.assertFalse(received)
        with patch.object(notes, "evidence", return_value=REFS):
            notes.start(build.build(), "a", build.build)
            for _ in range(100):
                if not notes.STATUS["running"]:
                    break
                time.sleep(0.025)
        self.assertEqual(notes.STATUS["saved"], 1, notes.STATUS)
        self.assertEqual(notes.STATUS["total"], 1)
        data = build.catalog()
        self.assertEqual(data["details"]["Fulica atra"]["notes"][0], "原有手写笔记")
        self.assertTrue(data["details"][SCI]["generated"])
        self.assertEqual(notes.start(data, "a", build.build)["total"], 0)
        self.assertEqual(len(received), 1)
        path, auth, body = received[0]
        self.assertEqual((path, auth), ("/v1/chat/completions", "Bearer " + FAKE_KEY))
        self.assertNotIn("private-", json.dumps(body))
        self.assertEqual(body["messages"][0]["content"], notes.instructions())
        self.assertEqual(json.loads(body["messages"][1]["content"])["name"], "美洲骨顶")
        build.package()
        with zipfile.ZipFile(self.base / "dist/羽习-离线版.zip") as z:
            self.assertEqual(z.namelist(), ["library.js"])
            public = z.read("library.js").decode()
            self.assertIn(URL, public)
            for private in [FAKE_KEY, REFS[0]["text"], "id-provider.json"]:
                self.assertNotIn(private, public)

    def test_cancel_is_separate(self):
        old = sources.STOP.is_set()
        timer = threading.Timer(0.1, notes.CANCEL.set)
        timer.start()
        with self.assertRaises(InterruptedError):
            notes.run_command([sys.executable, "-c", "import time;time.sleep(10)"], "", 5)
        self.assertEqual(sources.STOP.is_set(), old)

    def test_codex_isolated_and_no_fallback(self):
        def fake(args, content, timeout, **kw):
            self.assertIn("--ephemeral", args)
            self.assertIn("read-only", args)
            self.assertNotIn("OPENAI_API_KEY", kw["env"])
            self.assertIn(notes.instructions(), content)
            Path(args[args.index("--output-last-message") + 1]).write_text(json.dumps(DATA))
            return 0, b""

        with (
            patch.dict(os.environ, {"OPENAI_API_KEY": FAKE_KEY}),
            patch.object(notes, "run_command", side_effect=fake),
        ):
            out = notes.ask(dict(provider="codex", cli="fake"), dict(sci=SCI, evidence=REFS))
            self.assertEqual(json.loads(out), DATA)
        with (
            patch.object(notes, "codex_cli", side_effect=notes.ProviderError("未登录")),
            patch.object(notes, "http") as http,
        ):
            notes.generate([SCI], build.build)
            http.assert_not_called()
            self.assertIn("未登录", notes.STATUS["message"])


if __name__ == "__main__":
    unittest.main()
