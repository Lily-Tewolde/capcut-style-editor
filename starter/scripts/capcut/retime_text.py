"""retime_text.py <in timeline.json> <out timeline.json> <moves.json> [--with <tracks>]

Moves words on screen to new times, usually onto the frame I start saying them (onsets measured from the loudness,
since whisper's times run late). Each word can keep its end, keep its length, end where the next word on its track
starts, or end at a time I give, and a new beat can clear whatever was still up from the last one. Sounds and pictures
that came in on the same frame as a word can move with it. Never touches the draft: it reads CapCut's latest save and
writes a new timeline.

moves.json, a list:
  [{"text": "Hello",       which text: its words exactly (or "id": "<segment id>")
    "track": "big-*",      optional: only on these tracks (a trailing * matches a prefix)
    "near": 41.5,          optional: its current start in seconds, when the same words appear more than once
    "start": 41.37,        the new start, in seconds (snapped to the nearest frame); or "start_frame": 1241
    "end": "keep",         optional: "keep" (default, the end stays where it is), "length" (keeps its length),
                           "next" (ends where the next clip on its track starts, after all the moves; the end of the
                           video if none), or a time in seconds; or "end_frame": 1271
    "clear": "big-*"}]     optional: anything on these tracks still on screen when this word comes in, and which came
                           in before it, ends on that frame (a new beat clears the old one). Never shortens a clip
                           moved in the same run.

--with <tracks>  clips on these tracks (e.g. sounds-*,images*) that start on the same frame as a word's old start
                 move with it by the same amount. A sound keeps its length; a picture (a photo clip) follows the word's
                 end rule; a video clip keeps its length. If a moved sound now overlaps another clip on its track,
                 it moves to the first free track of the same family (sounds-1, sounds-2, ...), made if needed.

Every move is printed with its old and new times. If moved text would overlap another clip on its track, nothing is
written and the clash is listed. Then: write the new timeline into all five timeline files with CapCut closed and
lint, and print the word-by-word table (capcut texts) to check it.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline_lib as tl  # noqa: E402

p = argparse.ArgumentParser(description="Move text segments to new start times.")
p.add_argument("src", help="CapCut's latest save, as a timeline JSON")
p.add_argument("out", help="the new timeline JSON (not inside a draft)")
p.add_argument("moves", help="moves.json (shape in this script's docstring)")
p.add_argument("--with", dest="with_tracks", help="tracks whose clips move with a word that starts on the same frame")
a = p.parse_args()

d = tl.load(a.src)
where = tl.index(d)
half_frame = 500_000 / tl.fps(d)
try:
    moves = json.load(open(a.moves, encoding="utf-8"))
except (OSError, json.JSONDecodeError) as e:
    tl.die(f"can't read {a.moves}: {e}")
if not isinstance(moves, list) or not moves:
    tl.die(f"{a.moves} should be a list of moves")


def text_of(s):
    try:
        return json.loads(tl.record(d, where, s["material_id"])["content"]).get("text", "")
    except (KeyError, StopIteration, TypeError, ValueError):
        return ""


texts = [(t, s) for t in d["tracks"] if t["type"] == "text" for s in t["segments"]]


def select(n, mv):
    if "id" in mv:
        hits = [(t, s) for t, s in texts if s["id"] == mv["id"]]
    elif "text" in mv:
        ok = tl.matcher(mv["track"]) if mv.get("track") else (lambda _: True)
        exact = [(t, s) for t, s in texts if ok(tl.name_of(t)) and text_of(s) == mv["text"]]
        hits = exact or [(t, s) for t, s in texts if ok(tl.name_of(t))
                         and text_of(s).strip().casefold() == str(mv["text"]).strip().casefold()]
        if "near" in mv and hits:
            at = float(mv["near"]) * 1e6
            best = min(hits, key=lambda h: abs(tl.start_of(h[1]) - at))
            hits = [best] if abs(tl.start_of(best[1]) - at) <= 4 * half_frame else []
    else:
        tl.die(f"move {n} needs \"text\" or \"id\"")
    if not hits:
        tl.die(f"move {n}: no text matches {mv}")
    if len(hits) > 1:
        tl.die(f"move {n}: {len(hits)} texts match {mv}; add \"track\" or \"near\":\n  "
               + "\n  ".join(f"{tl.name_of(t)} @ {tl.secs(tl.start_of(s))}" for t, s in hits))
    return hits[0]


# Resolve everything on the timeline as it was, then apply.
plan, chosen = [], set()
for n, mv in enumerate(moves, 1):
    t, s = select(n, mv)
    if s["id"] in chosen:
        tl.die(f"move {n}: that text is already moved by an earlier entry")
    chosen.add(s["id"])
    if "start_frame" in mv:
        start = tl.frame_us(d, int(mv["start_frame"]))
    elif "start" in mv:
        start = tl.parse_time(d, mv["start"])
    else:
        tl.die(f"move {n} has no \"start\" or \"start_frame\"")
    end = mv.get("end", "keep")
    if "end_frame" in mv:
        end = tl.frame_us(d, int(mv["end_frame"]))
    elif end not in ("keep", "length", "next"):
        end = tl.parse_time(d, end)
    plan.append({"n": n, "track": t, "seg": s, "old": (tl.start_of(s), tl.end_of(s)), "start": start, "end": end,
                 "clear": mv.get("clear")})

followers = {}
if a.with_tracks:
    ok = tl.matcher(a.with_tracks)
    for t in d["tracks"]:
        if not ok(tl.name_of(t)) or t["type"] == "text":
            continue
        for s in t["segments"]:
            hits = [m for m in plan if abs(tl.start_of(s) - m["old"][0]) <= half_frame]
            if hits:
                if len({m["start"] - m["old"][0] for m in hits}) > 1:
                    print(f"note: {tl.clip_label(d, where, t, s)} starts with more than one moved word; "
                          f"it follows move {hits[0]['n']}", file=sys.stderr)
                followers[s["id"]] = (t, s, hits[0])


def apply_end(seg, start, rule, old):
    if rule == "keep":
        return old[1]
    if rule == "length":
        return start + (old[1] - old[0])
    if rule == "next":
        return None  # worked out after every start is in place
    return rule


log = []
for m in plan:
    s, start = m["seg"], m["start"]
    end = apply_end(s, start, m["end"], m["old"])
    s["target_timerange"]["start"] = start
    if end is not None:
        s["target_timerange"]["duration"] = end - start
for m in plan:
    if m["end"] == "next":
        s = m["seg"]
        later = [tl.start_of(x) for x in m["track"]["segments"] if x is not s and tl.start_of(x) > tl.start_of(s)]
        s["target_timerange"]["duration"] = min(later, default=d["duration"]) - tl.start_of(s)
for m in plan:
    s = m["seg"]
    if s["target_timerange"]["duration"] <= 0:
        tl.die(f"move {m['n']}: {text_of(s)!r} would end at or before its new start {tl.secs(tl.start_of(s))}")
    if tl.end_of(s) > d["duration"]:
        tl.die(f"move {m['n']}: {text_of(s)!r} would run past the end of the video")
    log.append(f"{text_of(s)!r} ({tl.name_of(m['track'])}): {tl.secs(m['old'][0])}-{tl.secs(m['old'][1])} -> "
               f"{tl.secs(tl.start_of(s))}-{tl.secs(tl.end_of(s))}")

# Clips that move with their word.
lane_moves = []
for t, s, m in followers.values():
    shift = m["start"] - m["old"][0]
    old_start, old_end = tl.start_of(s), tl.end_of(s)
    mat_kind = where.get(s.get("material_id"))
    is_photo = mat_kind == "videos" and tl.record(d, where, s["material_id"]).get("type") == "photo"
    s["target_timerange"]["start"] = old_start + shift
    if is_photo and m["end"] != "length":  # keep: its own end stays; next or a time: it ends with its word
        new_end = old_end if m["end"] == "keep" else tl.end_of(m["seg"])
        s["target_timerange"]["duration"] = new_end - tl.start_of(s)
        if isinstance(s.get("source_timerange"), dict):
            s["source_timerange"]["duration"] = s["target_timerange"]["duration"]
    if t["type"] == "audio" and not tl.fits(t, tl.start_of(s), tl.end_of(s), ignore=s):
        lane_moves.append((t, s))
    log.append(f"  with it: {tl.clip_label(d, where, t, s)} (was {tl.secs(old_start)}-{tl.secs(old_end)})")
for t, s in lane_moves:
    t["segments"].remove(s)
    new_t = tl.place_in_lane(d, s, tl.lane_prefix(tl.name_of(t)))
    log.append(f"  {tl.clip_label(d, where, new_t, s)} moved from {tl.name_of(t)} to {tl.name_of(new_t)} (it overlapped)")

# A new beat clears the old one.
moved_ids = {m["seg"]["id"] for m in plan} | set(followers)
for m in plan:
    if not m["clear"]:
        continue
    ok = tl.matcher(m["clear"])
    at = tl.start_of(m["seg"])
    for t in d["tracks"]:
        if not ok(tl.name_of(t)):
            continue
        for s in t["segments"]:
            if s["id"] not in moved_ids and tl.start_of(s) < at < tl.end_of(s):
                old_end = tl.end_of(s)
                s["target_timerange"]["duration"] = at - tl.start_of(s)
                if isinstance(s.get("source_timerange"), dict) and where.get(s.get("material_id")) == "videos" \
                        and tl.record(d, where, s["material_id"]).get("type") == "photo":
                    s["source_timerange"]["duration"] = s["target_timerange"]["duration"]
                log.append(f"  cleared: {tl.clip_label(d, where, t, s)} now ends {tl.secs(at)} (was {tl.secs(old_end)})")

# Text and pictures that now overlap are a mistake in the moves: refuse rather than guess.
clashes = []
for t in d["tracks"]:
    if t["type"] == "audio":
        continue
    segs = sorted(t["segments"], key=tl.start_of)
    for x, y in zip(segs, segs[1:]):
        if tl.end_of(x) > tl.start_of(y) + tl.TOLERANCE_US:
            clashes.append(f"{tl.name_of(t)}: {tl.clip_label(d, where, t, x)} runs to {tl.secs(tl.end_of(x))}, "
                           f"past {tl.clip_label(d, where, t, y)}")
if clashes:
    tl.die("not written, the moves make clips overlap on a track:\n  " + "\n  ".join(clashes))

tl.renumber(d)
tl.save(d, a.out, a.src)
print("\n".join(log))
