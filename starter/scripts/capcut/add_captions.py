"""add_captions.py <in timeline.json> <out timeline.json> <words.json> --style-from <track or segment id> --y <y>
                  --lead-frames <n> --case keep|lower --punct keep|strip [options]

My one-word captions: every word I say becomes its own caption, timed to the word, styled like a text that's already
in my draft, on a new "captions" track. Never touches the draft: it reads CapCut's latest save and writes a new
timeline.

The words: a transcript of the edit's own voice, so the times are edit times (build the voice from the footage clips
and transcribe it locally; never the raw clip, never CapCut's cloud captions). Any of:
  - whisper.cpp full JSON (whisper-cli -ojf): words are built from its timed tokens, with or without -ml 1 -sow;
  - whisper.cpp plain JSON (-oj) made with -ml 1, one word per entry;
  - Whisper or WhisperX JSON with word times (segments[].words[] or word_segments[]);
  - a plain list, [{"word": "hello", "start": 1.20, "end": 1.48}, ...] in seconds (start_ms and end_ms also read).
Bracketed non-words such as [BLANK_AUDIO] are skipped.

The style comes from one text segment already in the draft (--style-from: a track name, for its first text, or a
segment id): each caption is a copy of it with its own word, so it carries that text's font, colour, outline,
shadow, size, scale and animation. To use a capcut-cli preset instead, put any text styled with it on the timeline
first, or restyle the captions track afterwards (capcut restyle --track-name captions, with a style-only copy of the
preset: capcut-notes.md > Text).

These are style choices, so they have no defaults: I decide them once, write them in my style guide, and pass them
every time (or keep them in a settings file, below).
  --style-from   the text to copy the look from
  --y            caption height, CapCut's transform y: 0 is the middle, -1 the bottom edge, 1 the top. Or "keep" to
                 keep the copied text's own position.
  --lead-frames  how many frames before whisper's time each caption starts. Whisper usually lands 0 to 0.2 s after
                 the real onset; compare a few word starts with onsets measured from the loudness to set this.
  --case         keep the words as transcribed, or lower (with --keep-caps words keeping their capitals)
  --punct        keep punctuation, or strip it from the ends of each word ("don't", "$20" and "50%" stay whole)

Options, with defaults that add nothing of anyone's style:
  --size N            font size (default: the copied text's own)
  --scale S           scale (default: the copied text's own)
  --x X               horizontal position (default 0, the middle; "keep" keeps the copied text's)
  --min-frames N      shortest caption, in frames (default 1). A word too short for it is skipped and listed.
  --hold S            seconds a caption stays after its word ends when I pause before the next one (default 0)
  --keep-caps WORDS   with --case lower, words that keep their capitals (default I,I'm,I've,I'll,I'd)
  --avoid TRACKS      never show a caption while a clip on these tracks is on screen, e.g. big-* (a trailing *
                      matches a prefix); a caption ends exactly where one of them starts
  --min-stretch S     with --avoid, skip a stretch between those clips shorter than S seconds (default 0), so words
                      don't flash up for a moment between two screens
  --y-during T=Y      while a clip on tracks T is on screen, captions sit at Y instead (e.g. overlay-*=-0.6 to go
                      under a big overlay window). Can be given more than once; the first that matches wins.
  --track NAME        the new track's name (default captions)
  --above TRACK       put the captions track just above this track (default: the top of the list, over everything)
  --replace           replace an existing track of that name (its clips and their records go)
  --report FILE       write every caption (text, start, end, y, when it was said) as JSON

A caption starts lead-frames before its word, never before the stretch it's in, and at least min-frames after the
previous caption. It stays until the next caption, or hold seconds after its word ends, whichever comes first, and
never past a clip on an --avoid track or the end of the video.

--settings FILE reads any of these from JSON, with the option names as keys ("style_from", "y", "lead_frames",
"case", "punct", "keep_caps", "min_frames", "hold", "avoid", "min_stretch", "y_during", "size", "scale", "x",
"track", "above"); y_during is an object {"overlay-*": -0.6}. Options on the command line win.

Then: write the new timeline into all five timeline files with CapCut closed, lint, and look at test frames of the
captions over the real footage before I see the draft.
"""
import argparse
import copy
import json
import os
import re
import string
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline_lib as tl  # noqa: E402

p = argparse.ArgumentParser(description="One-word captions from a word-timed transcript.")
p.add_argument("src", help="CapCut's latest save, as a timeline JSON")
p.add_argument("out", help="the new timeline JSON (not inside a draft)")
p.add_argument("words", help="word-timed transcript of the edit's voice")
p.add_argument("--settings", help="JSON file with any of the options below")
p.add_argument("--style-from")
p.add_argument("--y")
p.add_argument("--lead-frames", type=int)
p.add_argument("--case", choices=["keep", "lower"])
p.add_argument("--punct", choices=["keep", "strip"])
p.add_argument("--size", type=float)
p.add_argument("--scale", type=float)
p.add_argument("--x")
p.add_argument("--min-frames", type=int)
p.add_argument("--hold", type=float)
p.add_argument("--keep-caps")
p.add_argument("--avoid")
p.add_argument("--min-stretch", type=float)
p.add_argument("--y-during", action="append")
p.add_argument("--track")
p.add_argument("--above")
p.add_argument("--replace", action="store_true")
p.add_argument("--report")
a = p.parse_args()

settings = {}
if a.settings:
    try:
        settings = json.load(open(a.settings, encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        tl.die(f"can't read {a.settings}: {e}")

DEFAULTS = {"x": "0", "min_frames": 1, "hold": 0.0, "keep_caps": "I,I'm,I've,I'll,I'd", "avoid": "",
            "min_stretch": 0.0, "y_during": None, "track": "captions", "above": None, "size": None, "scale": None}


def opt(name):
    v = getattr(a, name)
    if v is None:
        v = settings.get(name)
    if v is None:
        v = DEFAULTS.get(name)
    return v


missing = [f"--{n.replace('_', '-')}" for n in ("style_from", "y", "lead_frames", "case", "punct") if opt(n) is None]
if missing:
    tl.die("these are style choices with no default, so I need them (or a --settings file): " + ", ".join(missing))
if opt("case") not in ("keep", "lower") or opt("punct") not in ("keep", "strip"):
    tl.die("--case is keep or lower, --punct is keep or strip")

d = tl.load(a.src)
where = tl.index(d)
M = d["materials"]
fps = tl.fps(d)
F = 1 / fps
LEAD = int(opt("lead_frames")) * F
MIN = max(1, int(opt("min_frames"))) * F
HOLD = float(opt("hold"))
END = d["duration"] / 1e6
log = []


def as_list(v):
    return v if isinstance(v, list) else [x for x in str(v or "").split(",") if x.strip()]


# --- the words ---------------------------------------------------------------------------------------------------

def read_words(path):
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        tl.die(f"can't read {path}: {e}")
    out = []
    if isinstance(data, dict) and "transcription" in data:  # whisper.cpp
        current = None
        for entry in data["transcription"]:
            tokens = [t for t in entry.get("tokens") or [] if not re.fullmatch(r"\[_[^\]]*\]", t.get("text", ""))]
            if not tokens:  # plain -oj: one entry is one item (one word with -ml 1)
                if current:
                    out.append(current)
                    current = None
                out.append({"text": entry["text"], "start": entry["offsets"]["from"] / 1000,
                            "end": entry["offsets"]["to"] / 1000})
                continue
            for t in tokens:
                text = t["text"]
                if current is None or text.startswith(" "):
                    if current:
                        out.append(current)
                    current = {"text": text, "start": t["offsets"]["from"] / 1000, "end": t["offsets"]["to"] / 1000}
                else:  # punctuation or the rest of a word
                    current["text"] += text
                    current["end"] = t["offsets"]["to"] / 1000
        if current:
            out.append(current)
        return out
    if isinstance(data, dict) and "word_segments" in data:
        items = data["word_segments"]
    elif isinstance(data, dict) and "segments" in data:
        items = [w for s in data["segments"] for w in s.get("words") or []]
    elif isinstance(data, list):
        items = data
    else:
        tl.die(f"{path}: not a word list I can read (see the docstring)")
    for w in items:
        text = w.get("word", w.get("text"))
        if "start" in w and "end" in w:
            s, e = float(w["start"]), float(w["end"])
        elif "start_ms" in w and "end_ms" in w:
            s, e = w["start_ms"] / 1000, w["end_ms"] / 1000
        else:
            continue  # WhisperX leaves numbers it couldn't align untimed
        if text is not None:
            out.append({"text": str(text), "start": s, "end": e})
    return out


EDGE = set(string.punctuation + "“”‘’«»…–—¿¡") - set("$#@%'&")
keep_caps = {w.strip().lower(): w.strip() for w in as_list(opt("keep_caps"))}
words = []
raw_words = read_words(a.words)
for w in raw_words:
    text = w["text"].strip()
    if not text or re.fullmatch(r"[\[(].*[\])]", text):
        continue
    if opt("punct") == "strip":
        text = text.strip("".join(EDGE))
        if text.startswith("'") and not re.match(r"'(cause|em|til|n|s)\b", text, re.I):
            text = text.lstrip("'")
    if opt("case") == "lower":
        text = keep_caps.get(text.lower(), text.lower())
    if text:
        words.append({"text": text, "from": w["start"], "to": max(w["end"], w["start"])})
words.sort(key=lambda w: w["from"])
if not words:
    tl.die(f"no words in {a.words}")

# --- the style to copy -------------------------------------------------------------------------------------------
style = opt("style_from")
hits = tl.find_clips(d, style, types=("text",))
if not hits:
    t = tl.track_named(d, style)
    if t is None or t["type"] != "text" or not t["segments"]:
        tl.die(f"--style-from {style!r}: no text track or text segment by that name or id")
    hits = [(t, t["segments"][0])]
tmpl_track, tmpl_seg = hits[0]
if where.get(tmpl_seg["material_id"]) != "texts":
    tl.die(f"--style-from {style!r} isn't a text")
tmpl_mat = tl.record(d, where, tmpl_seg["material_id"])
tmpl_content = json.loads(tmpl_mat["content"])
if not tmpl_content.get("styles"):
    tl.die(f"--style-from {style!r}: that text has no style to copy")

# --- the captions track (replacing an old one if asked) ----------------------------------------------------------
name = opt("track")
old = tl.track_named(d, name)
if old is not None:
    if not a.replace:
        tl.die(f"there's already a track named {name!r}; pass --replace to replace it, or --track for another name")
    gone_ids = {s["material_id"] for s in old["segments"]} | {r for s in old["segments"] for r in s.get("extra_material_refs") or []}
    d["tracks"].remove(old)
    log.append(f"replaced the old {name} track ({len(old['segments'])} captions, {tl.drop_unused(d, gone_ids)} records removed)")
    where = tl.index(d)


def spans(patterns, exclude=None):
    ok = tl.matcher(patterns)
    return sorted((tl.start_of(s), tl.end_of(s)) for t in d["tracks"] if t is not exclude and ok(tl.name_of(t))
                  for s in t["segments"])


avoid_us = spans(as_list(opt("avoid")))
merged = []
for s0, s1 in avoid_us:
    if merged and s0 <= merged[-1][1] + tl.TOLERANCE_US:
        merged[-1] = (merged[-1][0], max(merged[-1][1], s1))
    else:
        merged.append((s0, s1))
stretches, cur = [], 0.0
min_stretch = max(float(opt("min_stretch")), 1e-9)
for s0, s1 in merged:
    if s0 / 1e6 - cur >= min_stretch:
        stretches.append((cur, s0 / 1e6))
    cur = max(cur, s1 / 1e6)
if END - cur >= min_stretch:
    stretches.append((cur, END))

y_rules = []
y_during = opt("y_during") or []
if isinstance(y_during, dict):
    y_during = [f"{k}={v}" for k, v in y_during.items()]
for rule in y_during:
    if "=" not in rule:
        tl.die(f"--y-during {rule!r}: give TRACKS=Y")
    pat, y = rule.rsplit("=", 1)
    y_rules.append((spans(pat), float(y)))


def snap(t):
    return round(t * fps) / fps


# --- timing, stretch by stretch ----------------------------------------------------------------------------------
captions, skipped = [], []
for g0, g1 in stretches:
    ws = [w for w in words if g0 <= w["from"] < g1]
    first = snap(g0) if snap(g0) >= g0 - 1e-9 else snap(g0) + F
    starts = []
    for w in ws:
        s = max(snap(w["from"] - LEAD), first)
        if starts:
            s = max(s, starts[-1] + MIN)
        starts.append(round(s, 6))
    for i, w in enumerate(ws):
        s = starts[i]
        nxt = starts[i + 1] if i + 1 < len(ws) else g1
        e = snap(min(nxt, w["to"] + HOLD, g1))
        if i + 1 < len(ws):
            e = min(max(e, s + MIN), nxt)
        if e - s < MIN - 1e-6:
            skipped.append(f"{w['text']!r} at {w['from']:.2f}: no room for {int(opt('min_frames'))} frame(s)")
            continue
        captions.append({"text": w["text"], "start": s, "end": e, "said": w["from"]})
outside = [w for w in words if not any(g0 <= w["from"] < g1 for g0, g1 in stretches)]
if outside:
    skipped.append(f"{len(outside)} word(s) said while an --avoid clip is on screen, in a stretch shorter than "
                   f"--min-stretch, or after the end of the video")

# --- caption clips: copies of the style text with their own word -------------------------------------------------
avoid_starts = sorted(s0 for s0, _ in avoid_us)
y_opt, x_opt = opt("y"), opt("x")
segs = []
for c in captions:
    mat = copy.deepcopy(tmpl_mat)
    mat["id"] = tl.new_id()
    content = copy.deepcopy(tmpl_content)
    content["text"] = c["text"]
    first_style = content["styles"][0]
    first_style["range"] = [0, len(c["text"].encode("utf-16-le")) // 2]
    if opt("size") is not None:
        first_style["size"] = float(opt("size"))
        mat["font_size"] = float(opt("size"))
    content["styles"] = [first_style]
    mat["content"] = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
    for k in ("words", "current_words"):
        if isinstance(mat.get(k), dict):
            mat[k] = {"start_time": [], "end_time": [], "text": []}
    if mat.get("base_content"):
        mat["base_content"] = ""
    M["texts"].append(mat)
    where[mat["id"]] = "texts"

    seg = copy.deepcopy(tmpl_seg)
    start_us, end_us = tl.snap_us(d, c["start"]), tl.snap_us(d, c["end"])
    nxt = next((x for x in avoid_starts if x > start_us), None)
    if nxt is not None and end_us > nxt:  # end exactly where the avoided clip starts, to the microsecond
        end_us = nxt
    end_us = min(end_us, d["duration"])
    refs, _ = tl.clone_refs(tmpl_seg.get("extra_material_refs") or [], d, where, d, where)
    seg.update(id=tl.new_id(), raw_segment_id=tl.new_id(), material_id=mat["id"],
               target_timerange={"start": start_us, "duration": end_us - start_us}, keyframe_refs=[],
               common_keyframes=[], extra_material_refs=refs, track_attribute=0)
    clip = seg.get("clip") or {"scale": {"x": 1.0, "y": 1.0}, "rotation": 0.0, "transform": {"x": 0.0, "y": 0.0},
                               "flip": {"vertical": False, "horizontal": False}, "alpha": 1.0}
    y = clip["transform"]["y"] if str(y_opt) == "keep" else float(y_opt)
    for rule_spans, rule_y in y_rules:
        if any(s0 <= start_us < s1 for s0, s1 in rule_spans):
            y = rule_y
            break
    x = clip["transform"]["x"] if str(x_opt) == "keep" else float(x_opt)
    clip["transform"] = {"x": x, "y": y}
    if opt("scale") is not None:
        clip["scale"] = {"x": float(opt("scale")), "y": float(opt("scale"))}
        if isinstance(seg.get("uniform_scale"), dict):
            seg["uniform_scale"] = {"on": True, "value": float(opt("scale"))}
    seg["clip"] = clip
    c.update(start=round(start_us / 1e6, 6), end=round(end_us / 1e6, 6), y=y)
    segs.append(seg)

track = tl.make_track("text", name, tmpl_track)
track["segments"] = segs
if opt("above"):
    anchor = tl.track_named(d, opt("above"))
    if anchor is None:
        tl.die(f"--above {opt('above')!r}: no track by that name")
    d["tracks"].insert(d["tracks"].index(anchor) + 1, track)
else:
    d["tracks"].append(track)
tl.renumber(d)
tl.save(d, a.out, a.src)

if a.report:
    json.dump(captions, open(a.report, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
log.append(f"{len(captions)} captions on a new '{name}' track, from {len(words)} words "
           f"({len(raw_words)} items in the transcript), styled like {tl.clip_label(d, where, tmpl_track, tmpl_seg)}")
if avoid_us:
    log.append("stretches between --avoid clips: " + ", ".join(f"{g0:.2f}-{g1:.2f}" for g0, g1 in stretches))
for s in skipped:
    log.append(f"  skipped {s}")
print("\n".join(log))
