"""fix_meta.py <scratch draft> <draft> [--backup-dir DIR]

After rebuilding a draft's timeline in place (rebuild_in_place.md): the draft's file register has to match the new
timeline. CapCut 9.3 and newer find local media through draft_meta_info.json, keyed the way the timeline expects, and
`capcut lint` flags a mismatch as media-unlinked. This takes the register from the scratch compile, points it at the
draft's own folder, and keeps the draft's identity (its id, folder, name, cover and when it was created).

Backs up the draft's register into a new folder under --backup-dir (or $CAPCUT_BACKUPS) first, refuses while CapCut
is open, and refuses if any file the new register lists isn't in the draft (copy new media into the draft's assets
first: adopt_scratch.py does). Standard library only.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import write_timeline as wt  # noqa: E402

KEEP = ("draft_fold_path", "draft_id", "draft_json_file", "draft_root_path", "tm_draft_create", "draft_name",
        "draft_cover")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("scratch")
    p.add_argument("draft")
    p.add_argument("--backup-dir")
    a = p.parse_args()
    scratch, draft = os.path.abspath(a.scratch), os.path.abspath(a.draft)
    for f in (scratch, draft):
        if not os.path.isfile(os.path.join(f, "draft_meta_info.json")):
            wt.die(f"{f} has no draft_meta_info.json")
    if scratch == draft:
        wt.die("the scratch compile and the draft are the same folder")
    root = wt.backup_root(a.backup_dir)
    wt.require_closed()

    old = json.load(open(os.path.join(draft, "draft_meta_info.json"), encoding="utf-8"))
    text = open(os.path.join(scratch, "draft_meta_info.json"), encoding="utf-8").read()
    for form in sorted({os.path.realpath(scratch), scratch, a.scratch.rstrip("/")}, key=len, reverse=True):
        text = text.replace(json.dumps(form)[1:-1], json.dumps(draft)[1:-1]).replace(form, draft)
    m = json.loads(text)
    for k in KEEP:
        if k in old:
            m[k] = old[k]
    m["tm_draft_modified"] = int(time.time() * 1_000_000)

    files = [v.get("file_Path") for g in m.get("draft_materials", []) for v in g.get("value", []) if v.get("file_Path")]
    resolved = [f if os.path.isabs(f) else os.path.normpath(os.path.join(draft, f)) for f in files]
    missing = [f for f in resolved if not os.path.exists(f)]
    if missing:
        wt.die(f"{len(missing)} files in the new register aren't in the draft, e.g. {missing[:3]}. Copy new media into "
               f"the draft's assets first (adopt_scratch.py)")
    outside = [f for f in resolved if not os.path.abspath(f).startswith(draft + os.sep)]
    bk = wt.backup(draft, [os.path.join(draft, "draft_meta_info.json")], root, "register before fix")
    wt.write_json(os.path.join(draft, "draft_meta_info.json"), m, compact=False)
    print(f"file register: {len(files)} files, all present, keyed as the new timeline expects; draft id "
          f"{m.get('draft_id')} kept. Backup: {bk}")
    if outside:
        print(f"note: {len(outside)} registered files sit outside the draft folder (CapCut often can't read the "
              f"Desktop or Documents): {outside[:3]}")


if __name__ == "__main__":
    main()
