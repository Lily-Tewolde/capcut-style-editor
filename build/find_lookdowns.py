"""Find the moments in a cut where the creator looks down, so they can be cut or swapped for another take.

Usage: python3 -I find_lookdowns.py <video> <pieces.txt> <out-dir> [--fps 10] [--ratio 0.75] [--min-frames 3]

pieces.txt has one kept piece per line: `<start-seconds> <end-seconds> [label]`, times in the raw video
(lines starting with # are skipped). Alternate takes can go in the same file to see which are clean.

The head often barely tilts when someone glances down at notes, so this looks at the eyes: Apple
Vision face landmarks give how open each eye is (eyes.swift). A frame counts as lowered when its
openness falls below `ratio` x the median for the whole video, so it adapts to each face. A run of
`min-frames` or more lowered frames is a "look"; shorter runs are usually blinks. A big smile narrows
the eyes too, so every run gets a strip of face crops (check-<n>.png) to confirm by eye before
anything is cut.

Writes eyes.tsv (every frame) and lookdowns.json (every run) to <out-dir> and prints a summary.
Reads the video only.
"""
import argparse
import json
import os
import statistics
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from swiftbin import binary  # noqa: E402


def measure(video, pieces, fps):
    eyes = binary("eyes")
    rows = []
    for i, (a, b, label) in enumerate(pieces):
        out = subprocess.run([eyes, video, str(a), str(b), str(fps)], capture_output=True, text=True, check=True).stdout
        for line in out.splitlines():
            p = line.split()
            if len(p) < 9:
                rows.append(dict(piece=i, t=float(p[0]), open=None))
                continue
            rows.append(dict(piece=i, t=float(p[0]), open=(float(p[1]) + float(p[2])) / 2,
                             pupil=(float(p[3]) + float(p[4])) / 2, face=[float(x) for x in p[5:9]]))
    return rows


def find_runs(rows, pieces, ratio, min_frames, fps):
    seen = [r["open"] for r in rows if r["open"] is not None]
    if not seen:
        raise SystemExit("no face found in any frame")
    median = statistics.median(seen)
    limit = ratio * median
    runs = []
    for i, (a, b, label) in enumerate(pieces):
        frames = [r for r in rows if r["piece"] == i]
        low = [r["open"] is not None and r["open"] < limit for r in frames]
        j = 0
        while j < len(frames):
            if not low[j]:
                j += 1
                continue
            k = j
            while k < len(frames) and (low[k] or (k + 1 < len(frames) and low[k + 1])):  # bridge a one-frame gap
                k += 1
            run = frames[j:k]
            runs.append(dict(piece=i, label=label, start=round(run[0]["t"], 3), end=round(run[-1]["t"] + 1 / fps, 3),
                             frames=len(run), min_open=round(min(r["open"] for r in run), 3),
                             min_pupil=round(min(r["pupil"] for r in run), 3),
                             at_piece_start=j == 0, at_piece_end=k == len(frames),
                             kind="look" if len(run) >= min_frames else "short (likely a blink)"))
            j = k
    return median, limit, runs


def strip(video, rows, run, path, fps):
    """Face crops from a little before the run to a little after, side by side.

    The video is opened once and only that stretch is decoded. Each crop is the first frame at or after its
    moment, 1/fps apart. Opening the video once per crop ran a decoder per crop at the same time, which on a
    long run in a 4K phone video grew to tens of GB of memory."""
    faces = [r["face"] for r in rows if r["piece"] == run["piece"] and r["open"] is not None]
    fx = statistics.median(f[0] for f in faces)
    fy = statistics.median(f[1] for f in faces)
    fw = statistics.median(f[2] for f in faces)
    fh = statistics.median(f[3] for f in faces)
    cx, cy, side = fx + fw / 2, fy + fh / 2, fw * 1.8  # a square about twice the face's width, in frame widths
    crop = (f"crop=iw*{side:.3f}:iw*{side:.3f}:max(0\\,iw*{cx - side / 2:.3f}):max(0\\,ih*{cy:.3f}-iw*{side * 0.45:.3f}),"
            "scale=200:200")
    t0 = max(0.0, run["start"] - 2 / fps)
    n = max(1, round((run["end"] + 2 / fps - t0) * fps))
    pick = f"select='if(gte(t,ld(1)/{fps:g}-0.001),st(1,ld(1)+1),0)'"  # the first frame at or after each moment
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t0:.3f}", "-t", f"{n / fps:.3f}", "-i", video,
                    "-vf", f"{pick},{crop},tile={n}x1", "-frames:v", "1", path], check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("video")
    ap.add_argument("pieces")
    ap.add_argument("out")
    ap.add_argument("--fps", type=float, default=10)
    ap.add_argument("--ratio", type=float, default=0.75, help="lowered = openness below ratio x the video's median")
    ap.add_argument("--min-frames", type=int, default=3, help="shorter runs are reported as likely blinks")
    o = ap.parse_args()
    pieces = []
    for line in open(o.pieces):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        p = line.split(maxsplit=2)
        pieces.append((float(p[0]), float(p[1]), p[2] if len(p) > 2 else ""))
    os.makedirs(o.out, exist_ok=True)
    rows = measure(o.video, pieces, o.fps)
    with open(os.path.join(o.out, "eyes.tsv"), "w") as f:
        f.write("piece\ttime\topen\tpupil\n")
        for r in rows:
            f.write(f"{r['piece']}\t{r['t']:.3f}\t{'' if r['open'] is None else round(r['open'], 3)}\t"
                    f"{'' if r['open'] is None else round(r['pupil'], 3)}\n")
    median, limit, runs = find_runs(rows, pieces, o.ratio, o.min_frames, o.fps)
    for n, run in enumerate(runs, 1):
        run["check"] = f"check-{n}.png"
        strip(o.video, rows, run, os.path.join(o.out, run["check"]), o.fps)
    json.dump(dict(median_open=round(median, 3), limit=round(limit, 3), runs=runs), open(os.path.join(o.out, "lookdowns.json"), "w"), indent=1)
    faceless = sum(r["open"] is None for r in rows)
    print(f"{len(rows)} frames from {len(pieces)} pieces ({faceless} without a face); median openness {median:.3f}, lowered below {limit:.3f}")
    for run in runs:
        where = "start" if run["at_piece_start"] else "end" if run["at_piece_end"] else "middle"
        print(f"  piece {run['piece'] + 1:>3} {run['start']:8.2f}-{run['end']:8.2f}s  {run['frames']} frames at the {where:6s} "
              f"open {run['min_open']:.2f}  {run['kind']}  {run['label']}  -> {run['check']}")


if __name__ == "__main__":
    main()
