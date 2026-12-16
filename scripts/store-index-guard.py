#!/usr/bin/env python3
"""Keep CapCut's project index intact around a capcut-cli write.

When capcut-cli registers a new draft (init, quickstart, compile, register),
it re-saves the drafts folder's root_meta_info.json through JavaScript's
JSON.parse / JSON.stringify. JavaScript cannot hold integers above 2**53
exactly, so the cloud IDs on cloud-synced entries come back rounded, e.g.
1234567890123456789 -> 1234567890123456800. (Seen with capcut-cli 0.39.1.)

Usage:
  store-index-guard.py snapshot <drafts-folder> <snapshot-file>
  store-index-guard.py check    <drafts-folder> <snapshot-file> [--repair]

`check` compares every entry that was in the snapshot with the live index.
With --repair it puts back integers that were only rounded, by swapping their
digits in the file text, so nothing else in the file is rewritten. Any other
difference is reported and left alone. New entries are listed, not judged.
The live file is copied to <snapshot-file>.before-repair before a repair.

Exit code 0 when every pre-existing entry matches the snapshot (after any
repair), 1 when something differs, 2 on a usage or safety error.
"""

import json
import os
import re
import shutil
import subprocess
import sys

INDEX = "root_meta_info.json"
SAFE_INT = 2**53


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def entries(index):
    store = index.get("all_draft_store", [])
    return {e.get("draft_fold_path") or e.get("draft_id"): e for e in store}


def differences(old, new, where=""):
    """Yield (path, old, new) for every leaf that differs."""
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(set(old) | set(new)):
            yield from differences(old.get(key), new.get(key), f"{where}.{key}")
    elif isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        for i, (a, b) in enumerate(zip(old, new)):
            yield from differences(a, b, f"{where}[{i}]")
    elif old != new:
        yield where, old, new


def only_rounded(old, new):
    return (
        isinstance(old, int)
        and isinstance(new, int)
        and not isinstance(old, bool)
        and abs(old) > SAFE_INT
        and float(old) == float(new)
    )


def capcut_running():
    if sys.platform != "darwin":
        return False
    result = subprocess.run(["pgrep", "-i", "-x", "capcut"], capture_output=True)
    return result.returncode == 0


def main(argv):
    if len(argv) < 4 or argv[1] not in ("snapshot", "check"):
        print(__doc__.split("Usage:")[1].split("`check`")[0].strip(), file=sys.stderr)
        return 2
    mode, drafts, snapshot = argv[1], argv[2], argv[3]
    repair = "--repair" in argv[4:]
    live = os.path.join(drafts, INDEX)
    if not os.path.isfile(live):
        print(f"No {INDEX} in {drafts}", file=sys.stderr)
        return 2

    if mode == "snapshot":
        shutil.copy2(live, snapshot)
        print(f"Snapshot of {len(entries(load(live)))} entries saved to {snapshot}")
        return 0

    before, after = entries(load(snapshot)), entries(load(live))
    added = [k for k in after if k not in before]
    missing = [k for k in before if k not in after]
    rounded, other = [], []
    for key, old_entry in before.items():
        if key in after:
            for where, old, new in differences(old_entry, after[key]):
                (rounded if only_rounded(old, new) else other).append((key, where, old, new))

    for key in added:
        print(f"new entry: {key}")
    for key in missing:
        print(f"MISSING entry: {key}")
    for key, where, old, new in other:
        print(f"CHANGED {key}{where}: {old!r} -> {new!r}")
    for key, where, old, new in rounded:
        print(f"rounded {key}{where}: {old} -> {new}")

    if rounded and repair:
        if capcut_running():
            print("CapCut is running; quit it before repairing.", file=sys.stderr)
            return 2
        with open(live, encoding="utf-8") as fh:
            text = fh.read()
        for key, where, old, new in rounded:
            pattern = re.compile(r"(?<![\d.])" + re.escape(str(new)) + r"(?![\d.])")
            hits = len(pattern.findall(text))
            if hits != 1:
                print(f"Not repairing {key}{where}: {new} appears {hits} times", file=sys.stderr)
                return 1
            text = pattern.sub(str(old), text)
        shutil.copy2(live, snapshot + ".before-repair")
        tmp = live + ".guard-tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, live)
        print(f"repaired {len(rounded)} rounded value(s)")
        return main([argv[0], "check", drafts, snapshot])

    return 0 if not (rounded or other or missing) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
