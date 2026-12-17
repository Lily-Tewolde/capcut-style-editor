"""add.py: what goes on my review page, and reading back my notes. Claude runs it; I just look at the page.

  add.py <work folder> item --section gate2 --section-title "Gate 2: the full preview" --id preview \\
         --kind video --title "The whole edit" --look-for "Timing of the big text against my voice" \\
         --file full-preview/edit.mp4 [--file ...] [--option A --option B] [--intro "..."] [--landscape]
  add.py <work folder> done <section id>       the section moves to "Earlier" on the page
  add.py <work folder> notes [<section id>]    my notes as text, item by item (what I chose, my verdict, what I wrote)

Kinds: video, audio, image, images (a grid of stills), text (a question with no media). Files are paths relative to the
work folder (or absolute ones inside a folder the server was started with --allow). Adding an item that already
exists replaces it, so a fixed test can go back up under the same id. Standard library only.
"""
import argparse
import json
import os
import sys
import time


def load(path, empty):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return empty


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


ap = argparse.ArgumentParser()
ap.add_argument("work")
sub = ap.add_subparsers(dest="cmd", required=True)
a = sub.add_parser("item")
a.add_argument("--section", required=True)
a.add_argument("--section-title")
a.add_argument("--intro")
a.add_argument("--video-title", help="the video's name in the page header")
a.add_argument("--id", required=True)
a.add_argument("--kind", choices=["video", "audio", "image", "images", "text"], required=True)
a.add_argument("--title", required=True)
a.add_argument("--look-for", default="")
a.add_argument("--file", action="append", default=[])
a.add_argument("--option", action="append", default=[])
a.add_argument("--landscape", action="store_true", help="a wide video (videos are shown portrait by default)")
d = sub.add_parser("done")
d.add_argument("section")
n = sub.add_parser("notes")
n.add_argument("section", nargs="?")
args = ap.parse_args()

work = os.path.realpath(args.work)
review_dir = os.path.join(work, "review")
os.makedirs(review_dir, exist_ok=True)
MANIFEST, NOTES = os.path.join(review_dir, "review.json"), os.path.join(review_dir, "notes.json")
r = load(MANIFEST, {"sections": []})

if args.cmd == "item":
    for f in args.file:
        p = f if os.path.isabs(f) else os.path.join(work, f)
        if not os.path.isfile(p):
            sys.exit(f"no such file: {f}")
    if args.video_title:
        r["video"] = args.video_title
    sec = next((s for s in r["sections"] if s["id"] == args.section), None)
    if sec is None:
        sec = {"id": args.section, "title": args.section_title or args.section, "status": "open", "items": []}
        r["sections"].append(sec)
    if args.section_title:
        sec["title"] = args.section_title
    if args.intro:
        sec["intro"] = args.intro
    sec["status"] = "open"
    item = {"id": args.id, "kind": args.kind, "title": args.title, "look_for": args.look_for, "files": args.file,
            "options": args.option, "added": time.strftime("%Y-%m-%d %H:%M:%S")}
    if args.landscape:
        item["portrait"] = False
    sec["items"] = [i for i in sec["items"] if i["id"] != args.id] + [item]
    save(MANIFEST, r)
    print(f"on the page: {sec['title']} > {args.title}")
elif args.cmd == "done":
    for s in r["sections"]:
        if s["id"] == args.section:
            s["status"] = "done"
    save(MANIFEST, r)
    print(f"{args.section} moved to Earlier")
else:
    notes = load(NOTES, {})
    sent = notes.get("_sent", {})
    for s in r["sections"]:
        if args.section and s["id"] != args.section:
            continue
        print(f"## {s['title']}" + (f" (sent {sent[s['id']]})" if s["id"] in sent else " (not sent yet)"))
        for it in s.get("items", []):
            nt = notes.get(it["id"], {})
            bits = [f"chose {nt['choice']}" if nt.get("choice") else "",
                    {"good": "looks good", "change": "needs a change"}.get(nt.get("verdict", ""), ""),
                    f"\"{nt['note'].strip()}\"" if nt.get("note", "").strip() else ""]
            bits = [b for b in bits if b]
            print(f"- {it['title']}: " + ("; ".join(bits) if bits else "no notes yet"))
