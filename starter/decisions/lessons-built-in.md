# Lessons built in

Every mistake that cost a round of fixes in the edits this kit comes from, and what catches it now. Read it once to see why each check exists. When a new mistake costs me a round, add it here with the check that will catch it next time, and put that check into the playbook.

## Cuts
| What went wrong | What catches it now |
|---|---|
| A cut ended inside a word: the silent t at the end of a word was cut off. | `cut.py check` flags any edge in a quiet gap under 0.15 s, and any edge with no room after the last sound. |
| A retake was kept twice, and stutters ("and builds, and builds") stayed in. | `cut.py check --words` flags repeats inside a piece, the same words on both sides of a splice, and pieces that open the same way. `cut.py retranscribe` writes the stutters whisper tidies away. The whole-cut m4a at gate 1 catches the rest by ear. |
| Whisper's long-form pass invented repeats and dropped whole retakes. | Each spoken stretch is transcribed on its own (playbook stage 2, `cut.py retranscribe`). |
| Dead space was left inside a line. | `cut.py check` lists every pause left inside a piece; `--max-pause` splits at the ones longer than my rule. |
| The fix for a stutter I pointed at changed another part of the line, and the stutter stayed. | The exact spot I name gets fixed and comes back as its own listen-back (playbook stage 3). |
| An awkward line was kept for its detail. | Take rule 5: drop a line that sounds awkward in every take. Toss-ups get listen-backs. |
| A word whisper timed a little early fell out of its piece without a warning, so the text and captions skipped it. | `cut.py` matches words to pieces by the stretch of speech they're in, and `check` flags any piece whose "What I say" doesn't match the words it hears. |
| Glances down were only cut after the first build. | `find_lookdowns.py` runs over the whole recording at intake, before any take is chosen. |

## Words on screen
| What went wrong | What catches it now |
|---|---|
| Every word of the hook was stacked at once, too big, running off the edges and lost on a bright wall. | Sizes come from my word-length table, `wallmap.swift` and `place_text.py` keep words readable, and every screen is previewed over the real frame before anything is written. |
| Words came in 4 to 13 frames after I said them, because they were timed from whisper. | Every word on screen is timed from `cut.py onsets`, measured from the loudness; `retime_text.py` moves words onto them. |
| A new phrase had nothing of its own on screen; the last word of the screen before just stayed up. | A question in my style guide, and a check in playbook stage 6. |
| A title came out wider than the frame, and nothing said so. | `full_preview.py` warns about text wider than the frame or in the platforms' bottom and right zones, and won't render text with no font set. |
| Text styles were guessed: sentence chunks, a shadow I never use. | No rule yet? Ask first: options as test frames on my review page before anything is built. |
| Captions sat on something bright behind me and disappeared. | Test frames of the captions over the real sections before writing. |

## Pictures
| What went wrong | What catches it now |
|---|---|
| Generic pictures where I wanted my own kind of picture. | The shortlist with options at gate 1; my picture rules in the style guide. |
| A grid of eight objects where the words named one. | One object per picture (playbook stage 7). |
| A related logo where the words named a different brand. | A brand gets its own real icon (playbook stage 7). |
| Cut-outs with a light fringe, holes, the wrong part removed, or dark text that vanished on the wall. | `cutout.py` picks a method per picture, checks every cut-out, and puts a contact sheet over my real background into gate 1. |

## Sound and voice
| What went wrong | What catches it now |
|---|---|
| Generated sound effects that didn't sound like my edits. | My own sounds first, and a listen-back before anything new. |
| A sound too quiet to hear under my voice, and sounds too low overall. | Every sound has to be heard over my voice; the level is set by ear from an m4a. |
| Sounds clipped the mix. CapCut has no limiter. | `scripts/preview/mix_check.py` before writing, keeping peaks under -1 dBFS; the full preview reports the peak too. |
| Sounds that didn't fit what was on screen, and the same sound back to back. | `animated-visuals/style.md`. |
| Voice processing that didn't sound like me. | Natural processing first, chosen by ear from a before/after (playbook stage 4). |

## Animated overlays
| What went wrong | What catches it now |
|---|---|
| Motion that looked AI-made: bumps, bounces, chaos. | Springs with no overshoot, calm motion (`animated-visuals/style.md`). |
| App screens that didn't look like the real app: how it opens, its fonts, its icons, a made-up mock. | As real as possible: real screenshots checked before rendering, real fonts and icons, never a stand-in. |
| The overlay showed my literal words, not what I actually did. | `animated-visuals/meaning.md`, a one-line brief per item approved at gate 1, and a question when a line could mean two things. |
| A window covered my face for seconds, missed because only key stills were checked. | A contact sheet of the whole preview at one or two frames a second. |
| Badges hid behind what they marked, and a highlight frame ran into the next word. | The collision check in playbook stage 9. |
| Light rings around soft shadows once the overlay was in CapCut. | Every render is re-saved premultiplied before it goes in (`capcut-notes.md`). |
| Preview layers drifted up to 0.19 s against my voice, from frames counted per piece. | `scripts/preview/preview_layers.py` maps every edit frame to the source frame CapCut shows. |
| The opening reused an earlier video's idea. | A new idea for every video's opening and overlays; only generic screens get reused. |

## Layers and the draft
| What went wrong | What catches it now |
|---|---|
| Cut-out masks came out mirrored, so the wall covered my face. | `mask_check.sh` tints a mask over its real frame before handover; `matte.swift` writes them the right way round. |
| Text showed over me, because switching background removal on isn't enough. | CapCut's mask cache gets written and attached (`matte.swift`, then `scripts/capcut/attach_masks.py`). |
| A clean-wall still flickered where it met things that move. | It covers only the wall where light changes, fades out (`plate_fade.py`), and is checked frame by frame (`background_sim.py`). |
| The cut-out ended up under the text after a save. | `scripts/capcut/order_tracks.py` as the last write, every time. |
| A rebuilt draft's file register no longer matched its timeline, so media would show as missing. | `scripts/capcut/fix_meta.py`, in the order `scripts/capcut/rebuild_in_place.md` gives. |
| Pictures and words got knocked out of place while I fixed something else. | Every track except the ones I move myself is locked on every write. |

## How we work
| What went wrong | What catches it now |
|---|---|
| Notes came one at a time: eight rounds and nine CapCut writes on the first video. | Two gates and one CapCut write. |
| Time lost finding what to review in the chat. | Everything to review goes on my review page. |
| A lane re-placed its work every time an overlay zone changed. | Zones and time windows are fixed at gate 1. |
| Agents kept polishing with no stopping point. | A finish line in every brief. |
| Sessions compacted mid-edit and lost track. | `HANDOFF.md` updated every round. |
| One edit left about 30 GB behind. | The cleanup report at the end of every session. |
