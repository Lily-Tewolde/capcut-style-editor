# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow"]
# ///
"""The whole edit as one video with its full mix, stacked the way the draft will stack it. One JSON plan, two modes:

    uv run scripts/preview/full_preview.py <plan.json> <out.mp4> [--from S] [--to S] [--mix-only] [--sheet <png>]
                                           [--parts-dir <folder>] [--strict]
    uv run scripts/preview/full_preview.py <plan.json> <out.mp4> --final [--lufs -14 | --lufs off] [--true-peak -1.5]
                                           [--crf 17 | --bitrate 16M] [--preset medium] [--from S] [--to S]
                                           [--parts-dir <folder>] [--strict]

Preview (the gate 2 review): the picture comes from the layers preview_layers.py made (base.mp4, me.mov,
voice.wav), and the sounds play at their planned levels with no limiter, the way CapCut will play them. If the mix
goes over the ceiling the report says where and which sounds; mix_check.py gives the levels that fit.

Final (--final, for when the video isn't finished in CapCut: no CapCut, or CapCut 10 or newer, which capcut-cli can't
write): the finished video at full quality. The picture is built straight from my raw clip (or the processed voice
copy) and the cut plan with exact piece timing, the same frame map preview_layers.py uses, so nothing drifts. My
voice is cut from the same plan and loudness-normalised to --lufs (two-pass EBU R128, true peak under --true-peak),
the sounds are mixed on top, and any sound that would push a peak over the ceiling is lowered (each one is named).
Captions are burned in. H.264 high profile, yuv420p, BT.709, 30 fps (the plan's fps), AAC 48 kHz, faststart. It
never writes over an existing file (--overwrite to allow it).

The plan (paths relative to the plan's folder; every key is optional except what the mode needs):

    {
      "fps": 30, "size": [1080, 1920],
      "layers": "layers",                         preview: the folder preview_layers.py wrote
      "footage": "raw.mov",                       final: my raw clip or the processed voice copy
      "cutplan": "clip.cutplan.md",               final: the cut plan (scripts/cut/cut.py's format)
      "masks": "masks/2",                         final: CapCut-format masks for my cut-out ("-" or absent: none)
      "voice": "voice-processed.wav",             final: my voice with the raw clip's timing (default: the footage)
      "voice_gain_db": 0,
      "shift": [0, 0], "mirror_top": false, "strip": null, "plate": null,      final: centring, as preview_layers.py
      "overlays": [{"file": "overlays/intro.mov", "start": 0.0, "layer": "over"}],
      "stills":   [{"file": "titles/title.png", "start": 0.5, "end": 2.0, "layer": "under"}],
      "pictures": [{"file": "pics/cup.png", "start": 1.0, "end": 3.2, "x": 0.45, "y": 0.5, "scale": 0.35,
                    "rotation": -8, "layer": "under"}],
      "text_style": {"font": "/path/to/My Font.ttf", "size": 15, "color": "#FFFFFF"},
      "text":     [{"text": "THREE", "start": 1.2, "end": 2.0, "x": 0, "y": 0.45, "size": 22, "layer": "under"}],
      "caption_style": {"font": "/path/to/My Font.ttf", "size": 12, "x": 0, "y": -0.45, "color": "#FFFFFF",
                        "stroke_color": "#000000", "stroke_width": 4},
      "captions": [{"text": "three", "start": 1.20, "end": 1.52}],
      "sounds":   [{"file": "sfx/pop.wav", "start": 1.20, "gain_db": -6}],
      "sound_cue_files": [{"cues": "overlays/sounds/intro-cues.json", "folder": "sfx", "ext": ".wav"}],
      "ceiling_db": -1
    }

Times are edit seconds. What each kind is:
  overlays  videos with alpha (ProRes 4444 straight alpha: the original render, not the premultiplied copy made for
            CapCut), full frame, from "start" until the file ends.
  stills    full-frame PNGs with transparency (text or pictures already rendered, caption PNGs), "start" to "end".
  pictures  a picture placed like a CapCut photo: fitted inside the frame, then "scale"d, centred on x, y (CapCut
            positions: -1 to 1, y up), "rotation" in degrees clockwise, optional "opacity".
  text      a line of text drawn with its font file (FreeType). Every text and caption needs one: set "font" in
            "text_style" or "caption_style", or on the item (there is no fallback font; a relative path is from the
            plan's folder). "size" is CapCut's font size x scale; text at size S is about (its width at 100 pt) x
            S/100 x 0.0058 of the frame wide, as in CapCut. Centred on x, y. Also
            "color", "opacity", "stroke_color" and "stroke_width" (px), "shadow_color", "shadow_opacity",
            "shadow_blur" (px), "shadow_offset" ([x, y] px), "rotation", "font_index" (for .ttc files). "\\n" breaks
            lines. "text_style" holds the defaults every text item starts from.
  captions  text items too, starting from "caption_style", always drawn on top of everything. captions_plan.py
            makes them from my word onsets (cut.py onsets --json).
  sounds    a sound file at "start", at "gain_db" or "volume" (CapCut's linear volume), optional "offset" and
            "duration" (seconds into the file, and how much of it). "sound_cue_files" adds the cue files overlay
            agents write ({"sound", "at", "gain_db"} each), the sounds found in "folder".
Stacking, bottom to top: the base (my footage, edge strip and wall still), everything with "layer": "under", my
cut-out, everything with "layer": "over" (the default), then the captions. Within a side, a higher "z" goes on top
(default 0); on a tie overlays < stills < pictures < text, then the order they're listed in.

Before rendering it checks every text and caption against the frame: wider than the frame, or reaching into the
bottom 20% or the right 15% (where TikTok and Instagram put their caption, username and buttons; a rule of thumb, not
official figures). Each one is named with its time; --strict stops on any of them instead of rendering.

Writes <out.mp4>, and its working files (mix.wav, mix-report.txt with the peak, anything over the ceiling, every
sound with its level and the layout warnings, and for --final the cut and normalised voice) into a folder next to
the plan: <plan folder>/parts/<output name>/, or --parts-dir. Never beside the output, so an exports folder only
ever gets the finished video. --from/--to render a stretch, --mix-only only the mix and its report, --sheet a
contact sheet of the result at one frame a second. Needs ffmpeg.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mix_check as mc  # noqa: E402
import preview_layers as pl  # noqa: E402

K = 0.0058      # CapCut: text at font size S, scale 1, is (width at 100 pt) x S/100 x K frame widths wide
KIND_ORDER = {"overlay": 0, "still": 1, "picture": 2, "text": 3}


# ---- drawing text, pictures and stills ------------------------------------------------------------------------

def colour(c, opacity=1.0):
    c = (c or "#FFFFFF").lstrip("#")
    if len(c) not in (6, 8) or not re.fullmatch(r"[0-9a-fA-F]+", c):
        sys.exit(f"colour {c!r}: use #RRGGBB or #RRGGBBAA")
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    a = int(c[6:8], 16) if len(c) == 8 else 255
    return r, g, b, int(round(a * opacity))


_fonts = {}


def font(path, px, index=0, label="a text item"):
    if not path:
        sys.exit(f"{label} has no font. Set the font file in the plan: \"font\" in \"text_style\" (for text) or "
                 f"\"caption_style\" (for captions), or on the item itself.")
    key = (path, round(px * 4), index)
    if key not in _fonts:
        if not os.path.exists(path):
            sys.exit(f"{label}: no font file at {path}")
        _fonts[key] = ImageFont.truetype(path, size=max(1, int(round(px))), index=index)
    return _fonts[key]


def place(tile, x, y, w, h, rotation=0):
    """A tile centred on CapCut position x, y (-1 to 1, y up), turned clockwise. Returns (x0, y0, rgba uint8)."""
    if rotation:
        tile = tile.rotate(-rotation, resample=Image.BICUBIC, expand=True)
    cx, cy = (x + 1) / 2 * w, (1 - y) / 2 * h
    a = np.asarray(tile)
    return int(round(cx - a.shape[1] / 2)), int(round(cy - a.shape[0] / 2)), a


def render_text(t, w, h, label="a text item"):
    if "size" not in t or "text" not in t:
        sys.exit(f"{label} needs \"text\" and \"size\" (in it or in its style): {t}")
    px = t["size"] * K * w                      # the em size in canvas px
    f = font(t.get("font"), px, t.get("font_index", 0), label)
    lines = str(t["text"]).split("\n")
    asc, desc = f.getmetrics()
    lh = asc + desc
    sw = int(round(t.get("stroke_width", 0)))
    blur = float(t.get("shadow_blur", 0))
    off = t.get("shadow_offset", [0, 0])
    shadow = float(t.get("shadow_opacity", 0)) > 0
    pad = sw + 2 + (int(math.ceil(blur * 3 + max(abs(off[0]), abs(off[1])))) if shadow else 0)
    widths = [f.getlength(line) for line in lines]
    tw, th = int(math.ceil(max(widths))) + 2 * pad, lh * len(lines) + 2 * pad
    fill = colour(t.get("color"), t.get("opacity", 1.0))
    stroke = colour(t.get("stroke_color", "#000000"), t.get("opacity", 1.0))

    def draw(target, ink, stroke_ink):
        d = ImageDraw.Draw(target)
        for j, (line, lw) in enumerate(zip(lines, widths)):
            d.text(((tw - lw) / 2, pad + asc + j * lh), line, font=f, fill=ink, anchor="ls",
                   stroke_width=sw, stroke_fill=stroke_ink)

    tile = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    if shadow:
        m = Image.new("L", (tw, th), 0)
        draw(m, 255, 255)
        m = m.filter(ImageFilter.GaussianBlur(blur)) if blur else m
        sc = colour(t.get("shadow_color", "#000000"), float(t["shadow_opacity"]))
        sh = Image.new("RGBA", (tw, th), sc[:3] + (0,))
        sh.putalpha(m.point(lambda v: v * sc[3] // 255))
        tile.alpha_composite(sh, (int(off[0]), int(off[1])))
    layer = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    draw(layer, fill, stroke)
    tile.alpha_composite(layer)
    return place(tile, t.get("x", 0), t.get("y", 0), w, h, t.get("rotation", 0))


_images = {}


def picture_file(path):
    if path not in _images:
        if not os.path.exists(path):
            sys.exit(f"no picture at {path}")
        _images[path] = Image.open(path).convert("RGBA")
    return _images[path]


def render_picture(p, w, h):
    im = picture_file(p["file"])
    s = min(w / im.width, h / im.height) * p.get("scale", 1.0)
    im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
    if p.get("opacity", 1.0) < 1:
        im.putalpha(im.getchannel("A").point(lambda v: int(v * p["opacity"])))
    return place(im, p.get("x", 0), p.get("y", 0), w, h, p.get("rotation", 0))


def render_still(s, w, h):
    im = picture_file(s["file"])
    if im.size != (w, h):
        im = im.resize((w, h), Image.LANCZOS)
    return 0, 0, np.asarray(im)


def trim(sprite):
    """Crop a sprite to where it has any alpha, to keep blending cheap."""
    x0, y0, a = sprite
    rows, cols = np.flatnonzero(a[..., 3].max(1)), np.flatnonzero(a[..., 3].max(0))
    if not len(rows):
        return None
    return x0 + cols[0], y0 + rows[0], np.ascontiguousarray(a[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1])


def blend(frame, sprite):
    """Straight-alpha RGBA sprite over a float RGB frame, in place, clipped to the frame."""
    if sprite is None:
        return
    x0, y0, a = sprite
    h, w = frame.shape[:2]
    xa, ya, xb, yb = max(x0, 0), max(y0, 0), min(x0 + a.shape[1], w), min(y0 + a.shape[0], h)
    if xa >= xb or ya >= yb:
        return
    s = a[ya - y0:yb - y0, xa - x0:xb - x0]
    al = s[..., 3:].astype(np.float32) / 255
    region = frame[ya:yb, xa:xb]
    region *= 1 - al
    region += s[..., :3].astype(np.float32) / 255 * al


def blend_full(frame, rgba):
    a = rgba[..., 3]
    rows = np.flatnonzero(a.max(1))
    if not len(rows):
        return
    cols = np.flatnonzero(a.max(0))
    blend(frame, (int(cols[0]), int(rows[0]), rgba[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]))


# ---- the plan -------------------------------------------------------------------------------------------------

def resolve(base, p):
    return None if p in (None, "", "-") else mc.resolve(p, base)


def layout_warnings(name, start, end, sprite, w, h):
    """Where a drawn text or caption is hard to read on a phone: off the frame, or under the platforms' buttons."""
    if sprite is None:
        return []
    x0, y0, a = sprite
    x1, y1 = x0 + a.shape[1], y0 + a.shape[0]
    where = f"{name} at {start:.2f}-{end:.2f} s"
    out = []
    if x0 < 0 or x1 > w or y0 < 0 or y1 > h:
        out.append(f"{where} runs off the frame ({a.shape[1]} px wide on a {w} px frame, from x {x0} to {x1})")
    if 0.8 * h < y1 <= h:
        out.append(f"{where} reaches into the bottom 20% of the frame (down to {y1 / h:.0%}), under the platforms' "
                   f"caption and username")
    if 0.85 * w < x1 <= w:
        out.append(f"{where} reaches into the right 15% of the frame (out to {x1 / w:.0%}), under the platforms' "
                   f"buttons")
    return out


def build_items(plan, base, fps, w, h):
    """Every visual item with its frames, side, order and a pre-drawn sprite (overlays are read as they play), the
    captions, and the layout warnings for text and captions."""
    fr = lambda t: int(round(t * fps))
    items, warnings = [], []
    for kind, key in (("overlay", "overlays"), ("still", "stills"), ("picture", "pictures"), ("text", "text")):
        for n, it in enumerate(plan.get(key, [])):
            it = dict(plan.get("text_style", {}), **it) if kind == "text" else dict(it)
            side = it.get("layer", "over")
            if side not in ("under", "over"):
                sys.exit(f"{key}[{n}]: layer is \"under\" or \"over\", not {side!r}")
            f0 = fr(it["start"])
            f1 = fr(it["end"]) if "end" in it else None
            if kind != "overlay" and f1 is None:
                sys.exit(f"{key}[{n}] needs an end time")
            if "file" in it:
                it["file"] = resolve(base, it["file"])
                if not os.path.exists(it["file"]):
                    sys.exit(f"{key}[{n}]: no file at {it['file']}")
            sprite = None
            if kind == "still":
                sprite = trim(render_still(it, w, h))
            elif kind == "picture":
                sprite = trim(render_picture(it, w, h))
            elif kind == "text":
                if it.get("font"):
                    it["font"] = resolve(base, it["font"])
                name = f"text[{n}] \"{str(it.get('text', '')).replace(chr(10), ' / ')}\""
                sprite = trim(render_text(it, w, h, name))
                warnings += layout_warnings(name, it["start"], it["end"], sprite, w, h)
            items.append(dict(kind=kind, side=side, z=it.get("z", 0), n=n, f0=f0, f1=f1, item=it, sprite=sprite,
                              proc=None, done=False, label=f"{key}[{n}] " + (os.path.basename(it.get("file", "")) or str(it.get("text", "")).replace("\n", " / "))))
    items.sort(key=lambda i: (i["z"], KIND_ORDER[i["kind"]], i["n"]))
    caps = []
    style = plan.get("caption_style", {})
    for n, c in enumerate(plan.get("captions", [])):
        c = dict(style, **c)
        if c.get("font"):
            c["font"] = resolve(base, c["font"])
        name = f"captions[{n}] \"{c.get('text', '')}\""
        sprite = trim(render_text(c, w, h, name))
        warnings += layout_warnings(name, c["start"], c["end"], sprite, w, h)
        caps.append(dict(f0=fr(c["start"]), f1=fr(c["end"]), sprite=sprite, text=c["text"]))
    return items, caps, warnings


def overlay_frame(o, f, fps, w, h):
    """The overlay's frame at edit frame f, or None when it isn't playing."""
    k = f - o["f0"]
    if k < 0 or o["done"] or (o["f1"] is not None and f >= o["f1"]):
        return None
    if o["proc"] is None:
        ss = max(0.0, (k - 0.5) / fps) if k else 0.0
        o["proc"] = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{ss:.6f}", "-i", o["item"]["file"],
                                      "-vf", f"scale={w}:{h}", "-fps_mode", "passthrough", "-f", "rawvideo",
                                      "-pix_fmt", "rgba", "-"],
                                     stdout=subprocess.PIPE, bufsize=w * h * 8)
    b = o["proc"].stdout.read(w * h * 4)
    if len(b) < w * h * 4:
        o["proc"].stdout.close()
        o["proc"].wait()
        o["done"] = True
        return None
    return np.frombuffer(b, np.uint8).reshape(h, w, 4)


# ---- the voice for the final render ---------------------------------------------------------------------------

def loudnorm(src, out, lufs, tp):
    """Two-pass EBU R128 to lufs, true peak under tp. Returns a line for the report."""
    def run(af):
        r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", src, "-af", af, "-ar", str(mc.SR), "-ac", "2"]
                           + (["-c:a", "pcm_f32le", "-y", out] if "measured_I" in af else ["-f", "null", "-"]),
                           capture_output=True, text=True)
        if r.returncode:
            sys.exit(r.stderr[-500:])
        return json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
    m = run(f"loudnorm=I={lufs}:TP={tp}:LRA=11:print_format=json")
    if m["input_i"] in ("-inf", "inf") or float(m["input_i"]) < -70:
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", src, "-ar", str(mc.SR), "-ac", "2",
                        "-c:a", "pcm_f32le", out], check=True)
        return "my voice is silent here: left as it is"
    lra = min(50, max(11, math.ceil(float(m["input_lra"])) + 1))
    r = run(f"loudnorm=I={lufs}:TP={tp}:LRA={lra}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
            f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:"
            f"linear=true:print_format=json")
    line = (f"my voice: {float(m['input_i']):.1f} LUFS -> {float(r['output_i']):.1f} LUFS (target {lufs}), true peak "
            f"{float(r['output_tp']):.1f} dBTP, {r['normalization_type']} normalisation")
    if abs(float(r["output_i"]) - lufs) > 1:
        line += (f". It misses the target by {abs(float(r['output_i']) - lufs):.1f} LU: my voice's peaks are too high "
                 f"for a straight gain under the true-peak limit. Give it gentle compression first (playbook stage 4)")
    return line


# ---- the command ----------------------------------------------------------------------------------------------

def write_wav(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).round().astype("<i2")
    with wave.open(path, "wb") as wv:
        wv.setnchannels(2)
        wv.setsampwidth(2)
        wv.setframerate(mc.SR)
        wv.writeframes(pcm.tobytes())


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("plan")
    p.add_argument("out")
    p.add_argument("--final", action="store_true")
    p.add_argument("--lufs", default="-14", help="final: my voice's loudness target, or off")
    p.add_argument("--true-peak", type=float, default=-1.5, help="final: the voice's true-peak limit, dBTP")
    p.add_argument("--ceiling", type=float, help="dBFS; default the plan's ceiling_db or -1")
    p.add_argument("--crf", type=float, help="quality (lower is better); default 17 final, 19 preview")
    p.add_argument("--bitrate", help="final: a target bitrate like 16M instead of --crf")
    p.add_argument("--preset", help="x264 preset; default medium final, fast preview")
    p.add_argument("--from", dest="t0", type=float, default=0.0)
    p.add_argument("--to", dest="t1", type=float)
    p.add_argument("--mix-only", action="store_true")
    p.add_argument("--sheet")
    p.add_argument("--overwrite", action="store_true")
    p.add_argument("--parts-dir", help="where the working files go; default <plan folder>/parts/<output name>")
    p.add_argument("--strict", action="store_true", help="stop on any layout warning instead of rendering")
    a = p.parse_args()

    plan = json.load(open(a.plan))
    base_dir = os.path.dirname(os.path.abspath(a.plan))
    if a.final and os.path.exists(a.out) and not a.overwrite:
        sys.exit(f"{a.out} exists: a final render is always a new file (--overwrite to replace it)")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    parts = os.path.abspath(a.parts_dir or os.path.join(base_dir, "parts",
                                                         os.path.splitext(os.path.basename(a.out))[0]))
    if parts == os.path.dirname(os.path.abspath(a.out)):
        sys.exit("--parts-dir is the output's own folder: give the working files a folder of their own")
    os.makedirs(parts, exist_ok=True)
    ceiling = 10 ** ((a.ceiling if a.ceiling is not None else plan.get("ceiling_db", -1.0)) / 20)
    report = []

    # the frame, then text and captions drawn and checked before anything slow
    if a.final:
        for key in ("footage", "cutplan"):
            if key not in plan:
                sys.exit(f"--final needs \"{key}\" in the plan")
        fps = pl.as_fps(plan.get("fps", 30))
        w, h = plan.get("size", [1080, 1920])
    else:
        layers = resolve(base_dir, plan.get("layers", "layers"))
        info = json.load(open(os.path.join(layers, "frames.json")))
        fps, (w, h) = pl.as_fps(info["fps"]), info["size"]
    fps_f = float(fps)
    items, caps = [], []
    if not a.mix_only:
        items, caps, warnings = build_items(plan, base_dir, fps_f, w, h)
        for line in warnings:
            print("layout:", line)
        report += ["layout: " + line for line in warnings] or ["layout: every text and caption fits the frame"]
        if warnings and a.strict:
            open(os.path.join(parts, "mix-report.txt"), "w").write("\n".join(report) + "\n")
            sys.exit(f"--strict: {len(warnings)} layout warning(s), nothing rendered")

    # the picture source and the voice
    if a.final:
        footage, cutplan = resolve(base_dir, plan["footage"]), resolve(base_dir, plan["cutplan"])
        rows = pl.read_plan(cutplan)["rows"]
        warn = pl.hdr_warning(footage)
        if warn:
            print("note:", warn)
            report.append("note: " + warn)
        ed = pl.EditFrames(footage, rows, fps, (w, h), resolve(base_dir, plan.get("masks")),
                           tuple(plan.get("shift", (0, 0))), plan.get("mirror_top", False),
                           resolve(base_dir, plan.get("strip")), resolve(base_dir, plan.get("plate")))
        n_frames, seconds = ed.frames, ed.total
        cut = os.path.join(parts, "voice-cut.wav")
        pl.cut_voice(resolve(base_dir, plan.get("voice")) or footage, rows, cut, codec="pcm_f32le")
        voice_file = cut
        if str(a.lufs).lower() != "off":
            voice_file = os.path.join(parts, "voice-loudnorm.wav")
            line = loudnorm(cut, voice_file, float(a.lufs), a.true_peak)
            print(line)
            report.append(line)
        voice = mc.decode(voice_file) * 10 ** (plan.get("voice_gain_db", 0) / 20)
    else:
        n_frames, seconds = info["frames"], info["seconds"]
        voice = mc.edit_voice(plan, base_dir)

    # the mix
    length = int(round(seconds * mc.SR))
    voice = np.concatenate([voice, np.zeros((max(0, length - len(voice)), 2), np.float32)])[:length]
    sounds = mc.load_sounds(plan, base_dir)
    gains = [s["gain"] for s in sounds]
    if a.final:
        gains, notes = mc.per_sound(voice, sounds, ceiling)
        gains, more = mc.keep_under(voice, sounds, gains, ceiling, length)
        for n in notes + more:
            report.append("lowered: " + n.strip())
    m = mc.mix(voice, sounds, gains, length)
    lines = mc.report(m, sounds, gains, ceiling)
    if not a.final and mc.peak(m) > ceiling:
        lines.append("CapCut would play this over the ceiling (it has no limiter): run mix_check.py for levels that fit")
    report += lines
    report.append("sounds:")
    for s, g in sorted(zip(sounds, gains), key=lambda x: x[0]["at"]):
        report.append(f"  {s['at'] / mc.SR:7.2f}  {s['name']}  {mc.db(g):+.2f} dB (volume {g:.3f})"
                      + (f", planned {mc.db(s['gain']):+.2f} dB" if g < s["gain"] - 1e-9 else ""))
    mix_wav = os.path.join(parts, "mix.wav")
    write_wav(mix_wav, m)
    open(os.path.join(parts, "mix-report.txt"), "w").write("\n".join(report) + "\n")
    print("\n".join(lines))
    if a.mix_only:
        print(f"mix: {mix_wav}; report: {os.path.join(parts, 'mix-report.txt')}")
        return

    # the picture
    under = [i for i in items if i["side"] == "under"]
    over = [i for i in items if i["side"] == "over"]
    cutout = bool(ed.masks) if a.final else os.path.exists(os.path.join(layers, "me.mov"))
    stack = ["base"] + [i["label"] for i in under] + (["my cut-out"] if cutout else []) + \
        [i["label"] for i in over] + [f"captions ({len(caps)})"]
    print("stack, bottom to top: " + ", ".join(stack))
    f0 = int(round(a.t0 * fps_f))
    f1 = n_frames if a.t1 is None else min(n_frames, int(round(a.t1 * fps_f)))
    if a.final:
        frames = ((b, me) for _, _, b, me in ed(f0, f1))
    else:
        def reader(path, ch, pix):
            ss = max(0.0, (f0 - 0.5) / fps_f) if f0 else 0.0
            proc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{ss:.6f}", "-i", path,
                                     "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", pix, "-"], stdout=subprocess.PIPE, bufsize=w * h * 8)
            last = None
            try:
                while True:
                    buf = proc.stdout.read(w * h * ch)
                    if len(buf) < w * h * ch:
                        break
                    last = np.frombuffer(buf, np.uint8).reshape(h, w, ch)
                    yield last
                while last is not None:     # hold the last frame if a layer ends a frame early
                    yield last
            finally:
                proc.kill()
                proc.wait()

        def layer_frames():
            bases = reader(os.path.join(layers, "base.mp4"), 3, "rgb24")
            mes = reader(os.path.join(layers, "me.mov"), 4, "rgba") if os.path.exists(
                os.path.join(layers, "me.mov")) else None
            for _ in range(f0, f1):
                yield next(bases), (next(mes) if mes else None)
        frames = layer_frames()

    rate = f"{fps.numerator}/{fps.denominator}"
    if a.final:
        vcodec = ["-c:v", "libx264", "-profile:v", "high", "-preset", a.preset or "medium"]
        vcodec += (["-b:v", a.bitrate, "-maxrate", a.bitrate, "-bufsize", a.bitrate] if a.bitrate
                   else ["-crf", str(a.crf or 17)])
        acodec = ["-c:a", "aac", "-b:a", "256k", "-ar", str(mc.SR)]
    else:
        vcodec = ["-c:v", "libx264", "-preset", a.preset or "fast", "-crf", str(a.crf or 19)]
        acodec = ["-c:a", "aac", "-b:a", "192k"]
    enc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{w}x{h}", "-r", rate, "-i", "-",
                            "-ss", f"{f0 / fps_f:.6f}", "-t", f"{(f1 - f0) / fps_f:.6f}", "-i", mix_wav,
                            "-map", "0:v", "-map", "1:a",
                            "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", *vcodec,
                            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                            *acodec, "-movflags", "+faststart", a.out], stdin=subprocess.PIPE)
    for f, (b, me) in zip(range(f0, f1), frames):
        frame = b.astype(np.float32) / 255
        for o in under:
            draw_item(frame, o, f, fps_f, w, h)
        if me is not None:
            blend_full(frame, me)
        for o in over:
            draw_item(frame, o, f, fps_f, w, h)
        for c in caps:
            if c["f0"] <= f < c["f1"]:
                blend(frame, c["sprite"])
        enc.stdin.write((frame * 255 + 0.5).astype(np.uint8).tobytes())
        if (f - f0) % 300 == 0:
            print(f"frame {f}/{f1}", flush=True)
    enc.stdin.close()
    enc.wait()
    if hasattr(frames, "close"):
        frames.close()
    for o in items:
        if o["proc"] is not None and not o["done"]:
            o["proc"].kill()
    if a.final and ed.missing_masks:
        print(f"{ed.missing_masks} frames had no mask (my cut-out is empty there)")
    if a.sheet:
        n = max(1, int(math.ceil((f1 - f0) / fps_f)))
        cols = 6
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", a.out, "-vf",
                        f"fps=1,scale=216:-2,tile={cols}x{math.ceil(n / cols)}", "-frames:v", "1", a.sheet],
                       check=True)
    print(f"{a.out}: {f1 - f0} frames ({(f1 - f0) / fps_f:.3f} s); the pieces add up to {seconds:.4f} s; mix report "
          f"{os.path.join(parts, 'mix-report.txt')}")


def draw_item(frame, o, f, fps, w, h):
    if o["kind"] == "overlay":
        rgba = overlay_frame(o, f, fps, w, h)
        if rgba is not None:
            blend_full(frame, rgba)
    elif o["f0"] <= f < o["f1"]:
        blend(frame, o["sprite"])


if __name__ == "__main__":
    main()
