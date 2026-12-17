"""Tests for the starter kit's preview tools: preview_layers.py, composite.sh, full_preview.py (preview and --final)
and mix_check.py.

Everything is made at test time in a temp folder; no media lives in the repo. The test clip is small (270x480,
30 fps, 6 s) and every frame carries its own frame number as a row of black and white blocks, so the tests can read
back exactly which source frame each output frame shows. Its right audio channel has a click on every 15th source
frame, which checks picture against sound at every join. The masks are CapCut-format files (raw 8-bit grey
256x448, named by microseconds) with a bar that moves with the frame number, so the cut-out's alignment can be
checked frame by frame too.

Run from the repo root: python3 -m unittest discover -s tests -v
Needs ffmpeg and ffprobe; the NumPy/Pillow scripts run through uv, as the docs say. Missing tools skip the tests
with the reason.
"""
import array
import json
import math
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
import zlib
from fractions import Fraction
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PREVIEW = REPO / "starter" / "scripts" / "preview"

W, H, FPS, SECONDS, SR = 270, 480, 30, 6, 48000
BG = (60, 90, 120)
CODE_Y0, CODE_Y1, BLOCK, STEP, LEFT = 8, 26, 18, 21, 6       # 12 blocks: white = 1, black = 0
PIECES = [(0.37, 1.13), (1.41, 2.02), (2.35, 3.11), (3.43, 4.07), (4.29, 5.57)]   # every edge falls mid-frame
TOTAL = sum(b - a for a, b in PIECES)
MASK_W, MASK_H = 256, 448
FIXED_MASK = (90, 170, 200, 300)     # mask cols and rows that are always "me": canvas x ~95-179, y ~214-321
CLICK_EVERY = 15


# ---- helpers ----------------------------------------------------------------------------------------------------

def have(cmd):
    return shutil.which(cmd) is not None


def run(cmd, cwd=None, ok=True, timeout=300):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if ok and r.returncode:
        raise AssertionError(f"{' '.join(map(str, cmd))} failed ({r.returncode}):\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    return r


def uv_script(script, *args, cwd=None, ok=True):
    return run(["uv", "run", "-q", PREVIEW / script, *args], cwd=cwd, ok=ok)


def probe(path, stream):
    out = run(["ffprobe", "-v", "error", "-select_streams", stream, "-count_frames", "-show_entries",
               "stream=nb_read_frames,duration,codec_name,profile,pix_fmt,sample_rate,width,height",
               "-of", "json", path]).stdout
    return json.loads(out)["streams"][0]


def frame_codes(video):
    """The frame number each frame of a video shows, read from its row of blocks."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True, check=True).stdout
    n = len(raw) // (W * H)
    y = (CODE_Y0 + CODE_Y1) // 2
    out = []
    for i in range(n):
        row = raw[i * W * H + y * W:i * W * H + (y + 1) * W]
        out.append(sum(1 << b for b in range(12) if row[LEFT + b * STEP + BLOCK // 2] > 128))
    return out


def rgb_frames(video):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return [raw[i * W * H * 3:(i + 1) * W * H * 3] for i in range(len(raw) // (W * H * 3))]


def pixel(frame, x, y):
    i = (y * W + x) * 3
    return tuple(frame[i:i + 3])


def audio(path):
    """Interleaved stereo float samples of any file's audio, at 48 kHz."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-f", "f32le", "-ac", "2", "-ar", str(SR),
                          "-"], capture_output=True, check=True).stdout
    a = array.array("f")
    a.frombytes(raw)
    return a


def peak_db(samples):
    return 20 * math.log10(max(max(abs(x) for x in samples), 1e-9))


def expected_map():
    """Edit frame -> source frame, worked out here independently of the tools: each piece starts at the exact sum of
    the pieces before it, and an edit frame shows the source frame on screen at that moment."""
    out, e = [], Fraction(0)
    for a, b in PIECES:
        a, d = Fraction(str(a)), Fraction(str(b)) - Fraction(str(a))
        i0, i1 = math.ceil(e * FPS), math.ceil((e + d) * FPS)
        k0 = math.floor(a * FPS + i0 - e * FPS)
        out += range(k0, k0 + i1 - i0)
        e += d
    return out


def write_png(path, w, h, rects):
    """A see-through PNG with opaque rectangles: rects are (x0, y0, x1, y1, (r, g, b, a))."""
    rows = []
    for y in range(h):
        row = bytearray(4 * w)
        for x0, y0, x1, y1, col in rects:
            if y0 <= y < y1:
                row[x0 * 4:x1 * 4] = bytes(col) * (x1 - x0)
        rows.append(b"\x00" + bytes(row))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))


def write_wav(path, left, right=None):
    right = left if right is None else right
    pcm = array.array("h", (int(max(-1, min(1, v)) * 32767) for pair in zip(left, right) for v in pair))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def write_overlay(path, seconds, rect, colour):
    """A ProRes 4444 overlay with straight alpha: one opaque rectangle on a see-through frame."""
    x0, y0, x1, y1 = rect
    clear, solid = bytes(4 * W), bytearray(4 * W)
    solid[x0 * 4:x1 * 4] = bytes(colour + (255,)) * (x1 - x0)
    frame = clear * y0 + bytes(solid) * (y1 - y0) + clear * (H - y1)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt",
                          "yuva444p10le", str(path)], stdin=subprocess.PIPE)
    p.stdin.write(frame * int(seconds * FPS))
    p.stdin.close()
    assert p.wait() == 0


def make_clip(folder):
    """raw.mov (numbered frames, tone bursts left, clicks right), masks/2/mask/<us>, test.cutplan.md."""
    bg_row = bytes(BG) * W
    video = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "4", "-g", "30", "-pix_fmt",
                              "yuv420p", str(folder / "video.mp4")], stdin=subprocess.PIPE)
    for k in range(SECONDS * FPS):
        code = bytearray(bg_row)
        for b in range(12):
            x = LEFT + b * STEP
            code[x * 3:(x + BLOCK) * 3] = (b"\xff\xff\xff" if (k >> b) & 1 else b"\x00\x00\x00") * BLOCK
        video.stdin.write(bg_row * CODE_Y0 + bytes(code) * (CODE_Y1 - CODE_Y0) + bg_row * (H - CODE_Y1))
    video.stdin.close()
    assert video.wait() == 0
    n = SECONDS * SR
    left = [0.3 * math.sin(2 * math.pi * 220 * i / SR) if (i // (SR // 4)) % 3 else 0.0 for i in range(n)]
    right = [0.0] * n
    for k in range(0, SECONDS * FPS, CLICK_EVERY):
        for j in range(4):
            right[k * SR // FPS + j] = 0.5
    write_wav(folder / "sound.wav", left, right)
    run(["ffmpeg", "-v", "error", "-y", "-i", folder / "video.mp4", "-i", folder / "sound.wav", "-map", "0:v",
         "-map", "1:a", "-c:v", "copy", "-c:a", "pcm_s16le", folder / "raw.mov"])

    masks = folder / "masks" / "2" / "mask"
    masks.mkdir(parents=True)
    c0, c1, r0, r1 = FIXED_MASK
    for k in range(SECONDS * FPS):
        bar = 20 + (k * 7) % 200
        top = bytearray(MASK_W)
        top[bar:bar + 24] = b"\xff" * 24
        fixed = bytearray(MASK_W)
        fixed[c0:c1] = b"\xff" * (c1 - c0)
        empty = bytes(MASK_W)
        data = bytes(top) * 100 + empty * (r0 - 100) + bytes(fixed) * (r1 - r0) + empty * (MASK_H - r1)
        (masks / str(round(k * 1_000_000 / FPS))).write_bytes(data)

    rows = ["| # | Edit | Source | Section | What I say |", "|---|---|---|---|---|"]
    e = 0.0
    for i, (a, b) in enumerate(PIECES, 1):
        rows.append(f"| {i} | {e:.2f}-{e + b - a:.2f} | {a:.2f}-{b:.2f} | test | piece {i} |")
        e += b - a
    (folder / "test.cutplan.md").write_text("# Test cut plan\n\n" + "\n".join(rows) + "\n")


def make_plan(folder):
    """Overlays under and over me, a full-frame still, a picture, text, a caption and two sounds (one too loud)."""
    write_overlay(folder / "under.mov", 2.0, (40, 230, 230, 290), (220, 30, 30))     # red, behind me
    write_overlay(folder / "over.mov", 2.0, (200, 100, 260, 140), (30, 30, 220))     # blue, over me
    write_png(folder / "still.png", W, H, [(120, 245, 150, 275, (30, 200, 60, 255))])  # green, over me
    write_png(folder / "pic.png", 40, 40, [(5, 5, 35, 35, (250, 210, 30, 255))])
    t = [i / SR for i in range(int(0.2 * SR))]
    write_wav(folder / "pop.wav", [0.25 * math.sin(2 * math.pi * 880 * x) * math.exp(-x * 12) for x in t])
    t = [i / SR for i in range(int(0.5 * SR))]
    write_wav(folder / "boom.wav", [0.7 * math.sin(2 * math.pi * 110 * x) * math.exp(-x * 3) for x in t])
    plan = {
        "layers": "layers", "footage": "raw.mov", "cutplan": "test.cutplan.md", "masks": "masks/2",
        "fps": FPS, "size": [W, H], "voice_gain_db": -6,
        "overlays": [{"file": "under.mov", "start": 0.5, "layer": "under"},
                     {"file": "over.mov", "start": 0.5, "layer": "over"}],
        "stills": [{"file": "still.png", "start": 0.5, "end": 2.5, "layer": "over"}],
        "pictures": [{"file": "pic.png", "start": 2.0, "end": 3.0, "x": 0.5, "y": -0.3, "scale": 0.2,
                      "rotation": 10, "layer": "over"}],
        "text_style": {"size": 10, "color": "#FFFFFF", "stroke_color": "#000000", "stroke_width": 1},
        "text": [{"text": "UNDER", "start": 0.2, "end": 3.0, "x": 0, "y": 0.0, "layer": "under"}],
        "caption_style": {"size": 14, "x": 0, "y": -0.7, "color": "#FFFFFF"},
        "captions": [{"text": "word", "start": 1.0, "end": 2.0}],
        "sounds": [{"file": "pop.wav", "start": 0.8, "gain_db": 0}, {"file": "boom.wav", "start": 2.0, "gain_db": 4}],
        "ceiling_db": -1,
    }
    (folder / "plan.json").write_text(json.dumps(plan, indent=1))


# ---- the tests --------------------------------------------------------------------------------------------------

@unittest.skipUnless(have("ffmpeg") and have("ffprobe"), "needs ffmpeg and ffprobe")
@unittest.skipUnless(have("uv"), "the preview scripts need NumPy and Pillow, run through uv (https://docs.astral.sh/uv/)")
class PreviewTools(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="preview-test-")
        cls.dir = Path(cls.tmp.name)
        make_clip(cls.dir)
        make_plan(cls.dir)
        cls.layers = cls.dir / "layers"
        uv_script("preview_layers.py", cls.dir / "raw.mov", cls.dir / "test.cutplan.md", cls.dir / "masks" / "2",
                  cls.layers, "--size", f"{W}x{H}", cwd=cls.dir)
        cls.frames = json.loads((cls.layers / "frames.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check_frames(self, video, start=0, stop=None):
        want = self.frames["source_frame"][start:stop]
        got = frame_codes(video)
        self.assertEqual(len(got), len(want), f"{video.name}: frame count")
        bad = [(i + start, g, w) for i, (g, w) in enumerate(zip(got, want)) if g != w]
        self.assertEqual(bad, [], f"{video.name}: frames showing the wrong source frame (edit frame, shows, should)")

    # preview_layers.py

    def test_layers_frame_map_is_exact(self):
        """frames.json matches an independent calculation, and base.mp4 shows exactly those source frames."""
        self.assertEqual(self.frames["source_frame"], expected_map())
        self.assertEqual(self.frames["frames"], math.ceil(TOTAL * FPS - 1e-9))
        self.check_frames(self.layers / "base.mp4")

    def test_layers_voice_is_the_sum_of_the_pieces(self):
        with wave.open(str(self.layers / "voice.wav")) as w:
            self.assertEqual(w.getnframes(), round(TOTAL * SR))
        self.assertAlmostEqual(float(probe(self.layers / "base.mp4", "a:0")["duration"]), TOTAL, delta=0.03)

    def test_layers_voice_stays_in_sync_at_every_join(self):
        """Each click (on every 15th source frame) lands while that frame, or the one before it, is on screen:
        under a frame of offset, and the same after the last join as before the first."""
        a = audio(self.layers / "voice.wav")
        right = a[1::2]
        clicks = [i for i in range(1, len(right)) if right[i] > 0.3 >= right[i - 1]]
        want_clicks = [k for k in range(0, SECONDS * FPS, CLICK_EVERY) for s0, s1 in PIECES if s0 <= k / FPS < s1]
        self.assertEqual(len(clicks), len(want_clicks), "every click in the kept pieces is in the voice")
        codes = frame_codes(self.layers / "base.mp4")
        for i, k in zip(clicks, want_clicks):
            shown = codes[math.floor(i / SR * FPS)]
            self.assertIn(k - shown, (0, 1), f"click of source frame {k} at edit {i / SR:.3f} s shows frame {shown}")

    def test_layers_cutout_lines_up_with_its_mask(self):
        """In me.mov, the moving bar of each frame's mask sits where that source frame's mask puts it."""
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.layers / "me.mov"), "-vf", "alphaextract",
                              "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
        n = len(raw) // (W * H)
        self.assertEqual(n, self.frames["frames"])
        y = 50
        for i in range(n):
            row = raw[i * W * H + y * W:i * W * H + (y + 1) * W]
            total = sum(row)
            self.assertGreater(total, 0, f"frame {i}: no cut-out")
            centre = sum(x * v for x, v in enumerate(row)) / total
            k = self.frames["source_frame"][i]
            want = (20 + (k * 7) % 200 + 12) * W / MASK_W - 0.5
            self.assertLess(abs(centre - want), 2.5, f"frame {i} (source {k}): cut-out at x {centre:.1f}, mask at {want:.1f}")

    # composite.sh

    @unittest.skipUnless(have("bash"), "needs bash")
    def test_composite_stacks_under_me_over(self):
        out = self.dir / "comp.mp4"
        run(["bash", PREVIEW / "composite.sh", self.layers, "0.6", "1.0", self.dir / "under.mov",
             self.dir / "over.mov", out])
        v = probe(out, "v:0")
        self.assertEqual(int(v["nb_read_frames"]), 30)
        self.assertAlmostEqual(float(probe(out, "a:0")["duration"]), 1.0, delta=0.03)
        f = rgb_frames(out)[10]
        r, g, b = pixel(f, 60, 260)
        self.assertTrue(r > 150 and g < 90, f"the under overlay shows beside me: {r, g, b}")
        r, g, b = pixel(f, 130, 260)
        self.assertTrue(abs(r - BG[0]) < 30 and abs(b - BG[2]) < 30, f"my cut-out sits over the under overlay: {r, g, b}")
        r, g, b = pixel(f, 230, 120)
        self.assertTrue(b > 150 and r < 90, f"the over overlay is on top: {r, g, b}")

    # full_preview.py, preview mode

    def test_full_preview_matches_the_cut_and_flags_clipping(self):
        out = self.dir / "preview.mp4"
        uv_script("full_preview.py", self.dir / "plan.json", out, "--sheet", self.dir / "sheet.png", cwd=self.dir)
        self.check_frames(out)
        self.assertAlmostEqual(float(probe(out, "a:0")["duration"]), TOTAL, delta=0.03)
        report = (self.dir / "preview-parts" / "mix-report.txt").read_text()
        self.assertIn("over the ceiling", report)
        self.assertRegex(report, r"over at 2\.0\d-2\.\d\d s .*boom\.wav", "the clipping stretch names the sound")
        self.assertTrue((self.dir / "sheet.png").stat().st_size > 0)
        frames = rgb_frames(out)
        f = frames[45]                      # edit 1.5 s: overlays, still and caption all on
        r, g, b = pixel(f, 60, 260)
        self.assertTrue(r > 150 and g < 90, f"under overlay: {r, g, b}")
        r, g, b = pixel(f, 100, 260)
        self.assertTrue(abs(r - BG[0]) < 30 and abs(b - BG[2]) < 30, f"me over the under overlay: {r, g, b}")
        r, g, b = pixel(f, 135, 260)
        self.assertTrue(g > 150 and r < 90, f"the still over me: {r, g, b}")

        def caption_pixels(frame):
            return sum(1 for y in range(395, 425) for x in range(90, 180) if min(pixel(frame, x, y)) > 200)
        self.assertGreater(caption_pixels(frames[45]), 10, "the caption shows in its time")
        self.assertEqual(caption_pixels(frames[75]), 0, "and not after it")

    # full_preview.py --final

    def test_final_render(self):
        out = self.dir / "final.mp4"
        r = uv_script("full_preview.py", self.dir / "plan.json", out, "--final", "--lufs", "-16", cwd=self.dir)
        self.check_frames(out)
        v, a = probe(out, "v:0"), probe(out, "a:0")
        self.assertEqual((v["codec_name"], v["profile"], v["pix_fmt"]), ("h264", "High", "yuv420p"))
        self.assertEqual((a["codec_name"], a["sample_rate"]), ("aac", str(SR)))
        self.assertAlmostEqual(float(a["duration"]), TOTAL, delta=0.03)
        report = (self.dir / "final-parts" / "mix-report.txt").read_text()
        self.assertIn("my voice:", report)
        self.assertRegex(report, r"lowered: +2\.00 +boom\.wav", "the loud sound is lowered and named")
        self.assertIn("samples over the ceiling: 0", report)
        mix = audio(self.dir / "final-parts" / "mix.wav")
        self.assertLessEqual(peak_db(mix), -1.0 + 0.01)
        self.assertLessEqual(peak_db(audio(out)), -0.5, "the encoded audio stays clear of full scale")
        again = uv_script("full_preview.py", self.dir / "plan.json", out, "--final", cwd=self.dir, ok=False)
        self.assertNotEqual(again.returncode, 0, "a final render never writes over a file")
        self.assertIn("exists", again.stderr + again.stdout)
        self.assertIn("frames", r.stdout)

    def test_final_stretch_matches_the_same_frames(self):
        out = self.dir / "final-stretch.mp4"
        uv_script("full_preview.py", self.dir / "plan.json", out, "--final", "--lufs", "off", "--from", "1",
                  "--to", "2.5", cwd=self.dir)
        self.check_frames(out, 30, 75)

    # mix_check.py

    def test_mix_check_lowers_the_loud_sound(self):
        new = self.dir / "plan-fixed.json"
        r = uv_script("mix_check.py", self.dir / "plan.json", "--write", new, cwd=self.dir)
        self.assertIn("boom.wav", r.stdout)
        sounds = {s["file"]: s for s in json.loads(new.read_text())["sounds"]}
        self.assertEqual(sounds["pop.wav"]["gain_db"], 0, "a sound that fits keeps its level")
        self.assertEqual(sounds["boom.wav"]["gain_db_planned"], 4)
        self.assertLess(sounds["boom.wav"]["gain_db"], 4)
        again = uv_script("mix_check.py", new, cwd=self.dir)
        self.assertIn("all fine at their planned levels", again.stdout)
        self.assertIn("at or over 0 dBFS (clipping): 0", again.stdout)

    # preview_layers.py on HDR footage

    def test_hdr_footage_gets_a_warning(self):
        clip = self.dir / "hlg.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=64x64:r=30:d=0.2", "-vf",
             "setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc", "-c:v", "libx264", clip])
        code = (f"import sys; sys.path.insert(0, {str(PREVIEW)!r}); import preview_layers as p; "
                f"print(p.hdr_warning({str(clip)!r})); print(p.hdr_warning({str(self.dir / 'raw.mov')!r}))")
        out = run(["uv", "run", "-q", "--with", "numpy", "--with", "pillow", "python", "-c", code],
                  cwd=self.dir).stdout.splitlines()
        self.assertIn("HDR (HLG)", out[0])
        self.assertEqual(out[1], "None")


if __name__ == "__main__":
    unittest.main()
