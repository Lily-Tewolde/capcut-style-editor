"""Place big on-screen words so every one of them reads: off bright patches of wall, inside the frame,
not on top of each other, and not hidden behind the person's cut-out.

Usage: python3 -I place_text.py <groups.json> <placed.json> [--preview <dir>]

groups.json:
{
  "video": "<raw clip>",
  "font": "<font file the words use>",
  "canvas": [1080, 1920],                  (optional)
  "options": {...},                        (optional, see OPTIONS below)
  "groups": [
    {"moments": [<seconds in the raw clip while this group is on screen>, ...],
     "words": [{"text": "...", "size": <font size x scale>, "x": <where it would go>, "y": <...>,
                "shrink": true}],          (words in reading order, top to bottom)
     "images": [{"id": "...", "path": "<image>", "scale": <CapCut photo scale>}]}   (optional)
  ]
}

Each word keeps its size and stays near its suggested spot, moved only as far as it needs to be.
A group may shrink a little (OPTIONS shrink) when nothing fits at full size. Images go in the
clearest gap beside the words. placed.json repeats the groups with x, y and size filled in, a cost
per group (0 is clean; above about 1 means some text still touches bright wall), and for phrases
the largest font size that keeps them on one line in CapCut. With --preview, every group is drawn
over its last moment with the person cut out on top (preview.swift), to check by eye.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from swiftbin import binary  # noqa: E402

K = 0.00579        # CapCut: text at font size S, scale 1, is (width at 100pt) x S/100 x K frame widths wide
WRAP = 0.82        # CapCut wraps a line wider than this share of the frame, measured before scale
MW, MH = 108, 192  # resolution of the background maps

OPTIONS = dict(
    margin=0.92,            # keep words inside this share of the frame from the centre
    bright=203, dim=179,    # displayed wall brightness (0-255) that washes out white text fully / partly
    hidden_ok=0.08,         # share of a word that may sit behind the person before it costs
    y_search=[-0.12, 0.12], # how far up or down from its suggested y a word may move
    x_weight=0.5, y_weight=1.5,
    min_step=0.6,           # each word sits at least this share of the suggested gap below the one before
    shrink=[[1.0, 0.0], [0.92, 0.25], [0.85, 0.6]],  # [size factor, cost of using it]
    image_y_range=[-0.96, 0.96],
    image_edge_pull=[0.0, 0.0],  # [weight, |x| below which an image is pulled towards the sides]
)


def sat(vals):
    t = [[0.0] * (MW + 1) for _ in range(MH + 1)]
    for y in range(MH):
        row = 0.0
        for x in range(MW):
            row += vals[y * MW + x]
            t[y + 1][x + 1] = t[y][x + 1] + row
    return t


def area(t, b):
    """Sum of a map over a box (x0, x1, y0, y1) in CapCut coordinates, and the box's cell count."""
    x0, x1, y0, y1 = b
    c0 = min(MW, max(0, int(round((x0 + 1) / 2 * MW))))
    c1 = min(MW, max(0, int(round((x1 + 1) / 2 * MW))))
    r0 = min(MH, max(0, int(round((1 - y1) / 2 * MH))))
    r1 = min(MH, max(0, int(round((1 - y0) / 2 * MH))))
    if c1 <= c0 or r1 <= r0:
        return 0.0, 0
    return t[r1][c1] - t[r0][c1] - t[r1][c0] + t[r0][c0], (c1 - c0) * (r1 - r0)


def overlap(a, b):
    return max(0, min(a[1], b[1]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[2], b[2]))


class Placer:
    def __init__(self, spec):
        self.video, self.font = spec["video"], spec["font"]
        self.cw, self.ch = spec.get("canvas", [1080, 1920])
        self.o = {**OPTIONS, **spec.get("options", {})}
        texts = sorted({w["text"] for g in spec["groups"] for w in g["words"]})
        out = subprocess.run([binary("measure"), self.font, *texts], capture_output=True, text=True, check=True).stdout
        m = json.loads(out)
        self.w100, self.cap = m["widths"], m["cap"] / 100

    def box(self, text, size, x, y):
        w = 2 * self.w100[text] * size / 100 * K
        h = 2 * (self.cap + 0.08) * size * K * self.cw / self.ch
        return x - w / 2, x + w / 2, y - h / 2, y + h / 2

    def maps(self, moments):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([binary("wallmap"), self.video, str(MW), str(MH), d, *[f"{t:.3f}" for t in moments]], check=True)
            bright = open(os.path.join(d, "bright.gray"), "rb").read()
            person = open(os.path.join(d, "person.gray"), "rb").read()
        o = self.o
        bad = sat([0 if person[i] else 1.0 if bright[i] > o["bright"] else 0.4 if bright[i] > o["dim"] else 0 for i in range(MW * MH)])
        vis = sat([0 if person[i] else 1 for i in range(MW * MH)])
        return bad, vis

    def words(self, words, bad, vis):
        o = self.o
        best = None
        for factor, penalty in o["shrink"]:
            options = []
            for w in words:
                size = w["size"] * (factor if w.get("shrink", True) else 1)
                half = self.w100[w["text"]] * size / 100 * K
                found = []
                lo, hi = round(o["y_search"][0] * 100), round(o["y_search"][1] * 100)
                for yi in range(lo, hi + 1, 2):
                    y = w["y"] + yi / 100
                    x = -o["margin"] + half
                    while x <= o["margin"] - half + 1e-9:
                        b = self.box(w["text"], size, x, y)
                        bsum, n = area(bad, b)
                        vsum, _ = area(vis, b)
                        hidden = 1 - vsum / n if n else 1
                        c = (4 * (bsum / n if n else 1) + 6 * max(0, hidden - o["hidden_ok"])
                             + o["x_weight"] * abs(x - w["x"]) + o["y_weight"] * abs(y - w["y"]))
                        found.append((c, w["text"], size, round(x, 3), round(y, 3), b))
                        x += 0.02
                if not found:  # wider than the frame at this size: centre it and say so through the cost
                    found.append((20, w["text"], size, 0.0, w["y"], self.box(w["text"], size, 0.0, w["y"])))
                found.sort(key=lambda f: f[0])
                options.append(found[:150])
            beam = [(penalty, [])]
            for i, found in enumerate(options):
                step = o["min_step"] * (words[i - 1]["y"] - words[i]["y"]) if i else 0
                grown = []
                for total, chosen in beam:
                    for f in found:
                        if chosen and f[4] > chosen[-1][4] - step:
                            continue
                        clash = 0
                        for c in chosen:
                            a, b = f[5], c[5]
                            trim = lambda q: (q[0], q[1], q[2] + 0.15 * (q[3] - q[2]), q[3] - 0.15 * (q[3] - q[2]))
                            clash += 40 * overlap(trim(a), trim(b)) / min((a[1] - a[0]) * (a[3] - a[2]), (b[1] - b[0]) * (b[3] - b[2]))
                        grown.append((total + f[0] + clash, chosen + [f]))
                grown.sort(key=lambda g: g[0])
                beam = grown[:80]
            if beam and (best is None or beam[0][0] < best[0]):
                best = beam[0]
        total, chosen = best
        return [dict(text=f[1], size=round(f[2], 2), x=f[3], y=f[4]) for f in chosen], round(total, 2)

    def image_size(self, path):
        out = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", path], capture_output=True, text=True, check=True).stdout
        vals = [int(line.split()[-1]) for line in out.splitlines() if "pixel" in line]
        return vals[0], vals[1]

    def images(self, placed, images, vis):
        o = self.o
        taken = [self.box(w["text"], w["size"], w["x"], w["y"]) for w in placed]
        out = []
        for img in images:
            pw, ph = self.image_size(img["path"])
            fit = min(self.cw / pw, self.ch / ph)  # CapCut fits a photo inside the frame, then scales it
            hx, hy = pw * fit * img["scale"] / self.cw, ph * fit * img["scale"] / self.ch
            best = None
            ylo, yhi = round(o["image_y_range"][0] * 100), round(o["image_y_range"][1] * 100)
            for xi in range(-46, 47, 2):
                for yi in range(ylo, yhi + 1, 2):
                    x, y = xi / 50, yi / 100
                    b = (x - hx, x + hx, y - hy, y + hy)
                    if b[0] < -0.96 or b[1] > 0.96 or b[2] < -0.96 or b[3] > 0.96:
                        continue
                    clash = sum(overlap(b, t) for t in taken) / (4 * hx * hy)
                    vsum, n = area(vis, b)
                    hidden = 1 - vsum / n if n else 1
                    near = min((abs(x - (t[0] + t[1]) / 2) + abs(y - (t[2] + t[3]) / 2) for t in taken), default=0)
                    weight, edge = o["image_edge_pull"]
                    c = 20 * clash + 3 * max(0, hidden - 0.1) + 0.5 * near + weight * max(0, edge - abs(x))
                    if best is None or c < best[0]:
                        best = (c, x, y)
            if best is None:
                raise SystemExit(f"image {img.get('id', img['path'])} does not fit in the frame at scale {img['scale']}")
            out.append({**img, "x": round(best[1], 2), "y": round(best[2], 2)})
            taken.append((best[1] - hx, best[1] + hx, best[2] - hy, best[2] + hy))
        return out

    def place(self, group):
        bad, vis = self.maps(group["moments"])
        words, cost = self.words(group["words"], bad, vis)
        for w in words:
            if " " in w["text"]:
                w["max_font_size"] = round(WRAP / (self.w100[w["text"]] / 100 * K), 1)
        return {**group, "words": words, "images": self.images(words, group.get("images", []), vis), "cost": cost}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("groups")
    ap.add_argument("placed")
    ap.add_argument("--preview", help="folder for one picture per group")
    a = ap.parse_args()
    spec = json.load(open(a.groups))
    placer = Placer(spec)
    groups = []
    for n, g in enumerate(spec["groups"], 1):
        g = placer.place(g)
        groups.append(g)
        print(f"group {n:>3}: cost {g['cost']:5.2f}  " + "  ".join(f"{w['text']}@({w['x']:+.2f},{w['y']:+.2f})" for w in g["words"]))
    json.dump({**spec, "groups": groups}, open(a.placed, "w"), indent=1)
    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        jobs = [dict(video=spec["video"], time=g["moments"][-1], font=spec["font"], cutout=True,
                     out=os.path.join(a.preview, f"group-{n:03d}.png"), texts=g["words"],
                     images=[dict(path=i["path"], x=i["x"], y=i["y"], scale=i["scale"]) for i in g["images"]])
                for n, g in enumerate(groups, 1)]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(jobs, f)
        subprocess.run([binary("preview"), f.name], check=True)
        os.unlink(f.name)


if __name__ == "__main__":
    main()
