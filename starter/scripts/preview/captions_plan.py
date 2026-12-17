# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""My captions for the full preview and the final render, from my word onsets: the caption path for the FFmpeg route.

    uv run scripts/preview/captions_plan.py <onsets.json> <edit voice> (--into <plan.json> | --out <captions.json>)
        --words-per-caption N --max-width F --pause-break S
        --lead-frames N --min-frames N --hold-frames N --case keep|lower|upper --punct keep|strip
        --font <font file> --size S --color "#RRGGBB" --x X --y Y [--stroke-color "#RRGGBB" --stroke-width PX]
        [--font-index I] [--fps 30] [--frame-width 1080]

<onsets.json> is what `cut.py onsets ... --json` writes: every word with its start in edit time, measured from the
loudness ("edit"). <edit voice> is my voice as the edit plays it (voice.wav from preview_layers.py), where the pauses
and the end of each word are measured.

How words become captions (every value is mine to set; nothing is assumed):
  --words-per-caption  the most words on screen at once.
  --max-width          the widest a caption may be, as a fraction of the frame, measured with the font at its size
                       (CapCut's sizes: text at size S is about (its width at 100 pt) x S/100 x 0.0058 of the frame).
                       A group that would be wider is split. A single word wider than this is reported.
  --pause-break        a pause longer than this many seconds always starts a new caption.
  --lead-frames        each caption comes in this many frames before its first word starts (0 for on the word).
  --hold-frames        when a pause follows a caption, it stays this many frames after its last word ends. With no
                       pause it runs until the next caption comes in.
  --min-frames         no caption is shorter than this, unless the next one has to come in first (those are listed).
  --case, --punct      keep, lower or upper case; keep or strip punctuation at the edges of each word.
Style: --font (a font file), --size (CapCut's font size x scale), --color, --x and --y (CapCut positions, -1 to 1,
y up), and optionally an outline (--stroke-color, --stroke-width in px). They become the plan's "caption_style".

--into writes "caption_style" and "captions" into an existing plan (full_preview.py's JSON) and keeps everything else;
the plan's "fps" and "size" are used when it has them. --out writes {"caption_style", "captions"} on its own. Then
full_preview.py checks every caption against the frame and the platforms' buttons. Needs ffmpeg.
"""
import argparse
import json
import os
import re
import sys

from PIL import ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "cut"))
from cut import MIN_PAUSE, loudness, quiet_runs  # noqa: E402

K = 0.0058   # as full_preview.py: text at size S is (width at 100 pt) x S/100 x K frame widths wide


def fmt(word, case, punct):
    w = word.strip()
    if punct == "strip":
        w = re.sub(r"^[^\w']+|[^\w']+$", "", w)
    return {"keep": w, "lower": w.lower(), "upper": w.upper()}[case]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("onsets")
    p.add_argument("voice")
    out = p.add_mutually_exclusive_group(required=True)
    out.add_argument("--into")
    out.add_argument("--out")
    p.add_argument("--words-per-caption", type=int, required=True)
    p.add_argument("--max-width", type=float, required=True)
    p.add_argument("--pause-break", type=float, required=True)
    p.add_argument("--lead-frames", type=int, required=True)
    p.add_argument("--min-frames", type=int, required=True)
    p.add_argument("--hold-frames", type=int, required=True)
    p.add_argument("--case", choices=("keep", "lower", "upper"), required=True)
    p.add_argument("--punct", choices=("keep", "strip"), required=True)
    p.add_argument("--font", required=True)
    p.add_argument("--size", type=float, required=True)
    p.add_argument("--color", required=True)
    p.add_argument("--x", type=float, required=True)
    p.add_argument("--y", type=float, required=True)
    p.add_argument("--stroke-color")
    p.add_argument("--stroke-width", type=float, default=0)
    p.add_argument("--font-index", type=int, default=0)
    p.add_argument("--fps", type=float)
    p.add_argument("--frame-width", type=int)
    a = p.parse_args()
    if a.words_per_caption < 1 or not 0 < a.max_width <= 1:
        sys.exit("--words-per-caption is 1 or more, --max-width a fraction of the frame (0 to 1)")
    if not os.path.isfile(a.font):
        sys.exit(f"no font file at {a.font}")

    plan = json.load(open(a.into, encoding="utf-8")) if a.into else {}
    fps = a.fps or plan.get("fps") or 30
    width = a.frame_width or (plan.get("size") or [1080])[0]
    words = sorted(json.load(open(a.onsets, encoding="utf-8")), key=lambda w: w["edit"])
    if not words:
        sys.exit(f"{a.onsets} has no words")

    # where each word ends and how long the pause after it is, from the loudness of my edit voice
    db, _, speech = loudness(a.voice)
    total = len(db) * 0.01
    pauses = [r for r in quiet_runs(speech) if r[1] - r[0] >= MIN_PAUSE]
    ends, gaps = [], []
    for i, w in enumerate(words):
        nxt = words[i + 1]["edit"] if i + 1 < len(words) else total
        q = next((r for r in pauses if w["edit"] + 0.02 < r[0] < nxt), None)
        ends.append(q[0] if q else nxt)
        gaps.append(max(0.0, nxt - q[0]) if q else 0.0)

    em = a.size * K * width
    f = ImageFont.truetype(a.font, size=max(1, int(round(em))), index=a.font_index)
    texts = [fmt(w["word"], a.case, a.punct) for w in words]

    def frac(idx):
        line = " ".join(texts[i] for i in idx if texts[i])
        return (f.getlength(line) + 2 * a.stroke_width) / width

    groups, cur, why = [], [], {"words": 0, "width": 0, "pause": 0}
    for i in range(len(words)):
        if cur:
            reason = ("pause" if gaps[cur[-1]] > a.pause_break else
                      "words" if len(cur) >= a.words_per_caption else
                      "width" if frac(cur + [i]) > a.max_width else None)
            if reason:
                why[reason] += 1
                groups.append(cur)
                cur = []
        cur.append(i)
    groups.append(cur)

    snap = lambda t: round(t * fps) / fps
    starts = [max(0.0, snap(words[g[0]]["edit"] - a.lead_frames / fps)) for g in groups]
    caps, short, wide = [], [], []
    for j, g in enumerate(groups):
        start = starts[j]
        nxt = starts[j + 1] if j + 1 < len(groups) else None
        last = g[-1]
        end = ends[last] + a.hold_frames / fps if (gaps[last] > 0 or nxt is None) else nxt
        end = max(end, start + a.min_frames / fps)
        if nxt is not None and end > nxt:
            end = nxt
        end = snap(end)
        text = " ".join(texts[i] for i in g if texts[i])
        if not text:
            continue
        if round((end - start) * fps) < a.min_frames:
            short.append(f"{start:.2f} s \"{text}\": {round((end - start) * fps)} frames (the next caption comes in)")
        if len(g) == 1 and frac(g) > a.max_width:
            wide.append(f"{start:.2f} s \"{text}\": {frac(g):.2f} of the frame on its own")
        caps.append({"text": text, "start": round(start, 3), "end": round(end, 3)})

    style = {"font": os.path.abspath(a.font), "size": a.size, "color": a.color, "x": a.x, "y": a.y}
    if a.font_index:
        style["font_index"] = a.font_index
    if a.stroke_width:
        style.update(stroke_color=a.stroke_color or "#000000", stroke_width=a.stroke_width)
    if a.into:
        had = len(plan.get("captions", []))
        plan["caption_style"], plan["captions"] = style, caps
        json.dump(plan, open(a.into, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        where = f"{a.into}" + (f" (replacing its {had} captions)" if had else "")
    else:
        json.dump({"caption_style": style, "captions": caps}, open(a.out, "w", encoding="utf-8"), indent=1,
                  ensure_ascii=False)
        where = a.out
    for c in caps:
        print(f"{c['start']:7.2f} {c['end']:7.2f}  {c['text']}")
    print(f"{len(caps)} captions from {len(words)} words into {where}. New caption at: a pause over "
          f"{a.pause_break} s {why['pause']}x, {a.words_per_caption} words {why['words']}x, the width {why['width']}x.")
    for s in short:
        print("shorter than --min-frames:", s)
    for s in wide:
        print("wider than --max-width:", s)


if __name__ == "__main__":
    main()
