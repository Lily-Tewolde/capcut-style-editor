"""app_icons.py: real app icons as see-through PNGs for my overlays (they go in public/icons/). Made on this
computer from what's already here; nothing is downloaded.

  app_icons.py app <App.app or icon.icns> <out.png> [--size 512]
      An installed Mac app's own icon, taken from its bundle and trimmed to the icon, e.g.
      app_icons.py app /Applications/Safari.app public/icons/safari.png
  app_icons.py tile <logo.png> <out.png> [--fill 0.62] [--size 512]
      A logo centred on a white rounded-square tile with a light grey edge: how an app icon that is a logo on
      white looks, and the edge keeps it readable over a white window. For when the only file I have is the logo
      itself (from the company's press or brand page, used the way its guidelines allow).
  app_icons.py blank <out.png> [--size 512]
      The white tile alone, to put a mark on inside the overlay.

The tile is a superellipse, close to the shape of Apple's icons. Needs Pillow and NumPy
(`uv run --with pillow --with numpy python tools/app_icons.py ...`), and macOS `sips` for .icns files.
"""
import argparse
import glob
import os
import plistlib
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image


def trim(im):
    a = np.asarray(im)[..., 3]
    ys, xs = np.where(a > 8)
    if not len(xs):
        sys.exit('the picture is fully see-through')
    return im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))


def find_icns(path):
    if path.endswith('.icns'):
        return path
    res = os.path.join(path, 'Contents', 'Resources')
    info = os.path.join(path, 'Contents', 'Info.plist')
    if os.path.exists(info):
        with open(info, 'rb') as f:
            name = plistlib.load(f).get('CFBundleIconFile')
        if name:
            icns = os.path.join(res, name if name.endswith('.icns') else name + '.icns')
            if os.path.exists(icns):
                return icns
    found = sorted(glob.glob(os.path.join(res, '*.icns')), key=os.path.getsize, reverse=True)
    if found:
        return found[0]
    sys.exit(f'{path} has no .icns file: its icon is only in Assets.car. Take it from the app\'s Get Info window '
             '(select the icon, copy, then paste into Preview as a new file) or from the company\'s press page.')


def from_app(src, out, size):
    icns = find_icns(src)
    with tempfile.TemporaryDirectory() as tmp:
        png = os.path.join(tmp, 'icon.png')
        subprocess.run(['sips', '-s', 'format', 'png', '--resampleWidth', str(size), icns, '--out', png], check=True, capture_output=True)
        trim(Image.open(png).convert('RGBA')).save(out)


def white_tile(size):
    n = 5.0
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    f = np.abs((xx + 0.5 - size / 2) / (size / 2)) ** n + np.abs((yy + 0.5 - size / 2) / (size / 2)) ** n
    alpha = np.clip((1 - f) * size / 6, 0, 1)
    edge = np.clip((f - 0.86) / 0.06, 0, 1) * alpha  # the grey perimeter, about 2% of the width
    rgb = np.ones((size, size, 3), np.float32) * (1 - edge[..., None]) + np.array([0.80, 0.80, 0.82], np.float32) * edge[..., None]
    return Image.fromarray(np.dstack([(rgb * 255).astype(np.uint8), (alpha * 255).astype(np.uint8)]), 'RGBA')


def logo_tile(logo, out, size, fill):
    tile = white_tile(size)
    m = trim(Image.open(logo).convert('RGBA'))
    scale = fill * size / max(m.size)
    w, h = max(1, round(m.size[0] * scale)), max(1, round(m.size[1] * scale))
    tile.alpha_composite(m.resize((w, h), Image.LANCZOS), ((size - w) // 2, (size - h) // 2))
    tile.save(out)


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sub = p.add_subparsers(dest='cmd', required=True)
a = sub.add_parser('app')
a.add_argument('src')
a.add_argument('out')
a.add_argument('--size', type=int, default=512)
t = sub.add_parser('tile')
t.add_argument('logo')
t.add_argument('out')
t.add_argument('--fill', type=float, default=0.62, help='the logo\'s longest side as a share of the tile')
t.add_argument('--size', type=int, default=512)
b = sub.add_parser('blank')
b.add_argument('out')
b.add_argument('--size', type=int, default=512)
args = p.parse_args()

os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
if args.cmd == 'app':
    from_app(args.src, args.out, args.size)
elif args.cmd == 'tile':
    logo_tile(args.logo, args.out, args.size, args.fill)
else:
    white_tile(args.size).save(args.out)
print(args.out)
