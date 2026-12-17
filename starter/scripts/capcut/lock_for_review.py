"""lock_for_review.py <in timeline.json> <out timeline.json> [--editable captions,big-*,images*]

Before I go into CapCut: every layer is locked except the ones I want to move myself (by default the captions, the
big text and the picture layers), so I can't knock anything else out of place. Tracks are matched by the names my
build gives them; a name ending in * matches anything that starts with it. Prints what it locked and unlocked. Run it
as the last step of every write, on the same new timeline that goes into all five timeline files.
"""
import argparse
import json

LOCKED, UNLOCKED = 4, 0  # CapCut's track "attribute" values

p = argparse.ArgumentParser()
p.add_argument("src")
p.add_argument("out")
p.add_argument("--editable", default="captions,big-*,images*",
               help="comma-separated track names that stay movable; a trailing * matches a prefix")
a = p.parse_args()
patterns = [x.strip() for x in a.editable.split(",") if x.strip()]


def editable(name):
    return any(name.startswith(pt[:-1]) if pt.endswith("*") else name == pt for pt in patterns)


d = json.load(open(a.src))
changed = []
for t in d["tracks"]:
    name = t.get("name") or t["type"]
    want = UNLOCKED if editable(name) else LOCKED
    if t.get("attribute", 0) != want:
        changed.append(f"{'unlocked' if want == UNLOCKED else 'locked'} {name}")
    t["attribute"] = want
open_tracks = [t.get("name") or t["type"] for t in d["tracks"] if t["attribute"] == UNLOCKED]
assert open_tracks, f"no track matches --editable {a.editable}: check the track names your build gives"
json.dump(d, open(a.out, "w"), ensure_ascii=False, separators=(",", ":"))
print("\n".join(changed) or "locks already as they should be")
print("editable in CapCut:", ", ".join(open_tracks))
