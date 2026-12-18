# Throughput: shortening the loop

**North star:** `<how many videos, in how long>`. Set it once the first video is done and timed.

**Order: right first, then fast.** Follow the flow step by step, keep the error rate low and let the two gates catch everything. Measure the time but don't push it. Speed work starts once a video comes out right with few errors.

This file maps which jobs can run at once, what blocks each stage, and how progress is measured. The order of work is in [playbook.md](playbook.md); every error I catch goes in [error-log.md](error-log.md).

## Stage map
"Needs first" is what blocks a stage. "Runs beside" is what agents can do at the same time. "My gate" is where I have to look and say yes.

| Stage (playbook) | Needs first | Runs beside | Agent | My gate | CapCut closed? |
|---|---|---|---|---|---|
| 1. Intake and transcription | the raw file | every other video's intake; voice (4) | transcription (local whisper) | no | no |
| 2. Transcript audit | 1 | voice (4); picture search (7) | lead | no | no |
| 3. Cut plan and the hook check | 2 | voice (4); picture shortlist (7); overlay design (9) | lead | **gate 1:** the cut, hook check, overlay brief, picture shortlist, whether centring or masks are needed | no |
| 4. Voice | 1 | 2, 3, 7, 9 | audio | one listen-back | no |
| 5. Layers and background (only when needed) | footage; the locked cut for masks | 6, 7, 9 | vision | no | no |
| 6. Big text | gate 1 | 5, 9 | screens | in the big review | no |
| 7. Images | the transcript's keywords (search); gate 1 (placing) | 2, 3, 4, 9 | images, then screens | shortlist at gate 1 | no |
| 8. Sound | 6 | 9 | screens | in the big review | no |
| 9. Animated overlays | the transcript (design); the locked cut (timing) | 2 to 8 | one per item | brief at gate 1; clips in the big review | no |
| 10. Write the draft, once | the big review's fixes | other videos' lanes | lead | ask me to quit CapCut | **yes** |
| 11. Captions (join step) | big text and overlays placed | the mix check, the preview video | lead | frames in the big review | no |
| Big review, then my CapCut pass | the join step; then the write | building the next video | me | **gate 2:** all notes at once; then my pass | open for my pass |
| 12. Logging and committing | each round | everything | lead | my go on the pull request (or the change summary, without GitHub) | no |

## Parallel lanes
- **Within one video:** right after transcription, overlay agents design from the transcript and an images agent pulls picture candidates, while the lead gets the cut right. After gate 1, three lanes run at once: screens (big text, pictures and sounds in one agent, since they share screens), overlays (one agent per item) and background (only when needed). Then the join step makes captions, checks the mix and renders the preview for gate 2. Everything goes into CapCut in one write.
- **Across videos:** intake and transcription for every video at the start, as one background queue. Each video then gets its own lead agent and handoff file. While I review video N in CapCut, agents build N+1; their writes wait until CapCut is closed.

## Running the lanes
How the parallel work runs in Claude Code:
- **The lead** is the main session. It owns the cut plan, both gates, the handoff file and every write to the CapCut draft. Lanes never write to the draft; each writes into its own folder (`work/<video>/screens/`, `work/<video>/overlays/<item>/`, `work/<video>/background/`) and reports back.
- **Each lane is a subagent**, started with Claude Code's Agent tool. Start the lanes that can run together in one message, so they really run at the same time: after transcription, overlay design and the picture search beside the cut; after gate 1, screens, one overlay agent per item, and background.
- **Work that shares the screen stays in one lane.** Big text, pictures and their sounds all sit on the same screens, so one agent places them all; split up, they collide.
- **Zones are fixed at gate 1.** Each overlay's screen zone and time window are in the approved brief, and the screens lane plans around them from the start. Any change goes to every lane in one message.
- **Every brief says:**
  1. what to read (the style guide sections, the playbook stage, `animated-visuals/overlay-brief-template.md` for overlays)
  2. the inputs (the locked cut plan, the word times, the zone and window)
  3. what to make and where to save it
  4. the checks to run on its own work (previews over my real footage, a contact sheet of the whole stretch, timing against the words)
  5. the finish line and what to report: the files, the checks and their results, anything that needs my decision
- **No time boxes,** and no new polishing rounds after the finish line.
- **Renders and long encodes run in the background,** so a lane isn't idle waiting on one.
- **The lead checks each lane's work itself** (opens the previews, reruns the checks) before anything goes on my review page.
- **Several videos at once:** queue every transcription first, then give each video its own lead session and `HANDOFF.md`. While I'm in CapCut on one, the others keep building; their writes wait until CapCut is closed.

## Common blockers and how to shorten them
| Blocker | How to shorten |
|---|---|
| My review time, the one part that can't run in parallel | One pack per gate on the review page, and one go. |
| CapCut has to be closed for every write | Batch writes. Build the draft while the last pieces are finished, then patch them in before I open it. |
| Rework from errors | The error log feeds the playbook. Check every rule before the first build, and show test frames or listen-backs before every write. |
| Lanes waiting on each other | Fix overlay zones and time windows in the brief at gate 1, so the screens lane plans around them from the start. |
| Agents polishing forever | A finish line in every brief. No time boxes. |
| Long sessions compacting | One agent per video with its own handoff; the lead keeps only the summary. |

## How we measure
Every session, in [error-log.md](error-log.md):
- session start and end, and how many videos were finished
- per video: rounds to final, errors I caught, time from intake to final, and my review minutes
- the error rate per video and per stage, so the stage with the most slips gets fixed first

Session targets come from what each session measures, not guesses.

## Notes per session
Times per stage, what drove them, and what to do faster next time.
