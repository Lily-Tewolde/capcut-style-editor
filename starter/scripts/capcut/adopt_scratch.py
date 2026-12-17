"""adopt_scratch.py <scratch draft> <draft> <out timeline.json>

The middle of rebuilding a draft's timeline in place (rebuild_in_place.md), when the cuts changed: the timeline a
scratch compile made (`capcut compile <spec> --out <scratch>`, then `capcut migrate`) becomes the draft's.

1. Copies any media file in the scratch's assets/ that the draft's assets/ doesn't have yet (same relative path).
   A file with the same name but a different size stops it: rename one of them in the spec.
2. Rewrites the scratch folder's paths in the timeline to the draft's folder, and keeps the draft's own id.
3. Checks every video and audio file the timeline plays is there (CapCut library sounds point at CapCut's cache and
   are listed, not fatal).
4. Writes the result to <out timeline.json> in a work folder, not into the draft. Then fix_meta.py, masks
   (attach_masks.py), restyle, order_tracks.py, lock_for_review.py and write_timeline.py, in that order.

Copying media is a write into the draft, so CapCut has to be closed. Standard library only.
"""
import argparse
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline_lib as tl  # noqa: E402
import write_timeline as wt  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("scratch")
    p.add_argument("draft")
    p.add_argument("out")
    a = p.parse_args()
    scratch, draft = os.path.abspath(a.scratch), os.path.abspath(a.draft)
    for f in (scratch, draft):
        if not wt.is_draft(f):
            tl.die(f"{f} isn't a CapCut draft folder")
    if scratch == draft:
        tl.die("the scratch compile and the draft are the same folder")
    src = wt.latest_copy(scratch)
    d = tl.load(src)

    # 1. new media into the draft
    plan, clash = [], []
    for root, _, files in os.walk(os.path.join(scratch, "assets")):
        for f in files:
            if f.startswith("."):
                continue
            s = os.path.join(root, f)
            dst = os.path.join(draft, os.path.relpath(s, scratch))
            if not os.path.exists(dst):
                plan.append((s, dst))
            elif os.path.getsize(dst) != os.path.getsize(s):
                clash.append(os.path.relpath(s, scratch))
    if clash:
        tl.die("these files are in both drafts with different sizes, so one would replace the other: "
               + ", ".join(clash[:5]) + ". Give the new one another name in the spec")
    if plan:
        wt.require_closed()
    for s, dst in plan:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(s, dst)

    # 2. paths and id
    forms = sorted({os.path.realpath(scratch), scratch, a.scratch.rstrip("/")}, key=len, reverse=True)

    def repoint(x):
        if isinstance(x, dict):
            for k, v in x.items():
                x[k] = repoint(v)
        elif isinstance(x, list):
            for i, v in enumerate(x):
                x[i] = repoint(v)
        elif isinstance(x, str):
            for form in forms:
                x = x.replace(form, draft)
        return x
    repoint(d)
    did = wt.draft_id(draft)
    if did:
        d["id"] = did

    # 3. every file there
    gone = wt.missing_media(d, draft)
    inside = [g for g in gone if g.startswith(draft + os.sep)]
    if inside:
        tl.die(f"{len(inside)} files the timeline plays aren't in the draft: {inside[:3]}")
    tl.save(d, a.out, src)
    print(f"{len(plan)} new media files copied into the draft; paths point at the draft; draft id {did} kept; "
          f"{len(d['tracks'])} tracks. Written to {a.out}")
    if gone:
        print(f"{len(gone)} files outside the draft aren't on this computer (CapCut library sounds are expected): "
              + ", ".join(os.path.basename(g) for g in gone[:6]))


if __name__ == "__main__":
    main()
