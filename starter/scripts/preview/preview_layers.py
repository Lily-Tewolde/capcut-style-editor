# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow"]
# ///
"""My locked cut as preview layers for the whole edit, frame-exact against my voice.

    uv run scripts/preview/preview_layers.py <footage> <cutplan.md> <masks or -> <out folder>
        [--voice <file>] [--fps 30] [--size 1080x1920]
        [--shift X,Y] [--mirror-top] [--strip <edge strip video>] [--plate <wall still.png>]

<footage> is my raw clip or the processed voice copy (same video stream). <cutplan.md> is the cut plan in
scripts/cut/cut.py's format (its Source column). <masks> is a CapCut-format mask folder (what
scripts/vision/matte.swift writes: mask/<microseconds> files, raw 8-bit grey 256x448), either that folder or the
mask/ folder inside it; pass - if I have no cut-out. Writes into <out folder>:

  base.mp4     the background as the draft stacks it: my footage (shifted, with the edge strip and the wall still if
               given), with my voice.
  me.mov       my cut-out alone: my footage through the masks, ProRes 4444 with straight alpha. Overlays go under me
               (base < overlay < me) or over me (me < overlay). For previews only: never put it in a draft.
  voice.wav    my voice for the edit: the pieces cut from --voice (or the footage), back to back with hard cuts, as
               CapCut plays them. 48 kHz stereo.
  frames.json  edit frame -> source frame, and each piece's first edit frame, frame count and first source frame.

How every edit frame finds its source frame (the reason this exists): each piece starts in the edit at the exact sum
of the pieces before it, kept in whole microseconds like CapCut keeps it. Edit frame i (time i/fps) shows the source
frame on screen at that moment: the piece's source start plus (i/fps minus the piece's edit start), rounded down to
a frame. Counting frames per piece instead loses a fraction of a frame at every join, and over a few dozen joins the
picture drifts a few frames against the voice.

Optional, for a centred draft only (most videos need none of these):
  --shift X,Y     the footage moved X px right and Y px down on the canvas (negative for left or up), as in the draft.
  --mirror-top    fill the gap a downward shift leaves at the top by mirroring the rows under it.
  --strip F       the edge track (scripts/centring/edge_strip.py), flush left at the same vertical shift, read at the
                  footage's own frame times.
  --plate F       a full-frame PNG with transparency (a clean wall still), drawn over the footage and under me, as it
                  sits in the draft.

Assumes the footage and the project share one frame rate (--fps, 30 by default); mask files are keyed
round(frame x 1000000 / fps). A clip that isn't 9:16 is fitted inside the frame, as CapCut places it. Needs ffmpeg.
Other scripts import this one (full_preview.py builds its final render from the same frames).
"""
import argparse
import json
import math
import os
import subprocess
import sys
from fractions import Fraction

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cut"))
from cut import audio_graph, read_plan  # noqa: E402

MASK_W, MASK_H = 256, 448
SR = 48000


# ---- probing --------------------------------------------------------------------------------------------------

def probe_video(path):
    """Display width and height (rotation applied), and the colour transfer."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,color_transfer:stream_side_data=rotation", "-of", "json", path],
                         capture_output=True, text=True, check=True).stdout
    s = json.loads(out)["streams"][0]
    w, h = s["width"], s["height"]
    rot = next((abs(int(d.get("rotation", 0))) for d in s.get("side_data_list", []) if "rotation" in d), 0)
    if rot in (90, 270):
        w, h = h, w
    return w, h, s.get("color_transfer", "")


def hdr_warning(path):
    _, _, trc = probe_video(path)
    if trc in ("arib-std-b67", "smpte2084"):
        return (f"{os.path.basename(path)} is HDR ({'HLG' if trc == 'arib-std-b67' else 'PQ'}). CapCut tone-maps "
                f"it; this ffmpeg reads it as SDR, so colours here look flat. For a final render, use an SDR copy "
                f"(or record with HDR video off).")
    return None


def fit(src_w, src_h, w, h):
    """Where a clip lands on the canvas when fitted inside it, as CapCut places a new clip: (fw, fh, x0, y0)."""
    s = min(w / src_w, h / src_h)
    fw, fh = int(round(src_w * s)), int(round(src_h * s))
    return fw, fh, (w - fw) // 2, (h - fh) // 2


# ---- the frame map --------------------------------------------------------------------------------------------

def as_fps(fps):
    return Fraction(str(fps)).limit_denominator(1001)


def layout(rows, fps):
    """Each piece's place in the edit, in whole microseconds as CapCut keeps it, and its frames.

    Returns (pieces, total seconds). A piece: n, s0, s1, edit_start, duration, first_frame (edit frame), frames,
    source_frame (the source frame at its first edit frame)."""
    fps = as_fps(fps)
    pieces, e = [], 0
    for r in rows:
        s0, s1 = round(r["s0"] * 1_000_000), round(r["s1"] * 1_000_000)
        d = s1 - s0
        i0 = math.ceil(Fraction(e) * fps / 1_000_000)
        i1 = math.ceil(Fraction(e + d) * fps / 1_000_000)
        k0 = math.floor(Fraction(s0) * fps / 1_000_000 + i0 - Fraction(e) * fps / 1_000_000)
        pieces.append(dict(n=r["n"], s0=r["s0"], s1=r["s1"], edit_start=e / 1e6, duration=d / 1e6, first_frame=i0,
                           frames=i1 - i0, source_frame=k0))
        e += d
    return pieces, e / 1e6


def mask_key(k, fps):
    """CapCut's file name for source frame k's mask: its media time in microseconds."""
    return math.floor(Fraction(k) * 1_000_000 / as_fps(fps) + Fraction(1, 2))


def mask_dir(path):
    if path in (None, "", "-"):
        return None
    if os.path.isdir(os.path.join(path, "mask")):
        path = os.path.join(path, "mask")
    if not os.path.isdir(path):
        sys.exit(f"no mask folder at {path}")
    return path


# ---- reading frames -------------------------------------------------------------------------------------------

class FrameReader:
    """n frames from source frame k0 on, one numpy array at a time. Seeks half a frame early so a frame whose time
    stamp is a hair off still counts as k0. Holds the last frame if the file ends early (counted in .short)."""

    def __init__(self, path, k0, n, fps, vf, w, h, pix="rgb24"):
        self.ch = {"rgb24": 3, "rgba": 4}[pix]
        self.n, self.w, self.h, self.short = n, w, h, 0
        ss = max(0.0, (k0 - 0.5) / float(as_fps(fps)))
        # passthrough: one output frame per decoded frame (the default would repeat the first one to fill the
        # fraction of a frame the seek leaves before it)
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{ss:.6f}", "-i", path, "-frames:v", str(n), "-vf", vf,
               "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", pix, "-"]
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=w * h * self.ch * 2)

    def __iter__(self):
        last, size = None, self.w * self.h * self.ch
        for _ in range(self.n):
            b = self.p.stdout.read(size)
            if len(b) == size:
                last = np.frombuffer(b, np.uint8).reshape(self.h, self.w, self.ch)
            else:
                self.short += 1
                if last is None:
                    last = np.zeros((self.h, self.w, self.ch), np.uint8)
            yield last
        self.p.stdout.close()
        self.p.wait()


def shift_img(img, dx, dy):
    if not dx and not dy:
        return img
    out = np.zeros_like(img)
    h, w = img.shape[:2]
    hh, ww = h - abs(dy), w - abs(dx)
    if hh <= 0 or ww <= 0:
        return out
    ys, yd = (0, dy) if dy >= 0 else (-dy, 0)
    xs, xd = (0, dx) if dx >= 0 else (-dx, 0)
    out[yd:yd + hh, xd:xd + ww] = img[ys:ys + hh, xs:xs + ww]
    return out


class EditFrames:
    """The edit, frame by frame: for each edit frame, (edit frame, source frame, base RGB, my cut-out RGBA or None),
    all uint8 at the canvas size. Frames run from `start` (inclusive) to `stop` (exclusive), edit frame numbers."""

    def __init__(self, footage, rows, fps=30, size=(1080, 1920), masks=None, shift=(0, 0), mirror_top=False,
                 strip=None, plate=None):
        self.footage, self.fps, (self.w, self.h) = footage, fps, size
        self.pieces, self.total = layout(rows, fps)
        self.frames = self.pieces[-1]["first_frame"] + self.pieces[-1]["frames"]
        self.masks = mask_dir(masks)
        self.dx, self.dy = shift
        self.mirror_top = mirror_top
        sw, sh, _ = probe_video(footage)
        self.fw, self.fh, self.fx, self.fy = fit(sw, sh, self.w, self.h)
        self.vf = (f"scale={self.fw}:{self.fh}:flags=lanczos,pad={self.w}:{self.h}:{self.fx}:{self.fy}"
                   if (self.fw, self.fh) != (self.w, self.h) else f"scale={self.w}:{self.h}:flags=lanczos")
        self.strip = strip
        if strip:
            stw, sth, _ = probe_video(strip)
            self.strip_w = int(round(stw * self.h / sth))
        self.plate = None
        if plate:
            p = np.asarray(Image.open(plate).convert("RGBA").resize((self.w, self.h), Image.LANCZOS))
            self.plate = (p[..., :3].astype(np.float32), p[..., 3:].astype(np.float32) / 255)
        self.missing_masks = 0
        self.short_frames = 0

    def mask(self, k):
        # the nearest mask within a frame: a piece's first or last frame can sit just outside the range the masks
        # were made for
        for kk in (k, k + 1, k - 1):
            p = os.path.join(self.masks, str(mask_key(kk, self.fps)))
            if os.path.exists(p):
                break
        else:
            self.missing_masks += 1
            return np.zeros((self.h, self.w, 1), np.uint8)
        m = np.fromfile(p, np.uint8)
        if m.size != MASK_W * MASK_H:
            sys.exit(f"{p}: a mask is {MASK_W}x{MASK_H} grey bytes, this one has {m.size}")
        m = Image.fromarray(m.reshape(MASK_H, MASK_W)).resize((self.fw, self.fh), Image.BILINEAR)
        out = np.zeros((self.h, self.w), np.uint8)
        out[self.fy:self.fy + self.fh, self.fx:self.fx + self.fw] = np.asarray(m)
        return out[..., None]

    def __call__(self, start=0, stop=None):
        stop = self.frames if stop is None else min(stop, self.frames)
        for pc in self.pieces:
            a = max(pc["first_frame"], start)
            b = min(pc["first_frame"] + pc["frames"], stop)
            if a >= b:
                continue
            k0 = pc["source_frame"] + (a - pc["first_frame"])
            feet = FrameReader(self.footage, k0, b - a, self.fps, self.vf, self.w, self.h)
            strip_reader = (FrameReader(self.strip, k0, b - a, self.fps, f"scale={self.strip_w}:{self.h}",
                                        self.strip_w, self.h) if self.strip else None)
            strips = iter(strip_reader) if strip_reader else None
            for j, f in enumerate(feet):
                k = k0 + j
                moved = shift_img(f, self.dx, self.dy)
                base = moved
                if self.strip or (self.mirror_top and self.dy > 0) or self.plate is not None:
                    base = moved.copy()
                    if strips is not None:
                        s = next(strips)
                        y0 = max(self.dy, 0)
                        base[y0:, :self.strip_w] = s[:self.h - y0]
                    if self.mirror_top and self.dy > 0:     # after the strip, so the corner mirrors it too
                        base[:self.dy] = base[self.dy:2 * self.dy][::-1]
                    if self.plate is not None:
                        rgb, al = self.plate
                        base = (base.astype(np.float32) * (1 - al) + rgb * al + 0.5).astype(np.uint8)
                me = None
                if self.masks:
                    me = np.concatenate([moved, shift_img(self.mask(k), self.dx, self.dy)], 2)
                yield a + j, k, base, me
            self.short_frames += feet.short + (strip_reader.short if strip_reader else 0)


# ---- the voice ------------------------------------------------------------------------------------------------

def cut_voice(src, rows, out, codec="pcm_s16le"):
    """The pieces cut from src (same timing as the raw clip), back to back with hard cuts, 48 kHz stereo."""
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", src, "-filter_complex", audio_graph(rows),
                    "-map", "[out]", "-ar", str(SR), "-ac", "2", "-c:a", codec, out], check=True)


def duration(path, stream="a:0"):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", stream, "-show_entries",
                          "stream=duration,nb_frames", "-of", "json", path], capture_output=True, text=True,
                         check=True).stdout
    s = json.loads(out)["streams"][0]
    return float(s.get("duration", 0)), int(s.get("nb_frames", 0) or 0)


# ---- the command ----------------------------------------------------------------------------------------------

def pair(s, kind=int, sep=","):
    a, b = s.lower().replace("x", sep).split(sep)
    return kind(a), kind(b)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("footage")
    p.add_argument("plan")
    p.add_argument("masks")
    p.add_argument("out")
    p.add_argument("--voice", help="where my voice comes from (same timing as the raw clip); default the footage")
    p.add_argument("--fps", default="30")
    p.add_argument("--size", default="1080x1920")
    p.add_argument("--shift", default="0,0")
    p.add_argument("--mirror-top", action="store_true")
    p.add_argument("--strip")
    p.add_argument("--plate")
    a = p.parse_args()
    w, h = pair(a.size)
    fps = as_fps(a.fps)
    os.makedirs(a.out, exist_ok=True)
    rows = read_plan(a.plan)["rows"]
    warn = hdr_warning(a.footage)
    if warn:
        print("note:", warn)

    ed = EditFrames(a.footage, rows, fps, (w, h), a.masks, pair(a.shift), a.mirror_top, a.strip, a.plate)
    rate = f"{fps.numerator}/{fps.denominator}"
    silent = os.path.join(a.out, "base-silent.mp4")
    base = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{w}x{h}", "-r", rate, "-i", "-",
                             "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                             "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-colorspace", "bt709",
                             "-color_primaries", "bt709", "-color_trc", "bt709", silent], stdin=subprocess.PIPE)
    me = None
    if ed.masks:
        me = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba",
                               "-s", f"{w}x{h}", "-r", rate, "-i", "-", "-c:v", "prores_ks", "-profile:v", "4",
                               "-pix_fmt", "yuva444p10le", os.path.join(a.out, "me.mov")], stdin=subprocess.PIPE)
    index = []
    for i, k, b, m in ed():
        assert i == len(index), (i, len(index))
        base.stdin.write(b.tobytes())
        if me:
            me.stdin.write(m.tobytes())
        index.append(k)
        if i % 300 == 0:
            print(f"frame {i}/{ed.frames}", flush=True)
    base.stdin.close()
    base.wait()
    if me:
        me.stdin.close()
        me.wait()

    voice = os.path.join(a.out, "voice.wav")
    cut_voice(a.voice or a.footage, rows, voice)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", silent, "-i", voice, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                    os.path.join(a.out, "base.mp4")], check=True)
    os.remove(silent)
    json.dump(dict(fps=float(fps), size=[w, h], frames=len(index), seconds=ed.total,
                   pieces=ed.pieces, source_frame=index), open(os.path.join(a.out, "frames.json"), "w"), indent=0)
    vd, _ = duration(voice)
    print(f"{len(index)} frames ({len(index) / float(fps):.3f} s of picture); voice {vd:.4f} s; the pieces add up to "
          f"{ed.total:.4f} s")
    if ed.masks:
        print(f"{ed.missing_masks} frames without a mask" + (" (my cut-out is empty there)" if ed.missing_masks else ""))
    if ed.short_frames:
        print(f"{ed.short_frames} frames past the end of a file (the last frame was held)")


if __name__ == "__main__":
    main()
