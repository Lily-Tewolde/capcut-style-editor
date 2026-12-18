#!/usr/bin/env python3
"""cut.py: splice a talking clip cleanly, from the cut plan. Standard library only, plus ffmpeg (and whisper-cli
for `retranscribe`). Nothing is uploaded.

  cut.py check  <raw clip> <cutplan.md> [--words <name>.whisper.json] [--max-pause S] [--write <new cutplan.md>]
  cut.py listen <raw clip> <cutplan.md> <out.m4a> [--pieces 5-7 | --around 6] [--swap 6=12.30-14.55] [--audio F]
  cut.py hook   <raw clip> <cutplan.md> <out folder> [--words <name>.whisper.json] [--seconds 15]
  cut.py retranscribe <raw clip> <cutplan.md> [--pieces 5-7] [--model M]
  cut.py onsets <raw clip> <cutplan.md> --words <name>.whisper.json [--json out.json]

The cut plan is a Markdown table with one row per piece, in edit order, like:

  | # | Edit | Source | Section | What I say |
  |---|---|---|---|---|
  | 1 | 0.00-2.41 | 63.12-65.53 | hook | Here are three things I automated |

Source is the range in the raw clip, in seconds. The column is found by its header ("Source"); Edit is rewritten by
`check --write` from the sources, so it never drifts.

check   Measures where speech really starts and stops from the loudness (whisper's word times aren't precise enough to
        cut on) and checks every piece:
        - each start and end sits in a real pause (0.15 s of quiet or more), with a little room before the first sound
          and after the last. A quiet gap shorter than that is inside a word (the closure of a t, k or p), so an end
          there cuts the word off.
        - pauses left inside a piece, with their length (how long a pause survives is a style choice: --max-pause).
        - with --words: a word or phrase said twice in a row inside a piece (a stutter), the same phrase at the end of
          one piece and the start of the next, and pieces that open with the same words (a retake kept twice).
          Whisper tidies stutters away, so a clean transcript proves little: use `retranscribe` on anything doubtful.
        --write saves a new cut plan with the safe fixes made: an edge inside speech or a short dip moves to the
        nearest real pause when that's within 0.3 s, edges get their room, and with --max-pause a piece is split at
        any pause longer than that. Anything bigger is reported, never moved.
listen  An m4a of the cut as the edit will play it, hard cuts and all: the whole cut, a few pieces (--pieces 5-7), or
        one splice with a piece of context either side (--around 6). --swap N=A-B plays another take for piece N, for
        a listen-back of each option. --audio plays a processed voice file with the same timing as the raw clip.
hook    The first --seconds of the cut as a rough video, the first 3 seconds as one 4x3 grid (what a scroller sees
        with the sound off), the whole stretch at one frame a second, and, with --words, each word's time in the
        edit. Prints the cuts in the first 8 seconds and any stretch longer than 1.5 s without one.
onsets  Every word's start in edit time, measured from the loudness, next to whisper's time. Whisper often lands a
        few frames late, so big text and captions are timed from these. A word after a pause is measured from where
        the sound starts; a word in the middle of a phrase from the dip before it, which is less sure, so it's marked
        to check by ear.
retranscribe
        Transcribes every piece on its own, with a little silence in front, twice: plain, and with a prompt full of
        disfluencies that makes whisper write repeats and false starts down. Read the two side by side; the prompt can
        also invent words on short pieces.
"""
import argparse
import array
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

HOP = 0.01          # seconds per loudness frame
MIN_PAUSE = 0.15    # a quiet stretch at least this long is a real pause; shorter is inside a word
LEAD = 0.04         # room left before the first sound of a piece
TAIL = 0.06         # room left after its last sound
SNAP = 0.30         # --write only moves an edge this far, at most
DISFLUENT = "Umm, so, like, I- I- I was, uh, thinking, um, that, that we could, like, you know, try it."
RANGE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*s?\s*$")


# ---- the cut plan ---------------------------------------------------------------------------------------------

def read_plan(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    header, src_col, edit_col, rows = None, None, None, []
    for i, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if header is None and any(c.lower().startswith("source") for c in cells):
            header = cells
            src_col = next(j for j, c in enumerate(cells) if c.lower().startswith("source"))
            edit_col = next((j for j, c in enumerate(cells) if c.lower().startswith("edit")), None)
            continue
        if header is None or not re.match(r"^\d+$", cells[0]) or src_col >= len(cells):
            continue
        m = RANGE.match(cells[src_col])
        if not m:
            sys.exit(f"{path}:{i + 1}: piece {cells[0]} has no source range like 12.30-14.55 in its Source column")
        rows.append({"line": i, "n": int(cells[0]), "cells": cells, "s0": float(m[1]), "s1": float(m[2])})
    if header is None:
        sys.exit(f"{path}: no table with a 'Source' column")
    if not rows:
        sys.exit(f"{path}: the table has no pieces")
    for r in rows:
        if r["s1"] <= r["s0"]:
            sys.exit(f"piece {r['n']}: the source range ends before it starts")
    return {"lines": lines, "header": header, "src": src_col, "edit": edit_col, "rows": rows}


def write_plan(plan, pieces, path):
    """pieces: list of (cells, s0, s1) in edit order. Renumbers, rewrites Source and Edit."""
    out, t, first = [], 0.0, plan["rows"][0]["line"]
    last = plan["rows"][-1]["line"]
    keep_before = plan["lines"][:first]
    keep_after = plan["lines"][last + 1:]
    for n, (cells, s0, s1) in enumerate(pieces, 1):
        cells = list(cells)
        cells[0] = str(n)
        cells[plan["src"]] = f"{s0:.2f}-{s1:.2f}"
        if plan["edit"] is not None:
            cells[plan["edit"]] = f"{t:.2f}-{t + s1 - s0:.2f}"
        t += s1 - s0
        out.append("| " + " | ".join(cells) + " |")
    Path(path).write_text("\n".join(keep_before + out + keep_after) + "\n", encoding="utf-8")


def pick(rows, spec):
    if not spec:
        return rows
    a, _, b = spec.partition("-")
    a, b = int(a), int(b or a)
    chosen = [r for r in rows if a <= r["n"] <= b]
    if not chosen:
        sys.exit(f"no pieces numbered {spec}")
    return chosen


def swaps(rows, specs):
    by_n = {}
    for s in specs or []:
        n, _, rng = s.partition("=")
        m = RANGE.match(rng)
        if not m:
            sys.exit(f"--swap {s}: use N=12.30-14.55")
        by_n[int(n)] = (float(m[1]), float(m[2]))
    return [dict(r, s0=by_n[r["n"]][0], s1=by_n[r["n"]][1]) if r["n"] in by_n else r for r in rows]


# ---- loudness -------------------------------------------------------------------------------------------------

def loudness(media):
    """dB per HOP frame of the clip's audio, the speech threshold, and per-frame speech flags."""
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "a.wav")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", media, "-vn", "-ac", "1", "-ar", "16000",
                        "-c:a", "pcm_s16le", wav], check=True)
        with wave.open(wav) as w:
            sr = w.getframerate()
            a = array.array("h", w.readframes(w.getnframes()))
    hop = int(sr * HOP)
    db = []
    for i in range(0, len(a) - hop + 1, hop):
        seg = a[i:i + hop]
        db.append(20 * math.log10(math.sqrt(sum(x * x for x in seg) / hop) / 32768 + 1e-9))
    s = sorted(db)
    floor = max(s[int(len(s) * 0.10)], -80.0)
    loud = s[int(len(s) * 0.95)]
    thr = floor + 0.35 * (loud - floor)
    return db, thr, [d > thr for d in db]


def quiet_runs(speech):
    """[(start s, end s)] of every quiet stretch."""
    runs, i = [], 0
    while i < len(speech):
        if speech[i]:
            i += 1
            continue
        j = i
        while j < len(speech) and not speech[j]:
            j += 1
        runs.append((i * HOP, j * HOP))
        i = j
    return runs


def where(t, runs):
    """('pause' | 'dip' | 'speech', the quiet run t is in or None)."""
    for a, b in runs:
        if a <= t < b:
            return ("pause" if b - a >= MIN_PAUSE else "dip"), (a, b)
    return "speech", None


def pauses_between(runs, t0, t1, at_least):
    return [(a, b) for a, b in runs if b - a >= at_least and a > t0 and b < t1]


def fix_start(t, runs):
    """A start that sits in a real pause, with LEAD before the next sound, or None if that's more than SNAP away."""
    kind, run = where(t, runs)
    if kind == "pause":
        a, b = run
        return max(a, min(t, b - LEAD))
    before = [r for r in runs if r[1] - r[0] >= MIN_PAUSE and r[1] <= t + 1e-9]
    if before and t - (before[-1][1] - LEAD) <= SNAP:
        a, b = before[-1]
        return max(a, b - LEAD)
    return None


def fix_end(t, runs):
    kind, run = where(t, runs)
    if kind == "pause":
        a, b = run
        return min(b, max(t, a + TAIL))
    after = [r for r in runs if r[1] - r[0] >= MIN_PAUSE and r[0] >= t - 1e-9]
    if after and (after[0][0] + TAIL) - t <= SNAP:
        a, b = after[0]
        return min(b, a + TAIL)
    return None


def nearest(t, runs):
    real = [r for r in runs if r[1] - r[0] >= MIN_PAUSE]
    before = [r for r in real if r[0] <= t]
    after = [r for r in real if r[1] >= t]
    out = []
    if before:
        out.append(f"pause before at {before[-1][0]:.2f}-{before[-1][1]:.2f}")
    if after:
        out.append(f"pause after at {after[0][0]:.2f}-{after[0][1]:.2f}")
    return "; ".join(out) or "no real pause near"


# ---- words ----------------------------------------------------------------------------------------------------

def read_words(path):
    """[(start, end, text, norm)] from whisper.cpp's full JSON (-ojf). A word's start is its first token's DTW time when
    there is one (much closer to the real onset than the segment offsets, though often a little late)."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    words = []
    for seg in d.get("transcription", []):
        for tok in seg.get("tokens", []):
            text = tok.get("text", "")
            if text.startswith("[_") or not text.strip():
                continue
            dtw = tok.get("t_dtw", -1)
            t0 = dtw / 100 if dtw is not None and dtw >= 0 else tok["offsets"]["from"] / 1000
            t1 = max(t0, tok["offsets"]["to"] / 1000)
            if text.startswith(" ") or not words:
                words.append([t0, t1, text.strip()])
            else:
                words[-1][1] = max(words[-1][1], t1)
                words[-1][2] += text
    out = []
    for t0, t1, text in words:
        norm = re.sub(r"[^\w']+", "", text.lower())
        if norm:
            out.append((t0, t1, text, norm))
    return out


def speech_stretches(speech):
    """[(start, end)] of the speech between real pauses."""
    edges = [0.0]
    for a, b in quiet_runs(speech):
        if b - a >= MIN_PAUSE:
            edges += [a, b]
    edges.append(len(speech) * HOP)
    return [(edges[i], edges[i + 1]) for i in range(0, len(edges) - 1, 2) if edges[i + 1] > edges[i]]


def piece_words(words, s0, s1, stretches=None):
    """The words said inside a piece. Whisper's word times can be a little early or late, so with the loudness's
    speech stretches a word goes with the stretch nearest its time: a stretch wholly inside the piece brings all its
    words, one wholly outside none, and only a stretch the piece cuts through falls back to the word's own time."""
    if not stretches:
        return [w for w in words if s0 - 0.02 <= w[0] < s1]
    out = []
    for w in words:
        t = w[0]
        a, b = min(stretches, key=lambda r: 0 if r[0] <= t < r[1] else min(abs(t - r[0]), abs(t - r[1])))
        if a >= s0 - 0.05 and b <= s1 + 0.05:
            out.append(w)
        elif b > s0 and a < s1 and s0 - 0.02 <= t < s1:
            out.append(w)
    return out


def plain(text):
    return re.sub(r"[^\w\s]", "", text.lower().replace("(cont.)", "")).split()


def repeats_inside(ws):
    """Back-to-back repeats of one, two or three words."""
    n = [w[3] for w in ws]
    found = []
    for k in (3, 2, 1):
        i = 0
        while i + 2 * k <= len(n):
            if n[i:i + k] == n[i + k:i + 2 * k]:
                found.append((ws[i][0], " ".join(w[2] for w in ws[i:i + k])))
                i += 2 * k
            else:
                i += 1
    return found


# ---- commands -------------------------------------------------------------------------------------------------

def cmd_check(a):
    plan = read_plan(a.plan)
    db, thr, speech = loudness(a.raw)
    runs = quiet_runs(speech)
    words = read_words(a.words) if a.words else None
    stretches = speech_stretches(speech)
    rows = plan["rows"]
    print(f"loudness threshold {thr:.1f} dB; a real pause is {MIN_PAUSE:.2f} s or more")
    problems, fixed, report = 0, [], []
    for i, r in enumerate(rows):
        s0, s1, notes, fine = r["s0"], r["s1"], [], []
        k0, run0 = where(s0, runs)
        k1, run1 = where(s1 - 1e-6, runs)
        if k0 != "pause":
            notes.append(f"start {s0:.2f} is inside {'speech' if k0 == 'speech' else 'a word (a quiet gap under 0.15 s)'}"
                         f" ({nearest(s0, runs)})")
        elif run0[1] - s0 < LEAD - 1e-6:
            notes.append(f"start {s0:.2f} leaves only {max(0, run0[1] - s0):.2f} s before the first sound")
        if k1 != "pause":
            notes.append(f"end {s1:.2f} is inside {'speech' if k1 == 'speech' else 'a word (a quiet gap under 0.15 s): the word is cut off'}"
                         f" ({nearest(s1, runs)})")
        elif s1 - run1[0] < TAIL - 1e-6:
            notes.append(f"end {s1:.2f} leaves only {max(0, s1 - run1[0]):.2f} s after the last sound")
        inner = pauses_between(runs, s0 + LEAD, s1 - TAIL, MIN_PAUSE)
        for pa, pb in inner:
            if a.max_pause is None:
                notes.append(f"pause of {pb - pa:.2f} s inside, at {pa:.2f} (set --max-pause to my rule)")
            elif pb - pa > a.max_pause:
                notes.append(f"pause of {pb - pa:.2f} s inside, at {pa:.2f} (longer than --max-pause)")
            else:
                fine.append(f"pause of {pb - pa:.2f} s inside, at {pa:.2f}: within --max-pause, fine")
        if words is not None:
            ws = piece_words(words, s0, s1, stretches)
            r["words"] = ws
            said, heard = plain(r["cells"][-1]), [x for w in ws for x in plain(w[2])]
            if said and heard and said != heard:
                notes.append(f"What I say doesn't match the words in this piece: heard \"{' '.join(heard)}\" "
                             f"(a word cut off or left over at an edge?)")
            for t, phrase in repeats_inside(ws):
                notes.append(f"said twice in a row at {t:.2f}: \"{phrase}\" (a stutter? keep the last clean run)")
            if not ws:
                notes.append("no words from the transcript fall in this piece")
        problems += len(notes)
        report.append((r, notes, fine))

        # the safe fixes, for --write
        n0 = fix_start(s0, runs) if (k0 != "pause" or run0[1] - s0 < LEAD) else s0
        n1 = fix_end(s1 - 1e-6, runs) if (k1 != "pause" or s1 - run1[0] < TAIL) else s1
        n0 = s0 if n0 is None else n0
        n1 = s1 if n1 is None else n1
        parts, start = [], n0
        if a.max_pause is not None:
            for pa, pb in pauses_between(runs, n0 + LEAD, n1 - TAIL, MIN_PAUSE):
                if pb - pa > a.max_pause:
                    parts.append((start, min(pb, pa + TAIL)))
                    start = max(pa, pb - LEAD)
        parts.append((start, n1))
        kept = [pp for pp in parts if pp[1] - pp[0] > 0.05]
        for k, (p0, p1) in enumerate(kept):
            cells = list(r["cells"])
            if len(kept) > 1 and words is not None:
                cells[-1] = " ".join(w[2] for w in piece_words(words, p0, p1, stretches)) or cells[-1]
            elif k:
                cells[-1] = "(cont.) " + cells[-1]
            fixed.append((cells, p0, p1))

    if words is not None:
        def head(r, k):
            return [w[3] for w in r.get("words", [])[:k]]
        def tail(r, k):
            return [w[3] for w in r.get("words", [])[-k:]]
        for x, y in zip(rows, rows[1:]):
            for k in (4, 3, 2):
                if len(x.get("words", [])) >= k and len(y.get("words", [])) >= k and tail(x, k) == head(y, k):
                    report[rows.index(y)][1].append(f"opens with \"{' '.join(head(y, k))}\", the same words piece "
                                                    f"{x['n']} ends on: said twice across the splice")
                    problems += 1
                    break
        seen = {}
        for r in rows:
            h = tuple(head(r, 3))
            if len(h) == 3 and h in seen:
                report[rows.index(r)][1].append(f"opens with the same three words as piece {seen[h]}: a retake kept "
                                                f"twice? A retake that starts with the same words replaces the earlier one")
                problems += 1
            seen.setdefault(h, r["n"])
        for x, y in zip(rows, rows[1:]):
            if x.get("words") and y.get("words") and x["words"][0][3] == y["words"][0][3] and len(x["words"]) > 1 \
                    and tuple(head(x, 3)) != tuple(head(y, 3)):
                report[rows.index(y)][1].append(f"starts with the same word as piece {x['n']} (\"{x['words'][0][2]}\"):"
                                                f" check it isn't a retake of it")
                problems += 1

    total = sum(r["s1"] - r["s0"] for r in rows)
    for r, notes, fine in report:
        mark = "ok " if not notes else "!! "
        print(f"{mark}piece {r['n']:>3}  {r['s0']:8.2f}-{r['s1']:<8.2f} {r['s1'] - r['s0']:5.2f} s")
        for n in notes:
            print(f"        {n}")
        for n in fine:
            print(f"        - {n}")
    print(f"{len(rows)} pieces, {total:.2f} s; {problems} things to look at")
    if a.write:
        write_plan(plan, fixed, a.write)
        new_total = sum(p1 - p0 for _, p0, p1 in fixed)
        print(f"wrote {a.write}: {len(fixed)} pieces, {new_total:.2f} s. Run check on it again: anything it couldn't "
              f"fix safely is still there.")


def audio_graph(rows, label="a", video=False):
    parts, names = [], []
    for i, r in enumerate(rows):
        parts.append(f"[0:a]atrim=start={r['s0']:.4f}:end={r['s1']:.4f},asetpts=PTS-STARTPTS[{label}{i}]")
        if video:
            parts.append(f"[0:v]trim=start={r['s0']:.4f}:end={r['s1']:.4f},setpts=PTS-STARTPTS[v{i}]")
            names.append(f"[v{i}][{label}{i}]")
        else:
            names.append(f"[{label}{i}]")
    parts.append("".join(names) + f"concat=n={len(rows)}:v={1 if video else 0}:a=1" + ("[v][out]" if video else "[out]"))
    return ";".join(parts)


def cmd_listen(a):
    plan = read_plan(a.plan)
    rows = plan["rows"]
    if a.around is not None:
        rows = pick(rows, f"{max(1, a.around - 1)}-{a.around + 1}")
    else:
        rows = pick(rows, a.pieces)
    rows = swaps(rows, a.swap)
    src = a.audio or a.raw
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", src, "-filter_complex", audio_graph(rows),
                    "-map", "[out]", "-c:a", "aac", "-b:a", "192k", a.out], check=True)
    print(f"{a.out}: pieces {rows[0]['n']} to {rows[-1]['n']}, {sum(r['s1'] - r['s0'] for r in rows):.2f} s")


def cmd_hook(a):
    plan = read_plan(a.plan)
    os.makedirs(a.out, exist_ok=True)
    rows, t = [], 0.0
    for r in plan["rows"]:
        if t >= a.seconds:
            break
        keep = min(r["s1"] - r["s0"], a.seconds - t)
        rows.append(dict(r, s1=r["s0"] + keep, edit0=t))
        t += keep
    clip = os.path.join(a.out, "hook_preview.mp4")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", a.raw, "-filter_complex",
                    audio_graph(rows, video=True), "-map", "[v]", "-map", "[out]", "-c:v", "libx264", "-crf", "20",
                    "-c:a", "aac", clip], check=True)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", clip, "-t", "3", "-vf",
                    "fps=4,scale=360:-2,tile=4x3", "-frames:v", "1", os.path.join(a.out, "hook_sheet.png")], check=True)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", clip, "-t", f"{a.seconds}", "-vf",
                    "fps=1,scale=216:-2,tile=5x3", "-frames:v", "1", os.path.join(a.out, "hook_sheet_15s.png")],
                   check=True)
    cuts = [r["edit0"] for r in rows[1:]]
    print(f"{clip}, hook_sheet.png (first 3 s at 4 frames a second), hook_sheet_15s.png (1 a second)")
    early = [c for c in cuts if c < 8]
    print("cuts in the first 8 s: " + (", ".join(f"{c:.2f}" for c in early) or "none"))
    marks = [0.0] + early + [min(8.0, t)]
    gaps = [(x, y) for x, y in zip(marks, marks[1:]) if y - x > 1.5]
    print("stretches over 1.5 s with no cut (fill with words or pictures, or cut tighter): "
          + (", ".join(f"{x:.2f}-{y:.2f}" for x, y in gaps) or "none"))
    if a.words:
        words = read_words(a.words)
        stretches = speech_stretches(loudness(a.raw)[2])
        lines = []
        for r in rows:
            for w in piece_words(words, r["s0"], plan["rows"][rows.index(r)]["s1"], stretches):
                if w[0] - r["s0"] >= r["s1"] - r["s0"]:
                    continue
                lines.append(f"{r['edit0'] + max(w[0], r['s0']) - r['s0']:6.2f}  {w[2]}")
        Path(a.out, "hook_words.txt").write_text("\n".join(lines) + "\n")
        print(f"hook_words.txt: {len(lines)} words with their edit times (whisper's times; it often runs a little late)")


def cmd_retranscribe(a):
    plan = read_plan(a.plan)
    rows = pick(plan["rows"], a.pieces)
    model = a.model or os.environ.get("WHISPER_MODEL") or os.path.expanduser(
        "~/.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin")
    if not os.path.exists(model):
        sys.exit(f"no Whisper model at {model} (set WHISPER_MODEL or pass --model)")
    with tempfile.TemporaryDirectory() as tmp:
        for r in rows:
            wav = os.path.join(tmp, f"p{r['n']}.wav")
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", a.raw, "-ss", f"{r['s0']:.3f}",
                            "-to", f"{r['s1']:.3f}", "-vn", "-ac", "1", "-ar", "16000",
                            "-af", "adelay=300|300,apad=pad_dur=0.3", "-c:a", "pcm_s16le", wav], check=True)
            texts = []
            for prompt in (None, DISFLUENT):
                cmd = ["whisper-cli", "-m", model, "-f", wav, "-l", a.lang, "-np", "-nt"]
                if prompt:
                    cmd += ["--prompt", prompt]
                out = subprocess.run(cmd, capture_output=True, text=True).stdout
                texts.append(" ".join(out.split()))
            print(f"piece {r['n']:>3}  {r['s0']:.2f}-{r['s1']:.2f}")
            print(f"   plain:     {texts[0]}")
            print(f"   stutters:  {texts[1]}")


def cmd_onsets(a):
    """Every word's start in edit time, measured from the loudness, for timing big text and captions."""
    plan = read_plan(a.plan)
    db, thr, speech = loudness(a.raw)
    words = read_words(a.words)
    stretches = speech_stretches(speech)
    n = len(db)
    rising = [i for i in range(1, n) if speech[i] and not speech[i - 1]]
    out, t = [], 0.0
    for r in plan["rows"]:
        prev_tw, prev_on = r["s0"] - 0.35, r["s0"] - HOP
        for w in piece_words(words, r["s0"], r["s1"], stretches):
            tw = max(w[0], r["s0"])
            # a pause only counts for this word if it comes after the word before it
            lo = int(max(r["s0"], prev_tw + 0.05, prev_on + 0.05, tw - 0.35) / HOP)
            hi = int(min(r["s1"], tw + 0.10) / HOP)
            starts = [i for i in rising if lo <= i <= hi]
            if starts:
                i, how = starts[-1], "after a pause"
            else:
                a0 = int(max(r["s0"], prev_on + 0.05, tw - 0.25) / HOP)
                a1 = max(int(tw / HOP), a0 + 1)
                window = range(a0, min(a1, n))
                i = (min(window, key=lambda k: db[k]) + 1) if len(window) else int(tw / HOP)
                how = "mid-phrase dip: check by ear"
            src = max(r["s0"], min(r["s1"], i * HOP))
            out.append({"word": w[2], "piece": r["n"], "source": round(src, 3), "whisper_edit": round(t + tw - r["s0"], 3),
                        "edit": round(t + src - r["s0"], 3), "how": how})
            prev_tw, prev_on = tw, src
        t += r["s1"] - r["s0"]
    print(f"{'edit':>7} {'whisper':>8} {'diff':>6}  word")
    for o in out:
        print(f"{o['edit']:7.2f} {o['whisper_edit']:8.2f} {o['edit'] - o['whisper_edit']:+6.2f}  {o['word']}"
              + ("" if o["how"] == "after a pause" else "   (" + o["how"] + ")"))
    late = [o for o in out if o["whisper_edit"] - o["edit"] > 1.5 / 30]
    print(f"{len(out)} words; whisper is more than a frame late on {len(late)} of them. Time text from 'edit', "
          f"never from whisper.")
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1))
        print(f"wrote {a.json}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("raw"); c.add_argument("plan")
    c.add_argument("--words"); c.add_argument("--max-pause", type=float); c.add_argument("--write")
    l = sub.add_parser("listen")
    l.add_argument("raw"); l.add_argument("plan"); l.add_argument("out")
    l.add_argument("--pieces"); l.add_argument("--around", type=int)
    l.add_argument("--swap", action="append"); l.add_argument("--audio")
    h = sub.add_parser("hook")
    h.add_argument("raw"); h.add_argument("plan"); h.add_argument("out")
    h.add_argument("--words"); h.add_argument("--seconds", type=float, default=15)
    t = sub.add_parser("retranscribe")
    t.add_argument("raw"); t.add_argument("plan")
    t.add_argument("--pieces"); t.add_argument("--model"); t.add_argument("--lang", default="en")
    o = sub.add_parser("onsets")
    o.add_argument("raw"); o.add_argument("plan"); o.add_argument("--words", required=True); o.add_argument("--json")
    a = p.parse_args()
    {"check": cmd_check, "listen": cmd_listen, "hook": cmd_hook, "retranscribe": cmd_retranscribe,
     "onsets": cmd_onsets}[a.cmd](a)


if __name__ == "__main__":
    main()
