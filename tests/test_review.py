"""Tests for the review page (starter/scripts/review): the agent adds items, the page serves them, notes save and
read back, and the server never hands out a file outside the video's work folder.
Run from the repo root: python3 -m unittest discover -s tests -v
"""
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
REVIEW = REPO / "starter" / "scripts" / "review"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ReviewPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="review-test-"))
        cls.work = cls.tmp / "work" / "my-video"
        cls.work.mkdir(parents=True)
        (cls.work / "clips").mkdir()
        (cls.work / "clips" / "cut.m4a").write_bytes(bytes(range(256)) * 40)
        (cls.tmp / "secret.txt").write_text("outside the work folder")
        cls.port = free_port()
        cls.server = subprocess.Popen([sys.executable, str(REVIEW / "serve.py"), str(cls.work), "--port", str(cls.port)],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for _ in range(50):
            try:
                urllib.request.urlopen(cls.url("/api/review"), timeout=1).close()
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("the review server didn't start")

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(timeout=5)
        cls.server.stdout.close()
        cls.server.stderr.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def url(cls, path):
        return f"http://127.0.0.1:{cls.port}{path}"

    def get(self, path, headers=None):
        req = urllib.request.Request(self.url(path), headers=headers or {})
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.headers, r.read()

    def post(self, path, data):
        req = urllib.request.Request(self.url(path), data=json.dumps(data).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read())

    def add(self, *args):
        return subprocess.run([sys.executable, str(REVIEW / "add.py"), str(self.work), *args],
                              capture_output=True, text=True, check=True).stdout

    def test_1_an_added_item_shows_on_the_page(self):
        out = self.add("item", "--section", "gate1", "--section-title", "Gate 1", "--id", "cut", "--kind", "audio",
                       "--title", "The whole cut", "--look-for", "Any stutter left", "--file", "clips/cut.m4a",
                       "--option", "A", "--option", "B")
        self.assertIn("Gate 1 > The whole cut", out)
        status, _, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"<html", body.lower())
        _, _, body = self.get("/api/review")
        review = json.loads(body)["review"]
        item = review["sections"][0]["items"][0]
        self.assertEqual((item["id"], item["kind"], item["options"]), ("cut", "audio", ["A", "B"]))

    def test_2_files_are_served_with_ranges(self):
        status, headers, body = self.get("/files/clips/cut.m4a")
        self.assertEqual(status, 200)
        self.assertEqual(len(body), 256 * 40)
        status, headers, body = self.get("/files/clips/cut.m4a", {"Range": "bytes=10-19"})
        self.assertEqual(status, 206)
        self.assertEqual(body, bytes(range(10, 20)))

    def test_3_nothing_outside_the_work_folder_is_served(self):
        for path in ("/files/../../secret.txt", "/files/%2e%2e/%2e%2e/secret.txt",
                     "/files/" + str(self.tmp / "secret.txt")):
            with self.subTest(path=path):
                with self.assertRaises(urllib.error.HTTPError) as e:
                    self.get(path)
                self.assertEqual(e.exception.code, 404)
                e.exception.close()

    def test_4_notes_save_and_read_back(self):
        self.post("/api/note", {"id": "cut", "choice": "B", "verdict": "change", "note": "the pause after item two"})
        self.post("/api/send", {"section": "gate1"})
        out = self.add("notes")
        self.assertIn("chose B", out)
        self.assertIn("needs a change", out)
        self.assertIn('"the pause after item two"', out)
        self.assertIn("(sent ", out)

    def test_5_a_finished_section_folds_away(self):
        self.add("done", "gate1")
        _, _, body = self.get("/api/review")
        self.assertEqual(json.loads(body)["review"]["sections"][0]["status"], "done")

    def test_6_a_missing_file_is_refused(self):
        r = subprocess.run([sys.executable, str(REVIEW / "add.py"), str(self.work), "item", "--section", "s",
                            "--id", "x", "--kind", "video", "--title", "t", "--file", "nope.mp4"],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no such file", r.stderr)


if __name__ == "__main__":
    unittest.main()
