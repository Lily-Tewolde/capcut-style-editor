"""starter/scripts/cleanup_report.py only reports, never deletes: it finds copies of a finished export left in a work
folder (the FFmpeg route, no CapCut draft) and says what to do when pointed at a folder that isn't a draft.
Run from the repo root: python3 -m unittest discover -s tests -v
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / "starter" / "scripts" / "cleanup_report.py"


class CleanupReport(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cleanup-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.work, self.exports = self.tmp / "work" / "clip", self.tmp / "exports"
        (self.work / "final").mkdir(parents=True)
        self.exports.mkdir()
        data = os.urandom(1_500_000)
        (self.work / "final" / "clip.mp4").write_bytes(data)
        (self.exports / "clip.mp4").write_bytes(data)
        (self.work / "scratch.bin").write_bytes(os.urandom(2_000_000))

    def run_report(self, *args):
        return subprocess.run([sys.executable, str(REPORT), *map(str, args)], capture_output=True, text=True)

    def test_a_copy_of_the_export_in_the_work_folder_is_listed(self):
        r = self.run_report("--work", self.work, "--exports", self.exports)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("final/clip.mp4", r.stdout)
        self.assertNotIn("scratch.bin\n   total", r.stdout)
        self.assertIn("Biggest items in clip", r.stdout)
        self.assertTrue((self.work / "final" / "clip.mp4").exists(), "it never deletes anything")

    def test_a_folder_that_isnt_a_draft_gets_a_clear_message(self):
        r = self.run_report(self.work)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("use --work", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
