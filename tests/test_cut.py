"""Tests for starter/scripts/cut/cut.py: the cut check, its safe fixes, listen-backs, the hook preview, word onsets.

A spoken test clip is made with macOS `say` at test time (no media lives in the repo). Times in the cut plans are
worked out from the clip's own loudness, so the tests don't depend on which voice `say` uses on this Mac.
Run from the repo root: python3 -m unittest discover -s tests -v
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CUT = REPO / "starter" / "scripts" / "cut" / "cut.py"
SCRIPT = ("[[slnc 900]] Here are three things I automated. [[slnc 700]] I built a system. [[slnc 600]] "
          "I built a system that runs my week. [[slnc 900]] Number one is planning. [[slnc 450]] "
          "Before you build. [[slnc 900]]")

spec = importlib.util.spec_from_file_location("cut", CUT)
cut = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cut)


def have(*tools):
    return all(shutil.which(t) for t in tools)


def run(*args, ok=True):
    r = subprocess.run([sys.executable, str(CUT), *map(str, args)], capture_output=True, text=True)
    if ok and r.returncode != 0:
        raise AssertionError(f"cut.py {' '.join(map(str, args))} failed:\n{r.stdout}\n{r.stderr}")
    return r


def duration(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(path)], capture_output=True, text=True, check=True).stdout)


def write_plan(path, rows):
    lines = ["# Cut plan", "", "| # | Edit | Source | Section | What I say |", "|---|---|---|---|---|"]
    for n, (a, b, words) in enumerate(rows, 1):
        lines.append(f"| {n} | 0 | {a:.2f}-{b:.2f} | test | {words} |")
    Path(path).write_text("\n".join(lines) + "\n\n## Hook check\n")


def whisper_json(path, words):
    """A whisper.cpp -ojf file from [(start seconds, text)], with DTW times like the real thing."""
    toks = [{"text": "[_BEG_]", "offsets": {"from": 0, "to": 0}, "t_dtw": -1}]
    for i, (t, w) in enumerate(words):
        end = words[i + 1][0] if i + 1 < len(words) else t + 0.3
        toks.append({"text": " " + w, "offsets": {"from": int(t * 1000), "to": int(end * 1000)},
                     "t_dtw": int(round(t * 100))})
    Path(path).write_text(json.dumps({"transcription": [{"tokens": toks}]}))


@unittest.skipUnless(have("say", "ffmpeg", "ffprobe"), "needs macOS `say` and ffmpeg")
class CutTool(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="cut-test-"))
        aiff = cls.tmp / "speech.aiff"
        subprocess.run(["say", "-o", str(aiff), SCRIPT], check=True)
        cls.raw = cls.tmp / "raw.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=540x960:r=30",
                        "-i", str(aiff), "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-ar", "48000", str(cls.raw)], check=True)
        _, _, speech = cut.loudness(str(cls.raw))
        runs = cut.quiet_runs(speech)
        pauses = [r for r in runs if r[1] - r[0] >= 0.3]
        # the speech between the long pauses: one chunk per sentence of SCRIPT
        cls.chunks = [(a[1], b[0]) for a, b in zip(pauses, pauses[1:])]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_clip_has_its_five_sentences(self):
        self.assertEqual(len(self.chunks), 5, self.chunks)

    def test_a_clean_plan_passes(self):
        plan = self.tmp / "clean.md"
        write_plan(plan, [(a - 0.08, b + 0.08, "x") for a, b in self.chunks[:3]])
        out = run("check", self.raw, plan).stdout
        self.assertIn("0 things to look at", out, out)

    def test_an_end_inside_speech_is_flagged_and_fixed(self):
        a, b = self.chunks[0]
        plan, fixed = self.tmp / "cutoff.md", self.tmp / "cutoff-fixed.md"
        write_plan(plan, [(a - 0.08, b - 0.12, "the last word cut off")])
        out = run("check", self.raw, plan, "--write", fixed).stdout
        self.assertRegex(out, r"end .* is inside (speech|a word)")
        self.assertIn("0 things to look at", run("check", self.raw, fixed).stdout)
        new = cut.read_plan(str(fixed))["rows"][0]
        self.assertGreater(new["s1"], b, "the fixed end should come after the last sound")
        self.assertLess(new["s1"], b + 0.3)

    def test_tight_edges_get_room(self):
        a, b = self.chunks[1]
        plan, fixed = self.tmp / "tight.md", self.tmp / "tight-fixed.md"
        write_plan(plan, [(a - 0.01, b + 0.01, "tight")])
        out = run("check", self.raw, plan, "--write", fixed).stdout
        self.assertIn("before the first sound", out)
        self.assertIn("after the last sound", out)
        self.assertIn("0 things to look at", run("check", self.raw, fixed).stdout)

    def test_a_long_pause_inside_a_piece_is_listed_and_split(self):
        (a, _), (_, d) = self.chunks[3], self.chunks[4]
        plan, fixed = self.tmp / "pause.md", self.tmp / "pause-fixed.md"
        write_plan(plan, [(a - 0.08, d + 0.08, "number one is planning before you build")])
        out = run("check", self.raw, plan, "--max-pause", "0.3", "--write", fixed).stdout
        self.assertIn("longer than --max-pause", out)
        rows = cut.read_plan(str(fixed))["rows"]
        self.assertEqual(len(rows), 2)
        self.assertIn("(cont.)", rows[1]["cells"][-1])
        self.assertEqual(rows[1]["cells"][1].split("-")[0], f"{rows[0]['s1'] - rows[0]['s0']:.2f}")

    def test_stutters_and_retakes_are_flagged_from_the_words(self):
        (a1, b1), (a2, b2) = self.chunks[1], self.chunks[2]
        words = [(a1 + 0.05, "I"), (a1 + 0.2, "built"), (a1 + 0.35, "a"), (a1 + 0.5, "I"), (a1 + 0.65, "built"),
                 (a1 + 0.8, "a"), (a1 + 0.95, "system"),
                 (a2 + 0.05, "I"), (a2 + 0.2, "built"), (a2 + 0.35, "a"), (a2 + 0.5, "system"), (a2 + 0.7, "that")]
        wj = self.tmp / "words.json"
        whisper_json(wj, [w for w in words if w[0] < b2])
        plan = self.tmp / "retake.md"
        write_plan(plan, [(a1 - 0.08, b1 + 0.08, "I built a, I built a system"), (a2 - 0.08, b2 + 0.08, "again")])
        out = run("check", self.raw, plan, "--words", wj).stdout
        self.assertIn('said twice in a row', out)
        self.assertIn("i built a", out.lower())
        self.assertIn("a retake kept twice", out)

    def test_a_word_timed_a_little_early_still_counts(self):
        # whisper puts each sentence's first word 0.13 s before the speech (and the piece) starts
        (a1, b1), (a2, b2) = self.chunks[1], self.chunks[2]
        words = [(a1 - 0.13, "I"), (a1 + 0.25, "built"), (a1 + 0.4, "a"), (a1 + 0.6, "system"),
                 (a2 - 0.13, "I"), (a2 + 0.25, "built"), (a2 + 0.4, "a"), (a2 + 0.6, "system"), (a2 + 0.9, "that")]
        wj, plan, oj = self.tmp / "early.json", self.tmp / "early.md", self.tmp / "early-onsets.json"
        whisper_json(wj, words)
        write_plan(plan, [(a1 - 0.05, b1 + 0.08, "I built a system"), (a2 - 0.05, b2 + 0.08, "I built a system that")])
        out = run("check", self.raw, plan, "--words", wj).stdout
        self.assertNotIn("doesn't match", out, out)
        run("onsets", self.raw, plan, "--words", wj, "--json", oj)
        got = json.loads(oj.read_text())
        self.assertEqual([o["word"] for o in got], ["I", "built", "a", "system", "I", "built", "a", "system", "that"])
        self.assertAlmostEqual(got[0]["source"], a1, delta=0.03)

    def test_a_word_left_out_of_a_piece_is_flagged(self):
        a, b = self.chunks[0]
        words = [(a + 0.05 + i * (b - a - 0.1) / 6, w) for i, w in
                 enumerate(["Here", "are", "three", "things", "I", "automated"])]
        wj, plan = self.tmp / "dropped.json", self.tmp / "dropped.md"
        whisper_json(wj, words)
        # the plan says the whole line, but the piece stops before "automated"
        write_plan(plan, [(a - 0.08, words[-1][0] - 0.02, "Here are three things I automated")])
        out = run("check", self.raw, plan, "--words", wj).stdout
        self.assertIn("doesn't match the words in this piece", out)

    def test_pauses_within_my_rule_are_not_counted(self):
        (a, _), (_, d) = self.chunks[3], self.chunks[4]
        plan = self.tmp / "rule.md"
        write_plan(plan, [(a - 0.08, d + 0.08, "x")])
        out = run("check", self.raw, plan, "--max-pause", "5").stdout
        self.assertIn("within --max-pause, fine", out)
        self.assertIn("0 things to look at", out)

    def test_listen_backs_are_the_right_length(self):
        rows = [(a - 0.08, b + 0.08, "x") for a, b in self.chunks]
        plan = self.tmp / "listen.md"
        write_plan(plan, rows)
        whole, around, swap = self.tmp / "whole.m4a", self.tmp / "around.m4a", self.tmp / "swap.m4a"
        run("listen", self.raw, plan, whole)
        self.assertAlmostEqual(duration(whole), sum(b - a for a, b, _ in rows), delta=0.05)
        run("listen", self.raw, plan, around, "--around", 3)
        self.assertAlmostEqual(duration(around), sum(b - a for a, b, _ in rows[1:4]), delta=0.05)
        a, b, _ = rows[2]
        run("listen", self.raw, plan, swap, "--around", 3, "--swap", f"3={a:.2f}-{a + 0.5:.2f}")
        self.assertAlmostEqual(duration(swap), sum(b - a for a, b, _ in rows[1:4]) - (b - a) + 0.5, delta=0.05)

    def test_hook_preview_grids_and_pace(self):
        rows = [(a - 0.08, b + 0.08, "x") for a, b in self.chunks]
        plan, out_dir = self.tmp / "hook.md", self.tmp / "hook"
        write_plan(plan, rows)
        out = run("hook", self.raw, plan, out_dir, "--seconds", 6).stdout
        for name in ("hook_preview.mp4", "hook_sheet.png", "hook_sheet_15s.png"):
            self.assertTrue((out_dir / name).exists(), name)
        self.assertAlmostEqual(duration(out_dir / "hook_preview.mp4"), 6.0, delta=0.1)
        self.assertIn("cuts in the first 8 s", out)
        self.assertIn("stretches over 1.5 s", out)

    def test_onsets_land_on_the_real_speech_starts(self):
        rows = [(a - 0.08, b + 0.08, "x") for a, b in self.chunks]
        plan, wj, oj = self.tmp / "onsets.md", self.tmp / "onset-words.json", self.tmp / "onsets.json"
        write_plan(plan, rows)
        # whisper's times run late: put each sentence's first word 0.15 s after it really starts
        whisper_json(wj, [(a + 0.15, f"word{i}") for i, (a, _) in enumerate(self.chunks)])
        run("onsets", self.raw, plan, "--words", wj, "--json", oj)
        got = json.loads(oj.read_text())
        self.assertEqual(len(got), len(self.chunks))
        for o, (a, _) in zip(got, self.chunks):
            self.assertEqual(o["how"], "after a pause")
            self.assertAlmostEqual(o["source"], a, delta=0.03)
            self.assertLess(o["edit"], o["whisper_edit"])

    def test_a_plan_without_a_source_column_is_refused(self):
        bad = self.tmp / "bad.md"
        bad.write_text("| # | Edit | Words |\n|---|---|---|\n| 1 | 0-1 | hi |\n")
        r = run("check", self.raw, bad, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Source", r.stderr + r.stdout)

    @unittest.skipUnless(have("whisper-cli") and os.path.exists(os.environ.get("WHISPER_MODEL") or os.path.expanduser(
        "~/.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin")), "needs whisper-cli and a Whisper model")
    def test_retranscribe_prints_both_passes(self):
        a, b = self.chunks[0]
        plan = self.tmp / "retranscribe.md"
        write_plan(plan, [(a - 0.08, b + 0.08, "x")])
        out = run("retranscribe", self.raw, plan).stdout
        self.assertIn("plain:", out)
        self.assertIn("stutters:", out)
        self.assertIn("three things", out.lower())


if __name__ == "__main__":
    unittest.main()
