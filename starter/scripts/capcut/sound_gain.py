"""sound_gain.py <in timeline.json> <out timeline.json> --tracks <names> --db <dB> [--skip-full]

Turns every clip on the tracks I name up or down by the same number of dB, the way I'd drag each clip's volume in
CapCut: all my sound effects up 4 dB, say, or the music down 3. Mixes stay in proportion, since every clip moves by
the same amount. Never touches the draft: it reads CapCut's latest save and writes a new timeline.

--tracks     track names, comma-separated; a trailing * matches a prefix (sounds-* for sounds-1, sounds-2, ...)
--db         the change in dB, up (4) or down (-3). Required: how loud my sounds sit is my call.
--skip-full  leave clips already at full volume (1.0 or more) as they are, e.g. a sound I set to full on purpose
--types      which kinds of track to change (default audio,video: video clips carry sound too; text never changes)

A muted clip (volume 0) stays muted. CapCut has no limiter on the whole mix: after turning sounds up, measure the
mix and keep its peaks under -1 dBFS (capcut-notes.md > Sound). Prints every clip it changed, and any that now play
louder than the file itself (volume over 1.0). Then: write the new timeline into all five timeline files with CapCut
closed and lint.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline_lib as tl  # noqa: E402

p = argparse.ArgumentParser(description="Change the volume of every clip on matching tracks by N dB.")
p.add_argument("src", help="CapCut's latest save, as a timeline JSON")
p.add_argument("out", help="the new timeline JSON (not inside a draft)")
p.add_argument("--tracks", required=True, help="track names; a trailing * matches a prefix")
p.add_argument("--db", type=float, required=True, help="change in dB (negative turns down)")
p.add_argument("--skip-full", action="store_true", help="leave clips at volume 1.0 or more alone")
p.add_argument("--types", default="audio,video", help="track types to change (default %(default)s)")
a = p.parse_args()

d = tl.load(a.src)
where = tl.index(d)
ok = tl.matcher(a.tracks)
types = {x.strip() for x in a.types.split(",") if x.strip()} - {"text"}
gain = 10 ** (a.db / 20)
log, changed, loud = [], 0, 0
matched = [t for t in d["tracks"] if ok(tl.name_of(t)) and t["type"] in types]
if not matched:
    tl.die(f"no {'/'.join(sorted(types))} track matches {a.tracks!r}: "
           + ", ".join(tl.name_of(t) for t in d["tracks"] if t["type"] in types))
for t in matched:
    for s in t["segments"]:
        v = s.get("volume", 1.0)
        label = tl.clip_label(d, where, t, s)
        if v == 0:
            log.append(f"{label}: muted, left muted")
            continue
        if a.skip_full and v >= 1.0:
            log.append(f"{label}: already full volume ({v}), unchanged")
            continue
        new = round(v * gain, 4)
        s["volume"] = new
        s["last_nonzero_volume"] = new
        changed += 1
        loud += new > 1.0
        log.append(f"{label}: volume {v} -> {new}" + ("  (now louder than the file)" if new > 1.0 else ""))
tl.save(d, a.out, a.src)
log.append(f"{changed} clip(s) on {len(matched)} track(s) changed by {a.db:+g} dB"
           + (f"; {loud} now above 1.0, so check the mix's peaks" if loud else ""))
print("\n".join(log))
