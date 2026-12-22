"""Regression tests with synthetic charts and no network or personal data."""

import base64
import io
import json
import tempfile
import unittest
import threading
import sys
import time
import subprocess
import media
import sources
from pathlib import Path
from unittest.mock import patch

import openpyxl
import manage
import trips
from test_ebird import sample


def encode(raw):
    return base64.b64encode(raw).decode()


def xlsx(*rows):
    book = openpyxl.Workbook()
    for row in rows:
        book.active.append(row)
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


class TestTrips(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        f = self.folder / "chart.txt"
        sample(f)
        self.data = dict(chart=encode(f.read_bytes()), name="测试", months=[1])
        self.center = encode(xlsx(["已记录鸟种"], ["中文名"], ["甲"], ["丁"]))
        self.ebird = encode(
            'Row #,Common Name,Scientific Name,Count\n1,"A, bird",Genus aa,1\n2,D,Genus dd,2'.encode(
                "utf-8-sig"
            )
        )
        self.taxa = [
            dict(
                comName=name,
                sciName="Genus " + code,
                category="species",
                order="Order",
                familySciName="Family",
                speciesCode=code,
            )
            for name, code in zip("甲乙丙丁", "aa bb cc dd".split())
        ]

        def state():
            path = self.folder / "courses.json"
            return json.loads(path.read_text()) if path.exists() else {"areas": [], "seen": []}

        self.state = state
        for key, val in [("state", state), ("taxonomy", lambda: self.taxa), ("PRIVATE", self.folder)]:
            m = patch.object(trips, key, val)
            m.start()
            self.addCleanup(m.stop)

    def test_two_sources_and_skip(self):
        for inputs in (
            {"center": self.center},
            {"ebird": self.ebird},
            {"center": self.center, "ebird": self.ebird},
        ):
            result = trips.prepare_trip({**self.data, **inputs})
            self.assertEqual((result["target"], result["count"], result["first"]), (1, 2, ["乙"]))
            self.assertEqual(result["duplicates"], 2 if len(inputs) == 2 else 0)
        self.assertEqual(trips.prepare_trip(self.data)["target"], 2)
        self.assertFalse((self.folder / "courses.json").exists())

    def test_persist_and_separate_trips(self):
        jan = trips.prepare_trip(dict(self.data, center=self.center, ebird=self.ebird), True)
        winter = trips.prepare_trip(dict(self.data, months=[12, 1, 12]), True)
        self.assertNotEqual(jan["id"], winter["id"])
        self.assertEqual(winter["target"], 2)
        self.assertEqual(len(self.state()["areas"]), 2)
        updated = trips.prepare_trip(dict(self.data, months=[1, 12], center="saved", ebird="saved"), True)
        self.assertEqual(updated["id"], winter["id"])
        self.assertEqual(updated["target"], 1)
        self.assertEqual(len(self.state()["areas"]), 2)
        self.assertEqual(self.state()["areas"][0]["rows"][0]["name"], "乙")

    def test_headers_and_encodings(self):
        self.assertEqual(trips.inspect_file({"file": self.center})["source"], "center")
        self.assertEqual(trips.inspect_file({"file": self.ebird})["source"], "ebird")
        rows, _ = trips.parse_life("鸟种名称\t拉丁名\n甲\tGenus aa".encode("gb18030"))
        self.assertEqual(rows, [{"name": "甲", "sci": "Genus aa"}])
        rows, _ = trips.parse_life("Scientific Name\nGenus aa\nGenus bb".encode())
        self.assertEqual(len(rows), 2)
        with self.assertRaises(ValueError):
            trips.parse_life(b"bad,header\n123,4")
        with self.assertRaises(ValueError):
            trips.prepare_trip(dict(self.data, months=[]))
        with self.assertRaises(ValueError):
            trips.prepare_trip(dict(self.data, months=[2]))
        with self.assertRaises(ValueError):
            trips.prepare_trip(dict(self.data, months=[13]))
        with self.assertRaises(ValueError):
            trips.prepare_trip(dict(self.data, center="saved"))

    def test_no_targets(self):
        body = dict(self.data, center=encode("中文名\n甲\n乙".encode()))
        self.assertEqual(trips.prepare_trip(body)["target"], 0)
        with self.assertRaises(ValueError):
            trips.prepare_trip(body, True)
        self.assertFalse((self.folder / "courses.json").exists())

    def run_tasks(self, work, download, publish=None, details=None):
        details = details or {k: dict(photos=[], sounds=[]) for k, _ in work}
        job = dict(running=True, ready=False, done=0, processed=0, failed=0, missing=0, audio=True)
        with (
            patch.object(manage, "JOB", job),
            patch.object(manage, "prepare", download),
            patch.object(manage, "publish", publish or (lambda: dict(details=details))),
        ):
            manage.refresh(work, details)
        self.assertFalse(job["running"])
        return job

    def test_photo_ready_before_audio_and_next_lesson_not_blocked(self):
        release_audio = threading.Event()
        observations = []

        def download(service, name, enhance, *, limit, **kwargs):
            if service == "xc":
                observations.append(release_audio.wait(3))
            if name == "six":
                observations.append(manage.JOB["ready"])
                release_audio.set()
                raise IOError()
            return ["image"] * limit

        work = [(str(i), ["in", "xc"]) for i in range(5)] + [("six", ["in"])]
        job = self.run_tasks(work, download)
        self.assertTrue(observations and all(observations))
        self.assertEqual(job["done"], 6)
        self.assertEqual(job["failed"], 1)
        self.assertEqual(job["photos"], 5)
        self.assertEqual(job["sounds"], 5)
        self.assertEqual(job["processed"], 22)

    def test_stop_preserves_a_published_image(self):
        details = {"one": dict(photos=[], sounds=[])}

        def publish():
            manage.STOP.set()
            return dict(details=details)

        def download(service, name, enhance, **kwargs):
            details[name]["photos"] = ["image"]
            return ["image"]

        job = self.run_tasks([("one", ["in"])], download, publish, details)
        self.assertTrue(job["stopped"])
        self.assertEqual(job["photos"], 1)
        self.assertFalse(manage.STOP.is_set())

    def test_cancellation_interrupts_transfer(self):
        process = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(15)"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(manage.STOP.clear)
        timer = threading.Timer(0.1, manage.STOP.set)
        with patch.object(sources.subprocess, "Popen", return_value=process):
            timer.start()
            start = time.monotonic()
            with self.assertRaises(InterruptedError):
                sources.fetch("https://example.invalid/test", self.folder / "test")
            self.assertLess(time.monotonic() - start, 2)
            self.assertIsNotNone(process.poll())

    def test_second_pass_reuses_first_photo(self):
        cache = self.folder / "cache"
        cache.mkdir()
        (self.folder / "public").mkdir()
        calls = []

        def download(item, photo, quick):
            calls.append(item["id"])
            path = str(item["id"]) + ".jpg"
            (self.folder / "public" / path).write_bytes(b"test")
            return dict(file=path, id=item["id"], sex=item["sex"], author="test")

        opts = [
            dict(id=i, sex=sex, author="test", obs=i, score=2 - i)
            for i, sex in enumerate(("male", "female"))
        ]
        with (
            patch.object(media, "BASE", self.folder),
            patch.object(media, "CACHE", cache),
            patch.object(media, "download", download),
            patch.object(media, "candidates", return_value=opts) as lookup,
        ):
            one = media.prepare("in", "Bird name", limit=1)
            two = media.prepare("in", "Bird name", limit=2)
            self.assertEqual(one, two[:1])
            self.assertEqual(media.prepare("in", "Bird name"), two)
            self.assertEqual(calls, [0, 1])
            self.assertEqual(lookup.call_count, 2)

    def test_pair_dispatch_and_incremental_publish(self):
        for service in ("in", "xc"):
            with self.subTest(service=service), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                options = [
                    dict(id=i, sex=sex, kind=kind, author="A", obs=i, score=10 - i)
                    for i, (sex, kind) in enumerate((("male", "song"), ("female", "call")))
                ]
                barrier = threading.Barrier(2, timeout=2)
                first_visible = threading.Event()
                calls = []

                def transfer(item, photo, quick):
                    calls.append(item["kind"])
                    barrier.wait()
                    if item["id"] == 1 and not first_visible.wait(2):
                        raise ValueError()
                    return dict(item, file=str(item["id"]))

                def publish():
                    selected = json.loads(next(root.glob("selection-*.json")).read_text())
                    if len(selected) == 1 and service == "in":
                        first_visible.set()
                    if service == "xc":
                        first_visible.set()
                    return {"details": {}}

                with (
                    patch.object(media, "CACHE", root),
                    patch.object(media, "download", transfer),
                    patch.object(media, "candidates", return_value=options) as lookup,
                ):
                    job = self.run_tasks([("Example", [service])], media.prepare, publish)
                    self.assertTrue(first_visible.is_set())
                    self.assertCountEqual(calls, ["song", "call"])
                    self.assertEqual(job["failed"], 0)
                    self.assertEqual(len(json.loads(next(root.glob("selection-*.json")).read_text())), 2)
                    self.assertEqual(lookup.call_count, 1)

    def test_slow_photo_chooses_next_medium(self):
        opts = [
            dict(
                id=i,
                sex="male",
                author="test",
                obs=i,
                score=2 - i,
                remote=f"https://example.invalid/{i}/large.jpg",
            )
            for i in range(2)
        ]
        attempted = []

        def fetch(url, path, timeout):
            attempted.append(url)
            if len(attempted) == 1:
                raise TimeoutError("curl 28 HTTP 200")
            path.write_bytes(b"\xff\xd8photo")

        with (
            patch.object(media, "CACHE", self.folder),
            patch.object(media, "MEDIA", self.folder),
            patch.object(media, "candidates", return_value=opts),
            patch.object(media, "fetch", fetch),
        ):
            self.assertEqual(len(media.prepare("in", "Bird name", limit=1, quick=True)), 1)
            self.assertEqual(
                attempted, ["https://example.invalid/0/medium.jpg", "https://example.invalid/1/medium.jpg"]
            )


if __name__ == "__main__":
    unittest.main()
