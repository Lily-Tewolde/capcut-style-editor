"""write_timeline.py <timeline.json> <draft> [--backup-dir DIR] [--as-built DIR]

The last step of every CapCut write: one timeline into every copy CapCut keeps of it, safely.

1. Refuses while CapCut is open (`pgrep -il capcut`): its autosave would overwrite the write.
2. Checks the timeline (nothing overlapping on a track, every record a clip points at present). Each file keeps
   its own id (the draft's, or a nested timeline's own), so CapCut still knows it as the same project.
3. Backs up every timeline copy and the file register (draft_meta_info.json) into a new folder under --backup-dir
   (or $CAPCUT_BACKUPS), named after the draft and the time.
4. Writes the same timeline to template-2.tmp, draft_info.json and draft_content.json, and to draft_info.json and
   template-2.tmp under Timelines/<id>/ (the main timeline in Timelines/project.json; its draft_content.json too
   if it has one), each replaced in one step.
5. Lists media the timeline plays that isn't there (CapCut library sounds live in CapCut's cache, so those are
   expected), and with --as-built saves a copy of what was written (draft_content.json and draft_meta_info.json)
   for comparing with my save after my pass in CapCut (`capcut diff`).

Then run `capcut sync-timelines <draft> --nested` and `capcut lint <draft>` to confirm. Standard library only. The
other scripts that write into a draft (fix_meta.py, adopt_scratch.py, attach_masks.py) use the helpers here.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline_lib as tl  # noqa: E402

ROOT_COPIES = ("draft_content.json", "draft_info.json", "template-2.tmp")
NESTED_COPIES = ("draft_info.json", "template-2.tmp")
NESTED_IF_THERE = ("draft_content.json",)
PLACEHOLDER = re.compile(r"##_draftpath_placeholder_[0-9A-Za-z-]+_##")


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def capcut_open():
    r = subprocess.run(["pgrep", "-il", "capcut"], capture_output=True, text=True)
    return [line for line in r.stdout.splitlines() if line.strip()]


def require_closed():
    running = capcut_open()
    if running:
        die("CapCut is open (" + "; ".join(running) + "). Quit it first: its autosave overwrites anything written "
            "while it's open")


def is_draft(folder):
    return os.path.isfile(os.path.join(folder, "draft_meta_info.json")) or any(
        os.path.isfile(os.path.join(folder, f)) for f in ROOT_COPIES)


def main_timeline(draft):
    """The main timeline's id from Timelines/project.json, or None for a draft without one."""
    p = os.path.join(draft, "Timelines", "project.json")
    if not os.path.isfile(p):
        return None
    return json.load(open(p, encoding="utf-8")).get("main_timeline_id")


def timeline_copies(draft, existing=True):
    """Every file CapCut keeps the timeline in, root ones first."""
    out = [os.path.join(draft, f) for f in ROOT_COPIES]
    tid = main_timeline(draft)
    if tid and os.path.isdir(os.path.join(draft, "Timelines", tid)):
        out += [os.path.join(draft, "Timelines", tid, f) for f in NESTED_COPIES]
        out += [os.path.join(draft, "Timelines", tid, f) for f in NESTED_IF_THERE
                if os.path.isfile(os.path.join(draft, "Timelines", tid, f))]
    return [p for p in out if os.path.isfile(p)] if existing else out


def latest_copy(draft):
    """The copy CapCut saved last. Copies saved within the same second count as one save; among those the nested
    draft_info.json wins, then the root one: CapCut 9 saves draft_info.json and template-2.tmp and can leave
    draft_content.json days older."""
    copies = timeline_copies(draft)
    if not copies:
        die(f"{draft} has no timeline files")

    def rank(p):
        nested = os.path.basename(os.path.dirname(os.path.dirname(p))) == "Timelines"
        kind = {"draft_info.json": 3, "template-2.tmp": 2}.get(os.path.basename(p), 1)
        return int(os.path.getmtime(p)), kind, nested
    return max(copies, key=rank)


def draft_id(draft):
    tid = main_timeline(draft)
    if tid:
        return tid
    for f in ROOT_COPIES:
        p = os.path.join(draft, f)
        if os.path.isfile(p):
            return json.load(open(p, encoding="utf-8")).get("id")
    return None


def media_path(path, draft):
    """A material's path on disk: CapCut's draft-folder shorthand replaced by the folder."""
    return PLACEHOLDER.sub(lambda _: os.path.abspath(draft), path or "")


def missing_media(d, draft):
    out = []
    for kind in ("videos", "audios"):
        for m in d["materials"].get(kind, []):
            p = media_path(m.get("path", ""), draft)
            if p and not os.path.exists(p):
                out.append(p)
    return out


def backup_root(given):
    root = given or os.environ.get("CAPCUT_BACKUPS")
    if not root:
        die("say where backups go: --backup-dir <folder> (or set CAPCUT_BACKUPS); keep it outside the drafts folder")
    if "com.lveditor.draft" in os.path.abspath(root) or is_draft(os.path.abspath(root)):
        die("keep backups outside CapCut's drafts folder")
    return root


def backup(draft, files, root, label):
    """Copies files into <root>/<draft name> <label> <time>/, keeping where each came from in its name."""
    dst = os.path.join(root, f"{os.path.basename(os.path.abspath(draft))} {label} {time.strftime('%Y-%m-%d %H%M%S')}")
    os.makedirs(dst, exist_ok=True)
    for f in files:
        rel = os.path.relpath(f, draft).replace(os.sep, "__")
        shutil.copy2(f, os.path.join(dst, rel))
    return dst


def write_json(path, obj, compact=True):
    """Replace a file in one step (a temp file next to it, then a rename), keeping its permissions."""
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".writing-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        if compact:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(obj, f, ensure_ascii=False)
    if os.path.exists(path):
        shutil.copymode(path, tmp)
    os.replace(tmp, path)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("timeline")
    p.add_argument("draft")
    p.add_argument("--backup-dir")
    p.add_argument("--as-built", help="a new folder for the as-built copy")
    a = p.parse_args()
    draft = os.path.abspath(a.draft)
    if not os.path.isdir(draft) or not is_draft(draft):
        die(f"{a.draft} isn't a CapCut draft folder")
    if os.path.abspath(a.timeline) in [os.path.abspath(f) for f in timeline_copies(draft)]:
        die("give a timeline from a work folder, not one of the draft's own files")
    if a.as_built and os.path.exists(os.path.join(a.as_built, "draft_content.json")):
        die(f"{a.as_built} already has an as-built copy: give a new folder")
    root = backup_root(a.backup_dir)
    require_closed()

    d = tl.load(a.timeline)
    tl.check(d)
    ids = {}
    for t in timeline_copies(draft, existing=False):
        try:
            ids[t] = json.load(open(t, encoding="utf-8")).get("id") if os.path.isfile(t) else None
        except (OSError, json.JSONDecodeError):
            ids[t] = None
    fallback = draft_id(draft) or d.get("id")
    if d.get("id") not in set(ids.values()) | {None}:
        print(f"the timeline's id {d.get('id')} isn't the draft's: each file keeps its own")

    copies = timeline_copies(draft)
    meta = os.path.join(draft, "draft_meta_info.json")
    bk = backup(draft, copies + ([meta] if os.path.isfile(meta) else []), root, "before write")
    targets = timeline_copies(draft, existing=False)
    for t in targets:
        d["id"] = ids.get(t) or fallback
        write_json(t, d)
    print(f"wrote the timeline ({len(d['tracks'])} tracks, "
          f"{sum(len(t['segments']) for t in d['tracks'])} clips) to {len(targets)} files: "
          + ", ".join(os.path.relpath(t, draft) for t in targets))
    print(f"backup of the files before: {bk}")
    if not main_timeline(draft):
        print("note: this draft has no Timelines/project.json, so only the three root files were written")

    gone = missing_media(d, draft)
    if gone:
        print(f"{len(gone)} media files the timeline plays aren't there (CapCut library sounds are expected; "
              f"anything in the draft's assets is not):")
        for g in gone[:12]:
            print("  " + g)
    if a.as_built:
        os.makedirs(a.as_built, exist_ok=True)
        shutil.copy2(targets[0], os.path.join(a.as_built, "draft_content.json"))
        if os.path.isfile(meta):
            shutil.copy2(meta, os.path.join(a.as_built, "draft_meta_info.json"))
        print(f"as-built copy: {a.as_built}")
    print("next: capcut sync-timelines <draft> --nested, then capcut lint <draft>")


if __name__ == "__main__":
    main()
