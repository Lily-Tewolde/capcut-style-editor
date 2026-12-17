"""order_tracks.py <in timeline.json> <out timeline.json> --order <name,name,...> [--others top|bottom]

Puts the draft's tracks in my layer order, bottom to top. capcut-cli sorts video tracks below text on every save
(and `capcut prune` re-sorts too), so a video track that has to sit above text, like my cut-out under the captions,
goes back where it belongs as the last step before writing.

--order lists track names from the bottom layer up. A name ending in * matches every track that starts with it,
kept in natural order (images-2 before images-10). Tracks are matched by name (an unnamed track by its type), and
each by the first name that fits. Every track has to be matched, so nothing moves by accident: list them all, or
say where the rest go with --others top or --others bottom (they keep their order). Audio tracks don't change what
I see, but they still need a place.

Example: --order "footage,edge,wall,overlay-back*,images*,sounds*,big-*,cutout,overlay-front*,captions"

Writes a new timeline (never into the draft): write it into the draft with write_timeline.py, with CapCut closed.
Prints the order it wrote. Standard library only.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline_lib as tl  # noqa: E402


def natural(name):
    return [int(x) if x.isdigit() else x.casefold() for x in re.split(r"(\d+)", name)]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("src")
    p.add_argument("out")
    p.add_argument("--order", required=True, help="track names bottom to top; a trailing * matches a prefix")
    p.add_argument("--others", choices=("top", "bottom"))
    a = p.parse_args()
    patterns = [x.strip() for x in a.order.split(",") if x.strip()]
    d = tl.load(a.src)

    taken, groups = set(), []
    for pat in patterns:
        fits = tl.matcher([pat])
        hits = [t for t in d["tracks"] if id(t) not in taken and fits(tl.name_of(t))]
        if not hits:
            print(f"note: no track matches {pat!r}", file=sys.stderr)
        if pat.endswith("*"):
            hits.sort(key=lambda t: natural(tl.name_of(t)))   # stable: same names keep their order
        taken.update(id(t) for t in hits)
        groups.append(hits)
    ordered = [t for g in groups for t in g]
    rest = [t for t in d["tracks"] if id(t) not in taken]
    if rest and not a.others:
        tl.die("these tracks aren't in --order: " + ", ".join(tl.name_of(t) for t in rest)
               + ". List them, or add --others top or --others bottom")
    d["tracks"] = (rest + ordered) if a.others == "bottom" else (ordered + rest)
    tl.renumber(d)
    tl.save(d, a.out, a.src)
    print("order, bottom to top: " + ", ".join(f"{tl.name_of(t)} ({t['type']})" for t in d["tracks"]))


if __name__ == "__main__":
    main()
