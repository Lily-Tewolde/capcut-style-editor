"""trim_sound.py <in timeline.json> <out timeline.json> --clip <which> (--end <time> | --length <seconds> |
                --until <tracks>) --fade-out <seconds> [--fade-in <seconds>]

Shortens one of my sound clips so it stops where I want, with a fade-out in CapCut's own format (an audio_fade
record the clip points at, the same thing CapCut writes when I drag a fade handle), so it doesn't stop on a click.
Use it when a sound runs on under something it shouldn't, like a line I want heard on its own. Never touches the
draft: it reads CapCut's latest save and writes a new timeline.

--clip       which clip: a segment id, <track>@<time> (the clip that starts then on that track), or
             name=<part of the sound's name> (must match one clip)
--end        the new end, in seconds (snapped to the nearest frame) or a frame number (375f)
--length     or the new length in seconds from the clip's start
--until      or end where the first clip on these tracks starts while the sound plays, e.g. --until big-* (a
             trailing * matches a prefix)
--fade-out   seconds of fade-out at the new end. Required, since how a sound ends is my call; 0.1 (three frames at 30
             fps) is enough to stop a click, 0 means none.
--fade-in    optional fade-in, in seconds (default none)

With no --end, --length or --until it only sets the fades. It only shortens: a new end after the clip's current end
is refused. Any fade the clip already had is replaced, not stacked. A clip played faster or slower keeps its speed;
its source length follows. Then: write the new timeline into all five timeline files with CapCut closed and lint.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline_lib as tl  # noqa: E402

p = argparse.ArgumentParser(description="Shorten a sound clip and give it a fade-out.")
p.add_argument("src", help="CapCut's latest save, as a timeline JSON")
p.add_argument("out", help="the new timeline JSON (not inside a draft)")
p.add_argument("--clip", required=True, help="segment id, <track>@<time> or name=<part of its name>")
g = p.add_mutually_exclusive_group()
g.add_argument("--end", help="new end: seconds or a frame number (375f)")
g.add_argument("--length", type=float, help="new length in seconds")
g.add_argument("--until", help="end where a clip on these tracks starts")
p.add_argument("--fade-out", type=float, required=True, help="fade-out in seconds (0 for none)")
p.add_argument("--fade-in", type=float, default=0.0, help="fade-in in seconds (default none)")
a = p.parse_args()

d = tl.load(a.src)
where = tl.index(d)
t, s = tl.one_clip(d, a.clip, types=("audio",), what="sound clip")
label = tl.clip_label(d, where, t, s)
start, old_end = tl.start_of(s), tl.end_of(s)

new_end = old_end
if a.end is not None:
    new_end = tl.parse_time(d, a.end)
elif a.length is not None:
    new_end = tl.frame_us(d, tl.frame_of(d, start + round(a.length * 1_000_000)))
elif a.until:
    ok = tl.matcher(a.until)
    hits = sorted(tl.start_of(x) for tr in d["tracks"] if ok(tl.name_of(tr)) for x in tr["segments"]
                  if start < tl.start_of(x) < old_end)
    if not hits:
        tl.die(f"nothing on {a.until} starts while {label} plays ({tl.secs(start)}-{tl.secs(old_end)})")
    new_end = hits[0]
if new_end > old_end + tl.TOLERANCE_US:
    tl.die(f"the new end {tl.secs(new_end)} is after the clip's end {tl.secs(old_end)}; this only shortens")
if new_end <= start:
    tl.die(f"the new end {tl.secs(new_end)} isn't after the clip's start {tl.secs(start)}")

length = new_end - start
speed = s.get("speed", 1.0) or 1.0
s["target_timerange"]["duration"] = length
if isinstance(s.get("source_timerange"), dict):
    s["source_timerange"]["duration"] = round(length * speed)

fade_in, fade_out = round(a.fade_in * 1_000_000), round(a.fade_out * 1_000_000)
if fade_in + fade_out > length:
    tl.die(f"fades of {a.fade_in + a.fade_out:.2f} s don't fit in a {length / 1e6:.2f} s clip")
old_fades = [r for r in s.get("extra_material_refs") or [] if where.get(r) == "audio_fades"]
s["extra_material_refs"] = [r for r in s.get("extra_material_refs") or [] if r not in old_fades]
tl.drop_unused(d, set(old_fades))
fade_note = "no fades"
if fade_in or fade_out:
    fade = {"id": tl.new_id(), "type": "audio_fade", "fade_type": 0, "fade_in_duration": fade_in,
            "fade_out_duration": fade_out}
    d["materials"].setdefault("audio_fades", []).append(fade)
    s["extra_material_refs"].append(fade["id"])
    fade_note = f"fade in {fade_in / 1e6:.3f}s, fade out {fade_out / 1e6:.3f}s"

tl.save(d, a.out, a.src)
print(f"{label}: {tl.secs(start)}-{tl.secs(old_end)} -> {tl.secs(start)}-{tl.secs(new_end)}, {fade_note}"
      + (f" (replaced {len(old_fades)} old fade)" if old_fades else "") + f", volume {s.get('volume', 1.0)} unchanged")
