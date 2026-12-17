"""edge_strip.py <footage> <out.mp4> --shift <px> [--width <px>] [--true-from <px>]

The edge track that fills the gap on the left when I'm centred by shifting my footage right (no zoom). Canvas sizes
are for a 1080-wide frame.

- From canvas x = --true-from to --width the strip is my footage unstretched, exactly where the footage layer puts it,
  so nothing near my arm sits in a different place on the two layers.
- Left of that, the far-left edge of the footage is squeezed in along a smooth curve that meets the unstretched part
  without a kink (built from 4 pieces cut from the full-resolution frame).
- Every frame keeps the footage's own timestamp, so CapCut shows the same frame on the strip as on the footage.

--shift is how far the footage moves right (canvas px), measured from my face for each video. --width defaults to
--true-from plus the shift, plus one px of overlap. Place it in CapCut flush left with the same vertical shift as the
footage. Needs ffmpeg. Takes a few minutes: it decodes the whole clip.
"""
import argparse
import json
import math
import subprocess

p = argparse.ArgumentParser()
p.add_argument("footage")
p.add_argument("out")
p.add_argument("--shift", type=float, required=True)
p.add_argument("--width", type=int)
p.add_argument("--true-from", type=int, default=200)
a = p.parse_args()
if a.width is None:
    a.width = int(math.ceil(a.true_from + a.shift)) + 1
a.width += a.width % 2  # H.264 in yuv420p needs an even width

info = json.loads(subprocess.run(
    ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
     "stream=width,height,time_base:stream_side_data=rotation", "-of", "json", a.footage],
    capture_output=True, text=True, check=True).stdout)["streams"][0]
w, h = info["width"], info["height"]
rot = next((abs(int(s.get("rotation", 0))) for s in info.get("side_data_list", []) if "rotation" in s), 0)
if rot in (90, 270):
    w, h = h, w
k = w / 1080  # source pixels per canvas pixel
tb = info["time_base"].replace("/", ":")

# u(x): which footage column (canvas scale) shows at strip column x. u = x - shift from true_from on;
# left of it a quadratic with u(0) = 0 and the same slope where they meet.
X1, s = a.true_from, a.shift
assert X1 >= 2 * s, "--true-from must be at least twice --shift for the curve to stay smooth"
q = s / X1 ** 2
u = lambda x: (X1 - s) - (X1 - x) + q * (X1 - x) ** 2
cuts = [0, X1 / 4, X1 / 2, 3 * X1 / 4, X1]
pieces = [(round(u(x0) * k), round(u(x1) * k), round(x1 - x0)) for x0, x1 in zip(cuts, cuts[1:])]
pieces.append((round((X1 - s) * k), round((a.width - s) * k), a.width - X1))
assert sum(p[2] for p in pieces) == a.width, pieces

n = len(pieces)
chain = [f"[0:v]format=yuv444p,split={n}" + "".join(f"[i{i}]" for i in range(n))]
for i, (c0, c1, ow) in enumerate(pieces):
    chain.append(f"[i{i}]crop={c1 - c0}:{h}:{c0}:0:exact=1,scale={ow}:1920:flags=lanczos[o{i}]")
chain.append("".join(f"[o{i}]" for i in range(n)) + f"hstack=inputs={n},format=yuv420p[v]")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.footage, "-filter_complex", ";".join(chain), "-map", "[v]",
                "-fps_mode", "passthrough", "-enc_time_base", tb, "-video_track_timescale", tb.split(":")[1],
                "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-color_primaries", "bt709",
                "-color_trc", "bt709", "-colorspace", "bt709", "-movflags", "+faststart", a.out], check=True)


def pts(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time",
                        "-of", "csv=p=0", f], capture_output=True, text=True, check=True).stdout
    return sorted(float(x) for x in r.split())


pa, pb = pts(a.footage), pts(a.out)
assert len(pa) == len(pb) and max(abs(x - y) for x, y in zip(pa, pb)) < 1e-4, "frame times differ from the footage"
print(f"{a.out}: {len(pb)} frames, same frame times as the footage; pieces (source px -> strip px): {pieces}")
