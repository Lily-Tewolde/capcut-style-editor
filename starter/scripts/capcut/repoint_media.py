"""repoint_media.py <in timeline.json> <out timeline.json> <old file name> <new file name>

Points every video clip that plays <old file name> (from the draft's assets/video) at <new file name> instead, keeping
everything else about the clip: its timing, transform, cut-out mask folder and settings. Use it when two files have
the same picture, e.g. the cut-out layer playing a copy of the raw footage while the footage track plays the processed
copy of the same video. Then the old file can go. It refuses if the two files' video streams don't match.

Run it on the draft's latest save, write the result into all five timeline files with CapCut closed, then check the
draft before moving the old file to the Trash. The draft folder is taken from the input path.
"""
import json
import os
import subprocess
import sys

src, out, old, new = sys.argv[1:5]
draft = os.path.dirname(os.path.abspath(src))
assets = os.path.join(draft, "assets", "video")


def stream(name):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=codec_name,width,height,nb_frames,duration,bit_rate,r_frame_rate", "-of", "json",
                        os.path.join(assets, name)], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)["streams"][0]


a, b = stream(old), stream(new)
assert a == b, f"video streams differ:\n{a}\n{b}"

d = json.load(open(src))
n = 0
for m in d["materials"]["videos"]:
    if m.get("material_name") == old and m.get("path", "").endswith("/assets/video/" + old):
        m["path"] = m["path"][: -len(old)] + new
        m["material_name"] = new
        n += 1
assert n > 0, f"no clip plays {old}"
json.dump(d, open(out, "w"), ensure_ascii=False, separators=(",", ":"))
print(f"{n} material(s) now play {new} instead of {old} (video streams identical)")
