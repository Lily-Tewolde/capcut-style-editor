"""Compile one of the Swift helpers in this folder once, and reuse the binary until its source changes."""
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "capcut-style-editor")


def binary(name):
    src = os.path.join(HERE, name + ".swift")
    out = os.path.join(CACHE, name)
    if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(src):
        os.makedirs(CACHE, exist_ok=True)
        r = subprocess.run(["swiftc", "-O", "-o", out, src], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"could not compile {name}.swift:\n{r.stderr}")
    return out
