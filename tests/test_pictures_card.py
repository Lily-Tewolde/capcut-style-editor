"""Tests for starter/scripts/pictures/card_cutout.py on synthetic cards.

Run from the repo root:  python3 -m unittest discover -s tests -v

Draws two flat rounded cards on a plain light background (no antialiasing, so every edge sits exactly on a pixel
boundary), cuts them out, and checks the mask: solid inside, clear outside and in the rounded corners, edges measured
exactly, the inset taking exactly that many pixels off, the crop keeping its size, and the refusals. Needs FFmpeg to
read and write the pictures; without it the tests are skipped. Everything goes in a temp folder.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "starter", "scripts", "pictures", "card_cutout.py")
W, H, RADIUS = 320, 420, 18
BACKGROUND = (236, 236, 236)
CARDS = [(40, 40, 280, 190, (30, 60, 160)), (40, 230, 280, 380, (180, 40, 40))]  # x0, y0, x1, y1 (pixel edges), colour


def inside_card(x, y, card):
    x0, y0, x1, y1, _ = card
    if not (x0 <= x < x1 and y0 <= y < y1):
        return False
    cx = min(max(x, x0 + RADIUS), x1 - 1 - RADIUS)
    cy = min(max(y, y0 + RADIUS), y1 - 1 - RADIUS)
    return (x - cx) ** 2 + (y - cy) ** 2 <= RADIUS * RADIUS


def alpha_of(png):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", png, "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
                         capture_output=True, check=True).stdout
    return raw


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg (ffmpeg and ffprobe) isn't installed")
class CardCutout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="card-cutout-test-")
        pixels = bytearray()
        for y in range(H):
            for x in range(W):
                colour = BACKGROUND
                for card in CARDS:
                    if inside_card(x, y, card):
                        colour = card[4]
                pixels += bytes(colour)
        ppm = os.path.join(cls.tmp, "cards.ppm")
        with open(ppm, "wb") as f:
            f.write(b"P6\n%d %d\n255\n" % (W, H) + bytes(pixels))
        cls.cards = os.path.join(cls.tmp, "cards.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ppm, cls.cards], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def cut(self, out, *args):
        return subprocess.run([sys.executable, "-I", TOOL, self.cards, os.path.join(self.tmp, out), *args],
                              capture_output=True, text=True)

    def test_mask_edges_corners_and_inset(self):
        r = self.cut("cut.png", "--radius", str(RADIUS), "--inset", "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("card 1: x 40.00-280.00, y 40.00-190.00", r.stdout)  # edges measured exactly
        self.assertIn("card 2: x 40.00-280.00, y 230.00-380.00", r.stdout)
        rgba = alpha_of(os.path.join(self.tmp, "cut.png"))
        self.assertEqual(len(rgba), W * H * 4)
        a = lambda x, y: rgba[(y * W + x) * 4 + 3]  # noqa: E731
        self.assertEqual(a(160, 115), 255)   # inside card 1
        self.assertEqual(a(160, 305), 255)   # inside card 2
        self.assertEqual(a(10, 10), 0)       # background
        self.assertEqual(a(160, 210), 0)     # between the cards
        self.assertEqual(a(41, 41), 0)       # the rounded corner
        self.assertEqual(a(40, 115), 0)      # the first column goes with a 1 px inset
        self.assertEqual(a(41, 115), 255)    # the second stays
        self.assertEqual(rgba[(115 * W + 160) * 4:(115 * W + 160) * 4 + 3], bytes(CARDS[0][4]))  # colour kept

    def test_crop_keeps_its_size(self):
        r = self.cut("crop.png", "--radius", str(RADIUS), "--inset", "1", "--crop", "20,20,280,200")
        self.assertEqual(r.returncode, 0, r.stderr)
        size = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                               os.path.join(self.tmp, "crop.png")], capture_output=True, text=True).stdout.strip()
        self.assertEqual(size, "280,200")
        rgba = alpha_of(os.path.join(self.tmp, "crop.png"))
        self.assertEqual(rgba[(95 * 280 + 140) * 4 + 3], 255)  # card 1's middle, moved by the crop
        self.assertEqual(rgba[3], 0)

    def test_refusals(self):
        r = self.cut("x.png", "--radius", "10", "--inset", "1", "--crop", "300,0,100,100")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("doesn't fit", r.stderr)
        blank = os.path.join(self.tmp, "blank.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=white:s=200x200",
                        "-frames:v", "1", blank], check=True)
        r = subprocess.run([sys.executable, "-I", TOOL, blank, os.path.join(self.tmp, "y.png"), "--radius", "10",
                            "--inset", "1"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("found no cards", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "y.png")))
        r = self.cut("z.png", "--inset", "1")
        self.assertNotEqual(r.returncode, 0)  # the radius is required


if __name__ == "__main__":
    unittest.main()
