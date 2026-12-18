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
import re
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
FONTS = ["/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc",
         "/Library/Fonts/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
         "/usr/share/fonts/dejavu/DejaVuSans.ttf"]


# ---- helpers ----------------------------------------------------------------------------------------------------

def have(cmd):
    return shutil.which(cmd) is not None


def find_font():
    """A font file for the text in the test plan: $TEST_FONT, or one that ships with macOS or most Linux systems."""
    for f in [os.environ.get("TEST_FONT")] + FONTS:
        if f and os.path.isfile(f):
            return f
    return None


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
        "text_style": {"font": find_font(), "size": 10, "color": "#FFFFFF", "stroke_color": "#000000",
                       "stroke_width": 1},
        "text": [{"text": "UNDER", "start": 0.2, "end": 3.0, "x": 0, "y": 0.0, "layer": "under"}],
        "caption_style": {"font": find_font(), "size": 14, "x": 0, "y": -0.5, "color": "#FFFFFF"},
        "captions": [{"text": "word", "start": 1.0, "end": 2.0}],
        "sounds": [{"file": "pop.wav", "start": 0.8, "gain_db": 0}, {"file": "boom.wav", "start": 2.0, "gain_db": 4}],
        "ceiling_db": -1,
    }
    (folder / "plan.json").write_text(json.dumps(plan, indent=1))


# ---- the tests --------------------------------------------------------------------------------------------------

@unittest.skipUnless(have("ffmpeg") and have("ffprobe"), "needs ffmpeg and ffprobe")
@unittest.skipUnless(have("uv"), "the preview scripts need NumPy and Pillow, run through uv (https://docs.astral.sh/uv/)")
@unittest.skipUnless(find_font(), "needs a TrueType font file for the text: set TEST_FONT")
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
        report = (self.dir / "parts" / "preview" / "mix-report.txt").read_text()
        self.assertIn("over the ceiling", report)
        self.assertRegex(report, r"over at 2\.0\d-2\.\d\d s .*boom\.wav", "the clipping stretch names the sound")
        self.assertIn("layout: every text and caption fits the frame", report)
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
            return sum(1 for y in range(345, 375) for x in range(90, 180) if min(pixel(frame, x, y)) > 200)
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
        report = (self.dir / "parts" / "final" / "mix-report.txt").read_text()
        self.assertIn("my voice:", report)
        self.assertRegex(report, r"lowered: +2\.00 +boom\.wav", "the loud sound is lowered and named")
        self.assertIn("samples over the ceiling: 0", report)
        mix = audio(self.dir / "parts" / "final" / "mix.wav")
        self.assertLessEqual(peak_db(mix), -1.0 + 0.01)
        self.assertLessEqual(peak_db(audio(out)), -0.5, "the encoded audio stays clear of full scale")
        again = uv_script("full_preview.py", self.dir / "plan.json", out, "--final", cwd=self.dir, ok=False)
        self.assertNotEqual(again.returncode, 0, "a final render never writes over a file")
        self.assertIn("exists", again.stderr + again.stdout)
        self.assertIn("frames", r.stdout)
        self.assertIn("my cut-out", r.stdout, "the plan has masks, so the stack has my cut-out")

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


    # full_preview.py: layout warnings, fonts, working files, the stack

    def variant(self, name, change):
        """A copy of the test plan with one change, beside it so its relative paths still work."""
        plan = json.loads((self.dir / "plan.json").read_text())
        change(plan)
        p = self.dir / f"plan-{name}.json"
        p.write_text(json.dumps(plan))
        return p

    def test_layout_warnings_name_the_item_and_its_time(self):
        def change(p):
            p["text"] = [{"text": "LOW", "start": 0.2, "end": 1.0, "x": 0, "y": -0.85},
                         {"text": "RIGHT", "start": 0.3, "end": 1.1, "x": 0.75, "y": 0.3},
                         {"text": "MUCH TOO WIDE FOR THIS FRAME", "start": 0.4, "end": 1.2, "x": 0, "y": 0.2,
                          "size": 30},
                         {"text": "FITS", "start": 0.5, "end": 1.3, "x": 0, "y": 0.4}]
            p["captions"] = [{"text": "low caption", "start": 1.0, "end": 1.5, "y": -0.9}]
        plan = self.variant("layout", change)
        out = self.dir / "layout.mp4"
        r = uv_script("full_preview.py", plan, out, "--from", "0", "--to", "0.3", cwd=self.dir)
        lines = [line for line in r.stdout.splitlines() if line.startswith("layout:")]
        text = "\n".join(lines)
        self.assertIn('text[0] "LOW" at 0.20-1.00 s reaches into the bottom 20%', text)
        self.assertIn('text[1] "RIGHT" at 0.30-1.10 s reaches into the right 15%', text)
        self.assertIn('text[2] "MUCH TOO WIDE FOR THIS FRAME" at 0.40-1.20 s runs off the frame', text)
        self.assertIn('captions[0] "low caption" at 1.00-1.50 s reaches into the bottom 20%', text)
        self.assertNotIn("FITS", text, "text that fits gets no warning")
        self.assertTrue(out.exists(), "without --strict it still renders")
        report = (self.dir / "parts" / "layout" / "mix-report.txt").read_text()
        self.assertIn('layout: text[0] "LOW"', report)

        strict = self.dir / "layout-strict.mp4"
        r = uv_script("full_preview.py", plan, strict, "--strict", "--from", "0", "--to", "0.3", cwd=self.dir, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("nothing rendered", r.stderr)
        self.assertFalse(strict.exists())

    def test_text_and_captions_need_a_font(self):
        for style, name in (("text_style", 'text[0] "UNDER"'), ("caption_style", 'captions[0] "word"')):
            plan = self.variant(f"nofont-{style}", lambda p: p[style].pop("font"))
            out = self.dir / f"nofont-{style}.mp4"
            r = uv_script("full_preview.py", plan, out, "--from", "0", "--to", "0.2", cwd=self.dir, ok=False)
            self.assertNotEqual(r.returncode, 0, f"no font in {style} must stop the render")
            self.assertIn(f"{name} has no font", r.stderr)
            self.assertIn('"text_style"', r.stderr)
            self.assertIn('"caption_style"', r.stderr)
            self.assertFalse(out.exists())

    def test_working_files_go_beside_the_plan_not_the_output(self):
        exports = self.dir / "exports"
        exports.mkdir()
        uv_script("full_preview.py", self.dir / "plan.json", exports / "video.mp4", "--final", "--lufs", "off",
                  "--from", "0", "--to", "0.3", cwd=self.dir)
        self.assertEqual(sorted(os.listdir(exports)), ["video.mp4"], "the exports folder only gets the video")
        self.assertTrue((self.dir / "parts" / "video" / "mix-report.txt").exists())
        self.assertTrue((self.dir / "parts" / "video" / "voice-cut.wav").exists())
        uv_script("full_preview.py", self.dir / "plan.json", exports / "other.mp4", "--final", "--lufs", "off",
                  "--from", "0", "--to", "0.3", "--parts-dir", self.dir / "elsewhere", cwd=self.dir)
        self.assertTrue((self.dir / "elsewhere" / "mix-report.txt").exists())
        r = uv_script("full_preview.py", self.dir / "plan.json", exports / "third.mp4", "--final", "--parts-dir",
                      exports, cwd=self.dir, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("output's own folder", r.stderr)
        self.assertEqual(sorted(os.listdir(exports)), ["other.mp4", "video.mp4"])

    def test_a_new_output_folder_is_made(self):
        out = self.dir / "not-made-yet" / "deeper" / "video.mp4"
        uv_script("full_preview.py", self.dir / "plan.json", out, "--final", "--lufs", "off",
                  "--from", "0", "--to", "0.3", cwd=self.dir)
        self.assertTrue(out.exists(), "the render makes its output folder instead of failing after the slow work")

    def test_stack_names_my_cutout_only_when_there_is_one(self):
        r = uv_script("full_preview.py", self.dir / "plan.json", self.dir / "stack.mp4", "--from", "0", "--to", "0.1",
                      cwd=self.dir)
        self.assertIn("my cut-out", r.stdout)
        bare = self.dir / "layers-without-cutout"
        bare.mkdir()
        for f in ("base.mp4", "voice.wav", "frames.json"):
            shutil.copy(self.layers / f, bare / f)
        plan = self.variant("no-cutout", lambda p: p.update(layers=bare.name))
        r = uv_script("full_preview.py", plan, self.dir / "stack-bare.mp4", "--from", "0", "--to", "0.1", cwd=self.dir)
        self.assertIn("stack, bottom to top: base,", r.stdout)
        self.assertNotIn("my cut-out", r.stdout)
        plan = self.variant("no-masks", lambda p: p.pop("masks"))
        r = uv_script("full_preview.py", plan, self.dir / "stack-final.mp4", "--final", "--lufs", "off", "--from", "0",
                      "--to", "0.1", cwd=self.dir)
        self.assertNotIn("my cut-out", r.stdout)


# ---- captions_plan.py ---------------------------------------------------------------------------------------------

WORDS = [("Hello,", 0.10, 0.30), ("this", 0.45, 0.20), ("is", 0.70, 0.15), ("a", 0.90, 0.10), ("test.", 1.05, 0.35),
         ("After", 2.00, 0.30), ("the", 2.35, 0.15), ("pause", 2.55, 0.40),
         ("supercalifragilisticexpialidocious", 3.20, 0.80)]
VOICE_SECONDS = 4.5


@unittest.skipUnless(have("ffmpeg"), "needs ffmpeg")
@unittest.skipUnless(have("uv"), "captions_plan.py needs Pillow, run through uv (https://docs.astral.sh/uv/)")
@unittest.skipUnless(find_font(), "needs a TrueType font file to measure captions: set TEST_FONT")
class CaptionsPlan(unittest.TestCase):
    """Words with known starts and ends, as cut.py onsets --json writes them, and a voice with real pauses: a short
    gap inside each phrase, a 0.6 s pause after "test." and a 0.25 s one after "pause"."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="captions-test-")
        cls.dir = Path(cls.tmp.name)
        n = int(VOICE_SECONDS * SR)
        v = [0.0] * n
        fade = int(0.005 * SR)
        for _, t, d in WORDS:
            a, b = int(t * SR), int((t + d) * SR)
            for i in range(a, b):
                edge = min(i - a, b - 1 - i, fade) / fade
                v[i] = 0.3 * edge * math.sin(2 * math.pi * 200 * i / SR)
        write_wav(cls.dir / "voice.wav", v)
        onsets = [{"word": w, "piece": 1, "source": t, "whisper_edit": round(t + 0.05, 3), "edit": t,
                   "how": "after a pause"} for w, t, _ in WORDS]
        (cls.dir / "onsets.json").write_text(json.dumps(onsets))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def captions(self, *extra, words=3, width=0.9, min_frames=10):
        out = self.dir / f"captions-{words}-{width}-{min_frames}.json"
        r = uv_script("captions_plan.py", self.dir / "onsets.json", self.dir / "voice.wav", "--out", out,
                      "--words-per-caption", words, "--max-width", width, "--pause-break", 0.4, "--lead-frames", 2,
                      "--min-frames", min_frames, "--hold-frames", 6, "--case", "lower", "--punct", "strip",
                      "--font", find_font(), "--size", 12, "--color", "#FFFFFF", "--x", 0, "--y", -0.4,
                      "--fps", FPS, "--frame-width", 1080, *extra, cwd=self.dir)
        return json.loads(out.read_text()), r.stdout

    def assertTime(self, got, want, what):
        self.assertLessEqual(abs(got - want), 1 / FPS + 0.001, f"{what}: {got:.3f} s, expected {want:.3f} s")

    def test_groups_breaks_and_timing(self):
        plan, out = self.captions()
        caps = plan["captions"]
        self.assertEqual([c["text"] for c in caps], ["hello this is", "a test", "after the pause",
                                                     "supercalifragilisticexpialidocious"])
        self.assertTime(caps[0]["start"], 0.10 - 2 / FPS, "the lead: two frames before the first word")
        self.assertTime(caps[0]["end"], caps[1]["start"], "no pause after it: it runs to the next caption")
        self.assertTime(caps[1]["start"], 0.90 - 2 / FPS, "next caption's lead")
        self.assertTime(caps[1]["end"], 1.40 + 6 / FPS, "a pause after it: its last word's end plus the hold")
        self.assertTime(caps[2]["start"], 2.00 - 2 / FPS, "after the pause")
        self.assertTime(caps[2]["end"], caps[3]["start"], "the hold stops where the next caption comes in")
        self.assertTime(caps[3]["end"], 4.00 + 6 / FPS, "the last caption holds after its word")
        for c in caps:
            self.assertAlmostEqual(c["start"] * FPS, round(c["start"] * FPS), places=1, msg="starts on a frame")
        self.assertIn("a pause over 0.4 s 1x", out)
        self.assertIn('wider than --max-width: ', out)
        self.assertIn("supercalifragilisticexpialidocious", out.split("wider than --max-width:")[1])
        style = plan["caption_style"]
        self.assertEqual((style["size"], style["color"], style["x"], style["y"]), (12, "#FFFFFF", 0, -0.4))
        self.assertTrue(os.path.isabs(style["font"]))

    def test_a_narrow_width_splits_groups(self):
        wide, _ = self.captions()
        narrow, out = self.captions(width=0.3)
        self.assertGreater(len(narrow["captions"]), len(wide["captions"]))
        self.assertGreater(int(re.search(r"the width (\d+)x", out).group(1)), 0)
        self.assertTrue(all(len(c["text"].split()) <= 3 for c in narrow["captions"]))

    def test_min_frames_stretches_a_caption_but_never_over_the_next(self):
        plan, out = self.captions(min_frames=30)
        caps = plan["captions"]
        self.assertTime(caps[1]["end"], caps[1]["start"] + 1.0, "stretched to 30 frames")
        self.assertTime(caps[0]["end"], caps[1]["start"], "can't stretch past the next caption")
        self.assertIn('shorter than --min-frames:', out)
        self.assertIn('"hello this is"', out)

    def test_into_a_plan_keeps_the_rest_of_it(self):
        plan = self.dir / "plan.json"
        plan.write_text(json.dumps({"fps": FPS, "size": [W, H], "layers": "layers", "sounds": [],
                                    "captions": [{"text": "old", "start": 0, "end": 1}]}))
        r = uv_script("captions_plan.py", self.dir / "onsets.json", self.dir / "voice.wav", "--into", plan,
                      "--words-per-caption", 2, "--max-width", 0.8, "--pause-break", 0.4, "--lead-frames", 0,
                      "--min-frames", 1, "--hold-frames", 0, "--case", "keep", "--punct", "keep", "--font",
                      find_font(), "--size", 12, "--color", "#FFFFFF", "--x", 0, "--y", -0.4, cwd=self.dir)
        d = json.loads(plan.read_text())
        self.assertEqual((d["layers"], d["sounds"], d["size"]), ("layers", [], [W, H]))
        self.assertEqual(d["captions"][0]["text"], "Hello, this", "case and punctuation kept")
        self.assertTime(d["captions"][0]["start"], 0.10, "no lead")
        self.assertIn("replacing its 1 captions", r.stdout)

    def test_every_value_is_required(self):
        r = run(["uv", "run", "-q", PREVIEW / "captions_plan.py", self.dir / "onsets.json", self.dir / "voice.wav",
                 "--out", self.dir / "x.json", "--font", find_font()], cwd=self.dir, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("required", r.stderr)


if __name__ == "__main__":
    unittest.main()
