"""Shared helpers for the timeline scripts in this folder. Not a tool on its own.

Every script here reads CapCut's latest save of my draft as a timeline JSON (a copy of draft_info.json, taken with
CapCut closed) and writes a new timeline JSON somewhere else. None of them writes into a draft: once I've checked the
result, it gets copied into all five timeline files with CapCut closed and a backup made (capcut-notes.md).

What lives here: loading and saving (with a refusal to write into a draft folder or over the input), frame and
microsecond maths on the draft's own frame rate, finding clips, copying records with new ids, track name patterns,
sound lanes, and the checks every script runs before it writes.
"""
import copy
import json
import os
import re
import subprocess
import sys
import uuid

PLACEHOLDER_RE = re.compile(r"^(##_draftpath_placeholder_[0-9A-Za-z-]+_##)")
# The small records CapCut keeps beside every clip. Copying a clip's shape copies only these.
COMPANION_KINDS = {"speeds", "placeholder_infos", "canvases", "sound_channel_mappings", "material_colors",
                   "vocal_separations"}
TOLERANCE_US = 1  # CapCut stores frame times rounded either way, so two clips may touch by a microsecond

_baseline = {}


def die(message):
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


# --- loading and saving -----------------------------------------------------------------------------------------

def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        die(f"can't read {path}: {e}")
    if not isinstance(d, dict) or "tracks" not in d or "materials" not in d:
        die(f"{path} isn't a CapCut timeline (no tracks or materials)")
    _baseline[id(d)] = _problems(d)
    return d


def _inside_draft(path):
    folder = os.path.dirname(os.path.abspath(path))
    if "com.lveditor.draft" in folder or "JianyingPro Drafts" in folder:
        return True
    for _ in range(3):  # the draft folder itself, Timelines/, Timelines/<id>/
        if os.path.exists(os.path.join(folder, "draft_meta_info.json")):
            return True
        folder = os.path.dirname(folder)
    return False


def save(d, out, src):
    """Check the timeline and write it, never into a draft folder and never over the input."""
    if os.path.abspath(out) == os.path.abspath(src):
        die("write the new timeline to a new file, not over the one it was read from")
    if _inside_draft(out):
        die(f"{out} is inside a CapCut draft. These scripts never write into a draft: write to a work folder, "
            "check the result, then copy it into the five timeline files with CapCut closed")
    check(d)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))


# --- time --------------------------------------------------------------------------------------------------------

def fps(d):
    return float(d.get("fps") or 30.0)


def frame_us(d, frame):
    return round(frame * 1_000_000 / fps(d))


def frame_of(d, us):
    return round(us * fps(d) / 1_000_000)


def snap_us(d, seconds):
    """The nearest frame to a time in seconds, in CapCut's microseconds."""
    return frame_us(d, round(seconds * fps(d)))


def parse_time(d, text):
    """'12.5' is seconds, '375f' is frame 375. Returns microseconds on the frame grid."""
    text = str(text).strip()
    try:
        if text.endswith("f"):
            return frame_us(d, int(text[:-1]))
        return snap_us(d, float(text))
    except ValueError:
        die(f"can't read the time {text!r}: give seconds (12.5) or a frame number (375f)")


def secs(us):
    return f"{us / 1e6:.3f}"


def start_of(seg):
    return seg["target_timerange"]["start"]


def end_of(seg):
    return seg["target_timerange"]["start"] + seg["target_timerange"]["duration"]


def new_id():
    return str(uuid.uuid4()).upper()


# --- records -----------------------------------------------------------------------------------------------------

def index(d):
    """Material id -> the materials list it sits in."""
    return {m["id"]: k for k, v in d["materials"].items() if isinstance(v, list)
            for m in v if isinstance(m, dict) and "id" in m}


def record(d, where, rid):
    return next(m for m in d["materials"][where[rid]] if m["id"] == rid)


def clone_refs(refs, src, src_where, dst, dst_where, kinds=None):
    """Copy the records a clip points at, with new ids, from one timeline into another (or the same one).
    kinds limits which lists are copied; the rest are left out and returned by name."""
    out, skipped = [], []
    for r in refs:
        kind = src_where.get(r)
        if kind is None:
            skipped.append(f"missing record {r}")
            continue
        if kinds is not None and kind not in kinds:
            skipped.append(kind)
            continue
        c = copy.deepcopy(record(src, src_where, r))
        c["id"] = new_id()
        dst["materials"].setdefault(kind, []).append(c)
        dst_where[c["id"]] = kind
        out.append(c["id"])
    return out, skipped


def used_ids(d):
    used = set()
    for t in d["tracks"]:
        for s in t["segments"]:
            used.add(s.get("material_id"))
            used.update(s.get("extra_material_refs") or [])
    return used


def drop_unused(d, ids):
    """Remove these records if no clip points at them any more. Returns how many went."""
    used = used_ids(d)
    gone = 0
    for k, v in d["materials"].items():
        if isinstance(v, list):
            keep = [m for m in v if not (isinstance(m, dict) and m.get("id") in ids and m["id"] not in used)]
            gone += len(v) - len(keep)
            d["materials"][k] = keep
    return gone


def placeholder(d):
    """CapCut's shorthand for the draft folder, as this timeline writes it (None if it doesn't use one)."""
    for kind in ("videos", "audios"):
        for m in d["materials"].get(kind, []):
            hit = PLACEHOLDER_RE.match(str(m.get("path", "")))
            if hit:
                return hit.group(1)
    return None


def registered_id(draft, rel_path):
    """The id CapCut's file register (draft_meta_info.json) gives a file in the draft, or None."""
    try:
        with open(os.path.join(draft, "draft_meta_info.json"), encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    want = rel_path.lstrip("./")
    for group in meta.get("draft_materials") or []:
        for entry in group.get("value") or []:
            p = str(entry.get("file_Path", ""))
            if p.lstrip("./") == want or p.endswith("/" + want):
                return entry.get("id") or None
    return None


def probe(path):
    """Duration in seconds, picture size and whether there's sound, from ffprobe."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                              "format=duration:stream=codec_type,width,height", "-of", "json", path],
                             capture_output=True, text=True, check=True).stdout
    except FileNotFoundError:
        die("ffprobe isn't installed (it comes with FFmpeg)")
    except subprocess.CalledProcessError as e:
        die(f"ffprobe can't read {path}: {e.stderr.strip()}")
    info = json.loads(out)
    video = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    return {"duration": float(info["format"]["duration"]), "width": video.get("width"),
            "height": video.get("height"), "has_audio": any(s.get("codec_type") == "audio"
                                                             for s in info.get("streams", []))}


def draft_folder(given, src):
    """The draft folder: --draft if given, else the folder the input timeline sits in, if that's a draft."""
    if given:
        if not os.path.isdir(given):
            die(f"no such draft folder: {given}")
        return given
    folder = os.path.dirname(os.path.abspath(src))
    if os.path.exists(os.path.join(folder, "draft_meta_info.json")):
        return folder
    die("pass --draft <draft folder>, so I can find the files in its assets folder")


# --- tracks ------------------------------------------------------------------------------------------------------

def matcher(patterns):
    """Track names, comma-separated or a list; a trailing * matches anything that starts with it."""
    if isinstance(patterns, str):
        patterns = patterns.split(",")
    patterns = [p.strip() for p in patterns or [] if p and p.strip()]
    return lambda name: any(name.startswith(p[:-1]) if p.endswith("*") else name == p for p in patterns)


def name_of(t):
    return t.get("name") or t["type"]


def track_named(d, name):
    hits = [t for t in d["tracks"] if name_of(t) == name]
    return hits[0] if hits else None


def make_track(kind, name, like=None):
    """A new empty track. With like, it copies that track's settings (CapCut's own flag value, for one)."""
    flag = like.get("flag", 0) if like else 0
    return {"id": new_id(), "type": kind, "flag": flag, "attribute": 0, "name": name, "is_default_name": False,
            "segments": []}


def fits(track, a, b, ignore=None):
    return all(b <= start_of(s) + TOLERANCE_US or a >= end_of(s) - TOLERANCE_US
               for s in track["segments"] if s is not ignore)


def lane_prefix(name):
    """sounds-3 -> sounds; a name without a number is its own prefix."""
    m = re.match(r"^(.*?)-(\d+)$", name)
    return m.group(1) if m else name


def place_in_lane(d, seg, prefix, kind="audio"):
    """Put a clip on the first track named <prefix>-N (or <prefix>) where it fits; make <prefix>-N+1 if none."""
    rx = re.compile(rf"^{re.escape(prefix)}(?:-(\d+))?$")
    lanes = [t for t in d["tracks"] if t["type"] == kind and rx.match(name_of(t))]
    a, b = start_of(seg), end_of(seg)
    for t in lanes:
        if fits(t, a, b):
            t["segments"].append(seg)
            t["segments"].sort(key=start_of)
            return t
    numbers = [int(rx.match(name_of(t)).group(1) or 1) for t in lanes]
    like = lanes[-1] if lanes else next((t for t in d["tracks"] if t["type"] == kind), None)
    t = make_track(kind, f"{prefix}-{max(numbers, default=0) + 1}", like)
    at = d["tracks"].index(lanes[-1]) + 1 if lanes else len(d["tracks"])
    d["tracks"].insert(at, t)
    t["segments"].append(seg)
    return t


def renumber(d):
    """Each clip's track_render_index is its track's place in the list, as CapCut saves it."""
    for i, t in enumerate(d["tracks"]):
        for s in t["segments"]:
            s["track_render_index"] = i


# --- finding clips -----------------------------------------------------------------------------------------------

def clip_label(d, where, t, s):
    m = record(d, where, s["material_id"]) if s.get("material_id") in where else {}
    label = m.get("name") or m.get("material_name") or ""
    if not label and "content" in m:
        try:
            label = json.loads(m["content"]).get("text", "")
        except (TypeError, ValueError):
            pass
    return f"{name_of(t)} @ {secs(start_of(s))} ({label})" if label else f"{name_of(t)} @ {secs(start_of(s))}"


def find_clips(d, spec, types=None):
    """Clips matching one of: a segment id; <track>@<seconds or Nf>; name=<part of the sound's or file's name>;
    text=<the text>. Returns (track, segment) pairs."""
    where = index(d)
    pairs = [(t, s) for t in d["tracks"] if types is None or t["type"] in types for s in t["segments"]]
    by_id = [(t, s) for t, s in pairs if s["id"] == spec]
    if by_id:
        return by_id
    if spec.startswith("name="):
        part = spec[5:].casefold()
        out = []
        for t, s in pairs:
            m = record(d, where, s["material_id"]) if s.get("material_id") in where else {}
            if part in str(m.get("name") or m.get("material_name") or "").casefold():
                out.append((t, s))
        return out
    if spec.startswith("text="):
        want = spec[5:]
        out = []
        for t, s in pairs:
            m = record(d, where, s["material_id"]) if s.get("material_id") in where else {}
            try:
                text = json.loads(m.get("content", "{}")).get("text", "")
            except (TypeError, ValueError):
                text = ""
            if text == want or text.strip().casefold() == want.strip().casefold():
                out.append((t, s))
        return out
    if "@" in spec:
        track, when = spec.rsplit("@", 1)
        at = parse_time(d, when)
        near = 1_000_000 / fps(d)  # within a frame
        return [(t, s) for t, s in pairs if name_of(t) == track and abs(start_of(s) - at) <= near]
    return []


def one_clip(d, spec, types=None, what="clip"):
    hits = find_clips(d, spec, types)
    if not hits:
        die(f"no {what} matches {spec!r} (give a segment id, <track>@<seconds>, name=<part of its name> "
            "or text=<its text>)")
    if len(hits) > 1:
        where = index(d)
        die(f"{len(hits)} {what}s match {spec!r}; be more exact:\n  "
            + "\n  ".join(f"{clip_label(d, where, t, s)}  id {s['id']}" for t, s in hits))
    return hits[0]


# --- checks ------------------------------------------------------------------------------------------------------

def _problems(d):
    ids, dup = set(), set()
    for t in d["tracks"]:
        for i in [t.get("id")] + [s.get("id") for s in t["segments"]]:
            (dup if i in ids else ids).add(i)
    for v in d["materials"].values():
        if isinstance(v, list):
            for m in v:
                if isinstance(m, dict) and "id" in m:
                    (dup if m["id"] in ids else ids).add(m["id"])
    where = index(d)
    dangling = {(s["id"], r) for t in d["tracks"] for s in t["segments"]
                for r in [s.get("material_id")] + list(s.get("extra_material_refs") or []) if r not in where}
    past = {s["id"] for t in d["tracks"] for s in t["segments"] if end_of(s) > d.get("duration", 0) + TOLERANCE_US}
    return dup, dangling, past


def check(d):
    """Before writing: every track in time order with nothing overlapping, every id unique, every record a clip
    points at present, nothing past the end of the video. Problems already in the input are only reported."""
    errors = []
    for t in d["tracks"]:
        t["segments"].sort(key=start_of)
        for p, q in zip(t["segments"], t["segments"][1:]):
            if end_of(p) > start_of(q) + TOLERANCE_US:
                errors.append(f"track {name_of(t)}: clips overlap at {secs(start_of(q))}")
        for s in t["segments"]:
            if start_of(s) < 0 or s["target_timerange"]["duration"] <= 0:
                errors.append(f"track {name_of(t)}: a clip at {secs(start_of(s))} has no length or starts before 0")
    dup, dangling, past = _problems(d)
    old_dup, old_dangling, old_past = _baseline.get(id(d), (set(), set(), set()))
    if dup - old_dup:
        errors.append(f"ids used twice: {sorted(dup - old_dup)[:5]}")
    if dangling - old_dangling:
        errors.append(f"clips point at records that don't exist: {sorted(dangling - old_dangling)[:5]}")
    if past - old_past:
        errors.append(f"clips run past the end of the video ({secs(d.get('duration', 0))}): {sorted(past - old_past)[:5]}")
    for label, old in (("ids used twice", old_dup), ("records missing", old_dangling), ("past the end", old_past)):
        if old:
            print(f"note: already in the input, left as is: {label}: {len(old)}", file=sys.stderr)
    if errors:
        die("not written:\n  " + "\n  ".join(errors))
