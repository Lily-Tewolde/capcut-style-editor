"""plate_fade.py <plate.png> <out.png> [--edge-fade 40] [--edge-gap 8] [--corner X0,X1,Y0,Y1]

Softens a clean-wall plate (the still of my wall that sits above the footage and under my cut-out) so it never ends in
a hard line next to something that moves. Canvas sizes are for a 1080-wide frame; the plate can be any size.

- Bottom edge: the plate fades out over --edge-fade px, ending --edge-gap px above where it used to stop, along a
  smoothed version of that edge. Whatever sits under it (furniture, a bed, my lap) stays my real footage.
- --corner: the plate is fully gone from a corner where the real wall never changes (check first: the wall's
  brightness across the edit's clips should barely vary there). It fades out from x X0 to X1 and from y Y0 to Y1, so
  everything left of X0 and below Y1 is my footage. Off unless given (e.g. 220,380,1000,1250 for a lower-left corner).

Needs Pillow and NumPy (`uv run --with pillow --with numpy python plate_fade.py ...`).
"""
import argparse

import numpy as np
from PIL import Image

p = argparse.ArgumentParser()
p.add_argument("plate")
p.add_argument("out")
p.add_argument("--edge-fade", type=float, default=40)
p.add_argument("--edge-gap", type=float, default=8)
p.add_argument("--corner")
a = p.parse_args()

P = np.asarray(Image.open(a.plate).convert("RGBA")).copy()
A = P[..., 3].astype(np.float32) / 255
H, W = A.shape
k = W / 1080

# bottom edge, smoothed over about 30 canvas px so the fade follows the real edge and not the jaggies
opaque = A > 0.5
bottom = np.array([np.where(opaque[:, x])[0].max() if opaque[:, x].any() else -1 for x in range(W)], float)
win = max(3, int(30 * k) | 1)
bottom = np.convolve(np.pad(bottom, win // 2, mode="edge"), np.ones(win) / win, mode="valid")
Y = np.arange(H)[:, None]
A = np.minimum(A, np.clip((bottom[None, :] - a.edge_gap * k - Y) / (a.edge_fade * k), 0, 1))


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


if a.corner:
    x0, x1, y0, y1 = [float(v) for v in a.corner.split(",")]
    x = np.arange(W) / k
    y = np.arange(H) / k
    A = A * (1 - smooth((y - y0) / (y1 - y0))[:, None] * (1 - smooth((x - x0) / (x1 - x0)))[None, :])

P[..., 3] = (A * 255 + 0.5).astype(np.uint8)
Image.fromarray(P, "RGBA").save(a.out)
print(f"{a.out}: bottom edge faded over {a.edge_fade:g} px" + (f", corner {a.corner} cleared" if a.corner else ""))
