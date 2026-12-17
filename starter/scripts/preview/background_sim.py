"""background_sim.py <draft dir> <timeline.json> <mask folder> <t0> <t1> <out dir> --shift X,Y [--plate F] [--strip F]

Rebuilds a centred draft's background frame by frame, the way the layers stack: footage (shifted right and down)
< edge strip (flush left) < wall plate < cut-out (footage through CapCut's per-frame masks). Writes one PNG per frame
of edit time t0 to t1, plus frames.json (edit frame -> footage frame). Use it to see where the background changes
from frame to frame (flicker, seams, ghosts) and to compare a fix before writing it: --plate and --strip try other
files in place of the draft's. Clip names are the ones my build gives: tracks "footage", "edge" and "wall".

Needs Pillow and NumPy (`uv run --with pillow --with numpy python background_sim.py ...`) and ffmpeg.
"""
import argparse
import json
import os
import subprocess

import numpy as np
from PIL import Image

p = argparse.ArgumentParser()
p.add_argument("draft")
p.add_argument("timeline")
p.add_argument("masks")
p.add_argument("t0", type=float)
p.add_argument("t1", type=float)
p.add_argument("out")
p.add_argument("--plate")
p.add_argument("--strip")
p.add_argument("--shift", required=True, help="the footage shift in canvas px, right,down")
a = p.parse_args()
SX, SY = [int(v) for v in a.shift.split(",")]
PH = "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##"

d = json.load(open(a.timeline))
mats = {m["id"]: m for m in d["materials"]["videos"]}
track = lambda name: [t for t in d["tracks"] if t.get("name") == name][0]["segments"]
media = lambda name: mats[track(name)[0]["material_id"]]["path"].replace(PH, a.draft)
foot, VOICE = track("footage"), media("footage")
STRIP, PLATE = a.strip or media("edge"), a.plate or media("wall")
SW = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width",
                         "-of", "csv=p=0", STRIP], capture_output=True, text=True, check=True).stdout)
os.makedirs(a.out, exist_ok=True)

plate = np.asarray(Image.open(PLATE).convert("RGBA").resize((1080, 1920), Image.LANCZOS)).astype(np.float32) / 255
pa = plate[..., 3:4]


def frames(path, k0, n, w, h, vf):
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{k0/30:.5f}", "-i", path, "-frames:v", str(n), "-vf", vf,
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.uint8).reshape(-1, h, w, 3)


def mask(k):  # CapCut keys masks by media time in µs; 256x448 gray
    f = f"{a.masks}/{round(k * 1e6 / 30)}"
    if not os.path.exists(f):
        return np.zeros((1920, 1080, 1), np.float32)
    m = Image.frombytes("L", (256, 448), open(f, "rb").read()).resize((1080, 1920), Image.BILINEAR)
    return (np.asarray(m).astype(np.float32) / 255)[..., None]


def shift(img):
    c = np.zeros_like(img)
    c[SY:, SX:] = img[:1920 - SY, :1080 - SX]
    return c


n0, n1, log = round(a.t0 * 30), round(a.t1 * 30), []
for s in foot:
    t, dur, src = s["target_timerange"]["start"], s["target_timerange"]["duration"], s["source_timerange"]["start"]
    f0, f1 = max(n0, round(t * 30 / 1e6)), min(n1, round((t + dur) * 30 / 1e6))
    if f0 >= f1:
        continue
    k0 = round(src * 30 / 1e6) + (f0 - round(t * 30 / 1e6))
    F = frames(VOICE, k0, f1 - f0, 1080, 1920, "scale=1080:1920")
    S = frames(STRIP, k0, f1 - f0, SW, 1920, "null")
    for i in range(f1 - f0):
        fr = F[i].astype(np.float32) / 255
        c = shift(fr)
        c[SY:, :SW] = S[i][:1920 - SY].astype(np.float32) / 255
        c = c * (1 - pa) + plate[..., :3] * pa
        m = shift(mask(k0 + i))
        c = c * (1 - m) + shift(fr) * m
        Image.fromarray((c * 255 + 0.5).clip(0, 255).astype(np.uint8)).save(f"{a.out}/{f0 + i:05d}.png")
        log.append((f0 + i, k0 + i))
json.dump(log, open(f"{a.out}/frames.json", "w"))
print(a.out, "frames", len(log))
