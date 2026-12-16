"""Measure where titles, images and captions sit relative to the creator's head (read only).

Usage: python3 -I placement.py <capcut-project-dir> <raw-clip> <work-dir>
Walks the timeline, maps each element's on-screen moment back to the raw clip,
extracts that frame, finds face and person outline with Apple Vision, and
reports positions relative to the head. Nothing in the project is written.
"""
import json
import os
import re
import subprocess
import sys
import statistics as st

project, raw, out = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(out, exist_ok=True)
doc = json.load(open(os.path.join(project, "template-2.tmp"), encoding="utf-8"))


def s(x):
    return (x or 0) / 1e6


def index(d):
    idx = {}
    for kind, arr in d["materials"].items():
        if isinstance(arr, list):
            for x in arr:
                if isinstance(x, dict) and "id" in x:
                    idx[x["id"]] = (kind, x)
    return idx


# ---- main time -> raw source time, with the footage scale on the way
def footage_at(T):
    def walk(d, t, scale, depth):
        idx = index(d)
        drafts = {m["id"]: m for m in d["materials"].get("drafts", [])}
        for sg in d["tracks"][0]["segments"] if d["tracks"] else []:
            a = s(sg["target_timerange"]["start"])
            b = a + s(sg["target_timerange"]["duration"])
            if not (a <= t < b):
                continue
            k, m = idx.get(sg["material_id"], ("?", {}))
            sc = scale * (sg.get("clip") or {}).get("scale", {}).get("x", 1)
            src = s(sg["source_timerange"]["start"]) + (t - a) if sg.get("source_timerange") else t - a
            sub = [drafts[r] for r in sg.get("extra_material_refs", []) if r in drafts]
            if re.search(r"IMG_\d{4}", m.get("path", "")):
                return src, sc
            if sub and depth < 3:
                return walk(sub[0]["draft"], src, sc, depth + 1)
        return None

    return walk(doc, T, 1.0, 0)


# ---- the cut-out track (background removal) on the top level
idx0 = index(doc)
cutout_track = None
for ti, t in enumerate(doc["tracks"]):
    for sg in t["segments"]:
        k, m = idx0.get(sg["material_id"], ("?", {}))
        mt = m.get("matting") if k == "videos" else None
        if isinstance(mt, dict) and mt.get("flag"):
            cutout_track = ti
            break


# ---- every visual element with its global time, layer and position
elements = []


def collect(d, offset, top_track, depth):
    idx = index(d)
    drafts = {m["id"]: m for m in d["materials"].get("drafts", [])}
    for ti, t in enumerate(d["tracks"]):
        tt = top_track if depth else ti
        for sg in t["segments"]:
            k, m = idx.get(sg["material_id"], ("?", {}))
            start = offset + s(sg["target_timerange"]["start"])
            dur = s(sg["target_timerange"]["duration"])
            sub = [drafts[r] for r in sg.get("extra_material_refs", []) if r in drafts]
            if sub and depth < 3 and t["type"] == "video" and not (depth == 0 and ti == 0):
                src = s(sg["source_timerange"]["start"]) if sg.get("source_timerange") else 0
                collect(sub[0]["draft"], start - src, tt, depth + 1)
                continue
            if depth == 0 and ti == 0:
                continue
            if tt == cutout_track:
                continue  # the cut-out copy of the creator, not an overlay
            cl = sg.get("clip") or {}
            kind = None
            if k == "texts":
                kind = "title"
                try:
                    c = json.loads(m["content"])
                    text, size = c["text"], (c.get("styles") or [{}])[0].get("size")
                except Exception:
                    text, size = "", None
            elif k == "text_templates":
                kind, text, size = "caption", "", None
            elif k == "videos" and m.get("type") == "photo":
                kind, text, size = "image", os.path.basename(m.get("path", "")), None
            elif k == "videos" and not re.search(r"IMG_\d{4}", m.get("path", "")) and not (m.get("matting") or {}).get("flag"):
                kind, text, size = "broll", os.path.basename(m.get("path", "")), None
            if not kind:
                continue
            if kind == "caption" or t.get("flag") == 1:
                kind = "caption"
            x = cl.get("transform", {}).get("x", 0)
            y = cl.get("transform", {}).get("y", 0)
            layer = "behind" if cutout_track is not None and tt < cutout_track else "front"
            elements.append(dict(kind=kind, start=start, dur=dur, x=x, y=y, scale=cl.get("scale", {}).get("x", 1),
                                 size=size, text=text[:30], layer=layer, track=tt))


collect(doc, 0.0, None, 0)

# ---- frames at each element's midpoint
jobs = {}
for e in elements:
    mid = e["start"] + min(e["dur"], 2) / 2
    hit = footage_at(mid)
    if not hit:
        e["src"] = None
        continue
    src, scale = hit
    key = round(src, 1)
    e["src"], e["footage_scale"] = key, scale
    jobs[key] = os.path.join(out, f"f{key:08.1f}.png")
for key, path in jobs.items():
    if not os.path.exists(path):
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(key), "-i", raw, "-frames:v", "1",
                        "-vf", "scale=540:960", path], check=False)
paths = [p for p in jobs.values() if os.path.exists(p)]
vision = {}
here = os.path.dirname(os.path.abspath(__file__))
for i in range(0, len(paths), 40):
    r = subprocess.run(["swift", os.path.join(here, "headpos.swift"), *paths[i:i + 40]], capture_output=True, text=True)
    for line in r.stdout.splitlines():
        try:
            o = json.loads(line)
            vision[o["image"]] = o
        except Exception:
            pass

# ---- relate each element to the head, in canvas coordinates (0..1, top-left)
rows = []
for e in elements:
    if e.get("src") is None:
        continue
    v = vision.get(jobs[e["src"]])
    if not v or not v["faces"]:
        continue
    fx, fy, fw, fh = max(v["faces"], key=lambda f: f[2] * f[3])
    sc = e["footage_scale"]
    cx = 0.5 + (fx + fw / 2 - 0.5) * sc
    cy = 0.5 + (fy + fh / 2 - 0.5) * sc
    w, h = fw * sc, fh * sc
    ax, ay = (1 + e["x"]) / 2, (1 - e["y"]) / 2
    # person outline: top of head row and whether the anchor is on the creator
    mask = v["mask"]

    def on_creator(px, py):
        gx = int((0.5 + (px - 0.5) / sc) * 54)
        gy = int((0.5 + (py - 0.5) / sc) * 96)
        return 0 <= gx < 54 and 0 <= gy < 96 and mask[gy][gx] == "1"

    top_rows = [i for i, r in enumerate(mask) if "1" in r]
    head_top = 0.5 + ((top_rows[0] / 96 if top_rows else fy) - 0.5) * sc
    rows.append(dict(e, face_cx=cx, face_cy=cy, face_w=w, face_h=h, head_top=head_top, ax=ax, ay=ay,
                     dx_faces=(ax - cx) / w, dy_faces=(ay - cy) / h, on_creator=on_creator(ax, ay)))

json.dump(rows, open(os.path.join(out, "placement.json"), "w"), indent=1)


def band(r):
    if r["ay"] < r["head_top"]:
        return "above head"
    if r["ay"] <= r["face_cy"] + r["face_h"] / 2:
        return "head height, " + ("beside head" if abs(r["dx_faces"]) > 0.75 else "over head/face")
    if r["ay"] <= r["face_cy"] + 2.5 * r["face_h"]:
        return "neck/shoulders"
    return "chest and below"


print(f"cut-out track: {cutout_track}; elements measured: {len(rows)} of {len(elements)}")
faces = [(r["face_cx"], r["face_cy"], r["face_w"], r["face_h"], r["head_top"]) for r in rows]
if faces:
    print("face (canvas 0..1, top-left): centre x %.2f y %.2f, width %.2f, height %.2f; top of head y %.2f" % tuple(
        st.median(f[i] for f in faces) for i in range(5)))
for kind in ("title", "image", "broll", "caption"):
    rs = [r for r in rows if r["kind"] == kind]
    if not rs:
        continue
    bands = {}
    for r in rs:
        bands[band(r)] = bands.get(band(r), 0) + 1
    layers = {}
    for r in rs:
        layers[r["layer"]] = layers.get(r["layer"], 0) + 1
    print(f"{kind}: {len(rs)} | layer {layers} | anchor on the creator: {sum(r['on_creator'] for r in rs)} | {bands}")
    print(f"   anchor y median {st.median(r['ay'] for r in rs):.2f} (range {min(r['ay'] for r in rs):.2f}-{max(r['ay'] for r in rs):.2f}); "
          f"x median {st.median(r['ax'] for r in rs):.2f}; offset from face centre in face-heights: dy median {st.median(r['dy_faces'] for r in rs):.1f}")
