# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""Catch sound effects that would clip the mix before they go in. CapCut has no limiter on the whole mix, so a sound
on top of my voice can push a peak past full scale and crackle.

    uv run scripts/preview/mix_check.py <plan.json> [--voice <edit voice>] [--ceiling -1] [--write <new plan.json>]

Reads the sounds and the voice from the same JSON plan full_preview.py renders (its docstring has the whole shape):

    {"layers": "layers",                          the preview_layers.py folder: its voice.wav is my edit's voice
     "voice_gain_db": 0,
     "sounds": [{"file": "sfx/pop.wav", "start": 1.20, "gain_db": -6},
                {"file": "sfx/whoosh.wav", "start": 4.05, "volume": 0.8, "offset": 0.1, "duration": 0.6}],
     "ceiling_db": -1}

A sound's level is "gain_db" (dB) or "volume" (CapCut's linear volume, 1.0 = as recorded); with neither it plays as
recorded. "offset" starts partway into the file, "duration" stops early. Paths are relative to the plan's folder.
Cue files an overlay agent wrote ({"sound", "at", "gain_db"} each) join in with
"sound_cue_files": [{"cues": "overlays/sounds/intro-cues.json", "folder": "sfx", "ext": ".wav"}].
--voice takes my edit's voice from another file (already cut, starting at edit time 0).

1. For each sound, my voice plus that sound at its planned level. If the peak goes over the ceiling (default
   -1 dBFS), the highest level that stays under it.
2. The whole mix with those levels, since sounds that overlap add up. Any stretch still over the ceiling is listed
   with the sounds playing there.
--write saves a copy of the plan with the lowered levels (the planned one kept as gain_db_planned), ready for
full_preview.py and for the CapCut write. Peaks are sample peaks at 48 kHz. Needs ffmpeg.
"""
import argparse
import json
import math
import os
import subprocess
import sys

import numpy as np

SR = 48000


def decode(path, offset=0.0, duration=None):
    """Any audio (or a video's audio) as 48 kHz stereo float."""
    cmd = ["ffmpeg", "-nostdin", "-v", "error"]
    if offset:
        cmd += ["-ss", f"{offset:.6f}"]
    cmd += ["-i", path]
    if duration:
        cmd += ["-t", f"{duration:.6f}"]
    cmd += ["-vn", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode:
        sys.exit(f"could not read the audio of {path}: {r.stderr.decode(errors='replace').strip()[:300]}")
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2)


def db(x):
    return 20 * math.log10(max(x, 1e-9))


def gain_of(cue):
    if "gain_db" in cue:
        return 10 ** (cue["gain_db"] / 20)
    return float(cue.get("volume", 1.0))


def resolve(path, base):
    return path if os.path.isabs(path) else os.path.normpath(os.path.join(base, path))


def cue_files(plan, base):
    """Sound cue files an overlay agent wrote (a list of {"sound", "at", "gain_db"}), as plan sounds. The plan lists
    them as "sound_cue_files": [{"cues": "overlays/sounds/intro-cues.json", "folder": "sfx", "ext": ".wav"}]."""
    out = []
    for spec in plan.get("sound_cue_files", []):
        folder = resolve(spec.get("folder", "."), base)
        for c in json.load(open(resolve(spec["cues"], base))):
            name = c["sound"] if os.path.splitext(c["sound"])[1] else c["sound"] + spec.get("ext", ".wav")
            out.append(dict({k: v for k, v in c.items() if k not in ("sound", "at")},
                            file=os.path.join(folder, name), start=c["at"]))
    return out


def load_sounds(plan, base):
    """The plan's sounds (and any sound cue files) with their audio, start sample and planned linear gain."""
    out = []
    for i, c in enumerate(plan.get("sounds", []) + cue_files(plan, base)):
        f = resolve(c["file"], base)
        x = decode(f, c.get("offset", 0.0), c.get("duration"))
        out.append(dict(i=i, cue=c, name=os.path.basename(f), at=int(round(c["start"] * SR)), data=x,
                        gain=gain_of(c)))
    return out


def edit_voice(plan, base, voice=None):
    path = voice or os.path.join(resolve(plan.get("layers", "layers"), base), "voice.wav")
    if not os.path.exists(path):
        sys.exit(f"no voice at {path}: run preview_layers.py first, or pass --voice")
    v = decode(path) * 10 ** (plan.get("voice_gain_db", 0) / 20)
    return v


def mix(voice, sounds, gains, length=None):
    """My voice plus every sound at its gain, as CapCut adds them: no limiter. length defaults to the voice's."""
    n = len(voice) if length is None else length
    out = np.zeros((n, 2), np.float32)
    out[:min(n, len(voice))] = voice[:n]
    for s, g in zip(sounds, gains):
        a = s["at"]
        if a >= n or g == 0:
            continue
        x = s["data"][:n - a]
        out[a:a + len(x)] += x * g
    return out


def peak(x):
    return float(np.abs(x).max()) if len(x) else 0.0


def highest_gain(v, x, planned, ceiling):
    """The highest gain at or under planned that keeps max|v + g x| at or under the ceiling, or None if my voice
    alone is over it. The peak is convex in g, so the gains that fit form one stretch from 0 up."""
    if peak(v) > ceiling:
        return None
    if peak(v + x * planned) <= ceiling:
        return planned
    lo, hi = 0.0, planned
    for _ in range(40):
        mid = (lo + hi) / 2
        if peak(v + x * mid) <= ceiling:
            lo = mid
        else:
            hi = mid
    return lo


def per_sound(voice, sounds, ceiling):
    """Step 1: each sound alone over my voice. Returns (gains, notes)."""
    gains, notes = [], []
    for s in sounds:
        x = s["data"]
        v = voice[s["at"]:s["at"] + len(x)]
        if len(v) < len(x):
            v = np.concatenate([v, np.zeros((len(x) - len(v), 2), np.float32)])
        g = highest_gain(v, x, s["gain"], ceiling)
        if g is None:
            notes.append(f"{s['cue']['start']:7.2f}  {s['name']}: my voice alone is over the ceiling here "
                         f"({db(peak(v)):.2f} dBFS); lower the voice, not the sound")
            g = s["gain"]
        elif g < s["gain"]:
            notes.append(f"{s['cue']['start']:7.2f}  {s['name']}: {db(s['gain']):+.2f} dB -> {db(g):+.2f} dB "
                         f"(volume {s['gain']:.3f} -> {g:.3f}); at its planned level it peaks at "
                         f"{db(peak(v + x * s['gain'])):.2f} dBFS")
        gains.append(g)
    return gains, notes


def keep_under(voice, sounds, gains, ceiling, length=None, rounds=30):
    """Step 2 made safe: lower the sounds playing wherever the whole mix is still over the ceiling, by how far it's
    over, until nothing is. Returns (gains, notes). For the final render, which has no CapCut to fall back on."""
    gains, notes = list(gains), []
    for _ in range(rounds):
        m = mix(voice, sounds, gains, length)
        over = np.nonzero(np.abs(m).max(1) > ceiling)[0]
        if not len(over):
            break
        t = over[0]
        excess = db(float(np.abs(m[t]).max())) - db(ceiling) + 0.05
        hit = [j for j, s in enumerate(sounds) if s["at"] <= t < s["at"] + len(s["data"]) and gains[j] > 0]
        if not hit:
            notes.append(f"{t / SR:7.2f}  my voice alone is over the ceiling; lower the voice")
            break
        for j in hit:
            gains[j] *= 10 ** (-excess / 20)
        notes.append(f"{t / SR:7.2f}  overlapping sounds over the ceiling: lowered "
                     + ", ".join(sounds[j]["name"] for j in hit) + f" by {excess:.2f} dB")
    return gains, notes


def report(m, sounds, gains, ceiling):
    """Lines about the mix: its peak and loudest moment, samples over the ceiling, and the stretches that are."""
    lines = []
    p = np.abs(m).max(1) if len(m) else np.zeros(1)
    win = SR // 20
    rms = np.sqrt(np.convolve((m.astype(np.float64) ** 2).mean(1), np.ones(win) / win, "same")) if len(m) else p
    lines.append(f"peak {db(float(p.max())):.2f} dBFS at {p.argmax() / SR:.2f} s; loudest 50 ms "
                 f"{db(float(rms.max())):.2f} dBFS at {rms.argmax() / SR:.2f} s; ceiling {db(ceiling):.2f} dBFS")
    over = np.nonzero(p > ceiling)[0]
    clip = np.nonzero(p >= 1.0)[0]
    lines.append(f"samples over the ceiling: {len(over)}; at or over 0 dBFS (clipping): {len(clip)}")
    if len(over):
        runs, start = [], over[0]
        for a, b in zip(over, over[1:]):
            if b - a > SR // 10:
                runs.append((start, a))
                start = b
        runs.append((start, over[-1]))
        for a, b in runs[:12]:
            playing = [s["name"] for s, g in zip(sounds, gains) if g and s["at"] <= b and a < s["at"] + len(s["data"])]
            lines.append(f"  over at {a / SR:.2f}-{b / SR:.2f} s ({db(float(p[a:b + 1].max())):.2f} dBFS): "
                         + (", ".join(playing) or "my voice alone"))
    return lines


def write_plan(plan, sounds, gains, out):
    new = json.loads(json.dumps(plan))
    n = len(new.get("sounds", []))
    lowered_cues = [s["name"] for s, g in zip(sounds, gains) if s["i"] >= n and g < s["gain"] - 1e-9]
    if lowered_cues:
        print("note: these come from sound cue files, so the plan can't carry their new levels; change them in the "
              "cue file: " + ", ".join(lowered_cues))
    for s, g in zip(sounds, gains):
        if s["i"] >= n:
            continue
        c = new["sounds"][s["i"]]
        if g < s["gain"] - 1e-9:
            c.setdefault("gain_db_planned", round(db(s["gain"]), 2))
            c.pop("volume", None)
            c["gain_db"] = math.floor(db(g) * 100) / 100
            c["volume"] = round(10 ** (c["gain_db"] / 20), 4)
    json.dump(new, open(out, "w"), indent=1, ensure_ascii=False)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("plan")
    p.add_argument("--voice")
    p.add_argument("--ceiling", type=float, help="dBFS, default the plan's ceiling_db or -1")
    p.add_argument("--write")
    a = p.parse_args()
    plan = json.load(open(a.plan))
    base = os.path.dirname(os.path.abspath(a.plan))
    ceiling = 10 ** ((a.ceiling if a.ceiling is not None else plan.get("ceiling_db", -1.0)) / 20)
    voice = edit_voice(plan, base, a.voice)
    sounds = load_sounds(plan, base)
    print(f"my voice: {len(voice) / SR:.2f} s, peak {db(peak(voice)):.2f} dBFS; {len(sounds)} sounds; ceiling "
          f"{db(ceiling):.2f} dBFS")
    gains, notes = per_sound(voice, sounds, ceiling)
    print("1. each sound over my voice: " + ("all fine at their planned levels" if not notes else "lowered"))
    for n in notes:
        print("   " + n)
    m = mix(voice, sounds, gains, len(voice))
    print("2. the whole mix with those levels:")
    for line in report(m, sounds, gains, ceiling):
        print("   " + line)
    if a.write:
        write_plan(plan, sounds, gains, a.write)
        print(f"wrote {a.write}")


if __name__ == "__main__":
    main()
