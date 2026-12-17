"""Tests for the starter kit's draft-assembly tools: latest_save.py, order_tracks.py, attach_masks.py,
write_timeline.py, adopt_scratch.py and fix_meta.py.

Each test rebuilds a small CapCut draft in a temp folder from the anonymized fixture in tests/fixtures/capcut/ (see
its README) and makes the one clip it plays with FFmpeg. Nothing touches the real CapCut drafts folder.

The tools refuse to write while CapCut is open, which they check with `pgrep -il capcut`. Every call here puts a
fake pgrep first on PATH: one that reports CapCut closed, or, for the refusal tests, one that reports it open. So the
tests behave the same whether or not CapCut happens to be running on this computer.

`capcut lint` and `capcut sync-timelines --nested` (both read-only here) run only when capcut-cli is installed.

Run from the repo root: python3 -m unittest discover -s tests -v
"""
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FIXTURE = REPO / "tests" / "fixtures" / "capcut"
TOOLS = REPO / "starter" / "scripts" / "capcut"
MEDIA = "media-002.mov"
PLACEHOLDER = re.compile(r"##_draftpath_placeholder_[0-9A-Za-z-]+_##")


# ---- helpers ----------------------------------------------------------------------------------------------------

def have(cmd):
    return shutil.which(cmd) is not None


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(obj, path):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def digest(path):
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def copies(draft):
    """The five timeline files of a draft built here."""
    tid = load(draft / "Timelines" / "project.json")["main_timeline_id"]
    return [draft / "draft_content.json", draft / "draft_info.json", draft / "template-2.tmp",
            draft / "Timelines" / tid / "draft_info.json", draft / "Timelines" / tid / "template-2.tmp"]


def new_id():
    return str(uuid.uuid4()).upper()


def track(d, name):
    return next(t for t in d["tracks"] if (t.get("name") or t["type"]) == name)


def with_cutout(d):
    """A copy of the footage track named cutout, above everything, playing the footage's own material."""
    cut = copy.deepcopy(track(d, "video"))
    cut["id"], cut["name"] = new_id(), "cutout"
    for s in cut["segments"]:
        s["id"], s["extra_material_refs"] = new_id(), []
    d["tracks"].append(cut)
    return d


def make_masks(folder, seconds, fps=30):
    """A mask folder in CapCut's format (what matte.swift writes) for source 0 to `seconds`."""
    for sub in ("mask", "maskinfo"):
        (folder / sub).mkdir(parents=True)
    times = [round(k * 1_000_000 / fps) for k in range(int(seconds * fps))]
    for t in times:
        (folder / "mask" / str(t)).write_bytes(b"\x80" * (256 * 448))
        (folder / "maskinfo" / str(t)).write_text('{"boundingBox": {"left": 0, "top": 0, "right": 1, "bottom": 1, '
                                                  '"width": 256, "height": 448}}')
    (folder / "mocf").write_text(json.dumps({"desc": {"num": len(times)}, "data": ",".join(map(str, times)) + ","}))
    save({"result_time_range": [{"start": 0, "end": times[-1]}]}, folder / "matting_result.json")
    return len(times)


class Drafts(unittest.TestCase):
    """Temp folders, a clip, drafts rebuilt from the fixture, and the tools run with a fake pgrep."""

    @classmethod
    def setUpClass(cls):
        if not FIXTURE.joinpath("timeline.json").exists():
            raise unittest.SkipTest("the CapCut fixture isn't in tests/fixtures/capcut yet")
        if not have("ffmpeg"):
            raise unittest.SkipTest("needs ffmpeg to make the clip the fixture plays")
        cls.tmp = tempfile.TemporaryDirectory(prefix="capcut-assembly-test-")
        cls.root = Path(cls.tmp.name)
        cls.clip = cls.root / MEDIA
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1636x472:rate=30:duration=4",
                            "-f", "lavfi", "-i", "sine=duration=4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a",
                            "aac", "-shortest", str(cls.clip)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        for state, script in (("closed", "exit 1\n"), ("open", 'echo "4242 CapCut"\nexit 0\n')):
            b = cls.root / f"pgrep-{state}"
            b.mkdir()
            (b / "pgrep").write_text("#!/bin/sh\n" + script)
            (b / "pgrep").chmod(0o755)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix=self._testMethodName[:40] + "-", dir=self.root))
        self.work = self.dir / "work"
        self.work.mkdir()
        self.backups = self.dir / "backups"

    def build_draft(self, name="project"):
        """The fixture as a draft folder: the timeline in all five files, the register pointed at the folder, the
        project pointer, and the clip in assets/video."""
        draft = self.dir / "drafts" / name
        timeline = load(FIXTURE / "timeline.json")
        nested = draft / "Timelines" / timeline["id"]
        nested.mkdir(parents=True)
        for f in ("draft_content.json", "draft_info.json", "template-2.tmp"):
            save(timeline, draft / f)
            if f != "draft_content.json":
                save(timeline, nested / f)
        shutil.copy(FIXTURE / "timelines-project.json", draft / "Timelines" / "project.json")
        meta = load(FIXTURE / "meta.json")
        meta["draft_fold_path"], meta["draft_root_path"] = str(draft), str(draft.parent)
        save(meta, draft / "draft_meta_info.json")
        (draft / "assets" / "video").mkdir(parents=True)
        shutil.copy(self.clip, draft / "assets" / "video" / MEDIA)
        return draft

    def tool(self, script, *args, capcut="closed", ok=True, env=None):
        e = {k: v for k, v in os.environ.items() if k != "CAPCUT_BACKUPS"}
        e["PATH"] = f"{self.root / ('pgrep-' + capcut)}{os.pathsep}{e.get('PATH', '')}"
        e.update(env or {})
        r = subprocess.run([sys.executable, str(TOOLS / script), *map(str, args)], capture_output=True, text=True,
                           env=e, timeout=120)
        if ok:
            self.assertEqual(r.returncode, 0, f"{script} failed:\n{r.stdout}\n{r.stderr}")
        else:
            self.assertNotEqual(r.returncode, 0, f"{script} should have refused:\n{r.stdout}\n{r.stderr}")
        return r

    def capcut_checks(self, draft):
        """capcut-cli's own read-only checks: every timeline copy agrees, and lint finds nothing but the expected
        missing-file for CapCut's draft-folder shorthand."""
        if not have("capcut"):
            return
        r = subprocess.run(["capcut", "sync-timelines", str(draft), "--nested"], capture_output=True, text=True)
        plan = json.loads(r.stdout[r.stdout.index("{"):r.stdout.rindex("}") + 1])
        self.assertTrue(plan.get("in_sync"), f"timeline copies disagree: {r.stdout[-800:]}")
        self.assertFalse(plan.get("applied"), "sync-timelines without --apply must not write")
        r = subprocess.run(["capcut", "lint", str(draft)], capture_output=True, text=True)
        self.assertTrue(r.stdout.strip().startswith("{"), f"capcut lint gave no JSON report: {r.stdout[:300]}{r.stderr[:300]}")
        issues = json.loads(r.stdout)["issues"]
        bad = [i for i in issues if i.get("severity") in ("error", "warning")
               and not (i.get("code") == "missing-file" and "##_draftpath_placeholder" in i.get("message", ""))]
        self.assertEqual(bad, [], "capcut lint found problems")


# ---- the tests --------------------------------------------------------------------------------------------------

class LatestSave(Drafts):

    def test_takes_the_newest_draft_info_and_flags_a_stale_copy(self):
        draft = self.build_draft()
        stale = load(draft / "draft_content.json")
        stale["tracks"] = stale["tracks"][:1]
        save(stale, draft / "draft_content.json")
        old = time.time() - 86400
        os.utime(draft / "draft_content.json", (old, old))
        out = self.work / "latest.json"
        r = self.tool("latest_save.py", draft, out)
        self.assertEqual(load(out), load(copies(draft)[3]), "the copy is the nested draft_info.json")
        self.assertIn("Timelines/", r.stdout.splitlines()[0])
        self.assertIn("draft_content.json", r.stdout, "the stale copy is named")

    def test_never_writes_into_the_draft(self):
        draft = self.build_draft()
        self.tool("latest_save.py", draft, draft / "copy.json", ok=False)
        self.assertFalse((draft / "copy.json").exists())


class OrderTracks(Drafts):

    def test_puts_the_cutout_back_above_text(self):
        draft = self.build_draft()
        d = with_cutout(load(copies(draft)[3]))
        d["tracks"].insert(0, d["tracks"].pop())          # where capcut-cli's save leaves video: under the text
        for n in ("images-10", "images-2"):
            d["tracks"].append({"id": new_id(), "type": "video", "name": n, "attribute": 0, "flag": 0, "segments": []})
        save(d, self.work / "in.json")
        r = self.tool("order_tracks.py", self.work / "in.json", self.work / "out.json",
                      "--order", "video,images*,text,cutout")
        out = load(self.work / "out.json")
        self.assertEqual([t["name"] for t in out["tracks"]], ["video", "images-2", "images-10", "text", "cutout"])
        for i, t in enumerate(out["tracks"]):
            for s in t["segments"]:
                self.assertEqual(s["track_render_index"], i)
        self.assertIn("bottom to top", r.stdout)

    def test_refuses_to_lose_a_track(self):
        draft = self.build_draft()
        save(with_cutout(load(copies(draft)[3])), self.work / "in.json")
        r = self.tool("order_tracks.py", self.work / "in.json", self.work / "out.json", "--order", "video,cutout",
                      ok=False)
        self.assertIn("text", r.stderr)
        self.assertFalse((self.work / "out.json").exists())
        self.tool("order_tracks.py", self.work / "in.json", self.work / "out.json", "--order", "video,cutout",
                  "--others", "bottom")
        self.assertEqual([t["name"] for t in load(self.work / "out.json")["tracks"]], ["text", "video", "cutout"])


class AttachMasks(Drafts):

    def template(self):
        """A timeline whose footage clip opens with masks (matting flag 3), as a draft that opens with a cut-out."""
        d = load(FIXTURE / "timeline.json")
        m = d["materials"]["videos"][0]
        m["matting"] = dict(m["matting"], flag=3, custom_matting_id=new_id(),
                            path=PLACEHOLDER.search(m["path"]).group(0) + "/matting/" + uuid.uuid4().hex)
        save(d, self.work / "template.json")
        return self.work / "template.json"

    def test_masks_go_in_and_only_the_cutout_is_cut_out(self):
        draft = self.build_draft()
        save(with_cutout(load(copies(draft)[3])), self.work / "in.json")
        n = make_masks(self.work / "masks", 3.0)
        r = self.tool("attach_masks.py", self.work / "in.json", self.work / "out.json", draft, self.work / "masks" / "mask",
                      "--track", "cutout", "--template", self.template())
        out = load(self.work / "out.json")
        mats = {m["id"]: m for m in out["materials"]["videos"]}
        cut = mats[track(out, "cutout")["segments"][0]["material_id"]]
        foot = mats[track(out, "video")["segments"][0]["material_id"]]
        self.assertNotEqual(cut["id"], foot["id"], "the cut-out got its own copy of the shared material")
        self.assertEqual(cut["matting"]["flag"], 3)
        self.assertEqual(foot["matting"]["flag"], 0, "the footage isn't cut out")
        h = cut["matting"]["path"].rsplit("/", 1)[1]
        self.assertRegex(cut["matting"]["path"], r"^##_draftpath_placeholder_[0-9A-Za-z-]+_##/matting/[0-9a-f]+$")
        self.assertEqual(len(os.listdir(draft / "matting" / h / "2" / "mask")), n)
        for f in ("maskinfo", "mocf", "matting_result.json"):
            self.assertTrue((draft / "matting" / h / "2" / f).exists())
        self.assertRegex(r.stdout, r"1\.0\d s of source 0\.00-4\.00 has no masks", "the uncovered second is reported")
        again = self.tool("attach_masks.py", self.work / "in.json", self.work / "out2.json", draft, self.work / "masks",
                          "--track", "cutout", "--template", self.template(), "--hash", h, ok=False)
        self.assertIn("already exists", again.stderr)

    def test_refuses_while_capcut_is_open_and_copies_nothing(self):
        draft = self.build_draft()
        save(with_cutout(load(copies(draft)[3])), self.work / "in.json")
        make_masks(self.work / "masks", 1.0)
        r = self.tool("attach_masks.py", self.work / "in.json", self.work / "out.json", draft, self.work / "masks",
                      "--track", "cutout", "--template", self.template(), capcut="open", ok=False)
        self.assertIn("CapCut is open", r.stderr)
        self.assertFalse((draft / "matting").exists())

    def test_refuses_a_folder_that_isnt_masks(self):
        draft = self.build_draft()
        save(with_cutout(load(copies(draft)[3])), self.work / "in.json")
        (self.work / "notmasks").mkdir()
        r = self.tool("attach_masks.py", self.work / "in.json", self.work / "out.json", draft, self.work / "notmasks",
                      "--track", "cutout", "--template", self.template(), ok=False)
        self.assertIn("isn't a CapCut mask folder", r.stderr)


class WriteTimeline(Drafts):

    def changed_timeline(self, draft):
        d = with_cutout(load(copies(draft)[3]))
        for t in d["tracks"]:
            t["attribute"] = 0 if t["name"] == "text" else 4
        save(d, self.work / "new.json")
        return self.work / "new.json"

    def test_writes_every_copy_with_a_backup_and_an_as_built_copy(self):
        draft = self.build_draft()
        nested_tmpl = copies(draft)[4]
        own = load(nested_tmpl)
        own["id"] = "NESTED-OWN-ID"
        save(own, nested_tmpl)
        before = {p: digest(p) for p in copies(draft)}
        new = self.changed_timeline(draft)
        r = self.tool("write_timeline.py", new, draft, "--backup-dir", self.backups, "--as-built", self.dir / "as-built")
        bodies = set()
        for p in copies(draft):
            d = load(p)
            self.assertEqual([t["name"] for t in d["tracks"]], ["video", "text", "cutout"], p.name)
            bodies.add(json.dumps({k: v for k, v in d.items() if k != "id"}, sort_keys=True))
        self.assertEqual(len(bodies), 1, "all five files hold the same timeline")
        self.assertEqual(load(nested_tmpl)["id"], "NESTED-OWN-ID", "a nested timeline keeps its own id")
        self.assertEqual(load(draft / "draft_info.json")["id"], load(FIXTURE / "timeline.json")["id"])
        [bk] = list(self.backups.iterdir())
        backed = {f.name for f in bk.iterdir()}
        self.assertEqual(len(backed), 6, f"five timeline copies and the register: {backed}")
        for p in copies(draft):
            rel = str(p.relative_to(draft)).replace(os.sep, "__")
            self.assertEqual(digest(bk / rel), before[p], f"the backup of {rel} is the file as it was")
        self.assertEqual(load(self.dir / "as-built" / "draft_content.json")["tracks"][2]["name"], "cutout")
        self.assertTrue((self.dir / "as-built" / "draft_meta_info.json").exists())
        self.assertIn("5 files", r.stdout)
        self.capcut_checks(draft)

    def test_refusals_leave_the_draft_as_it_was(self):
        draft = self.build_draft()
        before = {p: digest(p) for p in copies(draft)}
        new = self.changed_timeline(draft)
        r = self.tool("write_timeline.py", new, draft, "--backup-dir", self.backups, capcut="open", ok=False)
        self.assertIn("CapCut is open", r.stderr)
        r = self.tool("write_timeline.py", new, draft, ok=False)
        self.assertIn("--backup-dir", r.stderr, "backups are required")
        self.tool("write_timeline.py", copies(draft)[1], draft, "--backup-dir", self.backups, ok=False)
        bad = load(new)
        seg = copy.deepcopy(track(bad, "text")["segments"][0])
        seg["id"] = new_id()
        track(bad, "text")["segments"].append(seg)           # two clips at the same time on one track
        save(bad, self.work / "overlap.json")
        r = self.tool("write_timeline.py", self.work / "overlap.json", draft, "--backup-dir", self.backups, ok=False)
        self.assertIn("overlap", r.stderr)
        (self.dir / "as-built").mkdir()
        (self.dir / "as-built" / "draft_content.json").write_text("{}")
        self.tool("write_timeline.py", new, draft, "--backup-dir", self.backups, "--as-built", self.dir / "as-built",
                  ok=False)
        self.assertEqual({p: digest(p) for p in copies(draft)}, before, "no refusal changed a file")

    def test_backups_can_come_from_the_environment(self):
        draft = self.build_draft()
        self.tool("write_timeline.py", self.changed_timeline(draft), draft, env={"CAPCUT_BACKUPS": str(self.backups)})
        self.assertEqual(len(list(self.backups.iterdir())), 1)


class RebuildInPlace(Drafts):
    """adopt_scratch.py and fix_meta.py, with a scratch compile faked from the fixture: a new clip in its assets,
    a track that plays it by absolute path, its own id and its own file register."""

    def scratch(self, draft):
        s = self.build_draft("scratch")
        new = s / "assets" / "video" / "new-clip.mov"
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=64x64:r=30:d=1", "-c:v",
                            "libx264", "-pix_fmt", "yuv420p", str(new)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        typed = str(s.parent) + "//" + s.name           # a folder as someone might type it, as well as resolved
        for p in copies(s):
            d = load(p)
            d["id"] = "SCRATCH-ID"
            m = copy.deepcopy(d["materials"]["videos"][0])
            m.update(id=new_id(), path=os.path.realpath(new), material_name="new-clip.mov", local_material_id="NEWLOCAL")
            d["materials"]["videos"].append(m)
            d["tracks"].append({"id": new_id(), "type": "video", "name": "overlay-1", "attribute": 0, "flag": 0,
                                "segments": [{"id": new_id(), "material_id": m["id"], "extra_material_refs": [],
                                              "target_timerange": {"start": 0, "duration": 1_000_000},
                                              "source_timerange": {"start": 0, "duration": 1_000_000}}]})
            d["note_path"] = typed + "/assets"
            save(d, p)
        meta = load(s / "draft_meta_info.json")
        meta.update(draft_id="SCRATCH-ID", draft_name="scratch")
        entry = dict(meta["draft_materials"][0]["value"][0], id="NEWLOCAL", file_Path=os.path.realpath(new),
                     extra_info="new-clip.mov")
        meta["draft_materials"][0]["value"].append(entry)
        save(meta, s / "draft_meta_info.json")
        return s, typed

    def test_adopt_then_register_then_write(self):
        draft = self.build_draft()
        scratch, typed = self.scratch(draft)
        r = self.tool("fix_meta.py", scratch, draft, "--backup-dir", self.backups, ok=False)
        self.assertIn("aren't in the draft", r.stderr, "the register waits for the media")

        out = self.work / "adopted.json"
        self.tool("adopt_scratch.py", typed, draft, out)
        self.assertTrue((draft / "assets" / "video" / "new-clip.mov").exists(), "the new clip was copied in")
        text = out.read_text()
        self.assertNotIn("scratch", text, "no path still points at the scratch compile")
        d = load(out)
        self.assertEqual(d["id"], load(FIXTURE / "timeline.json")["id"], "the draft keeps its id")
        new = next(m for m in d["materials"]["videos"] if m["material_name"] == "new-clip.mov")
        self.assertTrue(new["path"].startswith(os.path.realpath(draft)) or new["path"].startswith(str(draft)))

        r = self.tool("fix_meta.py", typed, draft, "--backup-dir", self.backups)
        meta = load(draft / "draft_meta_info.json")
        self.assertEqual((meta["draft_id"], meta["draft_name"], meta["draft_fold_path"]),
                         (load(FIXTURE / "meta.json")["draft_id"], "project", str(draft)), "the draft's identity")
        paths = [v["file_Path"] for g in meta["draft_materials"] for v in g.get("value", [])]
        self.assertEqual(len(paths), 2)
        self.assertFalse(any("scratch" in p for p in paths), paths)
        self.assertEqual(len(list(self.backups.iterdir())), 1, "the old register was backed up")

        self.tool("write_timeline.py", out, draft, "--backup-dir", self.backups)
        self.assertEqual(len(load(draft / "draft_info.json")["tracks"]), 3)
        self.capcut_checks(draft)

    def test_adopt_refuses_a_name_clash(self):
        draft = self.build_draft()
        scratch, _ = self.scratch(draft)
        (draft / "assets" / "video" / "new-clip.mov").write_bytes(b"a different file")
        r = self.tool("adopt_scratch.py", scratch, draft, self.work / "adopted.json", ok=False)
        self.assertIn("different sizes", r.stderr)

    def test_fix_meta_refuses_while_capcut_is_open(self):
        draft = self.build_draft()
        scratch, _ = self.scratch(draft)
        before = digest(draft / "draft_meta_info.json")
        self.tool("fix_meta.py", scratch, draft, "--backup-dir", self.backups, capcut="open", ok=False)
        self.assertEqual(digest(draft / "draft_meta_info.json"), before)


if __name__ == "__main__":
    unittest.main()
