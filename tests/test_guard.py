"""Tests for the pre-commit guard, both the public repo's copy (scripts/guard.sh) and the starter's
(starter/scripts/guard.sh): what it refuses and what it lets through. Each test makes a throwaway git repo.
Run from the repo root: python3 -m unittest discover -s tests -v
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GUARDS = {"public": REPO / "scripts" / "guard.sh", "starter": REPO / "starter" / "scripts" / "guard.sh"}
NOREPLY = "1+someone@users.noreply.github.com"


def home(*parts):
    # built from pieces so this file doesn't trip the guard itself
    return "/" + "Users" + "/" + "/".join(parts)


class Guard(unittest.TestCase):
    def repo(self, guard, email=NOREPLY):
        d = Path(tempfile.mkdtemp(prefix="guard-test-"))
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        subprocess.run(["git", "init", "-q"], cwd=d, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=d, check=True)
        subprocess.run(["git", "config", "user.email", email], cwd=d, check=True)
        (d / "scripts").mkdir()
        shutil.copy(guard, d / "scripts" / "guard.sh")
        return d

    def stage(self, d, name, text=""):
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        subprocess.run(["git", "add", "-f", name], cwd=d, check=True)

    def guard(self, d):
        return subprocess.run(["bash", "scripts/guard.sh"], cwd=d, capture_output=True, text=True)

    def each(self):
        for label, path in GUARDS.items():
            with self.subTest(guard=label):
                yield self.repo(path)

    def test_clean_changes_pass(self):
        for d in self.each():
            self.stage(d, "notes.md", "I cut false starts even mid-sentence.\n")
            self.assertEqual(self.guard(d).returncode, 0)

    def test_the_guard_passes_itself(self):
        for label, path in GUARDS.items():
            with self.subTest(guard=label):
                d = self.repo(path)
                self.stage(d, "copy/scripts/guard.sh", path.read_text())
                r = self.guard(d)
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_home_folder_paths_are_refused(self):
        for d in self.each():
            self.stage(d, "a.md", f"see {home('someone', 'Desktop', 'clip.mov')}\n")
            self.stage(d, "b.md", "see /" + "home/someone/clip\n")
            self.stage(d, "c.md", "see C:\\" + "Users\\someone\\clip\n")
            r = self.guard(d)
            self.assertNotEqual(r.returncode, 0)
            for name in ("a.md", "b.md", "c.md"):
                self.assertIn(f"{name}: contains a personal file path", r.stderr)

    def test_personal_emails_are_refused(self):
        for d in self.each():
            self.stage(d, "a.md", "write to someone" + "@" + "gmail.com\n")
            self.assertIn("personal email", self.guard(d).stderr)

    def test_media_project_files_and_transcripts_are_refused(self):
        for d in self.each():
            for name in ("raw.mov", "voice.m4a", "sticker.png", "draft_content.json", "clip.whisper.json"):
                self.stage(d, name)
            err = self.guard(d).stderr
            for kind in ("video file", "audio file", "image file", "CapCut project file", "transcript"):
                self.assertIn(kind, err)

    def test_denylist_terms_are_refused(self):
        for d in self.each():
            deny = d.parent / (d.name + "-deny.txt")
            self.addCleanup(lambda p=deny: p.unlink(missing_ok=True))
            deny.write_text("# my fonts\nSecretFont\n")
            subprocess.run(["git", "config", "style-guard.denylist", str(deny)], cwd=d, check=True)
            self.stage(d, "style.md", "captions in secretfont, size 15\n")
            self.assertIn('contains "SecretFont" from the denylist', self.guard(d).stderr)

    def test_a_personal_commit_email_is_refused(self):
        for label, path in GUARDS.items():
            with self.subTest(guard=label):
                d = self.repo(path, email="someone" + "@" + "gmail.com")
                self.stage(d, "notes.md", "fine\n")
                r = self.guard(d)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("not a GitHub noreply address", r.stderr)

    def test_the_starter_accepts_a_placeholder_email_for_a_home_base_off_github(self):
        d = self.repo(GUARDS["starter"], email="me@my-video-style.invalid")
        self.stage(d, "notes.md", "fine\n")
        self.assertEqual(self.guard(d).returncode, 0)

    def test_the_public_repo_still_takes_only_noreply_addresses(self):
        d = self.repo(GUARDS["public"], email="me@my-video-style.invalid")
        self.stage(d, "notes.md", "fine\n")
        self.assertNotEqual(self.guard(d).returncode, 0)


if __name__ == "__main__":
    unittest.main()
