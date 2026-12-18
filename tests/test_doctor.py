"""Tests for scripts/doctor.sh: on a made-up fresh Mac it names what's missing in plain words and
how to get it; on a made-up ready Mac it passes; with CapCut 10 it points at the FFmpeg route.
Every tool is a stub in a throwaway folder, so the result doesn't depend on this machine."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOCTOR = REPO / "scripts" / "doctor.sh"


def stub(folder, name, body="exit 0"):
    p = Path(folder) / name
    p.write_text(f"#!/bin/sh\n{body}\n")
    p.chmod(0o755)


class Doctor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.bin = root / "bin"
        self.models = root / "models"
        self.bin.mkdir()
        self.models.mkdir()
        self.app = root / "CapCut.app"

    def tearDown(self):
        self.tmp.cleanup()

    def run_doctor(self, *args):
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": self.tmp.name,
               "WHISPER_MODEL_DIR": str(self.models), "CAPCUT_APP": str(self.app)}
        r = subprocess.run(["bash", str(DOCTOR), *args], env=env, capture_output=True, text=True)
        return r.returncode, r.stdout

    def fake_capcut_app(self, version):
        contents = self.app / "Contents"
        contents.mkdir(parents=True)
        (contents / "Info.plist").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict>'
            f"<key>CFBundleShortVersionString</key><string>{version}</string></dict></plist>\n")

    def test_a_fresh_mac_gets_each_missing_thing_and_how_to_get_it(self):
        stub(self.bin, "xcode-select", "exit 2")
        code, out = self.run_doctor("--route", "ffmpeg")
        self.assertGreater(code, 0)
        for line in ("MISSING  Xcode command line tools", "MISSING  FFmpeg", "MISSING  whisper.cpp",
                     "MISSING  a Whisper model", "MISSING  uv"):
            self.assertIn(line, out)
        self.assertIn("To get it: brew install ffmpeg", out)
        self.assertIn("xcode-select --install", out)
        # /usr/bin/python3 is only an installer stub until the command line tools are in
        self.assertIn("MISSING  Python 3", out)
        # CapCut doesn't matter on the FFmpeg route
        self.assertIn("CapCut desktop (not needed on the ffmpeg route)", out)
        self.assertNotIn("MISSING  CapCut", out)

    def test_a_ready_mac_passes_the_ffmpeg_route(self):
        for tool in ("xcode-select", "brew", "ffmpeg", "whisper-cli", "uv", "python3"):
            stub(self.bin, tool)
        (self.models / "ggml-base.bin").write_bytes(b"0")
        code, out = self.run_doctor("--route", "ffmpeg")
        self.assertEqual(code, 0, out)
        self.assertIn("Everything the ffmpeg route needs is here.", out)
        self.assertIn("ok       Whisper model (ggml-base.bin)", out)

    def test_capcut_10_points_at_the_ffmpeg_route(self):
        for tool in ("xcode-select", "brew", "ffmpeg", "whisper-cli", "uv", "python3", "node", "npm"):
            stub(self.bin, tool)
        stub(self.bin, "capcut", "echo 0.39.1")
        (self.models / "ggml-base.bin").write_bytes(b"0")
        self.fake_capcut_app("10.2.0")
        code, out = self.run_doctor("--route", "capcut")
        self.assertEqual(code, 1, out)
        self.assertIn("MISSING  CapCut 9.x", out)
        self.assertIn("use the FFmpeg route", out)

    def test_capcut_9_passes_the_capcut_route(self):
        for tool in ("xcode-select", "brew", "ffmpeg", "whisper-cli", "uv", "python3", "node", "npm"):
            stub(self.bin, tool)
        stub(self.bin, "capcut", "echo 0.39.1")
        (self.models / "ggml-base.bin").write_bytes(b"0")
        self.fake_capcut_app("9.5.0")
        code, out = self.run_doctor("--route", "capcut")
        self.assertEqual(code, 0, out)
        self.assertIn("ok       CapCut 9.5.0", out)

    def test_a_wrong_route_is_refused(self):
        code, _ = self.run_doctor("--route", "premiere")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
