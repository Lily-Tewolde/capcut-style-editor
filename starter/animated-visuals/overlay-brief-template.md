# Shared brief for overlay agents (copy into `work/<video>/overlays/BRIEF-COMMON.md`)

The part of every overlay agent's brief that stays the same from video to video. Fill in the angle brackets; each agent also gets its own item line from the approved overlay brief, with its screen zone and time window. Add a standing lesson here every time one costs a fix round.

## Read first
- `animated-visuals/style.md` (the rules), `animated-visuals/meaning.md` (what my phrases mean on screen), `animated-visuals/decision-log.md` (why).
- The approved overlay brief for this video: build exactly that. Anything you can't make real, report rather than invent.
- `decisions/playbook.md` stage 9: render settings, springs, motion blur, previews, and the premultiplied copy for CapCut.

## Your zone and window (fixed at gate 1)
Your item line names where your overlay lives and when. Stay inside it; if it can't work there, say so in your report instead of moving it, because the big text lane plans around these zones at the same time.
- **Above my head:** `<x and y range on the 1080 x 1920 frame>`, over my cut-out.
- **Behind me:** phones and tall screens, still and large, under my cut-out.
- **Bottom strip:** `<x and y range>`, only where captions are off.
- Never on my face or hair (`<where my head sits>`). The top 240 px and the right 120 px stay clear of anything important.

## Standing lessons
- No window over my face, ever. Check it on a contact sheet of your whole preview at 2 frames a second, not only on key stills.
- Real brand icons only: the icon is the brand the words name. A badge, flag or tick sits in front of whatever it marks.
- `<add one each time a lesson costs a fix round>`

## Preview over my footage (required)
- Preview over the layers `scripts/preview/preview_layers.py` made from the locked cut plan (the lead makes them once per cut), so the preview stays in sync with my voice.
- Render ProRes 4444 with alpha, make the premultiplied copy for CapCut, then preview the straight-alpha render with `scripts/preview/composite.sh <layers> <start> <seconds> <under.mov|-> <over.mov|-> <out.mp4>`.
- Look at your own preview and fix what's off before reporting: timing against the words, realism against the real product, nothing on my face, readable sizes.

## Sound cues
Write `work/<video>/overlays/sounds/<name>-cues.json`: a list of `{"sound", "at" (edit seconds), "gain_db"}`. A sound sits on the exact frame of its click, zoom or notification; the same sound never plays twice in a row; at most 3 in any half second; keep 0.1 s clear of the big text's own sounds.

## Finish line
You're done when every word moment in your item line lands, the whole-preview contact sheet shows nothing on my face, the stills read at phone size, the renders, premultiplied copies and cue file exist, and your report lists:
- what happens on which word
- the real-product references you matched
- fonts and any placeholders
- the files
- anything that needs my decision

No time limit: finish every step, then stop. Don't start new polishing rounds after the finish line.
