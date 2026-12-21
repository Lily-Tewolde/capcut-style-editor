"""Tests for the build tools in build/: the glance finder tells a glance from a blink and builds its check strips with
one decoder, the text placer moves a word
off a bright patch when there's room and says so when there isn't, and every Swift helper compiles.
A real face can't be faked, so the eye measurement itself (eyes.swift) is only compiled here, not run on a face.
Run from the repo root: python3 -m unittest discover -s tests -v
"""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
BUILD = REPO / "build"
FONTS = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
         "/Library/Fonts/Arial.ttf"]


def font():
    return next((f for f in FONTS if Path(f).exists()), None)


def load(name):
    sys.path.insert(0, str(BUILD))
    spec = importlib.util.spec_from_file_location(name, BUILD / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def clip(path, box):
    """A 3 s dark frame with one bright white box (x, y, w, h in pixels of a 1080 x 1920 frame)."""
    x, y, w, h = box
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"color=c=0x303030:s=1080x1920:r=30:d=3,drawbox=x={x}:y={y}:w={w}:h={h}:color=white:t=fill",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)


class GlanceFinder(unittest.TestCase):
    def test_a_glance_is_found_and_a_blink_is_not(self):
        fl = load("find_lookdowns")
        rows = []
        for k in range(40):                       # 4 s at 10 fps, eyes open about 0.30
            openness = 0.30
            if 10 <= k < 15:                       # five lowered frames: a glance
                openness = 0.15
            if k == 30:                            # one lowered frame: a blink
                openness = 0.12
            rows.append(dict(piece=0, t=k / 10, open=openness, pupil=0.5, face=[0.4, 0.3, 0.2, 0.15]))
        median, limit, runs = fl.find_runs(rows, [(0.0, 4.0, "line")], ratio=0.75, min_frames=3, fps=10)
        looks = [r for r in runs if r["kind"] == "look"]
        self.assertEqual(len(looks), 1)
        self.assertEqual((looks[0]["start"], looks[0]["end"], looks[0]["frames"]), (1.0, 1.5, 5))
        self.assertTrue(any(r["kind"].startswith("short") and r["start"] == 3.0 for r in runs))
        self.assertAlmostEqual(median, 0.30)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
    def test_the_check_strip_opens_the_video_once(self):
        # one decoder however long the run: a decoder per crop ran out of memory on long runs in 4K phone video
        fl = load("find_lookdowns")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            clip(tmp / "v.mp4", (100, 300, 500, 400))
            rows = [dict(piece=0, t=k / 10, open=0.3, pupil=0.5, face=[0.3, 0.2, 0.3, 0.2]) for k in range(30)]
            with mock.patch.object(fl.subprocess, "run", wraps=subprocess.run) as ran:
                fl.strip(str(tmp / "v.mp4"), rows, dict(piece=0, start=1.0, end=1.5), str(tmp / "check.png"), 10)
            self.assertEqual(ran.call_args.args[0].count("-i"), 1)
            size = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                                   str(tmp / "check.png")], capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(size, "1800,200")  # 0.8 to 1.7 s at 10 fps: nine crops of 200 px

    @unittest.skipUnless(shutil.which("swiftc") and shutil.which("ffmpeg"), "needs swiftc and ffmpeg")
    def test_a_clip_with_no_face_stops_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            clip(tmp / "v.mp4", (100, 300, 500, 400))
            (tmp / "pieces.txt").write_text("0 2 a\n")
            r = subprocess.run([sys.executable, "-I", str(BUILD / "find_lookdowns.py"), str(tmp / "v.mp4"),
                                str(tmp / "pieces.txt"), str(tmp / "out"), "--fps", "5"], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("no face found", r.stdout + r.stderr)


@unittest.skipUnless(shutil.which("swiftc") and shutil.which("ffmpeg") and font(), "needs swiftc, ffmpeg and a font")
class TextPlacer(unittest.TestCase):
    def place(self, tmp, box, words):
        clip(tmp / "v.mp4", box)
        (tmp / "groups.json").write_text(json.dumps({"video": str(tmp / "v.mp4"), "font": font(),
                                                     "groups": [{"moments": [1.0], "words": words}]}))
        r = subprocess.run([sys.executable, "-I", str(BUILD / "place_text.py"), str(tmp / "groups.json"),
                            str(tmp / "placed.json"), "--preview", str(tmp / "prev")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads((tmp / "placed.json").read_text())["groups"][0]

    PATCH, SUGGESTED = (380, 420, 320, 200), [{"text": "HELLO", "size": 40, "x": 0.0, "y": 0.45}]
    # the patch runs from y 0.5625 down to 0.354 in CapCut's units; the word is suggested in its middle

    def test_a_word_on_a_bright_patch_moves_away_from_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            g = self.place(tmp, self.PATCH, self.SUGGESTED)
            w = g["words"][0]
            self.assertLess(w["y"], 0.40, f"should move down off the middle of the patch: {w}")
            self.assertLess(abs(w["y"] - 0.45) + abs(w["x"]), 0.6, f"moved further than it had to: {w}")
            self.assertTrue((tmp / "prev" / "group-001.png").exists())

    def test_the_word_clears_the_patch_completely(self):
        """Not just the middle of the word: no letter's edge may stay on the patch either."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            w = self.place(tmp, self.PATCH, self.SUGGESTED)["words"][0]
            half = 0.11                     # half the height of a size 40 word, in CapCut's y units (measured)
            self.assertTrue(w["y"] + half < 0.354 or w["y"] - half > 0.5625, f"overlaps the patch: {w}")

    def test_words_keep_their_order_and_never_touch(self):
        """Suggested spots a little too close together still come out readable: in reading order, no letter of
        one word touching a letter of another, and nothing on the patch."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            words = [{"text": "ONE", "size": 30, "x": -0.2, "y": 0.36}, {"text": "TWO", "size": 30, "x": 0.0, "y": 0.24},
                     {"text": "THREE", "size": 30, "x": 0.2, "y": 0.12}]   # each about 0.15 tall: 0.12 apart overlaps
            g = self.place(tmp, (380, 1500, 320, 200), words)
            self.assertEqual([w["text"] for w in g["words"]], ["ONE", "TWO", "THREE"])
            self.assertTrue(all(a["y"] > b["y"] for a, b in zip(g["words"], g["words"][1:])), g["words"])
            pt = load("place_text")
            placer = pt.Placer({"video": str(tmp / "v.mp4"), "font": font(), "groups": [g]})
            ink = [placer.ink(w["text"], w["size"], w["x"], w["y"]) for w in g["words"]]
            for i in range(len(ink)):
                for j in range(i + 1, len(ink)):
                    touching = [(p, q) for p in ink[i] for q in ink[j] if pt.overlap(p, q) > 0]
                    self.assertFalse(touching, f"{g['words'][i]['text']} touches {g['words'][j]['text']}: {g['words']}")
            self.assertEqual(g["cost"], 0, g)

    def test_when_nothing_fits_it_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            g = self.place(tmp, (100, 300, 500, 400), [{"text": "BIG", "size": 45, "x": -0.35, "y": 0.55},
                                                      {"text": "WORDS", "size": 45, "x": -0.35, "y": 0.4}])
            self.assertGreater(g["cost"], 1, "text still touching the patch must show as a cost above 1")


class SwiftHelpers(unittest.TestCase):
    @unittest.skipUnless(shutil.which("swiftc"), "needs swiftc (Xcode's command line tools)")
    def test_every_build_helper_compiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            for src in sorted(BUILD.glob("*.swift")):
                with self.subTest(helper=src.name):
                    r = subprocess.run(["swiftc", "-O", str(src), "-o", str(Path(tmp) / src.stem)],
                                       capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, r.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
