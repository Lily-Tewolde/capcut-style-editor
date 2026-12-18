# Playbook: editing a new video

The order of work for a new video, from the raw clip to the merged pull request. Each stage says what to do, the tools, what to check before moving on, and which decision log holds the why. The rules for how I edit are in `style-guide.md`, the recipe is in `CLAUDE.md`, and CapCut's quirks are in `capcut-notes.md`; this page is the order. Folder locations live in `paths.local.md`, so commands here use placeholders like `<raw clip>` and `<draft>`. "Public repo" means capcut-style-editor. The scripts are in `scripts/` (index in `scripts/README.md`), and `work/<video>/` holds each video's own files (git-ignored).

Not every video needs every stage. When one doesn't apply (no overlays, already centred, nothing on the wall), skip it and say so. On the FFmpeg route (no CapCut), stages 4, 5, 10 and 11 change: see "The FFmpeg route" at the end.

A few stages name tools in the public repo's `build/` folder (the glance finder, the text placer, the wall map, the preview). If your copy of the public repo has no `build/` folder yet, do those checks by eye: face strips for glances, and test frames from `scripts/vision/preview4.swift` for readable text.

## Before starting
- **The flow: cut first, two gates, one CapCut write.**
  1. Transcribe, then get the cut right before anything goes on screen. Beside it, overlay agents can start designing from the transcript and an images agent can pull picture candidates by the transcript's keywords.
  2. **Gate 1 (short):** I approve the cut from an m4a of the whole cut (plus listen-backs for real toss-ups), the hook check, the overlay brief (one line per item: what it shows and what happens on which word) and the picture shortlist.
  3. Three lanes at once: screens (big text, pictures and sounds, one agent, since they share screens and would collide), overlays (one agent per item), background (masks, centring, only when needed).
  4. Join: captions, the full-mix clipping check, and a full-length preview video with sound (`uv run scripts/preview/full_preview.py <plan.json> <out.mp4> --sheet <png>`, over the layers from `uv run scripts/preview/preview_layers.py`).
  5. **Gate 2 (big review):** the preview video, a contact sheet of every screen, before-and-after stills, and a short list of choices to check. I give all my notes at once; they're fixed in one pass.
  6. **One CapCut write** with everything in it, then my pass in CapCut, which gets diffed and logged.
  7. The end-of-session cleanup (stage 13), with my yes before anything moves.
- Everything I need to review goes on my review page: start `python3 scripts/review/serve.py work/<video>` at intake, open http://127.0.0.1:8765, add each test, sheet and question with `scripts/review/add.py` as it's made (with what to look for), and read my notes back with `add.py notes`. Each gate is its own section; fold a finished one away with `add.py done`. In the chat, say only what's new on the page.
- Every agent's brief has a finish line: what done looks like, the checks it must pass, and what to report. No time boxes, because they make agents skip steps. After the finish line, no new polishing rounds. How to run the lanes: [throughput.md](throughput.md) > Running the lanes.
- No rule yet? Ask first. Anything `style-guide.md` doesn't cover yet (a new kind of screen, a font, a position, a kind of picture, a sound) gets two or three options as test frames or listen-backs on my review page before it's built. My pick goes into the style guide.
- Log every error I catch in [error-log.md](error-log.md) as it happens, with the stage it came from. When the kit itself is at fault (a script bug, a wrong or missing doc), also add a line to `work/kit-issues.md` for the end-of-session report.
- With several videos, queue intake and transcription for all of them first, then give each video its own lead agent and handoff file.
- CapCut stays on 9.x. If `capcut version` or `capcut doctor` warns about a version change, stop and tell me first.
- My content folders and my existing CapCut projects are read only. A file `ls -lO` shows as `dataless` is only in the cloud: ask me before reading it. Nothing of mine gets uploaded.

## 1. Intake and transcription
**Agents:** one background queue transcribes every video of the session; voice (4) can start as soon as the raw file is in.

**Do:** I drop the raw clip into my raw footage folder. Transcribe it on this computer with a time for every word. If the video had a script, keep it at hand for wording choices.

**Tools:** `<public repo>/scripts/transcribe.sh "<raw clip>" "<transcripts>"` (FFmpeg pulls the audio, whisper.cpp transcribes it locally). It writes `<name>.whisper.json` and `<name>.txt`.

**Check before moving on:** the JSON has a start and end for every word, only new files went into my transcripts folder, and nothing left this computer.

## 2. Auditing the transcript
**Agents:** beside it, voice (4) and the picture search (7).

**Do:** whisper's word times aren't precise enough to cut on or to time text against. Measure where speech really starts and stops from the loudness, and use that for every cut point and every word onset later.
- Find every retake of each line. A retake that starts with the same word replaces the earlier one, never doubles it.
- Mark filler and doubled words.
- Never cut inside a word. A dip in the sound shorter than about 0.15 s is inside a word (a stop like t, k or p); a piece ends at a real pause or after the word's last sound.

**Tools:** `python3 scripts/speech.py <audio.wav> <out.json>` finds speech chunks from the loudness (gaps under 0.12 s are inside a word, blips under 0.06 s are dropped). `python3 scripts/cut/cut.py retranscribe "<raw clip>" <cutplan.md>` transcribes every piece on its own, plain and with the stutter prompt below, side by side.

**Check before moving on:**
- Every planned piece starts and ends on a real pause in the loudness, not just on whisper's time. No line appears twice.
- Don't trust whisper's long-form pass for takes: it can invent repeats and drop whole retakes. Transcribe each spoken stretch on its own (cut at the speech chunks), with a little silence before it so the first word isn't lost.
- Whisper tidies stutters away by default, so a piece can read clean and still hold "and builds, and builds". Transcribe every planned piece, and the joined cut in short windows, with a prompt full of disfluencies (`--prompt "Umm, so, like, I- I- I was, uh, thinking, um, that, that we could, like, you know, try it."`), which makes it write repeats and false starts down. On short pieces that prompt can invent words, so read it next to the plain transcript.
- List every pause of 0.15 s or more left inside a piece, and close it unless it's a natural beat.

**Why:** [cuts.md](cuts.md).

## 3. Choosing the parts (the cut plan)
**Agents:** beside it, voice (4), the picture shortlist (7) and overlay design from the transcript (9). **Blocks:** my yes on the cut blocks the build, so it goes to me in one pack.

**Do:** plan the cut from the transcript and `style-guide.md` > Cuts.
- Follow the shape in `style-guide.md` > The shape of a video.
- Skip everything before the first good take of the hook, and everything after the last line.
- Keep one clean run of each phrase. Splice a sentence from two or three takes when none is clean. A splice can borrow or drop a word so it reads as one natural sentence; my own wording from a clean take comes first.
- Save the plan as `<name>.cutplan.md` in my transcripts folder, one row per piece:

  ```
  | # | Edit | Source | Section | What I say |
  |---|---|---|---|---|
  | 1 | 0.00-2.41 | 63.12-65.53 | hook | <the words> |
  ```
  Source is the range in the raw clip, in seconds; Edit is worked out from the sources.
- Check it with `python3 scripts/cut/cut.py check "<raw clip>" <cutplan.md> --words <name>.whisper.json [--max-pause <my pause rule>]`. It flags any start or end inside speech or inside a word (a quiet gap under 0.15 s, like the closure of a t or k), edges with no room before the first sound or after the last, pauses left inside a piece, stutters, the same words on both sides of a splice, and retakes kept twice. `--write <new plan>` makes the safe fixes (an edge moved to the nearest real pause within 0.3 s, a piece split at a pause longer than `--max-pause`) and reports the rest. Run it again until nothing is left that isn't a choice I'd make.
- Then the hook check (`CLAUDE.md`).
- If I cut glances down (`style-guide.md` > Formats), run `python3 -I <public repo>/build/find_lookdowns.py <video> <pieces.txt> <out-dir> --fps 10` once over the whole recording at intake, so every take's glances are known before choosing takes. It reads how open my eyes are, since my head angle usually misses a glance. Look at every flagged stretch yourself: one or two frames is usually a blink.

**How to pick a take** (in order):
1. Clean and complete: no stumble, filler, blip or long pause inside, and every word fully sounded (no ending cut off in a silent t or k).
2. No glance down, if I cut those. If every take of a line has one, splice the clean parts of two or three takes at real pauses, or drop the line.
3. My script's wording over an improvised variant, when a clean take of it exists.
4. The later take over the earlier one when both are clean.
5. If the line sounds awkward in every take, drop it rather than keep it for the detail.
Only a real toss-up after these gets a listen-back.

**Listen-backs:** `cut.py listen "<raw clip>" <cutplan.md> whole.m4a --audio <processed voice>` is the whole cut as the edit will play it. `--around 6` is piece 6 with a piece of context either side, and `--swap 6=<start>-<end>` plays another take in its place, so each option of a toss-up is its own m4a.

**Check before moving on (gate 1):** one pack on my review page: an m4a of the whole cut (my voice as the edit will play it, at the processed level), the list of every swap and drop, listen-backs only for toss-ups (an m4a of each option with a sentence of context either side; I pick by ear), the hook check, the overlay brief, the picture shortlist with its contact sheet (stage 7), and whether this video needs centring or masks. When I name a problem by where it is ("right before the second item"), fix that exact spot and send that spot back as its own listen-back.

**Why:** [cuts.md](cuts.md).

## 4. Voice level
**Agents:** an audio agent, any time after intake; it blocks only the build.

**Do:** phone audio is often far too quiet. Make a copy of the clip with the same video stream and processed audio, and point the footage clips at it, so the cut points stay exactly where they are. Copies of the footage used for other layers stay muted.
- Starting point: gain, gentle compression (around 3:1), two-pass loudness to about -14 LUFS with peaks under -1.5 dB. Try it without noise reduction or voice isolation first: processing can make a voice stop sounding like the person.

**Tools:** FFmpeg, with the video stream copied bit for bit.

**Check before moving on:** audio length and start match the original and sync is 0 samples off; CapCut has no voice enhance on the clips; I've heard a before/after m4a and said yes.

**Why:** [voice.md](voice.md).

## 5. Layers and background
**Agents:** a vision agent, only if this video needs it (decided at gate 1).

**Do:** build the draft in my layer order (`style-guide.md` > Layers and placement). The CapCut details for every step are in `capcut-notes.md`.
1. Ask me to quit CapCut and confirm it's closed: `pgrep -il capcut` returns nothing.
2. `python3 <public repo>/scripts/store-index-guard.py snapshot "<drafts folder>" "$TMPDIR/index-snapshot.json"`
3. Build the whole draft from one spec: `capcut compile <spec.json>`, then `capcut migrate "<new draft>" --like "<desktop donor>" --force-write` if compile seeded from a web project. Each kind of piece gets its own named track.
4. **Cut-out (if text sits behind me):** a muted copy of the footage pieces on a higher track, with masks (`capcut-notes.md` > A cut-out of me). Before handing over, check a mask over its real frame: `scripts/vision/mask_check.sh "<raw clip>" <mask folder> <source seconds> check.png`. The red has to sit exactly on me.
5. **Centring (if I'm off centre):** measure where my face sits on the kept pieces (`<public repo>/learn/headpos.swift`). Shift the footage and cut-out together without zooming, and fill the gap on the left with an edge track from `scripts/centring/edge_strip.py --shift <px>`. Recompute where my head is for placement, since it moves by the shift.
6. **Clean wall (if light moves on the wall behind me):** build a still of the wall from many frames (`scripts/vision/wallplate.swift`) and put it above the footage and under my cut-out. Cover only the wall where the light really changes (measure its brightness across the edit's clips), and fade it with `scripts/centring/plate_fade.py` so it never ends in a hard line next to something that moves. Rebuild the first seconds frame by frame with `scripts/preview/background_sim.py` and look at the edges before writing.
7. **Track order:** as the last write, move any video track that has to sit above text back up (capcut-cli sorts video below text on every save).
8. **Locks:** `scripts/capcut/lock_for_review.py` locks every track except the ones I move myself. Last step of every write.
9. Keep an as-built copy of `draft_content.json` in my backups folder for the review diff.
10. `capcut lint <draft>`, then `store-index-guard.py check "<drafts folder>" "$TMPDIR/index-snapshot.json" --repair`. Tell me it's ready.

**Why:** [layers-and-masks.md](layers-and-masks.md), [tools.md](tools.md).

## 6. Big text
**Agents:** the screens lane, beside images (7) and overlays (9). Goes in the big review with the pictures.

**Do:** the words on screen beyond the captions, in my saved preset layouts (`style-guide.md` > Titles and text on screen, `caption-presets/`).
- **Tracks:** one text track per word slot, so a group's words can come in one after another and clear together. Restyle with style-only copies of my presets (`capcut restyle --track-name <track>`; details in `capcut-notes.md` > Text).
- **Size:** fit each word to its length so nothing runs off the frame (`capcut-notes.md` has CapCut's width formula and its 0.82 wrap).
- **Position:** every word has to read: no white word on a bright patch of background, nothing hidden behind me or under the platform's bars and buttons. `<public repo>/build/wallmap.swift` finds bright patches and `<public repo>/build/place_text.py` moves words only as far as they have to go.
- **Timing:** each word comes in on the frame I start saying it, or a touch before, allowing for any intro animation. Take every time from `python3 scripts/cut/cut.py onsets "<raw clip>" <cutplan.md> --words <name>.whisper.json --json onsets.json`, never from whisper, which often lands a few frames late. That goes for every word on screen: the hook, item headings and names, and the ending. A last word can hold a moment so it doesn't flash by, but never so long that the next group lands behind my voice. Every phrase gets something of its own: a screen's last word never stays up through a new phrase.

**Tools:** `scripts/vision/glyphs.swift <font file> <words...>` for word and letter widths; `scripts/vision/preview4.swift <jobs.json>` (or the public `build/preview.swift`) draws every screen over its real frame, with my cut-out on top.

**Check before moving on:** look at every screen's preview before writing anything. Print the word-by-word table (when it's said, from `onsets.json`, against when it appears) for the whole video, and fix anything more than a frame behind (`scripts/capcut/retime_text.py` moves words, with their sounds and pictures, onto the measured onsets).

**Why:** [big-text.md](big-text.md).

## 7. Images and icons
**Agents:** an images agent starts right after transcription, pulling candidates by the transcript's keywords, so the shortlist is ready for gate 1; placing them happens in the screens lane. **Blocks:** my yes on the shortlist at gate 1.

**Do:**
- **Map each keyword to a picture** the way `style-guide.md` > Images and overlays says. One object per picture: a set (a sticker sheet, a grid) gets cut down to the one object the words name. A brand gets its own real icon: when the words name a product, show that product's logo, not a related one. If a screen starts to feel crowded, it gets fewer. If my style guide has no rule for a kind of picture yet, the shortlist shows options and I pick.
- **Find them** where `style-guide.md` says my pictures come from. Show me a shortlist. Download nothing until I say go, and save downloads into the work folder, never into my content folders.
- **Credit them:** each pick gets a row in `credits.md` before the video goes out.
- **Cut them out as soon as they're downloaded:** `uv run scripts/pictures/cutout.py cut <work>/pics/* --out <work>/cut --wall "<raw clip>" --wall-at 20 --sheet <work>/cut/contact-sheet.png`. It picks how to cut each picture (sticker, flat logo, pixel art, photo, or already see-through), checks every cut-out (holes, halos, leftover shadow, specks, a faint watermark layer, parts that disappear on a mid-grey wall) and draws one contact sheet over a real frame of my background, failures first. Crop off any caption, watermark or stray text first. Fix a failure with `--mode <name>=<mode>` and run it again, or name it for me if no mode fixes it.
- **Place them** per `style-guide.md`, never over my face, each coming in on the frame of its word.

**Check before moving on:** I've approved every picture, every cut-out passes the check or I've seen its failure on the contact sheet, `credits.md` is filled in, and the stage 6 previews show the pictures too.

**Why:** [images.md](images.md).

## 8. Sound
**Agents:** the screens lane, once the big text is placed.

**Do:** the sound effects `style-guide.md` > Sound describes, from my own sounds where I have them.
- A sound starts on the exact frame its word or picture appears. When text moves, its sounds move with it.
- Keep sounds at least 0.25 s apart, and drop a sound that runs into the next screen.
- Every sound has to be heard over my voice. A sound whose peak sits far under my voice at that moment (20 dB or more) is lost: raise it or swap it.
- Reusing a sound from one of my CapCut presets means copying the clip whole (`scripts/capcut/copy_sound.py`). `trim_sound.py` shortens one with a fade, and `sound_gain.py` turns a set of tracks up or down by dB.
- CapCut has no limiter: measure the whole mix and lower any sound that would push a peak over -1 dBFS (`uv run scripts/preview/mix_check.py <plan.json> --write <new plan>` gives the highest level that fits for each sound).

**Check before moving on:** an m4a of the opening with sound for me to hear, and my word on the overall level (sounds that are right on paper can still be too quiet or too loud by ear).

**Why:** [sound.md](sound.md).

## 9. Animated overlays
**Agents:** overlay agents start designing from the transcript right after transcription, then time everything to my words once the cut is locked. One agent per item, all at once, each starting from `animated-visuals/overlay-brief-template.md`. **Blocks:** my yes on the overlay brief at gate 1.

**Overlay brief:** one line per item, written before building: what screen it shows, what happens on which word, its screen zone (above my head, behind me, a strip at the bottom) and its time window. Zones are fixed at gate 1, because the big text lane plans around them; any change goes to both lanes in one message. Read what I mean, not just my words: check `animated-visuals/meaning.md`, and when a line could mean two things, ask. Each video gets a new idea for its opening and its overlays; reuse an earlier screen only when it's generic (a browser, a code editor, a phone home screen), and say so in the brief.

**Do:** the rules are in `animated-visuals/style.md`. Build in Remotion from the kit in `remotion/` (its README has the setup): `src/kit.tsx` holds the motion helpers (window morphs, typing with a caret, a pointer, notifications, springs), `src/Example.tsx` shows the pattern, and `src/HookOrbit.tsx` is one opening. Render on this computer as ProRes 4444 with alpha:
`npx remotion render src/index.ts <Composition> out/<name>.mov --codec=prores --prores-profile=4444 --pixel-format=yuva444p10le --image-format=png`
Starting motion settings: every move a spring with no overshoot (`spring` damping 200), fades with a small rise and blur, `@remotion/motion-blur` on anything that travels.

**Tools:** `uv run scripts/preview/preview_layers.py` turns the locked cut into preview layers for the whole edit (my footage with my voice, my cut-out alone, and which source frame each edit frame shows); `scripts/preview/composite.sh <layers> <start> <seconds> <under.mov|-> <over.mov|-> <out.mp4>` stacks an overlay under and over my cut-out the way the draft will. To pull one frame from a render, select it by number (`select='eq(n,N)'`, `-fps_mode passthrough`).

**Check before moving on:** timed to the word onsets of that section (`onsets.json`); nothing collides inside the overlay (a badge sits in front of what it marks, a frame or highlight never runs into the next word); nothing on my face at any frame, checked on a contact sheet of the whole preview at one or two frames a second (key-word stills alone can miss a window over my face for seconds); previews built so each edit frame maps to the source frame CapCut shows; I've seen a test and said yes before anything goes into a draft.

**Into CapCut:** re-save each render premultiplied (`capcut-notes.md` > Pictures and overlays), copy it into the draft's assets, and give each overlay its own track and its sounds their own clips, so everything under it stays editable: `scripts/capcut/add_overlays.py`. Each overlay starts on the exact edit time it was previewed against, so it lands where I approved it.

**Why:** [animated-visuals/decision-log.md](../animated-visuals/decision-log.md).

## 10. Review rounds
**Agents:** while I review one video, agents can build the next; writes wait until CapCut is closed. **Blocks:** CapCut open blocks every write.

**Do:**
- Gate 2 happens on my review page from the preview video and stills. Then one CapCut write with everything, then my pass in CapCut. Aim for two or three CapCut visits per video at most.
- While I'm in CapCut, my notes go into `work/<video>/vN-notes.md` and nothing changes until I've closed CapCut and said go.
- After I close it: confirm with `pgrep`, then `capcut diff "<as-built copy>" "<draft>" -H`, and drill in with `capcut segments` and `capcut texts`. Compare each word and picture's position, scale and rotation, and make before/after stills. Turn each of my moves into a rule, and carry my exact positions into any rebuild.
- Keep editing the same draft. When cuts change, rebuild the timeline in place (`capcut-notes.md` > Editing the same draft; the steps and tools are in `scripts/capcut/rebuild_in_place.md`).
- Update `work/<video>/HANDOFF.md` at the end of every round.

**Check before moving on:** every note applied or answered; lint and the index check pass; I said go before each write.

**Why:** [workflow.md](workflow.md).

## 11. Captions last
**Agents:** computed in the join step once big text and overlays are placed; caption frames go in the big review.

**Do:** only once the cut, big text and overlays are right.
- Transcribe the edit's own voice locally (build the voice track from the footage clips, then `whisper-cli` with `-ml 1 -sow` for one word per line), never CapCut's cloud captions. Check the words against the cut plan.
- Compare the word starts with `cut.py onsets` on the same cut. Whisper usually lands 0 to 0.2 s late, so captions may need to start a couple of frames early.
- Style, position and timing per `style-guide.md` > Captions: `scripts/capcut/add_captions.py` makes one-word captions from the word list with my lead, minimum length and hold, and never under big text.

**Check before moving on:** test frames of the captions over the real sections before writing, and my yes.

**Why:** [captions.md](captions.md).

## 12. Logging and committing
**Agents:** the lead, after every round.

**Do:** with GitHub, on a new `edit/<video>` branch off an up-to-date `main`; without it, on `main`:
- What I changed goes into `learnings-log.md` (entry format at the top of it), and the rules it implies into `style-guide.md`, the presets or the templates.
- Every decision goes into the matching file in `decisions/` (date, decision, why in my words, or "Not recorded"). Animated-visual decisions go into `animated-visuals/decision-log.md`, and the lasting ones into its `style.md`.
- First person, a few words of quote at most, no transcript passages, no file paths.
- With GitHub: show me the exact pull request title and description and wait for my go. Without GitHub: show me a plain summary of what changed and commit it on `main` after my yes (no branch needed).

**Check before moving on:** the pre-commit guard passes (never `--no-verify`), and with GitHub, the email check before the push shows only my noreply address.

**Why:** [workflow.md](workflow.md).

## 13. End-of-session cleanup
**Agents:** the lead, as the last step of every session.

**Do:** the steps are in `CLAUDE.md` > End-of-session cleanup. A file that's only in iCloud can go to the Trash the same way without downloading it: it lands in iCloud Drive's own Trash as a placeholder, so the space it frees is in iCloud, not on this computer. Pick files with a glob rather than a typed name: screen recordings have a narrow no-break space before AM or PM.

Last, if `work/kit-issues.md` has anything new, offer the kit report (`CLAUDE.md` > When the kit itself gets something wrong): grouped by kind, checked against open issues, stripped of anything personal, posted only after my yes.

**Check before moving on:** every clip on the draft's timeline has its file, every mask folder is there, every font is installed.

## The FFmpeg route
For a creator without CapCut, or on CapCut 10 or newer. Stages 1 to 3 (transcript, audit, cut, hook check, gate 1) and the lanes in 6 to 9 are the same; what goes into a CapCut draft goes into one JSON plan instead (`uv run scripts/preview/full_preview.py --help` shows its shape), and the agent renders the finished video.
- **Stage 4, voice:** no processed copy is needed for the render. `full_preview.py --final --lufs <my target>` brings my voice to my loudness in two passes and keeps the sound effects under the ceiling. Still make a before/after m4a at gate 1, so I pick the level by ear.
- **Stage 5, layers:** no draft, so no masks, locks or track order. A cut-out of me only matters if text sits behind me; then build the layers with `uv run scripts/preview/preview_layers.py` and put the text under the `me` layer in the plan.
- **Stages 6 to 8:** big text, pictures and sounds become plan entries with their times, positions and font files. `full_preview.py` warns about any text wider than the frame or in the platforms' bottom 20% and right 15% (`--strict` makes those failures); fix every warning.
- **Stage 11, captions:** `uv run scripts/cut/cut.py onsets ... --json onsets.json`, then `uv run scripts/preview/captions_plan.py onsets.json <whole-cut m4a> --into <plan.json>` with my caption rules (words per caption, width, pause breaks, lead, minimum and hold frames, case, font, size, colour, position) adds them to the plan. It lists any caption it couldn't fit. Centred captions need `--max-width 0.7` or less to stay clear of the right 15%, where the platforms put their buttons.
- **Gate 2:** render the full preview (`full_preview.py <plan> <out> --sheet <png>`) into `work/<video>/`, put it on my review page with a contact sheet, and get all my notes at once.
- **Stage 10, the final:** `full_preview.py <plan> work/<video>/final.mp4 --final --lufs <target> --parts-dir work/<video>/parts`, check it (length against the cut plan, loudness, a few stills), then copy the MP4 into my exports folder as a new file.
- **Learning:** my gate 2 notes are the corrections. Each goes into `learnings-log.md` and becomes a rule in `style-guide.md`.
- **Cleanup:** `python3 scripts/cleanup_report.py --work work/<video>` lists the work folder's biggest items and any copies of the export.

## Make the next video faster
After each video, list what was slow and what could be scripted or reused next time. Everything here is a suggestion until I decide it.

| What was slow | Suggestion for next time |
|---|---|
| | |
