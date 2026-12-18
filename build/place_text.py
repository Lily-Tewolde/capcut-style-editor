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

A group keeps its composition: its words move together, as one piece, only as far as they need to, and
shrink together a little (OPTIONS shrink) when nothing fits at full size. Then a single word may nudge or
shrink a little on its own to clear a patch or another word. Every check is made letter by letter, on each
letter's own ink where CapCut draws it, so a patch that catches only the tops of a few letters still counts.
When there is a spot within reach where every letter is clear of bright wall and of the person, the group
goes there. Words never touch each other. Images go in the clearest gap beside the words.

placed.json repeats the groups with x, y and size filled in, plus for each group:
  cost   what still doesn't read: 0 when every letter is clear; 1 or more for each word that touches
         bright wall (or comes within OPTIONS clear_px of it) or hides behind the person more than
         OPTIONS hidden_ok allows; 20 or more when a word is wider than the frame or the words can't
         be kept apart. Dim wall under letters adds to it too.
  moved  how far the words had to move or shrink to get there (0 is exactly where they were suggested)
and for phrases the largest font size that keeps them on one line in CapCut. With --preview, every group
is drawn over its last moment with the person cut out on top (preview.swift), to check by eye.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from swiftbin import binary  # noqa: E402

K = 0.00579        # CapCut: text at font size S, scale 1, is (width at 100pt) x S/100 x K frame widths wide
WRAP = 0.82        # CapCut wraps a line wider than this share of the frame, measured before scale
MW, MH = 108, 192  # resolution of the background maps
STEP = 0.02        # grid the words move on, in CapCut units

OPTIONS = dict(
    margin=0.92,            # keep every letter inside this share of the frame from the centre
    bright=203, dim=179,    # displayed wall brightness (0-255) that washes out white text fully / partly
    clear_px=20,            # keep letters at least this many pixels (of the canvas) away from bright and dim wall
    hidden_ok=0.08,         # share of a word's letters that may sit behind the person before the word counts as lost
    x_search=[-0.6, 0.6],   # how far left or right a group may move from its suggested spots
    y_search=[-0.3, 0.3],   # how far up or down a group may move from its suggested spots
    x_weight=0.5, y_weight=1.5,  # cost of moving a group one CapCut unit across or up and down
    nudge=[0.2, 0.1],       # how far a single word may move on its own, across and up or down, after the group moves
    nudge_weight=3,         # a word moving on its own costs this many times what the group moving costs
    word_gap=0.012,         # words never come closer than this, letter to letter (CapCut units, about 6 px across)
    min_step=0.6,           # each word sits at least this share of the suggested gap below the one before
    shrink=[[1.0, 0.0], [0.92, 0.25], [0.85, 0.6]],  # [size factor, cost of using it], for a group or a single word
    image_y_range=[-0.96, 0.96],
    image_edge_pull=[0.0, 0.0],  # [weight, |x| below which an image is pulled towards the sides]
)
TOUCH = 100        # what a word that doesn't read costs in the search: worse than any move or shrink
MAX_SETTLED = 1500  # group positions tried word by word, nearest first, when no clear spot turns up sooner


def sat(vals):
    t = [[0.0] * (MW + 1) for _ in range(MH + 1)]
    for y in range(MH):
        row = 0.0
        for x in range(MW):
            row += vals[y * MW + x]
            t[y + 1][x + 1] = t[y][x + 1] + row
    return t


def area(t, b):
    """Sum of a map over every cell a box (x0, x1, y0, y1, in CapCut coordinates) touches, and the cell count.
    A box that grazes a cell counts all of it, so an edge of a letter can't slip past a patch between cells."""
    x0, x1, y0, y1 = b
    c0 = max(0, math.floor((x0 + 1) / 2 * MW + 1e-6))
    c1 = min(MW, math.ceil((x1 + 1) / 2 * MW - 1e-6))
    r0 = max(0, math.floor((1 - y1) / 2 * MH + 1e-6))
    r1 = min(MH, math.ceil((1 - y0) / 2 * MH - 1e-6))
    if c1 <= c0 or r1 <= r0:
        return 0.0, 0
    return t[r1][c1] - t[r0][c1] - t[r1][c0] + t[r0][c0], (c1 - c0) * (r1 - r0)


def overlap(a, b):
    return max(0, min(a[1], b[1]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[2], b[2]))


def bounds(rects):
    return min(r[0] for r in rects), max(r[1] for r in rects), min(r[2] for r in rects), max(r[3] for r in rects)


def near(a, b, pad):
    return min(a[1], b[1]) - max(a[0], b[0]) > -pad and min(a[3], b[3]) - max(a[2], b[2]) > -pad


class Word:
    """One word at one size and spot: where its letters' ink sits, and how well they read there."""
    __slots__ = ("size", "x", "y", "letters", "box", "cost", "near", "lost", "clear", "wide")


class Placer:
    def __init__(self, spec):
        self.video, self.font = spec["video"], spec["font"]
        self.cw, self.ch = spec.get("canvas", [1080, 1920])
        self.o = {**OPTIONS, **spec.get("options", {})}
        texts = sorted({w["text"] for g in spec["groups"] for w in g["words"]} | {" "})
        out = subprocess.run([binary("measure"), self.font, *texts], capture_output=True, text=True, check=True).stdout
        m = json.loads(out)
        self.w100 = m["widths"]
        self.mid = (m["ascent"] - m["descent"]) / 2  # CapCut centres the line box, so the baseline sits this far below y
        self.glyphs = {t: m["glyphs"].get(t) or [[0, self.w100[t], 0, m["cap"]]] for t in texts}
        self.pad = (self.o["clear_px"] / (self.cw / 2), self.o["clear_px"] / (self.ch / 2))

    def ink(self, text, size, x, y):
        """Each letter's ink box in CapCut coordinates, for text at this size centred on (x, y) the way CapCut draws it."""
        s = size / 100 * K
        hf, vf = 2 * s, 2 * s * self.cw / self.ch
        ox, by = x - self.w100[text] * hf / 2, y - self.mid * vf
        return [(ox + g[0] * hf, ox + g[1] * hf, by + g[2] * vf, by + g[3] * vf) for g in self.glyphs[text]]

    def maps(self, moments):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([binary("wallmap"), self.video, str(MW), str(MH), d, *[f"{t:.3f}" for t in moments]], check=True)
            bright = open(os.path.join(d, "bright.gray"), "rb").read()
            person = open(os.path.join(d, "person.gray"), "rb").read()
        o = self.o
        n = MW * MH
        return dict(bad=sat([0 if person[i] else 1.0 if bright[i] > o["bright"] else 0.4 if bright[i] > o["dim"] else 0 for i in range(n)]),
                    hot=sat([0 if person[i] else 1 if bright[i] > o["bright"] else 0 for i in range(n)]),
                    vis=sat([0 if person[i] else 1 for i in range(n)]))

    def word(self, text, size, x, y, maps):
        """Measure a word letter by letter: None if any letter leaves the frame."""
        o, (px, py) = self.o, self.pad
        letters = self.ink(text, size, x, y)
        box = bounds(letters)
        if box[0] < -o["margin"] or box[1] > o["margin"] or box[2] < -o["margin"] or box[3] > o["margin"]:
            return None
        near_glare = hot = glare = seen = total = 0
        for r in letters:
            grown = (r[0] - px, r[1] + px, r[2] - py, r[3] + py)  # the letter plus the clear space it needs around it
            near_glare += area(maps["bad"], grown)[0]
            hot += area(maps["hot"], grown)[0]
            glare += area(maps["bad"], r)[0]
            v, t = area(maps["vis"], r)
            seen, total = seen + v, total + t
        hidden = 1 - seen / total if total else 1
        lost = hot > 0 or hidden > o["hidden_ok"]  # on bright wall, or behind the person: either way it doesn't read
        w = Word()
        w.size, w.x, w.y, w.letters, w.box, w.wide = size, x, y, letters, box, False
        w.cost = (1 if lost else 0) + 40 * (glare / total if total else 1) + 40 * max(0, hidden - o["hidden_ok"])
        w.near = 0.5 if near_glare else 0  # dim or bright wall inside the clear space: reads, but not as well
        w.lost, w.clear = lost, near_glare == 0 and not lost
        return w

    def too_wide(self, text, size, y):
        """A word wider than the frame even at its smallest size: centred, and the cost says so."""
        w = Word()
        w.size, w.x, w.y, w.letters = size, 0.0, y, self.ink(text, size, 0.0, y)
        w.box, w.cost, w.near, w.lost, w.clear, w.wide = bounds(w.letters), 20.0, 0, True, False, True
        return w

    def apart(self, a, b):
        """Two words never touch, and two words side by side keep at least a space between them."""
        if a.wide or b.wide:
            return True
        gap = self.o["word_gap"]
        if near(a.box, b.box, gap) and any(near(p, q, gap) for p in a.letters for q in b.letters):
            return False
        A, B = a.box, b.box
        if min(A[3], B[3]) - max(A[2], B[2]) > 0.5 * min(A[3] - A[2], B[3] - B[2]):  # on the same line
            space = 2 * self.w100[" "] * max(a.size, b.size) / 100 * K
            return max(A[0], B[0]) - min(A[1], B[1]) >= space
        return True

    def words(self, words, maps):
        o = self.o
        n = len(words)
        cx, cy = sum(w["x"] for w in words) / n, sum(w["y"] for w in words) / n
        smallest = min(f for f, _ in o["shrink"])
        cache = {}

        def at(i, size, x, y):
            key = (i, round(size, 3), x, y)
            if key not in cache:
                cache[key] = self.word(words[i]["text"], size, x, y, maps)
            return cache[key]

        # 1. the group as one piece: every spot and size it could take, cheapest move first
        groups = []
        xs = range(round(o["x_search"][0] / STEP), round(o["x_search"][1] / STEP) + 1)
        ys = range(round(o["y_search"][0] / STEP), round(o["y_search"][1] / STEP) + 1)
        for k, kpen in o["shrink"]:
            sizes, spans, more = [], [], []
            for w in words:
                size = w["size"] * (k if w.get("shrink", True) else 1)
                for f, fpen in sorted(o["shrink"], reverse=True):  # a word too wide for the frame shrinks alone first
                    if f < 1 and (not w.get("shrink", True) or k * f < smallest - 1e-9):
                        break
                    b = bounds(self.ink(w["text"], size * f, 0, 0))
                    if b[1] - b[0] <= 2 * o["margin"]:
                        size, kpen = size * f, kpen + fpen
                        break
                sizes.append(size)
                spans.append((-o["margin"] - b[0], o["margin"] - b[1]))  # where its centre can go and keep every letter in
                more.append(w.get("shrink", True) and size == w["size"] * k)  # may still shrink alone in step 2
            for xi in xs:
                for yi in ys:
                    dx, dy = xi * STEP, yi * STEP
                    spots, shift = [], 0.0
                    for w, size, (lo, hi), m in zip(words, sizes, spans, more):
                        x, y = cx + k * (w["x"] - cx) + dx, cy + k * (w["y"] - cy) + dy
                        nx = min(max(x, lo), hi) if lo <= hi else None  # a word that would leave the frame slides back in
                        shift += abs(nx - x) if nx is not None else 0
                        spots.append((size, nx if nx is None else round(nx, 3), round(y, 3), m))
                    moved = kpen + o["x_weight"] * abs(dx) + o["y_weight"] * abs(dy) + o["nudge_weight"] * o["x_weight"] * shift
                    groups.append((moved, k, spots))
        groups.sort(key=lambda g: g[0])

        # 2. word by word: the smallest nudge or shrink that leaves every letter clear and apart from the words before it
        nx_, ny_ = round(o["nudge"][0] / STEP), round(o["nudge"][1] / STEP)
        nudges = [(a * STEP, b * STEP) for a in range(-nx_, nx_ + 1) for b in range(-ny_, ny_ + 1)]
        choices = {}
        for k, _ in o["shrink"]:
            for shrinks in (True, False):
                c = [(fpen + o["nudge_weight"] * (o["x_weight"] * abs(ddx) + o["y_weight"] * abs(ddy)), f, ddx, ddy)
                     for f, fpen in o["shrink"] if (shrinks and k * f >= smallest - 1e-9) or f == 1.0
                     for ddx, ddy in nudges]
                choices[k, shrinks] = sorted(c)
        best = None  # (score, total, words): a group with every word readable always beats one without
        for moved, k, spots in groups[:MAX_SETTLED]:
            if best is not None and moved >= best[0]:
                break  # every group position from here on moves further than the best already found
            total, lost, done = moved, False, []
            for i, (size, x, y, shrinks) in enumerate(spots):
                floor = total + (TOUCH if lost else 0)
                if best is not None and floor >= best[0]:
                    break
                step = o["min_step"] * k * (words[i - 1]["y"] - words[i]["y"]) if i else 0
                if x is None:
                    pick = (0, self.too_wide(words[i]["text"], size, y), 0)
                else:
                    pick = None
                    for pen, f, ddx, ddy in choices[k, shrinks]:
                        if best is not None and floor + pen >= best[0]:
                            break
                        if pick is not None and pen >= pick[0]:
                            break  # options come cheapest first: nothing further on can beat the one in hand
                        ny = round(y + ddy, 3)
                        if done and ny > done[-1].y - step:
                            continue  # reading order: each word lower than the one before
                        w = at(i, size * f, round(x + ddx, 3), ny)
                        if w is None or not all(self.apart(w, d) for d in done):
                            continue
                        score = pen + w.cost + w.near + (TOUCH if w.lost else 0)  # this word reading beats a shorter move
                        if pick is None or score < pick[0]:
                            pick = (score, w, pen)
                        if w.clear:
                            break
                    if pick is None:
                        break
                _, w, pen = pick
                total += pen + w.cost + w.near
                lost = lost or w.lost
                done.append(w)
            if len(done) == n:
                score = total + (TOUCH if lost else 0)
                if best is None or score < best[0]:
                    best = (score, total, done)
        crowded = 0
        if best is None:  # nothing keeps the words apart and in the frame: keep the nearest group position and say so
            moved, k, spots = groups[0]
            done = [(at(i, size, x, y) if x is not None else None) or self.too_wide(words[i]["text"], size, y)
                    for i, (size, x, y, _) in enumerate(spots)]
            best = (0, moved + sum(w.cost + w.near for w in done), done)
            crowded = 20
        _, total, done = best
        cost = sum(w.cost for w in done) + crowded
        out = [dict(text=words[i]["text"], size=round(w.size, 2), x=w.x, y=w.y) for i, w in enumerate(done)]
        return out, round(cost, 2), round(total - sum(w.cost + w.near for w in done), 2)

    def image_size(self, path):
        out = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", path], capture_output=True, text=True, check=True).stdout
        vals = [int(line.split()[-1]) for line in out.splitlines() if "pixel" in line]
        return vals[0], vals[1]

    def images(self, placed, images, vis):
        o = self.o
        gap = o["word_gap"]
        letters = [(r[0] - gap, r[1] + gap, r[2] - gap, r[3] + gap) for w in placed for r in self.ink(w["text"], w["size"], w["x"], w["y"])]
        words = [bounds(self.ink(w["text"], w["size"], w["x"], w["y"])) for w in placed]
        taken = []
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
                    clash = (sum(overlap(b, r) for r in letters) + sum(overlap(b, t) for t in taken)) / (4 * hx * hy)
                    vsum, n = area(vis, b)
                    hidden = 1 - vsum / n if n else 1
                    close = min((abs(x - (t[0] + t[1]) / 2) + abs(y - (t[2] + t[3]) / 2) for t in words + taken), default=0)
                    weight, edge = o["image_edge_pull"]
                    c = 20 * clash + 3 * max(0, hidden - 0.1) + 0.5 * close + weight * max(0, edge - abs(x))
                    if best is None or c < best[0]:
                        best = (c, x, y)
            if best is None:
                raise SystemExit(f"image {img.get('id', img['path'])} does not fit in the frame at scale {img['scale']}")
            out.append({**img, "x": round(best[1], 2), "y": round(best[2], 2)})
            taken.append((best[1] - hx, best[1] + hx, best[2] - hy, best[2] + hy))
        return out

    def place(self, group):
        maps = self.maps(group["moments"])
        words, cost, moved = self.words(group["words"], maps)
        for w in words:
            if " " in w["text"]:
                w["max_font_size"] = round(WRAP / (self.w100[w["text"]] / 100 * K), 1)
        return {**group, "words": words, "images": self.images(words, group.get("images", []), maps["vis"]),
                "cost": cost, "moved": moved}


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
        print(f"group {n:>3}: cost {g['cost']:5.2f}  moved {g['moved']:4.2f}  "
              + "  ".join(f"{w['text']}@({w['x']:+.2f},{w['y']:+.2f})" for w in g["words"]))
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
