"""Checks that the docs, skills and agents only point at things that exist, and that every skill and agent has the
frontmatter Claude Code needs. A creator who follows the playbook should never hit a missing script.
Run from the repo root: python3 -m unittest discover -s tests -v
"""
import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STARTER = REPO / "starter"
# tools that live on a branch that hasn't merged yet; remove a name here once it's on main
PENDING = {"build/find_lookdowns.py", "build/place_text.py", "build/wallmap.swift", "build/preview.swift",
           "build/measure.swift", "build/eyes.swift"}
PATH = re.compile(r"(?<![\w./-])((?:scripts|learn|build|remotion|animated-visuals|decisions|caption-presets|templates)"
                  r"/[\w./-]+\.(?:py|sh|swift|md|tsx|ts|json|html))")


def docs():
    for p in sorted(list(STARTER.rglob("*.md")) + list((REPO / "skills").rglob("*.md")) +
                    list((REPO / "agents").rglob("*.md")) + [REPO / "README.md"]):
        if "results" not in p.parts:
            yield p


def frontmatter(path):
    text = path.read_text()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    out = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        if v:
            out[k.strip()] = v.strip()
    return out


class Docs(unittest.TestCase):
    def test_every_script_the_docs_name_exists(self):
        missing, pending = [], set()
        for doc in docs():
            for ref in PATH.findall(doc.read_text()):
                ref = ref.rstrip(".")
                if ref in PENDING:
                    pending.add(ref)
                    continue
                here = [doc.parent / ref, STARTER / ref, REPO / ref, STARTER / "scripts" / ref]
                if not any(p.exists() for p in here):
                    missing.append(f"{doc.relative_to(REPO)}: {ref}")
        self.assertEqual(missing, [], "docs point at files that don't exist")
        if pending:
            print(f"\n  (known: waiting on the look-downs branch for {', '.join(sorted(pending))})", end="")

    def test_skills_have_a_name_and_description(self):
        skills = sorted((REPO / "skills").glob("*/SKILL.md"))
        self.assertEqual({p.parent.name for p in skills}, {"video-setup", "edit-video", "hook-check", "picture-cutouts"})
        for p in skills:
            with self.subTest(skill=p.parent.name):
                fm = frontmatter(p)
                self.assertIsNotNone(fm, "no frontmatter")
                self.assertEqual(fm.get("name"), p.parent.name)
                self.assertGreater(len(fm.get("description", "")), 80)
                self.assertLess(len(p.read_text().splitlines()), 500, "keep SKILL.md under 500 lines")

    def test_agents_have_a_name_description_and_tools(self):
        agents = sorted((REPO / "agents").glob("*.md"))
        self.assertEqual({p.stem for p in agents}, {"screens-lane", "overlay-lane", "images-lane", "background-lane"})
        for p in agents:
            with self.subTest(agent=p.stem):
                fm = frontmatter(p)
                self.assertIsNotNone(fm, "no frontmatter")
                self.assertEqual(fm.get("name"), p.stem)
                self.assertTrue(fm.get("description"))
                self.assertTrue(fm.get("tools"))

    def test_the_plugin_manifests_agree(self):
        plugin = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text())
        market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text())
        self.assertEqual(plugin["name"], "capcut-style-editor")
        self.assertEqual([p["name"] for p in market["plugins"]], [plugin["name"]])
        self.assertEqual(market["plugins"][0]["source"], "./")

    def test_the_starter_style_guide_starts_blank(self):
        text = (STARTER / "style-guide.md").read_text()
        self.assertIn("Not learned yet", text)
        self.assertIn("No rule yet? Ask first", (STARTER / "CLAUDE.md").read_text())


if __name__ == "__main__":
    unittest.main()
