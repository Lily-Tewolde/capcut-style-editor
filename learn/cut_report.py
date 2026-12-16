"""What a creator cut from a raw recording, measured against its word-timed transcript.

Usage: python3 -I cut_report.py <capcut-project-dir> <transcript.whisper.json> [examples]

Reads the project (never writes it), finds the raw-clip pieces kept on the main
timeline (following compound clips), lines them up with the transcript from
scripts/transcribe.sh, and reports:
  - how much of the recording was kept,
  - how many removed words were said again in a kept take (retakes, restarts),
  - how many were never kept (condensing),
  - whether any "um"/"uh" survived.
With [examples] > 0 it prints that many never-kept passages for reading
locally. Never paste them into a repo.
"""

import json
import os
import re
import sys

STOP = set(
    "the a an and or but so to of in on for with is it its it's that this i i'm im you your my me we our "
    "they them be are was were have has had do does just like really very also as at by from about can will "
    "would oh gosh um uh yeah okay".split()
)


def seconds(us):
    return (us or 0) / 1e6


def kept_pieces(doc):
    """Raw-clip source ranges on the main track, in timeline order."""
    out = []

    def walk(d, depth):
        videos = {m["id"]: m for m in d["materials"].get("videos", [])}
        drafts = {m["id"]: m for m in d["materials"].get("drafts", [])}
        if not d["tracks"]:
            return
        for seg in sorted(d["tracks"][0]["segments"], key=lambda q: q["target_timerange"]["start"]):
            m = videos.get(seg.get("material_id"), {})
            nested = [drafts[r] for r in seg.get("extra_material_refs", []) if r in drafts]
            if re.search(r"IMG_\d{4}", m.get("path", "")):
                a = seconds(seg["source_timerange"]["start"])
                out.append((a, a + seconds(seg["source_timerange"]["duration"])))
            elif nested and depth < 3:
                walk(nested[0]["draft"], depth + 1)

    walk(doc, 0)
    unique = []
    for p in out:
        if p not in unique:
            unique.append(p)
    return unique


def words(transcript):
    """(word, start, end) from whisper.cpp full JSON, preferring DTW start times."""
    ws = []
    for seg in transcript["transcription"]:
        for t in seg.get("tokens", []):
            txt = t["text"]
            if txt.startswith("[_") or not txt.strip():
                continue
            start, end = t["offsets"]["from"] / 1000, t["offsets"]["to"] / 1000
            if t.get("t_dtw", -1) >= 0:
                start = max(start, t["t_dtw"] / 100 - 0.05)
            if txt.startswith(" ") or not ws:
                ws.append([txt.strip(), start, end])
            else:
                ws[-1][0] += txt
                ws[-1][2] = end
    return [tuple(w) for w in ws]


def norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower())


def report(project, transcript_path, examples=0):
    doc = json.load(open(os.path.join(project, "template-2.tmp"), encoding="utf-8"))
    pieces = kept_pieces(doc)
    ws = words(json.load(open(transcript_path, encoding="utf-8")))

    def kept(w):
        mid = (w[1] + w[2]) / 2
        return any(a - 0.05 <= mid <= b + 0.05 for a, b in pieces)

    kept_idx = [i for i, w in enumerate(ws) if kept(w)]
    kept_set = set(kept_idx)
    first, last = min(a for a, _ in pieces), max(b for _, b in pieces)
    removed = [i for i, w in enumerate(ws) if i not in kept_set and first - 0.2 <= w[1] <= last + 0.2]

    def content(i):
        t = norm(ws[i][0])
        return t and t not in STOP and len(t) > 2

    said_again, never = 0, []
    for i in removed:
        if not content(i):
            continue
        t = norm(ws[i][0])
        if any(norm(ws[k][0]) == t for k in kept_idx if abs(ws[k][1] - ws[i][1]) < 45):
            said_again += 1
        else:
            never.append(i)
    total = said_again + len(never)
    fillers = sum(1 for i in kept_idx if norm(ws[i][0]) in {"um", "uh", "erm"})

    print(f"words in recording: {len(ws)}; kept {len(kept_idx)} ({len(kept_idx) / max(1, len(ws)):.0%})")
    print(f"removed content words: {total}; said again in a kept take within 45s: {said_again} "
          f"({said_again / max(1, total):.0%}); never kept: {len(never)} ({len(never) / max(1, total):.0%})")
    print(f"um/uh kept: {fillers}")

    if examples:
        groups, cur = [], []
        for i in never:
            if cur and i - cur[-1] > 4:
                groups.append(cur)
                cur = []
            cur.append(i)
        if cur:
            groups.append(cur)
        for g in sorted(groups, key=len, reverse=True)[:examples]:
            a, b = g[0], g[-1]
            print("   never kept: ..." + " ".join(ws[j][0] for j in range(max(0, a - 3), min(len(ws), b + 4)))[:200] + "...")


if __name__ == "__main__":
    report(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 0)
