---
name: edit-video
description: Edit a creator's raw talking-head clip into a short video in their own style, from their home base's playbook. Local transcript, a clean cut checked against the real audio with listen-backs, the hook check, two review gates, then a CapCut draft or a finished FFmpeg render, and the creator's fixes logged so the next edit starts closer. Use when someone says "new video", "edit this clip", or drops a raw video in.
---

# Edit a video

Everything this skill follows lives in the creator's home base (made by the `video-setup` skill). Work from there, never from memory.

## Before anything
1. Go to the home base and read, in order: `CLAUDE.md`, `paths.local.md`, `style-guide.md`, `decisions/playbook.md`, `decisions/lessons-built-in.md`, and `work/<video>/HANDOFF.md` if this video was started before.
2. If `style-guide.md` still says "Not learned yet", run the `video-setup` skill first.
3. Start the review page for this video (`python3 scripts/review/serve.py work/<video>`) and tell the creator the address. Everything they review goes there. If Claude Code's sandbox won't let it open a local port, tell the creator to start it in their own terminal, or to allow it with `sandbox.network.allowLocalBinding: true` in their settings.

## The work
Follow `decisions/playbook.md` stage by stage, with its checks, on the route `CLAUDE.md` names (CapCut or FFmpeg). The parts that matter most:
- **The cut is the foundation.** Transcribe locally, then `scripts/cut/cut.py check` until every piece starts and ends in a real pause with no stutter or retake left in, and send the whole-cut m4a (`cut.py listen`) at gate 1.
- **The hook check** before anything visual (the `hook-check` skill, or `cut.py hook` and the questions in `CLAUDE.md`).
- **No rule yet? Ask first.** Anything the style guide doesn't cover gets two or three options on the review page before it's built.
- **Parallel lanes** after gate 1, as subagents with these agent definitions: `screens-lane`, `overlay-lane` (one per item), `images-lane` (picture search and cut-outs, which can start right after transcription) and `background-lane` (only when needed). How to brief and check them: `decisions/throughput.md` > Running the lanes. Only you, the lead, write to the CapCut draft.
- **Timing comes from `cut.py onsets`**, never from whisper.
- **Two gates and one write.** Gate 1: the cut, the hook check, the overlay brief, the picture shortlist. Gate 2: the full preview, a contact sheet and stills, all notes at once. Then one CapCut write, or the final render on the FFmpeg route.

## After
- CapCut route: when the creator has saved their pass, diff it against the as-built copy and log what they changed. FFmpeg route: their gate 2 notes are the corrections.
- Learnings, rules, decisions and errors go into the home base's logs, as `CLAUDE.md` says, and the pull request text goes to the creator for their go.
- Update `work/<video>/HANDOFF.md` at the end of every round, and run the end-of-session cleanup.
- Whenever the kit itself gets something wrong (a script bug, a wrong or missing doc, CapCut behaving in a way `capcut-notes.md` doesn't cover), log it in `work/kit-issues.md` as it happens. At the end of the session, offer the kit report without being asked: `CLAUDE.md` > When the kit itself gets something wrong. The creator may not know GitHub, so you do the work: group the problems, check for existing issues, strip anything personal, show the exact text, and post only after their yes.
