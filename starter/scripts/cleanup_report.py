"""cleanup_report.py <draft folder> [other folder ...]

End-of-session cleanup, report only: it never deletes or moves anything. Lists what could go, so I can say yes or no
before anything is moved to the Trash.

1. Files in the draft's assets/ that nothing on the timeline uses (old versions, swapped pictures).
2. Files in the other folders (a video's work folder, the session's temporary folder) that are byte-identical copies
   of a file the draft uses: the draft keeps its own copy, so these are duplicates.
3. The size of each other folder, biggest items first, for anything else worth a look.

The timeline is read from the draft's newest timeline file (CapCut's last save or my last write).
Never point it at my content folders or my other CapCut projects: those are read only.
"""
import hashlib
import json
import os
import sys

draft = os.path.abspath(sys.argv[1])
others = [os.path.abspath(p) for p in sys.argv[2:]]


def size(p):
    if os.path.isfile(p):
        return os.path.getsize(p)
    total = 0
    for root, _, files in os.walk(p):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def gb(n):
    return f"{n / 1e9:6.2f} GB"


def digest(p, cache={}):
    if p not in cache:
        h = hashlib.sha1()
        with open(p, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        cache[p] = h.hexdigest()
    return cache[p]


# the newest timeline file is CapCut's (or my) last save
candidates = [os.path.join(draft, f) for f in ("template-2.tmp", "draft_info.json", "draft_content.json")]
timeline = max((c for c in candidates if os.path.exists(c)), key=os.path.getmtime)
d = json.load(open(timeline))
on_timeline = {s["material_id"] for t in d["tracks"] for s in t["segments"]}


def resolve(path):
    if path.startswith("##_draftpath_placeholder_"):
        return draft + path[path.index("_##") + 3:]
    return path


used = set()
for kind in ("videos", "audios"):
    for m in d["materials"].get(kind, []):
        if m["id"] in on_timeline and m.get("path"):
            used.add(os.path.realpath(resolve(m["path"])))

print(f"Draft: {os.path.basename(draft)}  ({gb(size(draft)).strip()}; timeline read from {os.path.basename(timeline)})")
print("\n1. In the draft but not on the timeline:")
unused_total = 0
for root, _, files in os.walk(os.path.join(draft, "assets")):
    for f in sorted(files):
        p = os.path.join(root, f)
        if os.path.realpath(p) not in used and not f.startswith("."):
            unused_total += os.path.getsize(p)
            print(f"   {gb(os.path.getsize(p))}  {os.path.relpath(p, draft)}")
print(f"   total {gb(unused_total).strip()}")

used_by_size = {}
for p in used:
    if os.path.isfile(p) and p.startswith(draft):
        used_by_size.setdefault(os.path.getsize(p), []).append(p)

for folder in others:
    print(f"\n2. Copies of the draft's files in {os.path.basename(folder)}:")
    dup_total = 0
    for root, _, files in os.walk(folder):
        for f in files:
            p = os.path.join(root, f)
            try:
                n = os.path.getsize(p)
            except OSError:
                continue
            if n < 1_000_000 or n not in used_by_size:
                continue
            if any(digest(p) == digest(q) for q in used_by_size[n]):
                dup_total += n
                print(f"   {gb(n)}  {os.path.relpath(p, folder)}")
    print(f"   total {gb(dup_total).strip()}")
    print(f"3. Biggest items in {os.path.basename(folder)} ({gb(size(folder)).strip()} in all):")
    items = sorted(((size(os.path.join(folder, x)), x) for x in os.listdir(folder)), reverse=True)[:8]
    for n, x in items:
        print(f"   {gb(n)}  {x}")
