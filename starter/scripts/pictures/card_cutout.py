"""card_cutout.py <picture> <out.png> --radius <px> --inset <px> [--crop X,Y,W,H] [--threshold N] [--min-pixels N]

Cuts flat cards (rounded rectangles: bank cards, app tiles, UI cards, boarding passes) out of a picture on a plain
background, with a clean geometric mask instead of a segmentation guess, so their edges come out straight and their
corners round, with no light fringe. Use it when the general cut-out (cutout.py, beside this script) leaves a card's edges wobbly
or haloed.

How: the background colour is the top-left pixel. Cards are found as bands of rows with many pixels unlike the
background, then their columns. Each card's four edges are placed to a fraction of a pixel (where the edge's profile
crosses halfway to the card's own level, averaged over many scanlines), pulled in by --inset pixels so the fringe goes,
given corners of --radius pixels, and antialiased (4 x 4 supersampling). Several cards stacked down the picture each
get their own mask.

--radius      the cards' corner radius in pixels, as measured on the picture
--inset       how far to pull every edge in, in pixels (about 1 drops a light fringe; 0 keeps the measured edge)
--crop        keep only this part of the picture (x, y, width, height in pixels), so a new cut-out can replace an
              earlier one of the same crop with no change in size or position (default: the whole picture)
--threshold   how different from the background a pixel must be to count as card (default 14, of 255)
--min-pixels  how many such pixels a row needs to count as part of a card (default 40)

Needs FFmpeg (ffmpeg and ffprobe) to read and write the pictures; otherwise standard library only. Plain Python works
pixel by pixel, so a large picture takes a while. Prints where it found each card, so I can check them.
"""
import argparse
import statistics as st
import subprocess
import sys

p = argparse.ArgumentParser(description="Cut flat rounded cards out of a plain background.")
p.add_argument("src")
p.add_argument("out")
p.add_argument("--radius", type=float, required=True, help="corner radius in pixels")
p.add_argument("--inset", type=float, required=True, help="pull every edge in by this many pixels")
p.add_argument("--crop", help="X,Y,W,H to keep (default: the whole picture)")
p.add_argument("--threshold", type=int, default=14, help="difference from the background that counts (default 14)")
p.add_argument("--min-pixels", type=int, default=40, help="pixels a row needs to be part of a card (default 40)")
a = p.parse_args()

try:
    size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=width,height", "-of", "csv=p=0", a.src],
                          capture_output=True, text=True, check=True).stdout.strip().split(",")
    W, H = int(size[0]), int(size[1])
    o = subprocess.run(["ffmpeg", "-v", "error", "-i", a.src, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True, check=True).stdout
except FileNotFoundError:
    sys.exit("error: FFmpeg isn't installed")
except (subprocess.CalledProcessError, ValueError, IndexError):
    sys.exit(f"error: FFmpeg can't read {a.src}")
CX, CY, CW, CH = (int(v) for v in a.crop.split(",")) if a.crop else (0, 0, W, H)
if CX < 0 or CY < 0 or CX + CW > W or CY + CH > H:
    sys.exit(f"error: the crop {a.crop} doesn't fit in the {W} x {H} picture")
R, INSET = a.radius, a.inset
BG = o[0:3]


def dist(x, y):
    i = (y * W + x) * 3
    return max(abs(c - b) for c, b in zip(o[i:i + 3], BG))


# 1) find the cards: bands of rows with many non-background pixels, then their columns
rows = [sum(dist(x, y) > a.threshold for x in range(0, W, 2)) for y in range(H)]
bands, inside_band, band_start = [], False, 0
for y, c in enumerate(rows):
    if c > a.min_pixels and not inside_band:
        band_start, inside_band = y, True
    if c <= a.min_pixels and inside_band:
        bands.append((band_start, y - 1))
        inside_band = False
if inside_band:
    bands.append((band_start, H - 1))
cards = []
for y0, y1 in bands:
    cols = [sum(dist(x, y) > a.threshold for y in range(y0, y1 + 1, 2)) for x in range(W)]
    xs = [x for x, c in enumerate(cols) if c > (y1 - y0) // 6]
    if xs and y1 - y0 > 45 and xs[-1] - xs[0] > 45:
        cards.append([xs[0], xs[-1], y0, y1])
if not cards:
    sys.exit("error: found no cards; is the background plain, and does the top-left pixel show it?")


def crossing(profile, start):
    """Sub-pixel spot where a profile (outside -> inside) first crosses half of the inside level."""
    half = st.median(profile[-3:]) / 2
    for i in range(1, len(profile)):
        if profile[i - 1] < half <= profile[i]:
            return start + i - 1 + (half - profile[i - 1]) / (profile[i] - profile[i - 1])
    return start + len(profile) / 2


rects = []
for x0, x1, y0, y1 in cards:
    ys, xs = range(y0 + 20, y1 - 20, 3), range(x0 + 20, x1 - 20, 3)
    x_lo, x_hi = max(x0 - 4, 0), min(x1 + 4, W - 1)
    y_lo, y_hi = max(y0 - 4, 0), min(y1 + 4, H - 1)
    # crossing() works in pixel centres; the mask below works in pixel edges (pixel i spans i to i + 1), hence 0.5
    left = 0.5 + st.median(crossing([dist(x, y) for x in range(x_lo, x0 + 5)], x_lo) for y in ys)
    right = x_hi + 0.5 - st.median(crossing([dist(x, y) for x in range(x_hi, x1 - 5, -1)], 0) for y in ys)
    top = 0.5 + st.median(crossing([dist(x, y) for y in range(y_lo, y0 + 5)], y_lo) for x in xs)
    bottom = y_hi + 0.5 - st.median(crossing([dist(x, y) for y in range(y_hi, y1 - 5, -1)], 0) for x in xs)
    rects.append((left + INSET, top + INSET, right - INSET, bottom - INSET))
    print(f"card {len(rects)}: x {left:.2f}-{right:.2f}, y {top:.2f}-{bottom:.2f} "
          f"(mask pulled in {INSET} px, corners {R} px)")


def inside(px, py, r):
    x0, y0, x1, y1 = r
    rad = max(0.0, R - INSET)
    if not (x0 <= px <= x1 and y0 <= py <= y1):
        return False
    cx = min(max(px, x0 + rad), x1 - rad)
    cy = min(max(py, y0 + rad), y1 - rad)
    return (px - cx) ** 2 + (py - cy) ** 2 <= rad * rad


buf = bytearray()
SS = [(i + 0.5) / 4 for i in range(4)]
for y in range(CY, CY + CH):
    for x in range(CX, CX + CW):
        i = (y * W + x) * 3
        near = [rc for rc in rects if rc[0] - 1 <= x <= rc[2] + 1 and rc[1] - 1 <= y <= rc[3] + 1]
        alpha = 0
        if near:
            alpha = round(sum(any(inside(x + sx, y + sy, rc) for rc in near) for sx in SS for sy in SS) * 255 / 16)
        buf += bytes((o[i], o[i + 1], o[i + 2], alpha))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{CW}x{CH}", "-i", "-",
                a.out], input=bytes(buf), check=True)
print("wrote", a.out)
