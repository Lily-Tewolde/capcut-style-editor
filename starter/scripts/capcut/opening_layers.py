"""opening_layers.py <back.mov> <front.mov> <out folder> [--in-front "x,y x,y x,y ..."]... [--in-front-mask <png>] [--feather <px>]

Gets an overlay that comes as two layers, one under my cut-out and one over it (like the opening example's
HookOrbitBack and HookOrbitFront renders), ready for CapCut:
  - Cuts out of both layers anything in my footage that has to stay in front of them: a laptop lid, a desk edge,
    a mic. Give it as a polygon in frame pixels (--in-front, as many as needed; measure the points on a still of
    the footage as the edit shows it) or as a grey picture the size of the frame, white where the footage stays in
    front (--in-front-mask). The footage sits at the bottom of the stack, so without this the icons would pass in
    front of the lid. Leave both out when nothing needs to stay in front.
  - Saves each layer twice: preview/<name>.mov with straight alpha, as Remotion renders it, for watching with
    scripts/preview/composite.sh, and capcut/<name>.mov with premultiplied alpha, which is how CapCut reads ProRes
    4444 (straight alpha shows soft shadows as light rings; capcut-notes.md > Pictures and overlays).
<name> is each input's own file name. In the draft the back layer goes just under my cut-out and the front layer
just over it: scripts/capcut/add_overlays.py puts them there ("below": "cutout" and "above": "cutout").

Needs NumPy and Pillow (`uv run --with numpy --with pillow python scripts/capcut/opening_layers.py ...`) and ffmpeg.
"""
import argparse
import json
import os
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument('back')
p.add_argument('front')
p.add_argument('out')
p.add_argument('--in-front', action='append', default=[], metavar='"x,y x,y ..."',
               help='a polygon, in frame pixels, of footage that stays in front of both layers (repeat for more)')
p.add_argument('--in-front-mask', help='a grey picture the size of the frame, white where the footage stays in front')
p.add_argument('--feather', type=float, default=1.2, help='blur on the cut-out edge, in px (default 1.2)')
a = p.parse_args()


def probe(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height,r_frame_rate',
                          '-of', 'json', path], capture_output=True, text=True, check=True).stdout
    s = json.loads(out)['streams'][0]
    return s['width'], s['height'], s['r_frame_rate']


def frames(path, w, h):
    proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', path, '-f', 'rawvideo', '-pix_fmt', 'rgba', '-'], stdout=subprocess.PIPE)
    size = w * h * 4
    while True:
        buf = proc.stdout.read(size)
        if len(buf) < size:
            break
        yield np.frombuffer(buf, np.uint8).reshape(h, w, 4)
    proc.wait()


def encoder(path, w, h, rate, premultiply):
    vf = ['-vf', 'format=gbrap16le,premultiply=inplace=1'] if premultiply else []
    return subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{w}x{h}', '-r', rate, '-i', '-', *vf,
                             '-c:v', 'prores_ks', '-profile:v', '4', '-alpha_bits', '16', '-pix_fmt', 'yuva444p10le', '-color_range', 'tv',
                             '-color_trc', 'iec61966-2-1', '-color_primaries', 'bt709', path], stdin=subprocess.PIPE)


W, H, RATE = probe(a.back)
if probe(a.front)[:2] != (W, H):
    raise SystemExit('the two layers are different sizes')

keep = np.ones((H, W), np.float32)
if a.in_front or a.in_front_mask:
    m = Image.new('L', (W, H), 0)
    for poly in a.in_front:
        pts = [tuple(float(v) for v in pt.split(',')) for pt in poly.split()]
        ImageDraw.Draw(m).polygon(pts, fill=255)
    if a.in_front_mask:
        extra = Image.open(a.in_front_mask).convert('L')
        if extra.size != (W, H):
            raise SystemExit(f'--in-front-mask is {extra.size[0]}x{extra.size[1]}, the layers are {W}x{H}')
        m = Image.fromarray(np.maximum(np.asarray(m), np.asarray(extra)))
    if a.feather > 0:
        m = m.filter(ImageFilter.GaussianBlur(a.feather))
    keep = 1 - np.asarray(m, np.float32) / 255
keep = keep[..., None]

for sub in ('preview', 'capcut'):
    os.makedirs(os.path.join(a.out, sub), exist_ok=True)
for src in (a.back, a.front):
    name = os.path.basename(src)
    encs = [encoder(os.path.join(a.out, 'preview', name), W, H, RATE, False), encoder(os.path.join(a.out, 'capcut', name), W, H, RATE, True)]
    n = 0
    for f in frames(src, W, H):
        g = f.astype(np.float32)
        g[..., 3:4] *= keep
        data = np.clip(g + 0.5, 0, 255).astype(np.uint8).tobytes()
        for e in encs:
            e.stdin.write(data)
        n += 1
    for e in encs:
        e.stdin.close()
        e.wait()
    print(f'{name}: {n} frames -> preview/{name} (straight), capcut/{name} (premultiplied)')
