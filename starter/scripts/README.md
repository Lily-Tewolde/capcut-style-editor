# Scripts

The helpers for editing a video with an agent in CapCut. The playbook (`decisions/playbook.md`) says when each one comes in. Paths are always arguments or environment variables, never written into a script; where my files live is in `paths.local.md`, which never gets committed.

These sit beside the public repo's tools (capcut-style-editor: `scripts/transcribe.sh`, `scripts/store-index-guard.py`, `learn/` and `build/`), which the playbook also uses.

Python scripts that need packages say so in their header; run them with `uv run`. Swift helpers build with `swiftc -O <file>.swift -o <name>` and need Xcode's command line tools.

## review/ (one page for everything I need to review)
| Script | What it does |
|---|---|
| `serve.py` | Serves my review page for one video at http://127.0.0.1:8765, on this computer only: by gate, the videos, sounds and stills to look at, what to look for, choices as buttons, "Looks good" / "Needs a change", and a notes box per item that saves as I type, with a Speak button that transcribes my voice locally with whisper.cpp. Serves nothing outside the video's work folder and loads nothing from the web. `python3 scripts/review/serve.py work/<video>` |
| `page.html` | The page itself: plain HTML, CSS and JavaScript, no outside libraries. New items appear within a few seconds without a reload; finished sections fold away. |
| `add.py` | The agent's side: `item` puts a test or question on the page (the same id replaces it), `done` folds a section away, `notes` prints what I chose and wrote, item by item. |

## cut/ (splicing the talking clip)
| Script | What it does |
|---|---|
| `cut.py check <raw clip> <cutplan.md> [--words W] [--max-pause S] [--write new.md]` | Checks every piece of the cut plan against the real loudness: starts and ends inside speech or inside a word, edges with no room, pauses left inside, stutters, the same words on both sides of a splice, retakes kept twice. `--write` makes the safe fixes and reports the rest. |
| `cut.py listen <raw clip> <cutplan.md> <out.m4a> [--around N] [--swap N=A-B] [--audio F]` | An m4a of the whole cut, a few pieces, or one splice with context either side; `--swap` plays another take for a listen-back of each option. |
| `cut.py hook <raw clip> <cutplan.md> <folder> [--words W]` | The first 15 seconds of the cut as a rough video, the first 3 seconds as one grid, a grid of all 15 seconds, each word's edit time, and the stretches with no cut. |
| `cut.py onsets <raw clip> <cutplan.md> --words W [--json out.json]` | Every word's real start in edit time, measured from the loudness, next to whisper's (often late) time. Big text and captions are timed from it. |
| `cut.py retranscribe <raw clip> <cutplan.md> [--pieces 5-7]` | Transcribes each piece on its own, plain and with a stutter-revealing prompt, side by side. Whisper tidies stutters away otherwise. |
| `speech.py <audio.wav> <out.json>` | Speech chunks from the loudness, for finding takes and where each one starts and stops. |

## pictures/ (cutting pictures out, at download time)
| Script | What it does |
|---|---|
| `cutout.py` | Cuts every downloaded picture out the way that suits it (sticker, flat logo or tile, pixel art, photo through Apple Vision, or already see-through), checks each cut-out for holes, halos, leftover shadow, specks, faint watermark layers and parts that would vanish on a mid-grey background, and draws one contact sheet for the gate 1 review, failures first. `uv run scripts/pictures/cutout.py cut <pictures> --out <folder> --wall <frame or video> --sheet <png>`; `--mode <name>=<mode>` overrides one picture; `check <png>...` checks cut-outs made another way. |
| `card_cutout.py <picture> <out.png> --radius PX --inset PX` | Cards (bank cards, app tiles, UI cards) cut out with a clean geometric mask, for straight edges and round corners with no fringe, when `cutout.py` leaves them wobbly. |

## capcut/ (writing into a draft)
Each reads a timeline and writes a new one; none of them writes into a draft folder. Read CapCut's latest save from the draft's `draft_info.json`, then, with CapCut closed and a backup made, write the result into all five timeline files (`capcut-notes.md`). Before writing, each tool checks the result: segments in order with no overlaps, unique ids, every referenced record present.

| Script | What it does |
|---|---|
| `lock_for_review.py <in> <out> [--editable captions,big-*,images*]` | Locks every track except the ones I move myself, as the last step of every write. Tracks are matched by name; a trailing `*` matches a prefix. |
| `repoint_media.py <in> <out> <old file> <new file>` | Points clips from one file to another with the same picture (checked), keeping timing and masks, so a duplicate copy can go. |
| `order_tracks.py <in> <out> --order <bottom,...,top> [--others top\|bottom]` | Puts the tracks in my layer order, bottom to top (`*` matches a prefix). capcut-cli sorts video below text on every save, so a cut-out that sits above text goes back up as the last step. Every track must have a place. |
| `add_overlays.py <in> <out> <overlays.json> [--draft D] [--like TRACK] [--sound-like TRACK] [--sound-from T]` | Puts each see-through overlay on its own video track, just above or below a named track, and each of its sound cues on its own clip. Copies the clip shapes CapCut itself saves. |
| `add_captions.py <in> <out> <words.json> --style-from T --y Y --lead-frames N --case keep/lower --punct keep/strip [...]` | One-word captions from a whisper word list, with my lead, minimum length, hold before a pause, and never under big text (`--avoid`). Every style value is required, so nothing is guessed. |
| `copy_sound.py <in> <out> --clip WHICH --at T[:dB] ...` | Copies a sound clip whole (every record it points at, with new ids) onto new moments, from this draft or another (`--from`). |
| `trim_sound.py <in> <out> --clip WHICH (--end T \| --length S \| --until TRACKS) --fade-out S` | Shortens a sound and fades it out in CapCut's own format. |
| `sound_gain.py <in> <out> --tracks PATTERN --db N [--skip-full]` | Turns every clip on matching tracks up or down by N dB. |
| `retime_text.py <in> <out> <moves.json> [--with TRACKS]` | Moves words to new starts (from `cut.py onsets`), with the sounds and pictures that start on the same frame. Refuses moves that would make text overlap. |
| `opening_layers.py <back.mov> <front.mov> <out> [--in-front "x,y ..."]` | For an opening that circles me: cuts anything that stays in front (a desk edge) out of both layers, and writes straight-alpha preview copies and premultiplied CapCut copies. |
| `timeline_lib.py` | The helpers the tools above share. |

Writing into the draft. These refuse while CapCut is open (`pgrep -il capcut`), back up into a folder I name (`--backup-dir`, or `$CAPCUT_BACKUPS`), and never touch another project. The order for a rebuild after the cuts change is in `capcut/rebuild_in_place.md`.

| Script | What it does |
|---|---|
| `latest_save.py <draft> <out.json>` | Copies my latest save of the timeline (whichever copy CapCut wrote last; CapCut 9 can leave `draft_content.json` days older) into a work file. Only reads the draft. |
| `write_timeline.py <timeline.json> <draft> [--backup-dir D] [--as-built D]` | The last step of every write: checks the timeline, backs up every copy, and writes the same timeline to `template-2.tmp`, `draft_info.json`, `draft_content.json` and both files under `Timelines/<id>/`, each keeping its own id. `--as-built` keeps a copy for the review diff. |
| `attach_masks.py <in> <out> <draft> <mask folder> --track <cut-out> --template <draft>` | My cut-out ready when the draft opens: copies a CapCut-format mask folder into `<draft>/matting/<hash>/2` and points every clip on the cut-out track at it (flag 3), with the matting record shape from a draft that opens. Reports source ranges the masks don't cover. |
| `adopt_scratch.py <scratch> <draft> <out.json>` | For a rebuild in place: copies the scratch compile's new media into the draft, points every path at the draft and keeps the draft's id. |
| `fix_meta.py <scratch> <draft> [--backup-dir D]` | For a rebuild in place: the scratch compile's file register (`draft_meta_info.json`), pointed at the draft, keeping the draft's identity. CapCut 9.3+ finds local media through it. |
| `rebuild_in_place.md` | The order for rebuilding a draft's timeline when the cuts change: compile to scratch, migrate, adopt, write, register, restyle, masks, order, locks, the last write, then the checks. |

## vision/ (Apple Vision and Core Text, on this computer)
| Script | What it does |
|---|---|
| `mask_check.sh <video> <mask folder> <seconds> <out.png>` | Tints one cut-out mask red over its real frame, so a mirrored or shifted mask shows at a glance. |
| `matte.swift` | Writes CapCut's cut-out mask cache for chosen source ranges (person segmentation), so I'm cut out when the draft opens. |
| `personmask.swift` | The person mask over a set of frames. |
| `gaze.swift` | Eye openness and pupil height per frame, for finding glances down. |
| `cutout.swift` | Cuts an object out of a picture (`pictures/cutout.py` uses it for photos). |
| `glyphs.swift <font file> <text>...` | Width and letter boxes of words at 100pt in any font, for sizing and the no-touch check on big text. |
| `preview4.swift <jobs.json>` | Draws text and pictures over a real frame, with me cut out on top, the way the draft will show them: test frames before writing. |
| `wallplate.swift` | A clean still of the wall behind me, built from many frames, for when passing light washes out text. |

## centring/ (only when I'm off centre and the footage is shifted, not zoomed)
| Script | What it does |
|---|---|
| `edge_strip.py <footage> <out> --shift <px>` | Builds the edge track that fills the gap on the left: my footage unstretched except the far-left edge, with the footage's own frame times. |
| `plate_fade.py <plate> <out> [--corner X0,X1,Y0,Y1]` | Fades a clean-wall still out along its bottom edge (and out of a corner where the wall never changes), so it never ends in a hard line next to something that moves. |

## preview/ (watching the edit before it goes in, and the final render without CapCut)
Python scripts here need NumPy and Pillow: run them with `uv run`.

| Script | What it does |
|---|---|
| `preview_layers.py <footage> <cutplan.md> <masks or -> <out> [--voice F]` | The locked cut as layers for the whole edit: `base.mp4` (my footage with my voice), `me.mov` (my cut-out alone, ProRes 4444 with alpha), `voice.wav` and `frames.json`. Every edit frame shows the source frame CapCut shows (from each piece's exact start, so nothing drifts over many joins). Centring options: `--shift`, `--strip`, `--plate`. |
| `composite.sh <layers> <start> <seconds> <under.mov or -> <over.mov or -> <out.mp4>` | One overlay over a stretch of the edit, stacked the way the draft will (base < under < me < over), with my voice. For watching only. |
| `full_preview.py <plan.json> <out.mp4> [--sheet S]` | The whole edit as one video with its full mix, for gate 2: overlays, stills, pictures, text and captions from one JSON plan (its docstring has the shape), sounds at their planned levels with no limiter, and a report of any peak over the ceiling. |
| `full_preview.py <plan.json> <out.mp4> --final [--lufs -14]` | The FFmpeg route's finished video from the same plan: built straight from my raw clip and the cut plan, captions burned in, my voice at my loudness target, sounds lowered where they'd clip, H.264 high profile. Never writes over a file. |
| `mix_check.py <plan.json> [--write new.json]` | Each sound over my voice at its planned level: the highest level that keeps peaks under -1 dBFS (CapCut has no limiter), then the whole mix. `--write` saves the lowered levels. |
| `captions_plan.py <onsets.json> <edit voice> (--into plan.json \| --out F) ...` | My captions for the full preview and the final render, from `cut.py onsets --json`: words per caption, the widest a caption may be (measured with my font), breaks at pauses, lead, hold before a pause and minimum length in frames, case and punctuation, and my caption style. Every value is mine to give. |
| `background_sim.py ... --shift X,Y` | Rebuilds a centred draft's background frame by frame (footage, edge strip, wall still, cut-out), to find flicker and seams and try a fix before writing it. |

## Housekeeping
| Script | What it does |
|---|---|
| `cleanup_report.py <draft> [other folders]`, or `--work <folder> [--exports <folder>]` with no draft | At the end of a session, lists what could go: draft files nothing on the timeline uses, byte-identical copies of the draft's files (or of my finished exports, on the FFmpeg route), and each folder's biggest items. It never deletes anything. |
| `guard.sh` | The pre-commit guard: no footage, audio, images, CapCut project files, transcripts, home-folder paths, personal emails, or a commit email other than a GitHub noreply address or a `.invalid` placeholder. Optionally also anything in a denylist. Turn it on with `git config core.hooksPath .githooks`. |
