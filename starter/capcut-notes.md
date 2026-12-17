# CapCut notes: what makes a draft open cleanly

How CapCut's project files behave when an agent writes them, learned the hard way with capcut-cli 0.39.1 and CapCut 9.5.0 on macOS. None of this is about style; it's what keeps a draft from breaking. Add to it whenever CapCut surprises us, and test any new kind of media on a throwaway test project first.

## Before any write
- CapCut has to be closed (`pgrep -il capcut` returns nothing). Its autosave overwrites anything written while it's open.
- Back up the draft's timeline files first. Write on top of my latest save, never an older copy.
- capcut-cli refuses to write CapCut 10.x drafts. Keep CapCut on 9.x and stop if anything warns about a version change.

## Building a new draft
- Build the whole draft from one spec with `capcut compile <spec.json>`: footage pieces (`sourceStart`, start, duration), titles, pictures and captions, each kind on its own named track. compile copies the footage into `<draft>/assets/video/` itself.
- compile (and `capcut init --template auto`) can seed from a CapCut web project, which the CLI's own version guard then refuses. If a web project sits in the drafts folder, run compile with `--force-write` for the new draft only, then `capcut migrate "<new draft>" --like "<newest desktop project>" --force-write`. `--force-write` is only ever for a draft this route created minutes earlier.
- Registering a new draft rounds the long cloud IDs in CapCut's project index (`root_meta_info.json`). Wrap every compile, init or register with `<public repo>/scripts/store-index-guard.py snapshot "<drafts folder>" "$TMPDIR/index-snapshot.json"` before and `check ... --repair` after.
- `capcut lint <draft>` after every write. Its missing-file errors for CapCut library sounds and for CapCut's draft-path shorthand are expected.
- When I open a fresh draft, CapCut may show "Applying features" for a while. Judge the layers only after it finishes.

## Editing the same draft when cuts change
- Rebuild the timeline in place: compile with `--out` into `$TMPDIR`, migrate, copy any new media into the draft's assets, rewrite the media paths to the draft, keep the draft's own `id`, and write the same timeline to every copy: `template-2.tmp`, `draft_info.json`, `draft_content.json` and both files under `Timelines/<id>/`.
- Also take the scratch compile's `draft_meta_info.json` (its file register), pointed at the draft's folder with the draft's own id kept. CapCut 9.3+ finds local media through it, and lint flags a mismatch as media-unlinked.
- Then masks, locks, restyle and track order again, and `capcut sync-timelines --nested` to confirm every copy matches.
- If I trimmed or moved footage clips myself, rebuild anything that mirrors the footage (the cut-out, an edge strip) to match, shift text and images by the time I added or removed, and make masks for any new frames.

## Reading and writing the timeline
- CapCut's latest save is in `draft_info.json` (it's also what `capcut lint` reads). `draft_content.json` can be an older write. Read from `draft_info.json`, write into all five copies.
- What CapCut keeps beside each clip: a video clip keeps six companion records (speed, placeholder, canvas, sound channel mapping, colour, vocal separation), an audio clip four (no canvas or colour), and a text clip none once CapCut has saved it. New clips copy those shapes from clips CapCut saved.
- Clip order values: capcut-cli uses `render_index` 14000 for video, 11000 for audio and 15000 for text; `track_render_index` is the track's place in the list. New secondary video tracks take their `flag` from an existing one (overlays used 2), falling back to 0.
- Overlay videos use CapCut's draft-path shorthand and sound files absolute paths, the route proven to open. Lint reports the shorthand ones as missing (expected) and a sound outside the draft as "media outside the draft" (copy it in).
- One-word captions trip lint's reading-speed warning (20 characters a second); `--max-cps 0` turns that check off.
- Nested timeline files under `Timelines/<id>/` can carry their own id; keep each file's own id when writing (`scripts/capcut/write_timeline.py` does). `capcut sync-timelines <draft> --nested` without `--apply` only prints a plan, so "nothing to write" confirms every copy matches.

## Track order and locks
- capcut-cli sorts video tracks below text on every save, and `capcut prune` re-sorts too. If a video track has to sit above text (a cut-out of me under the captions), move it back as the last write, in all the timeline files.
- A track's `attribute` 4 locks it in CapCut, 0 leaves it movable. `scripts/capcut/lock_for_review.py` sets them from track names.

## A cut-out of me (so text can sit behind my head)
- The cut-out is a second copy of the footage pieces on a higher track, muted, playing the same footage file as the footage track (one copy of the footage per draft).
- Switching background removal on isn't enough. CapCut only cuts me out when the cut-out clips have its mask cache. Either toggle Remove background in CapCut myself, or write the masks: `capcut matting` on each piece, then per-frame masks from `scripts/vision/matte.swift`.
- `scripts/capcut/attach_masks.py` copies the mask folder in and points the cut-out clips at it, taking the record's shape from a draft that already opens with a cut-out. On a first edit there isn't one yet: switch on Remove background once on any clip in a throwaway CapCut project and save it, then use that project as the template.
- Mask format: keyed by media time (`round(frame x 1000000 / 30)` µs), upright 256 x 448 grey. `matting_result.json` takes a list of time ranges, so only the source ranges the edit uses need masks (about 2,000 frames for a one-minute edit). Every cut-out clip's material points at the same mask folder, with flag 3. CapCut fills in any frames it's missing and keeps the rest.
- Check one generated mask over its real frame before handing over (`scripts/vision/mask_check.sh`). A phone clip's rotation applied in Core Image's y-up space turns the picture 180 degrees, and reversing rows instead of bytes mirrors it, so the wrong side of the frame gets cut out.

## Pictures and overlays
- A PNG's transparency shows as is in CapCut, so cut-out pictures need no mask cache. Cut them out before they go in (`scripts/pictures/cutout.py`).
- Animated overlays go in as ProRes 4444 with alpha, each on its own track. CapCut reads ProRes 4444 as premultiplied alpha; straight-alpha renders turn soft shadows into light rings. Re-save each render for CapCut and keep the original for previews:
  `ffmpeg -i <render>.mov -vf "format=gbrap16le,premultiply=inplace=1" -c:v prores_ks -profile:v 4 -alpha_bits 16 -pix_fmt yuva444p10le -color_range tv -color_trc iec61966-2-1 -color_primaries bt709 <for-capcut>.mov`
- capcut-cli's `add-video` and `add-audio` write leaner records than the ones CapCut saves. For overlays and their sounds, copying records CapCut already loads in the same draft is the safer route.

## Text
- Text at font size S and scale 1 comes out about (its width at 100pt) x S/100 x 0.0058 of the frame wide (measured on a 9:16 project; `scripts/vision/glyphs.swift` measures a word at 100pt in any font).
- CapCut wraps a line wider than 0.82 of the frame, measured before scale. A long phrase needs a smaller font size and a bigger scale to stay on one line.
- Restyle tracks with style-only copies of my presets: no `transform`, an absolute font path, and no `font_size` when each word keeps its own size.
- CapCut caption templates can't be added from the terminal yet. Tell me so I add them in CapCut.

## Sound
- CapCut library sounds live in CapCut's online library, not on this computer. CapCut fetches them by library ID, so lint lists them as missing. That's expected.
- To reuse a sound from one of my presets, copy the clip whole: the audio material and its speeds, placeholder_infos, beats, sound_channel_mappings and vocal_separations records, all with new ids.
- CapCut has no limiter on the whole mix. Measure the mix before writing and keep peaks under -1 dBFS.
- Check CapCut hasn't switched on its own voice enhance on the footage (vocal separation, loudness or audio effects).

## Video frames, outside CapCut
- Any frame pulled after an ffmpeg `-ss` needs `-fps_mode passthrough`, or the first frame repeats and everything after it shifts by one.
- HDR phone footage (HLG or PQ) needs an SDR copy before previews and renders: the scripts warn when they see it.
