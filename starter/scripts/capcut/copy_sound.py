"""copy_sound.py <in timeline.json> <out timeline.json> --clip <which> --at <time>[:<dB>] [--at ...]
                [--from <timeline.json>] [--track <name> | --lanes <name>] [--remove <which>] [--min-gap <seconds>]

Puts one of my sound clips on new moments: a click on every number, a whoosh on every new screen. The clip is copied
whole, the way CapCut keeps it: its audio record and every record it points at (speed, placeholder_info, beats,
sound_channel_mapping, vocal_separation, and its fade if it has one), all with new ids. A CapCut library sound keeps
its library ID, so CapCut fetches it the same way it does the original (lint lists library sounds as missing files;
that's expected). Never touches the draft: it reads CapCut's latest save and writes a new timeline.

--clip picks the clip to copy, one of:
    a segment id;
    <track>@<time>        the clip that starts at that time on that track, e.g. sounds-1@18.067;
    name=<part of name>   the clip whose sound's name contains this, e.g. name=Mouse click (must match one clip).
--from <timeline.json>    take the clip from another draft or a preset project instead of this one. A sound file
                          that lives in the other draft's own folder has to be copied into this draft at the same
                          place; the script lists any it finds.
--at <time>[:<dB>]        a new moment, in seconds (snapped to the nearest frame) or a frame number (375f), with an
                          optional gain in dB relative to the copied clip's own volume (default 0, the same volume).
                          Give it once per moment.
--track <name>            put every copy on this track (made at the bottom of the list if it doesn't exist). Refuses
                          if a copy would overlap another clip there.
--lanes <name>            or (the default, sounds) put each copy on the first track named <name>-1, <name>-2, ...
                          where it fits, making a new one when none does.
--remove <which>          take a clip out first (same forms as --clip), with any records only it used. Give it once
                          per clip. With --remove and no --at, it only removes.
--min-gap <seconds>       afterwards, list any two sound starts closer together than this (report only).

A copy that would run past the end of the video is cut at the end, and says so. Then: write the new timeline into all
five timeline files with CapCut closed (capcut-notes.md) and lint.
"""
import argparse
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline_lib as tl  # noqa: E402

p = argparse.ArgumentParser(description="Copy a sound clip whole onto new moments.")
p.add_argument("src", help="CapCut's latest save, as a timeline JSON")
p.add_argument("out", help="the new timeline JSON (not inside a draft)")
p.add_argument("--clip", help="the clip to copy (segment id, <track>@<time> or name=<part of its name>)")
p.add_argument("--from", dest="source", help="take the clip from this other timeline JSON")
p.add_argument("--at", action="append", default=[], help="<time>[:<dB>], once per moment")
g = p.add_mutually_exclusive_group()
g.add_argument("--track", help="put every copy on this track")
g.add_argument("--lanes", default="sounds", help="lane tracks named <name>-N (default %(default)s)")
p.add_argument("--remove", action="append", default=[], help="a clip to take out first")
p.add_argument("--min-gap", type=float, help="report sound starts closer than this many seconds")
a = p.parse_args()
if not a.at and not a.remove:
    p.error("give --clip and at least one --at (or --remove)")
if a.at and not a.clip:
    p.error("--at needs --clip, the clip to copy")

d = tl.load(a.src)
log = []

# --- removals first ----------------------------------------------------------------------------------------------
for spec in a.remove:
    t, s = tl.one_clip(d, spec, types=("audio",), what="sound clip")
    label = tl.clip_label(d, tl.index(d), t, s)
    t["segments"].remove(s)
    gone = tl.drop_unused(d, {s["material_id"], *(s.get("extra_material_refs") or [])})
    log.append(f"removed {label} ({gone} records only it used)")
where = tl.index(d)

# --- the clip to copy --------------------------------------------------------------------------------------------
if a.at:
    src = tl.load(a.source) if a.source else d
    src_where = tl.index(src) if a.source else where
    src_track, tmpl = tl.one_clip(src, a.clip, types=("audio",), what="sound clip")
    tmpl_mat = tl.record(src, src_where, tmpl["material_id"])
    label = tl.clip_label(src, src_where, src_track, tmpl)
    if a.source and tl.PLACEHOLDER_RE.match(str(tmpl_mat.get("path", ""))):
        rel = tl.PLACEHOLDER_RE.sub("", tmpl_mat["path"]).lstrip("/")
        log.append(f"note: this sound's file lives in its own draft's folder ({rel}); copy it to the same place in "
                   "this draft before opening it in CapCut")
    base_vol = tmpl.get("volume", 1.0)
    length = tmpl["target_timerange"]["duration"]
    fixed = tl.track_named(d, a.track) if a.track else None
    if a.track and fixed is None:
        fixed = tl.make_track("audio", a.track, next((t for t in d["tracks"] if t["type"] == "audio"), None))
        d["tracks"].append(fixed)
    elif fixed is not None and fixed["type"] != "audio":
        tl.die(f"--track {a.track!r} isn't an audio track")

    for moment in a.at:
        when, _, gain = moment.partition(":")
        start = tl.parse_time(d, when)
        gain_db = float(gain) if gain else 0.0
        if start >= d["duration"]:
            tl.die(f"--at {moment}: after the end of the video ({tl.secs(d['duration'])})")
        mat = copy.deepcopy(tmpl_mat)
        mat["id"] = tl.new_id()
        kind = src_where[tmpl["material_id"]]
        d["materials"].setdefault(kind, []).append(mat)
        where[mat["id"]] = kind
        refs, _ = tl.clone_refs(tmpl.get("extra_material_refs") or [], src, src_where, d, where)
        seg = copy.deepcopy(tmpl)
        vol = round(base_vol * 10 ** (gain_db / 20), 4)
        play, note = length, ""
        if start + play > d["duration"]:
            play = d["duration"] - start
            note = ", cut at the end of the video"
        speed = seg.get("speed", 1.0) or 1.0
        seg.update(id=tl.new_id(), raw_segment_id=tl.new_id(), material_id=mat["id"], extra_material_refs=refs,
                   volume=vol, last_nonzero_volume=vol if vol > 0 else seg.get("last_nonzero_volume", 1.0),
                   keyframe_refs=[], common_keyframes=[], track_attribute=0)
        seg["target_timerange"] = {"start": start, "duration": play}
        if isinstance(seg.get("source_timerange"), dict):
            seg["source_timerange"] = {"start": seg["source_timerange"]["start"], "duration": round(play * speed)}
        if fixed is not None:
            if not tl.fits(fixed, start, start + play):
                tl.die(f"--at {moment}: the copy would overlap another clip on {a.track}")
            fixed["segments"].append(seg)
            fixed["segments"].sort(key=tl.start_of)
            track = fixed
        else:
            track = tl.place_in_lane(d, seg, a.lanes)
        log.append(f"{label} -> {tl.secs(start)} on {track['name']}, volume {vol} ({gain_db:+g} dB){note}")

tl.renumber(d)
tl.save(d, a.out, a.src)

if a.min_gap:
    starts = sorted((tl.start_of(s), tl.name_of(t)) for t in d["tracks"] if t["type"] == "audio" for s in t["segments"])
    close = [(x, y) for x, y in zip(starts, starts[1:]) if (y[0] - x[0]) / 1e6 < a.min_gap]
    log.append(f"sound starts closer than {a.min_gap} s: "
               + (", ".join(f"{tl.secs(x[0])} ({x[1]}) / {tl.secs(y[0])} ({y[1]})" for x, y in close) or "none"))
print("\n".join(log))
