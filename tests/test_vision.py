"""The Apple Vision helpers in starter/scripts/vision/ compile, and the mask check tints a mask over its frame.
Needs macOS with Xcode's command line tools (swiftc).
Run from the repo root: python3 -m unittest discover -s tests -v
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
VISION = REPO / "starter" / "scripts" / "vision"


def pixel(png, x, y):
    out = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(png), "-vf", f"crop=1:1:{x}:{y},format=rgb24",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return tuple(out[:3])


class Vision(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="vision-test-"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @unittest.skipUnless(shutil.which("swiftc"), "needs swiftc (Xcode's command line tools)")
    def test_every_swift_helper_compiles(self):
        for src in sorted(VISION.glob("*.swift")):
            with self.subTest(helper=src.name):
                r = subprocess.run(["swiftc", "-O", str(src), "-o", str(self.tmp / src.stem)],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr[-2000:])

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_the_mask_check_tints_the_person_red(self):
        video, masks, out = self.tmp / "v.mp4", self.tmp / "mask", self.tmp / "check.png"
        masks.mkdir()
        # a grey frame with a blue "person" on the right, and a mask that covers exactly that person
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=gray:s=1080x1920:r=30:d=2,drawbox=x=540:y=600:w=400:h=900:color=blue:t=fill",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)], check=True)
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=black:s=256x448:d=0.04,drawbox=x=128:y=140:w=95:h=210:color=white:t=fill",
                        "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", str(masks / "1000000")], check=True)
        r = subprocess.run(["bash", str(VISION / "mask_check.sh"), str(video), str(masks), "1.0", str(out)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        r_, g, b = pixel(out, 740, 1050)        # on the person: blue tinted red
        self.assertGreater(r_, 90)
        self.assertGreater(b, 90)
        self.assertEqual(pixel(out, 200, 1050)[0], pixel(out, 200, 1050)[2], "off the person: still plain grey")
        r = subprocess.run(["bash", str(VISION / "mask_check.sh"), str(video), str(masks), "0.5", str(out)],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("No mask", r.stderr)


if __name__ == "__main__":
    unittest.main()
