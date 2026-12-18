"""Tests for starter/scripts/pictures/cutout.py: each kind of picture gets cut out the right way, the check fails a bad
cut-out, and the contact sheet is drawn. Test pictures are drawn with ffmpeg at test time (no images in the repo).
The script runs through uv, as the docs say, so the first run may fetch NumPy, Pillow and SciPy into uv's cache.
Run from the repo root: python3 -m unittest discover -s tests -v
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CUTOUT = REPO / "starter" / "scripts" / "pictures" / "cutout.py"


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)], check=True)


def pixel(png, x, y):
    """(r, g, b, a) of one pixel, read with ffmpeg."""
    out = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(png), "-vf", f"crop=1:1:{x}:{y},format=rgba",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return tuple(out[:4])


def size(png):
    w, h = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                           str(png)], capture_output=True, text=True, check=True).stdout.strip().split(",")
    return int(w), int(h)


@unittest.skipUnless(shutil.which("uv") and shutil.which("ffmpeg"), "needs uv and ffmpeg")
class PictureCutouts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="cutout-test-"))
        src = cls.tmp / "pics"
        src.mkdir()
        # a flat logo: a blue disc on plain white
        ffmpeg("-f", "lavfi", "-i", "color=c=white:s=600x400,format=rgb24", "-vf",
               "geq=r='if(lt(hypot(X-300,Y-200),120),34,255)':g='if(lt(hypot(X-300,Y-200),120),102,255)'"
               ":b='if(lt(hypot(X-300,Y-200),120),238,255)'", "-frames:v", "1", src / "logo.png")
        # already see-through: an orange square on a transparent background
        ffmpeg("-f", "lavfi", "-i", "color=c=black@0.0:s=500x500,format=rgba", "-vf",
               "drawbox=x=150:y=150:w=200:h=200:color=orange@1:t=fill:replace=1", "-frames:v", "1", src / "clear.png")
        cls.out = cls.tmp / "cut"
        cls.sheet = cls.out / "contact-sheet.png"
        r = subprocess.run(["uv", "run", "-q", str(CUTOUT), "cut", str(src / "logo.png"), str(src / "clear.png"),
                            "--out", str(cls.out), "--sheet", str(cls.sheet)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"cutout.py cut failed:\n{r.stdout}\n{r.stderr}")
        cls.stdout = r.stdout
        cls.report = {i.get("source", ""): i for i in json.loads((cls.out / "cutout-report.json").read_text())}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def info(self, name):
        hit = [v for k, v in self.report.items() if Path(k).stem == name]
        self.assertTrue(hit, f"{name} missing from the report: {list(self.report)}")
        return hit[0]

    def test_a_flat_logo_is_keyed_out(self):
        info = self.info("logo")
        self.assertEqual(info["mode"], "flat", info)
        self.assertEqual(info["check"], "pass", info)
        png = self.out / "logo.png"
        w, h = size(png)
        self.assertEqual(pixel(png, 0, 0)[3], 0, "the corner outside the disc should be see-through")
        self.assertEqual(pixel(png, w // 2, h // 2)[3], 255, "the disc itself should be solid")

    def test_a_see_through_picture_keeps_its_transparency(self):
        info = self.info("clear")
        self.assertEqual(info["mode"], "alpha", info)
        self.assertEqual(info["check"], "pass", info)
        png = self.out / "clear.png"
        w, h = size(png)
        self.assertAlmostEqual(w, h, delta=4, msg="trimmed to the square object")
        self.assertIn("enlarged", info, "a 200 px object is under 400 px, so it gets enlarged")
        self.assertEqual(pixel(png, w // 2, h // 2)[3], 255)

    def test_the_contact_sheet_is_drawn(self):
        self.assertTrue(self.sheet.exists())
        self.assertGreater(size(self.sheet)[0], 400)

    def test_the_check_fails_a_cut_out_with_a_hole(self):
        bad = self.tmp / "ring.png"
        ffmpeg("-f", "lavfi", "-i", "color=c=black@0.0:s=400x400,format=rgba", "-vf",
               "drawbox=x=50:y=50:w=300:h=300:color=purple@1:t=fill:replace=1,"
               "drawbox=x=120:y=120:w=160:h=160:color=black@0.0:t=fill:replace=1", "-frames:v", "1", bad)
        r = subprocess.run(["uv", "run", "-q", str(CUTOUT), "check", str(bad)], capture_output=True, text=True)
        self.assertIn("FAIL", r.stdout)
        self.assertIn("see-through hole", r.stdout)


if __name__ == "__main__":
    unittest.main()
