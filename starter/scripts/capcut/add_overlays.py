"""add_overlays.py <in timeline.json> <out timeline.json> <overlays.json> [--draft <draft folder>] [--like <track>]
                  [--sound-like <track>] [--sound-from <timeline.json>] [--sound-tracks <name>]

My animated overlays into a draft: each see-through overlay clip on its own video track, placed just above or just
under a track I name (usually my cut-out, so an overlay can sit behind me or in front of me), starting at the edit
time I give. Each overlay's sound cues go in as their own audio clips on overlay sound tracks, so every overlay and
every sound stays separately movable in CapCut.

Before running it: render each overlay as ProRes 4444 with alpha, re-save it premultiplied for CapCut
(capcut-notes.md > Pictures and overlays), and copy it into <draft>/assets/video/. Copy each sound file into
<draft>/assets/audio/. This script reads those files (for their length and size) and never writes into the draft.

overlays.json:
  {"overlays": [
    {"file": "overlay-1.mov",   a file in <draft>/assets/video/
     "at": 6.2,                 where it starts in the edit: seconds (snapped to the nearest frame) or "186f" for a frame
     "track": "overlay-1",      optional: the new track's name (default overlay-<n>)
     "above": "cutout",         optional: sit just above this track. Or "below": "cutout" to sit just under it.
                                Several overlays on the same side of the same track stack in list order, first lowest.
                                With neither, it goes above the top video track (still under any text).
     "sounds": [                optional: this list, or the path of a JSON file holding it (relative to overlays.json)
       {"sound": "click.wav",   a file in <draft>/assets/audio/
        "at": 0.4,              seconds from the overlay's start
        "gain_db": -6,          required: the clip's volume in dB (0 = as the file was recorded)
        "play": 0.75,           optional: play only this long
        "fade_out": 0.3}]}]}    optional: a fade-out this long, in CapCut's own audio_fade format

Why it copies records: capcut-cli's add-video and add-audio write leaner records than the ones CapCut saves, so this
copies the shape of clips CapCut already loads in this draft. What it needs to find in the timeline:
  - for the overlays, a video clip of a local video file as CapCut saved it. By default the first one whose file
    isn't cut out (my footage clip is fine); --like <track> picks the first clip on that track instead. Its clip and
    file records are copied, the overlay's file, length and size go in, and the copy's cut-out mask, crop, speed,
    keyframes and position are reset. Of the records the clip points at, only the small ones CapCut keeps beside
    every clip (speed, placeholder, canvas, sound channel mapping, colour, vocal separation) are copied, with new
    ids; masks, effects, animations and the like are left behind and listed.
  - for the sounds, an audio clip as CapCut saved it: any sound I've added in CapCut and saved once. By default the
    first audio clip in the timeline; --sound-like <track> picks the first clip on that track, and --sound-from
    <timeline.json> takes it from another draft or preset project instead. Its clip record is copied with new
    companion records (not its beats or fades); the file record is the local "extract_music" record that
    capcut-cli also writes, which CapCut plays.
If the sound file is already in CapCut's file register (draft_meta_info.json), its register id is used; otherwise a
new one, which CapCut accepts.

Sound clips go on tracks named <sound-tracks>-1, -2, ... (default overlay-sounds), each on the first one where it
doesn't overlap another clip; new sound tracks go at the bottom of the track list. An overlay or a sound that would
run past the end of the video is cut at the end, and says so.

Then: write the new timeline into all five timeline files with CapCut closed (capcut-notes.md), lint, and lock with
lock_for_review.py. capcut-cli sorts video tracks below text on its next save, so if an overlay has to sit above a
text track, check the order again after any capcut-cli write.
"""
import argparse
import copy
import json
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline_lib as tl  # noqa: E402

p = argparse.ArgumentParser(description="Add see-through overlay clips and their sound cues to a timeline.")
p.add_argument("src", help="CapCut's latest save, as a timeline JSON")
p.add_argument("out", help="the new timeline JSON (not inside a draft)")
p.add_argument("overlays", help="overlays.json (shape in this script's docstring)")
p.add_argument("--draft", help="the draft folder (default: the input's folder, if it's a draft)")
p.add_argument("--like", help="copy the overlay clip shape from the first clip on this track")
p.add_argument("--sound-like", help="copy the sound clip shape from the first clip on this track")
p.add_argument("--sound-from", help="take the sound clip shape from this other timeline JSON")
p.add_argument("--sound-tracks", default="overlay-sounds", help="name for the overlay sound tracks (default %(default)s)")
a = p.parse_args()

d = tl.load(a.src)
draft = tl.draft_folder(a.draft, a.src)
where = tl.index(d)
M = d["materials"]
fps = tl.fps(d)
log = []

try:
    spec = json.load(open(a.overlays, encoding="utf-8"))
except (OSError, json.JSONDecodeError) as e:
    tl.die(f"can't read {a.overlays}: {e}")
items = spec.get("overlays") if isinstance(spec, dict) else spec
if not items:
    tl.die(f"{a.overlays} has no overlays")


# --- the clip shapes to copy -------------------------------------------------------------------------------------

def is_local_video(seg):
    m = tl.record(d, where, seg["material_id"]) if seg.get("material_id") in where else {}
    return (where.get(seg.get("material_id")) == "videos" and m.get("type") == "video"
            and not str(m.get("path", "")).startswith("http"))


if a.like:
    t = tl.track_named(d, a.like)
    if not t or not t["segments"]:
        tl.die(f"no clips on a track named {a.like!r}")
    VID = t["segments"][0]
else:
    candidates = [s for t in d["tracks"] if t["type"] == "video" for s in t["segments"] if is_local_video(s)]
    plain = [s for s in candidates if (tl.record(d, where, s["material_id"]).get("matting") or {}).get("flag", 0) == 0]
    if not candidates:
        tl.die("no video clip of a local file in this timeline to copy the clip shape from (see the docstring)")
    VID = (plain or candidates)[0]
VID_MAT = tl.record(d, where, VID["material_id"])

needs_sound = any(o.get("sounds") for o in items)
SND, snd_src, snd_where = None, d, where
if needs_sound:
    if a.sound_from:
        snd_src = tl.load(a.sound_from)
        snd_where = tl.index(snd_src)
    if a.sound_like:
        t = tl.track_named(snd_src, a.sound_like)
        if not t or t["type"] != "audio" or not t["segments"]:
            tl.die(f"no audio clips on a track named {a.sound_like!r}")
        SND = t["segments"][0]
    else:
        SND = next((s for t in snd_src["tracks"] if t["type"] == "audio" for s in t["segments"]), None)
    if SND is None:
        tl.die("my overlays have sounds, but there's no audio clip to copy the clip shape from. Add any sound in "
               "CapCut and save once, or pass --sound-from <timeline.json> of a draft or preset that has one")

prefix = tl.placeholder(d)
skipped_kinds = set()


def asset_path(sub, name, use_placeholder):
    if use_placeholder and prefix:
        return f"{prefix}/assets/{sub}/{name}"
    return os.path.join(os.path.abspath(draft), "assets", sub, name)


def asset_file(sub, name):
    path = os.path.join(draft, "assets", sub, name)
    if not os.path.isfile(path):
        tl.die(f"{name} isn't in the draft's assets/{sub}/ yet: copy it there first")
    return path


def fresh_video_material(name, info):
    m = copy.deepcopy(VID_MAT)
    use_ph = bool(tl.PLACEHOLDER_RE.match(str(VID_MAT.get("path", ""))))
    m.update(id=tl.new_id(), unique_id=uuid.uuid4().hex, type="video", path=asset_path("video", name, use_ph),
             material_name=name, duration=round(info["duration"] * 1_000_000), width=info["width"],
             height=info["height"], has_audio=info["has_audio"],
             local_material_id=tl.registered_id(draft, f"assets/video/{name}") or str(uuid.uuid4()))
    for k in ("material_id", "media_path", "local_id", "reverse_path", "intensifies_path", "reverse_intensifies_path",
              "intensifies_audio_path", "cartoon_path", "origin_material_id", "material_url"):
        if k in m:
            m[k] = ""
    if "audio_fade" in m:
        m["audio_fade"] = None
    if "crop" in m:
        m["crop"] = {"upper_left_x": 0.0, "upper_left_y": 0.0, "upper_right_x": 1.0, "upper_right_y": 0.0,
                     "lower_left_x": 0.0, "lower_left_y": 1.0, "lower_right_x": 1.0, "lower_right_y": 1.0}
    if "crop_ratio" in m:
        m["crop_ratio"] = "free"
    if "crop_scale" in m:
        m["crop_scale"] = 1.0
    if isinstance(m.get("matting"), dict):  # never carry a cut-out mask over to an overlay
        mt = m["matting"]
        for k, v in (("flag", 0), ("path", ""), ("interactiveTime", []), ("strokes", []), ("custom_matting_id", ""),
                     ("mask_video_path", ""), ("has_use_quick_brush", False), ("has_use_quick_eraser", False),
                     ("reverse", False), ("enable_matting_stroke", False)):
            if k in mt:
                mt[k] = v
    if isinstance(m.get("stable"), dict):
        m["stable"].update(stable_level=0, matrix_path="", time_range={"start": 0, "duration": 0})
    return m


def fresh_clip(template, src, src_where, mat_id, start, length, kinds):
    s = copy.deepcopy(template)
    refs, skipped = tl.clone_refs(template.get("extra_material_refs") or [], src, src_where, d, where, kinds)
    skipped_kinds.update(skipped)
    for r in refs:
        if where[r] == "speeds":
            tl.record(d, where, r).update(speed=1.0, mode=0, curve_speed=None)
    s.update(id=tl.new_id(), raw_segment_id=tl.new_id(), material_id=mat_id,
             source_timerange={"start": 0, "duration": length}, target_timerange={"start": start, "duration": length},
             speed=1.0, volume=1.0, last_nonzero_volume=1.0, track_attribute=0, keyframe_refs=[], common_keyframes=[],
             extra_material_refs=refs)
    for k, v in (("reverse", False), ("is_loop", False), ("group_id", ""), ("template_id", ""), ("caption_info", None)):
        if k in s:
            s[k] = v
    return s


# --- the overlays ------------------------------------------------------------------------------------------------

def place_track(new, item):
    tracks = d["tracks"]
    anchor_name = item.get("above") or item.get("below")
    if anchor_name:
        anchor = tl.track_named(d, anchor_name)
        if anchor is None:
            tl.die(f"no track named {anchor_name!r} to place {new['name']} against")
        key = ("above" if item.get("above") else "below", id(anchor))
        last = stacked.get(key)
        if last is not None:
            at = tracks.index(last) + 1
        elif key[0] == "above":
            at = tracks.index(anchor) + 1
        else:
            at = tracks.index(anchor)
        stacked[key] = new
    else:
        videos = [i for i, t in enumerate(tracks) if t["type"] == "video"]
        at = videos[-1] + 1 if videos else 0
    tracks.insert(at, new)


non_main_video = [t for t in d["tracks"] if t["type"] == "video"][1:]
stacked = {}
end_us = d["duration"]
sound_clips = []
names_taken = {tl.name_of(t) for t in d["tracks"]}

for n, item in enumerate(items, 1):
    for k in ("file", "at"):
        if k not in item:
            tl.die(f"overlay {n} has no {k!r}")
    if item.get("above") and item.get("below"):
        tl.die(f"overlay {n}: give above or below, not both")
    name = item.get("track") or f"overlay-{n}"
    if name in names_taken:
        tl.die(f"a track named {name!r} already exists; give overlay {n} another \"track\" name")
    names_taken.add(name)

    info = tl.probe(asset_file("video", item["file"]))
    mat = fresh_video_material(item["file"], info)
    M["videos"].append(mat)
    where[mat["id"]] = "videos"
    start = tl.parse_time(d, item["at"])
    frames = round(info["duration"] * fps)
    length = min(tl.frame_us(d, tl.frame_of(d, start) + frames) - start, mat["duration"])
    note = ""
    if start + length > end_us:
        length = end_us - start
        note = ", cut at the end of the video"
    if length <= 0:
        tl.die(f"overlay {n} starts at or after the end of the video ({tl.secs(end_us)})")
    seg = fresh_clip(VID, d, where, mat["id"], start, length, tl.COMPANION_KINDS)
    seg["render_index"] = 14000  # what CapCut and capcut-cli give a clip on an added video track
    seg["clip"] = {"scale": {"x": 1.0, "y": 1.0}, "rotation": 0.0, "transform": {"x": 0.0, "y": 0.0},
                   "flip": {"vertical": False, "horizontal": False}, "alpha": 1.0}
    if "uniform_scale" in seg:
        seg["uniform_scale"] = {"on": True, "value": 1.0}
    track = tl.make_track("video", name, non_main_video[0] if non_main_video else None)
    track["segments"].append(seg)
    place_track(track, item)
    side = f"above {item['above']}" if item.get("above") else f"below {item['below']}" if item.get("below") else "on top of the video tracks"
    log.append(f"{name}: {item['file']} at {tl.secs(start)}-{tl.secs(start + length)} ({frames} frames), {side}{note}")

    cues = item.get("sounds") or []
    if isinstance(cues, str):
        cue_path = os.path.join(os.path.dirname(os.path.abspath(a.overlays)), cues)
        try:
            cues = json.load(open(cue_path, encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            tl.die(f"can't read the cue list {cue_path}: {e}")
    for c in cues:
        for k in ("sound", "at", "gain_db"):
            if k not in c:
                tl.die(f"a sound cue of {name} has no {k!r}: {c}")
        sound_clips.append((tl.frame_us(d, tl.frame_of(d, start) + round(float(c["at"]) * fps)), name, c))

# --- the sounds --------------------------------------------------------------------------------------------------
sound_lengths = {}
for start, owner, c in sorted(sound_clips, key=lambda x: x[0]):
    fname = c["sound"]
    if fname not in sound_lengths:
        sound_lengths[fname] = round(tl.probe(asset_file("audio", fname))["duration"] * 1_000_000)
    mat_dur = sound_lengths[fname]
    play = min(round(float(c["play"]) * 1_000_000), mat_dur) if c.get("play") else mat_dur
    note = ""
    if start >= end_us:
        log.append(f"  {owner} {fname} at {tl.secs(start)}: after the end of the video, left out")
        continue
    if start + play > end_us:
        play = end_us - start
        note = ", cut at the end of the video"
    vol = round(10 ** (float(c["gain_db"]) / 20), 4)
    mat = {"id": tl.new_id(), "path": asset_path("audio", fname, False), "name": fname, "duration": mat_dur,
           "type": "extract_music", "category_id": "", "category_name": "local", "check_flag": 1, "music_id": "",
           "request_id": "", "source_platform": 0, "team_id": "", "text_id": "", "tone_category_id": "",
           "tone_category_name": "", "tone_effect_id": "", "tone_effect_name": "", "tone_platform": "",
           "tone_second_category_id": "", "tone_second_category_name": "", "tone_speaker": "", "tone_type": "",
           "wave_points": [], "local_material_id": tl.registered_id(draft, f"assets/audio/{fname}") or str(uuid.uuid4())}
    M.setdefault("audios", []).append(mat)
    where[mat["id"]] = "audios"
    seg = fresh_clip(SND, snd_src, snd_where, mat["id"], start, play, tl.COMPANION_KINDS)
    seg.update(volume=vol, last_nonzero_volume=vol)
    fade_out = round(float(c.get("fade_out") or 0) * 1_000_000)
    if fade_out:
        fade = {"id": tl.new_id(), "type": "audio_fade", "fade_type": 0, "fade_in_duration": 0,
                "fade_out_duration": min(fade_out, play)}
        M.setdefault("audio_fades", []).append(fade)
        where[fade["id"]] = "audio_fades"
        seg["extra_material_refs"].append(fade["id"])
    track = tl.place_in_lane(d, seg, a.sound_tracks)
    log.append(f"  {owner} {fname} at {tl.secs(start)} (cue {float(c['at']):.2f}s, {float(c['gain_db']):+g} dB = "
               f"volume {vol}) on {track['name']}, plays {play / 1e6:.2f}s"
               + (f" with a {fade_out / 1e6:.2f}s fade-out" if fade_out else "") + note)

tl.renumber(d)
tl.save(d, a.out, a.src)
others = sorted(k for k in skipped_kinds if k not in ("beats", "audio_fades"))
if others:
    log.append("left behind from the copied clip shapes (not wanted on a new clip): " + ", ".join(others))
log.append("tracks, bottom to top: " + " | ".join(tl.name_of(t) for t in d["tracks"]))
print("\n".join(log))
