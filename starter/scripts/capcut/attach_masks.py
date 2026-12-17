"""attach_masks.py <in timeline.json> <out timeline.json> <draft> <mask folder> --track <name> --template <draft or timeline.json>
                [--template-track <name>] [--hash <hex>]

My cut-out, ready when the draft opens. CapCut only cuts me out when the cut-out clips have its mask cache;
switching background removal on isn't enough. This puts a mask cache I made (scripts/vision/matte.swift writes
CapCut's format: mask/, maskinfo/, mocf and matting_result.json) into the draft and points the cut-out clips at it.

1. Copies <mask folder> (or the folder above it, if I give its mask/ folder) into <draft>/matting/<hash>/2. The hash
   is new each time unless --hash names one; an existing folder is never written over. CapCut has to be closed.
2. Every clip on the --track track(s) (a trailing * matches a prefix) gets a matting record copied from a draft that
   already opens with masks (--template: a draft folder or a timeline JSON; the first clip whose matting has flag 3,
   on --template-track if given), pointed at the new folder, with its own new matting id. All the clips share the one
   mask folder, since they all play the same footage.
3. A cut-out clip that shares its material with a clip on another track (the footage, say) gets its own copy of the
   material first, so only the cut-out is cut out.
4. Checks the masks cover every source range the cut-out clips play (matting_result.json's time ranges). CapCut
   fills in missing frames itself, slowly, so gaps are reported, not fatal.

Writes a new timeline (never into the draft): write it into the draft with write_timeline.py. Check one mask over
its real frame before handing the draft over (capcut-notes.md > A cut-out of me). Standard library only.
"""
import argparse
import copy
import json
import os
import shutil
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline_lib as tl  # noqa: E402
import write_timeline as wt  # noqa: E402

NEEDED = ("mask", "maskinfo", "mocf", "matting_result.json")


def template_matting(path, track=None):
    d = json.load(open(wt.latest_copy(path) if os.path.isdir(path) else path, encoding="utf-8"))
    mats = {m["id"]: m for m in d["materials"].get("videos", [])}
    for t in d["tracks"]:
        if track and tl.name_of(t) != track:
            continue
        for s in t["segments"]:
            mt = mats.get(s.get("material_id"), {}).get("matting") or {}
            if mt.get("flag") == 3 and mt.get("path"):
                return copy.deepcopy(mt)
    tl.die(f"no clip in {path}" + (f" on track {track}" if track else "") + " has a mask cache (matting flag 3): "
           "give a draft that opens with my cut-out")


def covered(ranges, a, b, slack):
    """Seconds of a..b (microseconds) that no range covers."""
    gaps, t = 0, a
    for r0, r1 in sorted(ranges):
        if r1 < t - slack:
            continue
        if r0 > t + slack:
            gaps += min(r0, b) - t
        t = max(t, r1)
        if t >= b - slack:
            break
    if t < b - slack:
        gaps += b - t
    return max(0, gaps) / 1e6


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("src")
    p.add_argument("out")
    p.add_argument("draft")
    p.add_argument("masks")
    p.add_argument("--track", required=True)
    p.add_argument("--template", required=True)
    p.add_argument("--template-track")
    p.add_argument("--hash")
    a = p.parse_args()
    draft = os.path.abspath(a.draft)
    if not wt.is_draft(draft):
        tl.die(f"{a.draft} isn't a CapCut draft folder")
    masks = a.masks.rstrip("/")
    if os.path.basename(masks) == "mask" and not os.path.isdir(os.path.join(masks, "mask")):
        masks = os.path.dirname(masks)
    lacking = [n for n in NEEDED if not os.path.exists(os.path.join(masks, n))]
    if lacking:
        tl.die(f"{masks} isn't a CapCut mask folder: no {', '.join(lacking)} (scripts/vision/matte.swift writes all four)")
    frames = len(os.listdir(os.path.join(masks, "mask")))
    ranges = [(r["start"], r["end"]) for r in json.load(open(os.path.join(masks, "matting_result.json")))
              .get("result_time_range", [])]

    d = tl.load(a.src)
    fits = tl.matcher(a.track)
    cut_tracks = [t for t in d["tracks"] if fits(tl.name_of(t))]
    if not cut_tracks or not any(t["segments"] for t in cut_tracks):
        tl.die(f"no clips on a track named {a.track}")
    if any(t["type"] != "video" for t in cut_tracks):
        tl.die(f"{a.track} matches a track that isn't video")
    tmpl = template_matting(a.template, a.template_track)

    wt.require_closed()
    h = a.hash or uuid.uuid4().hex
    dst = os.path.join(draft, "matting", h, "2")
    if os.path.exists(dst):
        tl.die(f"{dst} already exists: give another --hash, or leave it out for a new one")
    shutil.copytree(masks, dst)
    token = tl.PLACEHOLDER_RE.match(tmpl["path"])
    folder = f"{(token.group(1) if token else draft)}/matting/{h}"

    vids = d["materials"]["videos"]
    mats = {m["id"]: m for m in vids}
    cut_ids = {id(t) for t in cut_tracks}
    elsewhere = {s["material_id"] for t in d["tracks"] if id(t) not in cut_ids for s in t["segments"]}
    cloned, gaps, fps = 0, [], tl.fps(d)
    for t in cut_tracks:
        for s in t["segments"]:
            m = mats[s["material_id"]]
            if m["id"] in elsewhere:
                m = copy.deepcopy(m)
                m["id"] = tl.new_id()
                vids.append(m)
                mats[m["id"]] = m
                s["material_id"] = m["id"]
                cloned += 1
            mt = copy.deepcopy(tmpl)
            mt["path"] = folder
            mt["custom_matting_id"] = tl.new_id()
            m["matting"] = mt
            src = s.get("source_timerange") or {}
            if src:
                a0, a1 = src["start"], src["start"] + src["duration"]
                miss = covered(ranges, a0, a1, 1_000_000 / fps)
                if miss > 0:
                    gaps.append(f"{tl.name_of(t)} @ {tl.secs(tl.start_of(s))}: {miss:.2f} s of source "
                                f"{a0 / 1e6:.2f}-{a1 / 1e6:.2f} has no masks")
    tl.save(d, a.out, a.src)
    n = sum(len(t["segments"]) for t in cut_tracks)
    print(f"masks: {frames} frames into matting/{h}/2; {n} cut-out clips point at them (flag 3, each its own "
          f"matting id)" + (f"; {cloned} clips got their own copy of a material shared with another track" if cloned
                            else ""))
    if gaps:
        print("not covered by the masks (CapCut fills these in itself when the draft opens, slowly):")
        for g in gaps:
            print("  " + g)
    else:
        print("the masks cover every source range the cut-out plays")


if __name__ == "__main__":
    main()
