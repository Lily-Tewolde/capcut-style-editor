---
name: picture-cutouts
description: Cut pictures out of their backgrounds quickly and check every cut-out, for stickers and pictures on a video. Picks the right method per picture (die-cut sticker, flat logo or tile, pixel art, photo through Apple Vision, or already see-through), flags holes, halos, leftover shadows, specks, watermark layers and parts that vanish on the background, and draws one contact sheet. Use for "cut out these images", "remove the background", or as soon as a video's pictures are downloaded.
---

# Picture cut-outs

Runs on the creator's computer only; nothing is uploaded. Needs uv, and Xcode's command line tools for photos. The first run downloads NumPy, Pillow and SciPy into uv's cache; if that download is blocked (no network, or a sandbox), ask the creator to run `uv run scripts/pictures/cutout.py --help` once in their own terminal, then carry on.

1. Put the pictures in one folder (the video's work folder, never the creator's content folders). Crop off any caption, watermark or stray text first, and cut a set (a sticker sheet, a grid) down to the one object the words name.
2. From the creator's home base: `uv run scripts/pictures/cutout.py cut <folder>/* --out <folder>/cut --wall "<raw clip or a still of the background>" --wall-at 20 --sheet <folder>/cut/contact-sheet.png`. It writes a trimmed see-through PNG per picture, `cutout-report.json` (the method and why), and a contact sheet over the real background, mid grey and near white, failures first.
3. Look at every failure on the sheet. Fix one with `--mode <name>=<mode>` (`sticker`, `flat`, `pixel`, `photo`, `alpha`, plus `+tile`, `+card` or `+nocard`) and run it again. If no mode fixes it, show the creator and say why.
4. `uv run scripts/pictures/cutout.py check <png>...` checks cut-outs made any other way.
5. Put the contact sheet on the review page with the shortlist (`scripts/review/add.py <work> item --kind image --file cut/contact-sheet.png`), the failures as what to look for.
