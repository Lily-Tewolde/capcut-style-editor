# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow", "scipy"]
# ///
"""Cut the pictures for a video out of their backgrounds, check every cut-out, and draw one contact sheet.

    uv run scripts/pictures/cutout.py cut <source>... --out <folder> [--mode MODE | --mode NAME=MODE[+FLAG] ...]
                                      [--wall <frame.png or video>] [--wall-at 20] [--sheet <sheet.png>]
    uv run scripts/pictures/cutout.py check <cut-out.png>... [--wall ...] [--sheet <sheet.png>]

`cut` writes `<folder>/<name>.png` for every source (a trimmed see-through PNG of just the object), checks each one,
and writes `<folder>/cutout-report.json` (the measurements, the mode and why, and the check). `check` runs the same
check on PNGs made some other way.

How each picture gets cut. The mode is picked from simple measurements (a light ring then a shadow around the art;
how square the edges are, how few colours and how many pixel corners; whether the edge of the picture is one plain
colour; whether it is already see-through). `--mode NAME=MODE` overrides one file, `--mode MODE` all of them.
  sticker  A die-cut sticker photographed on white: a light ring around the art, then the photo's shadow. The art is
           kept, the border is rebuilt even along the art's outline at the measured width (stopping short of the
           shadow), its inward corners are rounded, and the shadow and paper texture are dropped.
  flat     A logo, tile or UI piece on a plain background: the background is keyed out from the edges in (anything it
           encloses stays solid), the edge is anti-aliased with the background colour taken out (no light halo), loose
           dust is dropped, and a plain frame inside the frame is keyed out too. A picture on a dark or coloured edge
           is a full-frame app tile and gets rounded corners (`+tile` forces that).
  pixel    Pixel art: rebuilt from its own pixel grid when it has a clean one (one colour per cell, every edge a whole
           pixel), otherwise colours snapped to its palette with hard edges. If it has thin dark detail standing
           straight on the wall (dark text on grey disappears), it goes on a white card with stepped pixel corners and
           an outline (`+card` / `+nocard` force it either way).
  photo    An object in a photo: Apple Vision cuts it out (scripts/vision/cutout.swift, compiled on first use).
  alpha    The source is already see-through: its own transparency is kept, minus any faint separate layer (a
           watermark, a baked-in shadow).
A cut-out under about 400 px is enlarged after cutting: pixel art by whole pixels, everything else with its edge
redrawn crisp.

The check prints PASS or FAIL for every cut-out with the reason: see-through holes inside the object, a light halo or
the photo's grey shadow along the edge, loose light specks, a faint see-through layer, and parts that would disappear
on a mid-grey wall (an edge too close to grey, or thin dark pieces standing on the wall). The contact sheet shows every
cut-out at its on-screen size (about 260 px wide) over a real wall frame, mid grey #8c8c8c and near white #e6e6e6,
failures first, so only those need a look.

Nothing is downloaded or uploaded. Paths are always arguments.
"""
import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from scipy import ndimage as ndi

HERE = Path(__file__).resolve().parent
VISION_SRC = HERE.parent / "vision" / "cutout.swift"
MODES = ("sticker", "flat", "pixel", "photo", "alpha")
FLAGS = ("card", "nocard", "tile")
SMALL = 400          # a source whose long side is under this gets enlarged
TARGET = 900         # ... to at least this
DISPLAY_W = 260      # a typical on-screen width for a picture, in a 1080-wide frame (change it to yours)
GREY, NEAR_WHITE = (0x8C,) * 3, (0xE6,) * 3


# ------------------------------------------------------------------------------------------------ small helpers
def lum(rgb):
    return rgb[..., :3].mean(-1)


def sat(rgb):
    return rgb[..., :3].max(-1) - rgb[..., :3].min(-1)


def to_lab(rgb):
    """CIE Lab of sRGB colours (L* 0 black .. 100 white), D65."""
    c = np.asarray(rgb, np.float64)[..., :3] / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = lin @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]])
    xyz = xyz / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def ring_pixels(a, k=3):
    return np.concatenate([a[:k].reshape(-1, a.shape[-1]), a[-k:].reshape(-1, a.shape[-1]),
                           a[:, :k].reshape(-1, a.shape[-1]), a[:, -k:].reshape(-1, a.shape[-1])])


def touching_border(mask, structure=None):
    """The parts of `mask` connected to the picture's edge (a flood fill from the edges)."""
    lab, n = ndi.label(mask, structure=structure)
    if n == 0:
        return np.zeros_like(mask)
    edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    return np.isin(lab, edge[edge > 0])


def touching(mask, seed):
    """The parts of `mask` that touch `seed`."""
    lab, n = ndi.label(mask)
    if n == 0:
        return np.zeros_like(mask)
    ids = np.unique(lab[seed & mask])
    return np.isin(lab, ids[ids > 0])


def keep_big(mask, frac):
    lab, n = ndi.label(mask)
    if n == 0:
        return mask
    sizes = ndi.sum(mask, lab, range(1, n + 1))
    return np.isin(lab, 1 + np.flatnonzero(sizes >= frac * sizes.max()))


def load(path):
    im = ImageOps.exif_transpose(Image.open(path))
    return np.asarray(im.convert("RGBA")).astype(np.float32)


def upscale(rgba, k, nearest=False, ky=None):
    im = Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8), "RGBA")
    if nearest:
        return np.asarray(im.resize((im.width * k, im.height * (ky or k)), Image.NEAREST)).astype(np.float32)
    rgb = im.convert("RGB").resize((im.width * k, im.height * k), Image.LANCZOS)
    rgb = rgb.filter(ImageFilter.UnsharpMask(radius=max(1.0, k * 0.6), percent=70, threshold=2))
    a = im.getchannel("A").resize(rgb.size, Image.BICUBIC)
    return np.dstack([np.asarray(rgb), np.asarray(a)]).astype(np.float32)


def sharpen_alpha(a, k):
    """Redraw a soft, enlarged edge crisp: the half-way line of the blurry edge becomes a 1-2 px anti-aliased edge."""
    return np.clip((a - 127.5) * (0.7 * k) + 127.5, 0, 255)


def bleed(rgba):
    """Give see-through pixels the colour of the nearest visible one, so CapCut's scaling never pulls a dark or
    white rim in from the hidden part."""
    vis = rgba[..., 3] > 0
    if vis.all() or not vis.any():
        return rgba
    _, (iy, ix) = ndi.distance_transform_edt(~vis, return_indices=True)
    out = rgba.copy()
    out[..., :3] = np.where(vis[..., None], rgba[..., :3], rgba[iy, ix, :3])
    return out


def trim(rgba, margin=4):
    a = rgba[..., 3]
    ys, xs = np.where(a > 0)
    if len(xs) == 0:
        raise ValueError("nothing left after the cut")
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    return np.pad(rgba[y0:y1, x0:x1], ((margin, margin), (margin, margin), (0, 0)))


def save(rgba, path):
    rgba = bleed(rgba)
    Image.fromarray(np.clip(np.round(rgba), 0, 255).astype(np.uint8), "RGBA").save(path, optimize=True)


# ------------------------------------------------------------------------------------------------ measurements
def ring_profile(rgb, art, dmax):
    """Luminance and saturation of the rings 1, 2, 3 ... px out from the art."""
    d = ndi.distance_transform_edt(~art)
    L, S = lum(rgb), sat(rgb)
    sel = (d >= 1) & (d < dmax)
    k = np.floor(d[sel]).astype(int)
    Lv, Sv = L[sel], S[sel]
    order = np.argsort(k, kind="stable")
    k, Lv, Sv = k[order], Lv[order], Sv[order]
    cuts = np.searchsorted(k, np.arange(1, dmax + 1))
    prof = {}
    for i in range(1, dmax):
        lo, hi = cuts[i - 1], cuts[i]
        if hi - lo < 20:
            continue
        prof[i] = (Lv[lo:hi], float(np.median(Sv[lo:hi])))
    return prof, d


def sticker_ring(rgb):
    """Is there a die-cut border around the art: a light ring a few px wide, then the photo's shadow? Returns the
    ring's outer edge in px from the art, or None, plus the art mask. (A light ring with no shadow can't be told
    from an app tile, so it isn't taken as a sticker.)"""
    L, S = lum(rgb), sat(rgb)
    art = ndi.binary_opening((L < 110) | (S > 45), iterations=1)
    if art.sum() < 200:
        return None, art
    art = ndi.binary_fill_holes(keep_big(art, 0.01))
    ys, xs = np.where(art)
    diag = float(np.hypot(np.ptp(xs), np.ptp(ys)))
    dmax = max(8, int(0.12 * diag))
    prof, _ = ring_profile(rgb, art, dmax + 2)
    if 3 not in prof:
        return None, art
    med = {i: float(np.median(v)) for i, (v, s) in prof.items()}
    band_l = max(med.get(i, 0) for i in range(2, 9))
    dark = {i: float((v < band_l - 12).mean()) for i, (v, s) in prof.items()}
    # the art's own anti-aliased edge ramps up first; the band starts where the rings level off
    start = next((i for i in range(1, 9) if med.get(i, 0) >= band_l - 12), None)
    if start is None or band_l < 200:
        return None, art
    for i in range(start + 1, dmax + 1):
        if i not in prof:
            return None, art
        if dark[i] >= 0.3:
            if i - start < 3:
                return None, art
            # a shadow is a soft band several px wide; a drawn outline is a line 1-2 px wide
            run = 0
            for j in range(i, dmax + 1):
                if dark.get(j, 0) < 0.2:
                    break
                run += 1
            if run < max(3, 0.2 * (i - start)):
                return None, art
            return i, art
        if med[i] < 200 or prof[i][1] > 25:
            return None, art
    return None, art


def pixel_stats(rgb):
    gx = np.abs(np.diff(rgb, axis=1)).sum(2)[:-1]
    gy = np.abs(np.diff(rgb, axis=0)).sum(2)[:, :-1]
    strong = np.hypot(gx, gy) > 60
    axis = float(((np.minimum(gx, gy) / (np.maximum(gx, gy) + 1e-6)) < 0.25)[strong].mean()) if strong.any() else 0.0
    hv = (gx > 60) & (gy < 20)
    vh = (gy > 60) & (gx < 20)
    corners = ndi.label(ndi.maximum_filter(hv, 3) & ndi.maximum_filter(vh, 3))[1]
    q = (rgb[::2, ::2] // 32).astype(int)
    _, cnt = np.unique(q[..., 0] * 64 + q[..., 1] * 8 + q[..., 2], return_counts=True)
    share = float(np.sort(cnt)[::-1][:12].sum() / cnt.sum())
    return {"axis": round(axis, 3), "colour_share": round(share, 3), "corners": int(corners)}


def measure(rgba):
    rgb, a = rgba[..., :3], rgba[..., 3]
    H, W = a.shape
    m = {"size": [W, H], "clear": round(float((a < 16).mean()), 3)}
    br = ring_pixels(rgb, 3)
    bg = np.median(br, 0)
    d = np.abs(br - bg).max(1)
    m["bg"] = [round(float(v)) for v in bg]
    m["bg_plain"] = round(float((d <= 24).mean()), 3)
    m["bg_noise"] = round(float(np.percentile(d[d <= 24], 90)) if (d <= 24).any() else 24.0, 1)
    m["bg_light"] = bool(bg.mean() >= 200 and np.ptp(bg) <= 30)
    m.update(pixel_stats(rgb))
    return m


def pick_mode(m, rgba):
    """The cut for this picture, and why, from the measurements."""
    if m["clear"] >= 0.02:
        return "alpha", f"already see-through ({m['clear']:.0%} clear)"
    if m["bg_plain"] < 0.85:
        return "photo", f"background isn't plain ({m['bg_plain']:.0%} of the edge is one colour)"
    if not m["bg_light"]:
        return "flat", "plain dark or coloured edge: the picture is a full-frame tile"
    edge, _ = sticker_ring(rgba[..., :3])
    if edge:
        m["sticker_edge"] = edge
        return "sticker", f"light ring {edge} px wide around the art, then shadow"
    if m["axis"] >= 0.86 and m["colour_share"] >= 0.85 and m["corners"] >= 30:
        return "pixel", (f"blocky: {m['axis']:.0%} of edges square to the frame, {m['colour_share']:.0%} in 12 colours, "
                         f"{m['corners']} pixel corners")
    return "flat", "plain light background"


# ------------------------------------------------------------------------------------------------ sticker
def die_cut_alpha(art, width, round_in):
    """Alpha of a die-cut sticker: the art's outline pushed out by `width` px, with inward corners rounded by
    `round_in` px (a closing done on distance fields, so the edge is smooth and anti-aliased)."""
    grown = ndi.distance_transform_edt(~art) <= width + round_in
    grown = ndi.binary_fill_holes(grown)
    back = ndi.gaussian_filter(ndi.distance_transform_edt(grown), 1.5)
    return np.clip(back - round_in + 0.5, 0, 1)


def cut_sticker(rgba, m, info):
    rgb = rgba[..., :3]
    bg = np.array(m["bg"], np.float32)
    edge, art = sticker_ring(rgb)
    if not edge:
        info["note"] = "no sticker ring found, cut as flat"
        return cut_flat(rgba, m, info)
    ys, xs = np.where(art)
    diag = float(np.hypot(np.ptp(xs), np.ptp(ys)))
    width = edge - 1 - 0.08 * edge                       # stop short of the shadow's first grey pixels
    round_in = float(np.clip(0.012 * diag, 6, 0.6 * width + 6))
    keep_px = float(np.clip(0.14 * width, 2, 6))         # the art's own anti-aliased edge is kept
    _, d = ring_profile(rgb, art, 2)
    ringsel = (d >= 0.3 * width) & (d <= 0.8 * width)
    border = np.median(rgb[ringsel], 0)
    if np.ptp(border) <= 12 and border.mean() >= 200:   # photo paper reads a little dark: lift it halfway to white
        border = border + (255 - border) / 2
    pad = int(np.ceil(width + round_in)) + 4
    rgb_p = np.pad(rgb, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
    art_p = np.pad(art, pad)
    alpha = die_cut_alpha(art_p, width, round_in)
    near = ndi.distance_transform_edt(~art_p) <= keep_px
    col = np.where((near | ndi.binary_fill_holes(art_p))[..., None], rgb_p, border)
    info.update(border_px=round(width, 1), round_in=round(round_in, 1), border_rgb=[round(float(v)) for v in border])
    return np.dstack([col, alpha * 255])


# ------------------------------------------------------------------------------------------------ flat
def tile_alpha(H, W, radius_frac=0.2237, ss=4):
    im = Image.new("L", (W * ss, H * ss), 0)
    r = radius_frac * min(W, H) * ss
    ImageDraw.Draw(im).rounded_rectangle([0, 0, W * ss - 1, H * ss - 1], radius=r, fill=255)
    return np.asarray(im.resize((W, H), Image.BOX)).astype(np.float32)


def key_background(rgb, m, info):
    """The background: everything near the edge colour that touches the edge, plus a plain frame inside the frame."""
    bg = np.array(m["bg"], np.float32)
    noise = m["bg_noise"]
    tol = float(np.clip(2.5 * noise + 12, 16, 48))
    dist = np.abs(rgb - bg).max(-1)
    bgmask = touching_border(dist <= tol)
    frames = 0
    for _ in range(1):  # a picture on a plain card on a plain background: key the card off too
        obj = ~bgmask
        if obj.sum() < 0.05 * obj.size:
            break
        rim = ndi.binary_dilation(bgmask, iterations=2) & obj
        if rim.sum() < 50:
            break
        c = np.median(rgb[rim], 0)
        dc = np.abs(rgb - c).max(-1)
        if (dc[rim] <= tol).mean() < 0.85 or c.mean() < 150:
            break
        region = touching(obj & (dc <= tol), rim)
        if region.sum() < 0.15 * obj.sum():
            break
        bgmask |= region
        frames += 1
    info.update(key_tol=round(tol, 1), frames_keyed=frames)
    return bgmask, noise


def soft_edge(rgb, bgmask, noise):
    """Anti-aliased alpha along the cut, and the edge colours with the background taken out (no light halo)."""
    obj = ~bgmask
    alpha = obj.astype(np.float32)
    col = rgb.copy()
    if not bgmask.any():
        return col, alpha * 255
    _, (iy, ix) = ndi.distance_transform_edt(~bgmask, return_indices=True)
    bgcol = rgb[iy, ix]
    dd = np.abs(rgb - bgcol).max(-1)
    D = ndi.maximum_filter(np.where(obj, dd, 0), size=5)
    dist = ndi.distance_transform_edt(obj)
    a = np.clip((dd - noise) / np.maximum(D - noise, 1), 0, 1)
    a = np.where(a < 0.03, 0, a)
    # the first ring of px against the background takes its alpha from its colour; the ring behind it is never
    # more see-through than the px in front of it (so a white border behind a 1 px outline stays solid)
    ring1 = obj & (dist <= 1.5) & (D > 40)
    ring2 = obj & (dist > 1.5) & (dist <= 2.5) & (D > 40)
    front = ndi.maximum_filter(np.where(ring1, a, 0), size=3)
    own2 = ring2 & (a >= front)
    alpha[ring1] = a[ring1]
    alpha[ring2] = np.maximum(a, front)[ring2]
    unmix = ring1 | own2
    un = bgcol + (rgb - bgcol) / np.maximum(a, 0.05)[..., None]
    col[unmix] = np.clip(un[unmix], 0, 255)
    return col, alpha * 255


def cut_flat(rgba, m, info, force_tile=False):
    rgb = rgba[..., :3]
    H, W = rgb.shape[:2]
    if force_tile or not m["bg_light"]:
        info["tile"] = True
        return np.dstack([rgb, tile_alpha(H, W)])
    bgmask, noise = key_background(rgb, m, info)
    if bgmask.mean() < 0.03:
        info["tile"] = True
        return np.dstack([rgb, tile_alpha(H, W)])
    col, alpha = soft_edge(rgb, bgmask, noise)
    # dust: tiny loose bits of near-background colour that JPEG noise left outside the key
    vis = alpha >= 128
    lab_, n = ndi.label(vis, structure=np.ones((3, 3), bool))
    if n > 1:
        idx = np.arange(1, n + 1)
        sizes = ndi.sum(vis, lab_, idx)
        bg = np.array(m["bg"], np.float32)
        mean_col = np.stack([ndi.mean(rgb[..., c], lab_, idx) for c in range(3)], 1)
        dust = (sizes < max(6, 0.0005 * sizes.max())) | ((sizes < 0.002 * sizes.max()) & (np.abs(mean_col - bg).max(1) < 60))
        gone = np.isin(lab_, idx[dust])
        alpha[gone] = 0
        if dust.any():
            info["dust_removed"] = int(dust.sum())
    return np.dstack([col, alpha])


# ------------------------------------------------------------------------------------------------ pixel
def kmeans(x, k_init, iters=8):
    c = k_init.copy()
    for _ in range(iters):
        lab = assign(x, c)
        for j in range(len(c)):
            sel = lab == j
            if sel.any():
                c[j] = x[sel].mean(0)
    return c


def assign(x, c, chunk=1 << 20):
    out = np.empty(len(x), np.int32)
    for i in range(0, len(x), chunk):
        d = ((x[i:i + chunk, None, :] - c[None]) ** 2).sum(-1)
        out[i:i + chunk] = d.argmin(1)
    return out


def palette_labels(rgb):
    """Snap every pixel to the art's own palette, drop the in-between colours JPEG leaves along edges, and clean
    single stray pixels: the colour regions come out with hard edges."""
    H, W = rgb.shape[:2]
    flat = rgb.reshape(-1, 3)
    q = (flat // 32).astype(int)
    code = q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2]
    codes, cnt = np.unique(code, return_counts=True)
    keep = codes[cnt >= 0.0005 * len(code)][:32]
    init = np.array([flat[code == c].mean(0) for c in keep], np.float32)
    sub = flat[:: max(1, len(flat) // 400000)]
    cent = kmeans(sub, init)
    lab = assign(flat, cent).reshape(H, W)
    # an in-between colour that only lives in thin lines along edges is anti-aliasing: give each of its pixels to
    # the nearer of the two solid colours it sits between
    counts = np.bincount(lab.ravel(), minlength=len(cent))
    thin = np.zeros(len(cent), bool)
    for j in range(len(cent)):
        sel = lab == j
        if sel.any():
            kept = ndi.binary_opening(sel, structure=np.ones((3, 3), bool)).sum()
            thin[j] = 1 - kept / sel.sum() >= 0.7
    solid = np.flatnonzero(~thin & (counts > 0))
    pix_all = rgb.reshape(H, W, 3)
    for j in np.flatnonzero(thin):
        best = None
        for a_ in range(len(solid)):
            for b_ in range(a_ + 1, len(solid)):
                i, k = solid[a_], solid[b_]
                seg = cent[k] - cent[i]
                t = float(np.dot(cent[j] - cent[i], seg) / max(np.dot(seg, seg), 1e-6))
                if 0.05 <= t <= 0.95:
                    off = np.linalg.norm(cent[i] + t * seg - cent[j])
                    if off < 24 and (best is None or off < best[0]):
                        best = (off, i, k)
        if best:
            _, i, k = best
            sel = lab == j
            pix = pix_all[sel]
            seg = cent[k] - cent[i]
            t = ((pix - cent[i]) @ seg) / max(float(seg @ seg), 1e-6)
            lab[sel] = np.where(t >= 0.5, k, i)
    # majority of each 3x3 neighbourhood, to clear lone pixels
    votes = np.stack([ndi.uniform_filter((lab == j).astype(np.float32), 3) for j in range(len(cent))])
    lab = np.where(votes.max(0) > 0.5, votes.argmax(0), lab)
    return lab, cent


def edge_peaks(rgb, axis):
    """How many strong edges cross each column (axis=1) or row (axis=0), counting only each edge's peak."""
    g = np.abs(np.diff(rgb, axis=axis)).sum(2)
    peak = (g >= ndi.maximum_filter1d(g, 3, axis=axis)) & (g > 50)
    return peak.sum(axis=1 - axis).astype(np.float64)


def grid_period(E, pmin=3.0, pmax=64.0):
    """The pixel-art cell size along one axis (the longest period the edge positions repeat at) and where the
    cell boundaries fall, in pixel-edge coordinates."""
    x = np.arange(len(E))
    tot = E.sum()
    ps = np.arange(pmin, min(pmax, len(E) / 6), 0.02)
    if tot == 0 or len(ps) == 0:
        return None
    z = np.concatenate([np.exp(-2j * np.pi * np.outer(1 / ps[i:i + 400], x)) @ E for i in range(0, len(ps), 400)]) / tot
    mags = np.abs(z)
    i = np.flatnonzero(mags >= 0.85 * mags.max()).max()
    p = float(ps[i])
    return p, float((-np.angle(z[i]) * p / (2 * np.pi)) % p + 1)


def grid_cells(rgb, px, bx, py, by, bg):
    """The colour of every cell (median of a few samples around its centre), and how well the cells rebuild the
    drawing: the share of drawn px (not background) away from cell boundaries that come out more than 48 off."""
    H, W = rgb.shape[:2]

    def axis(n, p, b):
        i0, i1 = int(np.floor(-b / p)), int(np.ceil((n - b) / p))
        centres = b + (np.arange(i0, i1) + 0.5) * p - 0.5
        samp = np.clip(np.round(centres[:, None] + np.array([-0.25, 0, 0.25]) * p), 0, n - 1).astype(int)
        pos = (np.arange(n) + 0.5 - b) / p
        idx = np.clip(np.floor(pos).astype(int) - i0, 0, i1 - i0 - 1)
        frac = pos % 1
        away = np.minimum(frac, 1 - frac) * p >= 1.5
        return samp, idx, away

    sy, iy, ay = axis(H, py, by)
    sx, ix, ax = axis(W, px, bx)
    samples = rgb[sy[:, None, :, None], sx[None, :, None, :]]
    cells = np.median(samples.reshape(len(sy), len(sx), 9, rgb.shape[2]), 2)
    rebuilt = cells[iy[:, None], ix[None, :]]
    off = np.abs(rgb - rebuilt).max(-1) > 48
    drawn = (np.abs(rgb[..., :3] - bg).max(-1) > 40) | (np.abs(rebuilt[..., :3] - bg).max(-1) > 40)
    judged = ay[:, None] & ax[None, :] & drawn
    return cells, float(off[judged].mean()) if judged.sum() > 100 else 1.0


def find_grid(rgba, bg):
    """The art's pixel grid, if it has one that rebuilds the drawing (at most 5% of drawn px off)."""
    rgb = rgba[..., :3]
    gx, gy = grid_period(edge_peaks(rgb, 1)), grid_period(edge_peaks(rgb, 0))
    if not gx or not gy:
        return None
    best = None
    for div in (1, 2, 3):  # the edges can repeat at twice or three times the real cell size
        px, py = gx[0] / div, gy[0] / div
        if min(px, py) < 3 or abs(px - py) > 0.1 * max(px, py):  # pixel art has square cells
            continue
        for dbx, dby in ((0, 0), (-0.5, 0), (0.5, 0), (-1, 0), (1, 0), (0, -0.5), (0, 0.5), (0, -1), (0, 1)):
            bx, by = gx[1] + dbx, gy[1] + dby
            cells, err = grid_cells(rgba, px, bx, py, by, bg)
            if best is None or err < best[0] - 0.005:
                best = (err, px, bx, py, by)
    if best is None:
        return None
    err, px, bx, py, by = best
    cells, err = grid_cells(rgba, px, bx, py, by, bg)
    if err > 0.05 or min(cells.shape[:2]) < 6:
        return None
    return cells, (px, py), err


def merge_colours(cells, tol=20):
    """Snap near-identical cell colours (JPEG noise) to one colour each."""
    flat = cells.reshape(-1, 3)
    q, inv, cnt = np.unique(np.round(flat / 4).astype(int), axis=0, return_inverse=True, return_counts=True)
    order = np.argsort(-cnt)
    centres, members = [], []
    for j in order:
        c = q[j] * 4.0
        for k, cc in enumerate(centres):
            if np.abs(cc - c).max() <= tol:
                members[k].append(j)
                break
        else:
            centres.append(c)
            members.append([j])
    lut = np.zeros((len(q), 3), np.float32)
    for k, js in enumerate(members):
        w = cnt[js]
        lut[js] = (q[js] * 4.0 * w[:, None]).sum(0) / w.sum()
    return lut[inv.ravel()].reshape(cells.shape), len(centres)


def stroke_width(mask):
    dt = ndi.distance_transform_edt(mask)
    ridge = (dt >= ndi.maximum_filter(dt, 3)) & (dt > 0)
    return float(2 * np.median(dt[ridge]) - 1) if ridge.any() else 1.0


def thin_dark_share(rgba, display_w=DISPLAY_W):
    """Share of the picture made of pieces standing straight on the wall that are mostly thin dark strokes (no
    stroke thicker than about 7 px on screen), like dark text on a grey wall: they would disappear. A letter's own
    white inside doesn't count as a backing."""
    a = rgba[..., 3] >= 128
    if not a.any():
        return 0.0
    xs = np.where(a.any(0))[0]
    scale = display_w / max(1, np.ptp(xs) + 1)
    lab_, n = ndi.label(a, structure=np.ones((3, 3), bool))
    dark = a & (lum(rgba) < 110)
    if n == 0 or not dark.any():
        return 0.0
    idx = np.arange(1, n + 1)
    area = ndi.sum(a, lab_, idx)
    dark_frac = ndi.sum(dark, lab_, idx) / area
    half = (ndi.maximum(ndi.distance_transform_edt(dark), lab_, idx) - 0.5) * scale  # a px counts to its centre
    thin = (dark_frac >= 0.4) & (half < 3.5)
    return float(area[thin].sum() / area.sum())


def card(rgba, ink, u=None):
    """Put the art on a white card with stepped pixel corners and a thin dark outline."""
    a = rgba[..., 3] >= 128
    ys, xs = np.where(a)
    art = rgba[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    dark = (lum(art) < 110) & (art[..., 3] >= 128)
    if u is None:
        u = max(2, int(round(stroke_width(dark) if dark.any() else 4)))
    pad = 4 * u
    h, w = art.shape[:2]
    H, W = h + 2 * pad + 2 * u, w + 2 * pad + 2 * u
    shape = np.ones((H, W), bool)
    for top, cut in ((0, 2 * u), (u, u)):  # two pixels off the first row, one off the second
        for rows in (slice(top, top + u), slice(H - top - u, H - top)):
            shape[rows, :cut] = False
            shape[rows, W - cut:] = False
    inner = ndi.binary_erosion(shape, structure=np.ones((3, 3), bool), iterations=u)
    out = np.zeros((H, W, 4), np.float32)
    out[shape] = (255, 255, 255, 255)
    out[shape & ~inner] = (*ink, 255)
    region = out[u + pad:u + pad + h, u + pad:u + pad + w]
    on = art[..., 3:4] / 255
    region[..., :3] = art[..., :3] * on + region[..., :3] * (1 - on)
    return out, u


def cut_pixel(rgba, m, info, flags):
    bg = np.array(m["bg"], np.float32)
    grid = find_grid(rgba, bg)
    if grid:
        # rebuilt from the art's own grid: one colour per cell, so every edge is a whole-pixel step
        cells, (px, py), err = grid
        col, ncol = merge_colours(cells[..., :3])
        if m["clear"] >= 0.02:
            alpha = np.where(cells[..., 3] >= 128, 255, 0).astype(np.float32)
        else:
            alpha = np.where(touching_border(np.abs(col - bg).max(-1) <= 40), 0, 255).astype(np.float32)
        out = np.dstack([col, alpha])
        cell = (px, py)
        info["grid"] = f"{cells.shape[1]} x {cells.shape[0]} cells of {px:.2f} x {py:.2f} px, {ncol} colours, {err:.1%} off"
        u = 1
    else:
        # no clean grid (JPEG too soft, or mixed cell sizes): snap colours to the art's palette instead
        lab, cent = palette_labels(rgba[..., :3])
        col = cent[lab]
        if m["clear"] >= 0.02:
            alpha = (rgba[..., 3] >= 128).astype(np.float32) * 255
        else:
            bglabs = np.flatnonzero(np.abs(cent - bg).max(1) <= 40)
            cand = np.isin(lab, bglabs)
            # flood in from the edges, but not through a 1-2 px gap where an outline only meets at a corner
            seed = touching_border(ndi.binary_erosion(cand, structure=np.ones((3, 3), bool), iterations=2, border_value=1))
            outside = ndi.binary_dilation(seed, structure=np.ones((3, 3), bool), iterations=3) & cand
            alpha = np.where(outside, 0, 255).astype(np.float32)
        out = np.dstack([col, alpha])
        info["grid"] = f"no clean grid; {len(cent)} palette colours"
        cell, u = (1.0, 1.0), None
    share = thin_dark_share(out)
    info["thin_dark_share"] = round(share, 3)
    if "card" in flags or (share >= 0.10 and "nocard" not in flags):
        vis = out[..., 3] >= 128
        cols = out[..., :3][vis]
        ink = cols[np.argmin(lum(cols))]
        out, u = card(out, tuple(float(v) for v in ink), u)
        info["card"] = f"white card with an outline (thin dark detail was {share:.0%} of the picture)"
    # back to the source's own cell size (cells can be a little wider than tall), and at least TARGET px long
    kx, ky = max(1, int(round(cell[0]))), max(1, int(round(cell[1])))
    vis = out[..., 3] >= 128
    bh, bw = np.ptp(np.where(vis.any(1))[0]) + 1, np.ptp(np.where(vis.any(0))[0]) + 1
    more = int(np.ceil(TARGET / max(bh * ky, bw * kx)))
    kx, ky = kx * more, ky * more
    if kx > 1 or ky > 1:
        out = upscale(out, kx, nearest=True, ky=ky)
        if more > 1:
            info["enlarged"] = f"x{more} by whole pixels"
    return out


# ------------------------------------------------------------------------------------------------ photo
def vision_binary():
    """Compile scripts/vision/cutout.swift once into the temp folder (keyed by the source's hash)."""
    src = VISION_SRC.read_bytes()
    tag = hashlib.sha1(src).hexdigest()[:10]
    out = Path(tempfile.gettempdir()) / f"cutout-vision-{tag}"
    if not out.exists():
        subprocess.run(["swiftc", "-O", str(VISION_SRC), "-o", str(out)], check=True, capture_output=True)
    return out


def cut_photo(rgba, m, info):
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src.png"
        Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8), "RGBA").save(src)
        res = subprocess.run([str(vision_binary()), str(src), str(Path(tmp) / "out.png")], capture_output=True, text=True)
        if res.returncode != 0:
            info["note"] = "Apple Vision found no subject, cut as flat"
            return cut_flat(rgba, m, info)
        return load(Path(tmp) / "out.png")


# ------------------------------------------------------------------------------------------------ cut one picture
def parse_modes(items):
    default, per = None, {}
    for it in items or []:
        name, _, spec = it.rpartition("=")
        mode, *flags = spec.split("+")
        if mode not in MODES or any(f not in FLAGS for f in flags):
            raise SystemExit(f"--mode {it}: modes are {', '.join(MODES)}; flags {', '.join(FLAGS)}")
        if name:
            per[name] = (mode, flags)
        else:
            default = (mode, flags)
    return default, per


def cut_one(path, out_dir, default, per):
    path = Path(path)
    rgba = load(path)
    m = measure(rgba)
    info = {"source": path.name, "measured": m}
    forced = per.get(path.stem) or per.get(path.name) or default
    if forced:
        mode, flags = forced
        info["why"] = "set by hand"
    else:
        mode, why = pick_mode(m, rgba)
        flags = []
        info["why"] = why
    info["mode"] = mode
    if mode == "sticker":
        out = cut_sticker(rgba, m, info)
    elif mode == "flat":
        out = cut_flat(rgba, m, info, force_tile="tile" in flags)
    elif mode == "pixel":
        out = cut_pixel(rgba, m, info, flags)
    elif mode == "photo":
        out = cut_photo(rgba, m, info)
    else:
        out = rgba.copy()
        solid = out[..., 3] >= 128
        faint = (out[..., 3] > 0) & ~solid & (ndi.distance_transform_edt(~solid) > 2)
        if faint.sum() > 0.002 * solid.sum():
            out[faint, 3] = 0
            info["note"] = "dropped a faint see-through layer (a watermark or a baked-in shadow)"
    out = trim(out)
    if mode != "pixel" and max(out.shape[:2]) < SMALL:
        # small: enlarge the finished cut-out (colours bled under the clear part first, so nothing light creeps in)
        k = int(np.ceil(TARGET / max(out.shape[:2])))
        blocky = mode == "alpha" and m["axis"] >= 0.86
        out = upscale(bleed(out), k, nearest=blocky)
        if not blocky:
            out[..., 3] = sharpen_alpha(out[..., 3], k)
        info["enlarged"] = f"x{k}, " + ("by whole pixels" if blocky else "edge redrawn crisp")
    dest = Path(out_dir) / f"{path.stem}.png"
    if dest.resolve() == path.resolve():
        raise ValueError("the cut-out would overwrite its own source: use another --out folder")
    save(out, dest)
    info["out"] = dest.name
    info["out_size"] = [int(out.shape[1]), int(out.shape[0])]
    return dest, info


# ------------------------------------------------------------------------------------------------ the check
def check_png(path, display_w=DISPLAY_W):
    """Measure one cut-out. Returns (ok, reasons, numbers)."""
    rgba = load(path)
    a = rgba[..., 3] / 255
    vis = a >= 0.5
    reasons, num = [], {}
    if not vis.any():
        return False, ["nothing visible"], num
    area = vis.sum()
    xs = np.where(vis.any(0))[0]
    scale = display_w / (np.ptp(xs) + 1)  # source px -> on-screen px
    px = 1 / scale                         # one on-screen px, in source px
    L, S = lum(rgba), sat(rgba)

    # 1. see-through holes inside the object (bigger than about 2 x 2 px on screen)
    clear = ~vis
    holes = clear & ~touching_border(clear)
    hl, hn = ndi.label(holes)
    big = [s for s in ndi.sum(holes, hl, range(1, hn + 1)) if s * scale * scale >= 4] if hn else []
    num["holes"] = len(big)
    if big:
        reasons.append(f"{len(big)} see-through hole{'s' * (len(big) > 1)} inside ({sum(big) / area:.1%} of it)")

    # 2. the edge: the outermost visible px, against the px about 3 on-screen px further in
    edge = vis & ndi.binary_dilation(clear, structure=np.ones((3, 3), bool))
    dt = ndi.distance_transform_edt(vis)
    inner = vis & (dt >= 3 * px) & (dt < 3 * px + 2)
    mid = vis & (dt >= 1.5 * px) & (dt < 1.5 * px + 2)
    if inner.any() and mid.any() and edge.sum() > 20:
        _, (iy, ix) = ndi.distance_transform_edt(~inner, return_indices=True)
        _, (my, mx) = ndi.distance_transform_edt(~mid, return_indices=True)
        Le, Se = L[edge], S[edge]
        Li, Si = L[iy[edge], ix[edge]], S[iy[edge], ix[edge]]
        Lm = L[my[edge], mx[edge]]
        # light halo: a near-white rim around something darker (keyed off white without taking the white out)
        halo = float(((Le >= 225) & (Se < 20) & (Li < 180)).mean())
        # grey rim: a photo's shadow left on. Grey that fades lighter towards the outside, or grey sitting outside
        # a white border (a sticker cut along its shadow instead of its border)
        greyish = (Se < 14) & (Le >= 110) & (Le <= 240)
        fading = (Si < 14) & (Le > Lm + 2) & (Lm > Li + 2)
        outside_white = (Li >= 200) & (Si < 20) & (Li > Le + 8)
        grey = float((greyish & (fading | outside_white)).mean())
        num["halo"], num["grey_rim"] = round(halo, 3), round(grey, 3)
        if halo > 0.10:
            reasons.append(f"light halo on {halo:.0%} of the edge")
        if grey > 0.15:
            reasons.append(f"grey rim on {grey:.0%} of the edge (the photo's shadow left on?)")

    # 3. loose specks of light or grey dust around the object
    lab_, n = ndi.label(vis, structure=np.ones((3, 3), bool))
    if n > 1:
        idx = np.arange(1, n + 1)
        sizes = ndi.sum(vis, lab_, idx)
        dusty = (ndi.mean(S, lab_, idx) < 18) & (ndi.mean(L, lab_, idx) >= 225)
        seen = sizes * scale * scale >= 1
        specks = int(((sizes < 0.001 * sizes.max()) & dusty & seen).sum())
        num["specks"] = specks
        if specks >= 3:
            reasons.append(f"{specks} loose light specks")

    # 4. a faint see-through layer (a watermark, or a shadow kept in the alpha)
    faint = (a > 0.03) & (a < 0.5) & (ndi.distance_transform_edt(~vis) > 2 * px)
    ys = np.where(vis.any(1))[0]
    box = (np.ptp(xs) + 1) * (np.ptp(ys) + 1)
    num["faint"] = round(float(faint.sum() / box), 3)
    if faint.sum() > 0.03 * box:
        reasons.append(f"faint see-through layer over {faint.sum() / box:.0%} of the box (watermark or shadow?)")

    # 5. contrast on a mid-grey wall: colour difference (CIE76 delta E) of the outer edge against grey
    ring = edge & (a > 0.9)
    if ring.any():
        de = np.linalg.norm(to_lab(rgba[ring]) - to_lab(np.array(GREY, np.float64)), axis=-1)
        low = float((de < 15).mean())
        num["edge_low_contrast"] = round(low, 3)
        if low > 0.35:
            reasons.append(f"{low:.0%} of the edge blends into a mid-grey wall")
    thin = thin_dark_share(rgba, display_w)
    num["thin_dark"] = round(thin, 3)
    if thin >= 0.10:
        reasons.append(f"thin dark detail straight on the wall ({thin:.0%} of it): it would disappear on grey")
    return not reasons, reasons, num


# ------------------------------------------------------------------------------------------------ contact sheet
def wall_frame(spec, at):
    """A frame of my wall: a PNG, or a video and a time (ffmpeg pulls one frame)."""
    if not spec:
        return None
    p = Path(spec)
    if p.suffix.lower() in (".png", ".jpg", ".jpeg"):
        return Image.open(p).convert("RGB")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "wall.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(at), "-i", str(p), "-frames:v", "1", str(out)], check=True)
        return Image.open(out).convert("RGB")


def contact_sheet(rows, wall, dest, display_w=DISPLAY_W):
    """One row per cut-out, failures first: the picture at on-screen size over the wall, mid grey and near white."""
    cw, ch, tw = 300, 300, 420
    backs = []
    if wall is not None:
        W, H = wall.size
        sx, sy = W / 1080, H / 1920
        patch = wall.crop((int(390 * sx), int(150 * sy), int(690 * sx), int(450 * sy)))  # the wall above my head
        backs.append(("wall", patch.resize((cw, ch))))
    backs += [("grey 8c", Image.new("RGB", (cw, ch), GREY)), ("white e6", Image.new("RGB", (cw, ch), NEAR_WHITE))]
    rows = sorted(rows, key=lambda r: (r["ok"], r["name"]))
    sheet = Image.new("RGB", (len(backs) * cw + tw, len(rows) * ch), (34, 34, 36))
    dr = ImageDraw.Draw(sheet)
    for i, r in enumerate(rows):
        st = Image.open(r["path"]).convert("RGBA")
        w = display_w
        h = round(st.height * w / st.width)
        if h > ch - 20:
            h = ch - 20
            w = round(st.width * h / st.height)
        s = st.resize((w, h), Image.LANCZOS)
        for j, (name, bg) in enumerate(backs):
            panel = bg.copy()
            panel.paste(s, ((cw - w) // 2, (ch - h) // 2), s)
            sheet.paste(panel, (j * cw, i * ch))
        x = len(backs) * cw + 14
        y = i * ch + 14
        dr.text((x, y), r["name"], fill=(255, 255, 255))
        dr.text((x, y + 20), "PASS" if r["ok"] else "FAIL", fill=(90, 210, 120) if r["ok"] else (255, 90, 80))
        lines = []
        if r.get("mode"):
            lines.append(f"mode: {r['mode']}")
            lines += wrap(r.get("why", ""), 58)
        for reason in r["reasons"]:
            lines += wrap("- " + reason, 58)
        if r.get("extra"):
            lines += wrap(r["extra"], 58)
        for k, line in enumerate(lines[:12]):
            dr.text((x, y + 44 + 16 * k), line, fill=(215, 215, 215))
        dr.line([(0, (i + 1) * ch - 1), (sheet.width, (i + 1) * ch - 1)], fill=(60, 60, 64))
    for j, (name, _) in enumerate(backs):
        dr.text((j * cw + 8, 6), name, fill=(30, 30, 30) if name != "wall" else (20, 20, 20))
    sheet.save(dest)
    return dest


def wrap(text, n):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n and cur:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return lines + ([cur] if cur else [])


# ------------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("cut", "check"):
        p = sub.add_parser(name)
        p.add_argument("files", nargs="+")
        p.add_argument("--wall", help="a frame of my wall (PNG), or a video to pull one from")
        p.add_argument("--wall-at", type=float, default=20, help="seconds into the --wall video (default 20)")
        p.add_argument("--sheet", help="where to write the contact sheet")
        p.add_argument("--display-width", type=int, default=DISPLAY_W)
        if name == "cut":
            p.add_argument("--out", required=True)
            p.add_argument("--mode", action="append", help="MODE for all, or NAME=MODE[+flag] for one file")
    a = ap.parse_args()

    rows, report = [], []
    if a.cmd == "cut":
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        default, per = parse_modes(a.mode)
        for f in a.files:
            try:
                dest, info = cut_one(f, out, default, per)
            except Exception as e:  # one bad picture shouldn't stop the batch
                print(f"{Path(f).name}: CUT FAILED ({e})")
                report.append({"source": Path(f).name, "error": str(e)})
                continue
            ok, reasons, num = check_png(dest, a.display_width)
            info.update(check="pass" if ok else "fail", reasons=reasons, numbers=num)
            report.append(info)
            extra = "; ".join(v for k, v in info.items() if k in ("card", "enlarged", "note"))
            rows.append({"path": dest, "name": dest.name, "ok": ok, "reasons": reasons, "mode": info["mode"],
                         "why": info["why"], "extra": extra})
            print(f"{'PASS' if ok else 'FAIL'}  {dest.name:34s} {info['mode']:8s} {info['why']}"
                  + (f"  [{extra}]" if extra else "") + "".join(f"\n      - {r}" for r in reasons))
        (out / "cutout-report.json").write_text(json.dumps(report, indent=1, default=str))
    else:
        for f in a.files:
            ok, reasons, num = check_png(f, a.display_width)
            rows.append({"path": Path(f), "name": Path(f).name, "ok": ok, "reasons": reasons})
            print(f"{'PASS' if ok else 'FAIL'}  {Path(f).name:34s}" + "".join(f"\n      - {r}" for r in reasons))
    fails = sum(not r["ok"] for r in rows)
    print(f"\n{len(rows) - fails} passed, {fails} failed" + (" (look at these on the sheet)" if fails else ""))
    if a.sheet and rows:
        contact_sheet(rows, wall_frame(a.wall, a.wall_at), a.sheet, a.display_width)
        print("contact sheet:", a.sheet)


if __name__ == "__main__":
    main()
