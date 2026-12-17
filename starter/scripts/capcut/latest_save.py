"""latest_save.py <draft> <out timeline.json>

Copies my latest save of a draft's timeline into a work file, so the timeline scripts here can work on it: whichever
of the timeline copies CapCut wrote last (usually Timelines/<id>/draft_info.json in CapCut 9). Only reads the
draft. It says which file it took, and warns if the copies differ, since then the newest one is my latest save and
the others are stale. Take it with CapCut closed, so the save is finished. Standard library only.
"""
import hashlib
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import write_timeline as wt  # noqa: E402

if len(sys.argv) != 3:
    sys.exit(__doc__)
draft, out = os.path.abspath(sys.argv[1]), sys.argv[2]
if not wt.is_draft(draft):
    wt.die(f"{sys.argv[1]} isn't a CapCut draft folder")
if os.path.abspath(out).startswith(draft + os.sep):
    wt.die("write the copy to a work folder, not into the draft")
if wt.capcut_open():
    print("note: CapCut is open, so its latest save may not be on disk yet", file=sys.stderr)
src = wt.latest_copy(draft)
shutil.copy2(src, out)


def digest(p):
    import json
    d = json.load(open(p, encoding="utf-8"))
    d.pop("id", None)
    return hashlib.sha1(json.dumps(d, sort_keys=True).encode()).hexdigest()


kinds = {p: digest(p) for p in wt.timeline_copies(draft)}
differ = [os.path.relpath(p, draft) for p, h in kinds.items() if h != kinds[src]]
print(f"{os.path.relpath(src, draft)} -> {out}")
if differ:
    print(f"note: these copies differ from it (older saves or a write that missed them): {', '.join(differ)}")
