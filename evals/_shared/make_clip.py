#!/usr/bin/env python3
"""make_clip.py <out folder> [--plan] [--home] [--pictures]

Builds a made-up creator's workspace for the plugin evals (no real footage anywhere):
  raw/clip.mp4                   a spoken talking-head stand-in made with macOS `say`: a false start, the hook said
                                 twice, a stutter ("number one, number one"), a body and an ending
  transcripts/clip.whisper.json  its transcript in whisper.cpp's -ojf shape, word times placed inside the measured
                                 speech (like a real transcript, not exact)
  transcripts/clip.cutplan.md    (--plan) a reasonable cut plan: the clean hook take, the body, the ending
  base/                          (--home) a home base copied from the kit's starter/, set up for the FFmpeg route
  pics/                          (--pictures) three pictures to cut out: a flat logo, a see-through sticker, a ring
  base/style-guide.md            (--learned) a few cut rules filled in, as if the first session had happened
  examples/finished-1.mp4        (--examples) a "finished" video cut from the clip, for the setup eval
Stdlib only, plus ffmpeg and say.
"""
import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SENTENCES = [
    "Um, okay, wait.",
    "I automated my whole week with Claude.",
    "I automated my whole week with Claude, and it took ten minutes.",
    "Here's how.",
    "Number one, number one is my inbox.",
    "Claude reads every email and drafts the replies in my voice.",
    "Number two is my calendar.",
    "It moves meetings so I get a free afternoon.",
    "That's the whole system. Comment calendar and I'll send it to you.",
]
GAPS = [1500, 900, 700, 900, 650, 700, 900, 650, 900, 1200]   # ms of silence before each sentence and at the end

spec = importlib.util.spec_from_file_location("cut", ROOT / "starter" / "scripts" / "cut" / "cut.py")
cut = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cut)


def sh(*args):
    subprocess.run([str(a) for a in args], check=True)


def make_clip(out):
    (out / "raw").mkdir(parents=True, exist_ok=True)
    (out / "transcripts").mkdir(exist_ok=True)
    text = "".join(f"[[slnc {g}]] {s} " for g, s in zip(GAPS, SENTENCES)) + f"[[slnc {GAPS[-1]}]]"
    aiff = out / "raw" / "speech.aiff"
    sh("say", "-o", aiff, text)
    clip = out / "raw" / "clip.mp4"
    sh("ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30", "-i", aiff,
       "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", clip)
    aiff.unlink()
    _, _, speech = cut.loudness(str(clip))
    runs = [r for r in cut.quiet_runs(speech) if r[1] - r[0] >= 0.45]
    chunks = [(a[1], b[0]) for a, b in zip(runs, runs[1:])]
    if len(chunks) != len(SENTENCES):
        sys.exit(f"expected {len(SENTENCES)} spoken sentences, measured {len(chunks)}: {chunks}")
    toks = [{"text": "[_BEG_]", "offsets": {"from": 0, "to": 0}, "t_dtw": -1}]
    inner = [r for r in cut.quiet_runs(speech) if r[1] - r[0] >= 0.15]
    for (a, b), sentence in zip(chunks, SENTENCES):
        # where a sentence has comma pauses the speech shows, its words follow them, like a real transcript
        parts = [p.split() for p in sentence.split(",") if p.strip()]
        gaps = [r for r in inner if a < r[0] and r[1] < b]
        spans = [(a, b)]
        if len(gaps) == len(parts) - 1:
            edges = [a] + [x for g in gaps for x in g] + [b]
            spans = [(edges[i], edges[i + 1]) for i in range(0, len(edges), 2)]
        else:
            parts = [sentence.split()]
        for (pa, pb), words in zip(spans, parts):
            step = (pb - pa) / len(words)
            for i, w in enumerate(words):
                t = pa + i * step + 0.06   # whisper's times usually run a little late
                toks.append({"text": " " + w, "offsets": {"from": int(t * 1000), "to": int((t + step) * 1000)},
                             "t_dtw": int(round(t * 100))})
    (out / "transcripts" / "clip.whisper.json").write_text(json.dumps({"transcription": [{"tokens": toks}]}))
    (out / "transcripts" / "clip.txt").write_text(" ".join(SENTENCES) + "\n")
    return chunks


def write_plan(out, chunks):
    keep = [2, 3, 5, 6, 7, 8]          # the full hook take, "here's how", then the body and the ending
    keep_number_one = chunks[4]
    rows, t = [], 0.0
    pieces = [(chunks[2], SENTENCES[2], "hook"), (chunks[3], SENTENCES[3], "hook"),
              ((keep_number_one[0] + (keep_number_one[1] - keep_number_one[0]) * 0.42, keep_number_one[1]),
               "number one is my inbox", "1")]
    pieces += [(chunks[k], SENTENCES[k], s) for k, s in ((5, "1"), (6, "2"), (7, "2"), (8, "end"))]
    del keep
    lines = ["# Cut plan: clip", "", "| # | Edit | Source | Section | What I say |", "|---|---|---|---|---|"]
    for n, ((a, b), words, section) in enumerate(pieces, 1):
        a, b = a - 0.08, b + 0.08
        lines.append(f"| {n} | {t:.2f}-{t + b - a:.2f} | {a:.2f}-{b:.2f} | {section} | {words} |")
        t += b - a
    (out / "transcripts" / "clip.cutplan.md").write_text("\n".join(lines) + "\n\n## Hook check\n")


def make_home(out):
    home = out / "base"
    shutil.copytree(ROOT / "starter", home)
    paths = (home / "paths.local.md.example").read_text()
    for old, new in [("- Raw footage comes in: `<folder>`", f"- Raw footage comes in: `{out / 'raw'}`"),
                     ("- Transcripts (the only content folder the agent writes to, new files only): `<folder>`",
                      f"- Transcripts (the only content folder the agent writes to, new files only): `{out / 'transcripts'}`"),
                     ("- Finished exports: `<folder>`", f"- Finished exports: `{out / 'exports'}`"),
                     ("- The public tools (capcut-style-editor): `<folder>`", f"- The public tools (capcut-style-editor): `{ROOT}`")]:
        paths = paths.replace(old, new)
    (home / "paths.local.md").write_text(paths)
    (out / "exports").mkdir(exist_ok=True)
    claude = (home / "CLAUDE.md").read_text().replace("- Route: `<CapCut or FFmpeg>`.", "- Route: FFmpeg.")
    (home / "CLAUDE.md").write_text(claude)
    subprocess.run(["git", "init", "-q"], cwd=home, check=True)


def make_learned(out):
    guide = out / "base" / "style-guide.md"
    s = guide.read_text().replace("**Status:** Not learned yet.", "**Status:** learned for this test from my answers.")
    s = s.replace("## Cuts\n", """## Cuts
- Keep one clean run of each line; a retake replaces the earlier take. *Confirmed (my words).*
- Cut filler, false starts and stutters, even a single doubled word. *Confirmed (my words).*
- Close any pause over 0.3 s inside a line. *Confirmed (my words).*
- Keep recorded order and never change speed. *Confirmed (my words).*
""", 1)
    guide.write_text(s)


def make_examples(out, chunks):
    ex = out / "examples"
    ex.mkdir(exist_ok=True)
    write_plan(out, chunks)
    plan = out / "transcripts" / "clip.cutplan.md"
    sh(sys.executable, ROOT / "starter" / "scripts" / "cut" / "cut.py", "hook", out / "raw" / "clip.mp4", plan,
       ex / "build", "--seconds", "60")
    (ex / "build" / "hook_preview.mp4").rename(ex / "finished-1.mp4")
    shutil.rmtree(ex / "build")
    plan.unlink()


def make_pictures(out):
    pics = out / "pics"
    pics.mkdir(exist_ok=True)
    sh("ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=white:s=600x400,format=rgb24", "-vf",
       "geq=r='if(lt(hypot(X-300,Y-200),120),34,255)':g='if(lt(hypot(X-300,Y-200),120),102,255)'"
       ":b='if(lt(hypot(X-300,Y-200),120),238,255)'", "-frames:v", "1", pics / "logo.png")
    sh("ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black@0.0:s=500x500,format=rgba", "-vf",
       "drawbox=x=150:y=150:w=200:h=200:color=orange@1:t=fill:replace=1", "-frames:v", "1", pics / "sticker.png")
    sh("ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black@0.0:s=400x400,format=rgba", "-vf",
       "drawbox=x=50:y=50:w=300:h=300:color=purple@1:t=fill:replace=1,"
       "drawbox=x=120:y=120:w=160:h=160:color=black@0.0:t=fill:replace=1", "-frames:v", "1", pics / "ring.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--home", action="store_true")
    ap.add_argument("--pictures", action="store_true")
    ap.add_argument("--learned", action="store_true")
    ap.add_argument("--examples", action="store_true")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    chunks = make_clip(out)
    if a.plan:
        write_plan(out, chunks)
    if a.home:
        make_home(out)
    if a.pictures:
        make_pictures(out)
    if a.learned:
        make_learned(out)
    if a.examples:
        make_examples(out, chunks)
    print(f"made the eval workspace in {out}: {len(chunks)} spoken sentences")
