# Decision log: workflow

How I work with the agent on an edit, from the raw clip to the pull request; the full recipe is in `CLAUDE.md`. The "Starter" rows came with the starter kit, each with the reason it was added.

| Date | Decision | Why |
|---|---|---|
| Starter | Every session about my videos starts in this repo. It holds my style; the public tools hold the method. | The agent needs my rules, my history and my folders before it touches a video. |
| Starter | Every video takes the same route: transcribe locally, plan the cut, check the hook, gate 1, build, gate 2, one CapCut write, my pass, then the diff and the learnings. | The next edit starts from what I corrected last time. |
| Starter | My content folders and my existing CapCut projects are read only. | An agent mistake should never cost me footage or a finished project. |
| Starter | Before anything writes a CapCut project, ask me to quit CapCut and confirm it's closed with `pgrep`. | CapCut's autosave overwrites changes made while it's open. |
| Starter | Keep an as-built copy of every draft, and compare my saved version with it (`capcut diff`, then `capcut segments` and `capcut texts`). | So every change I make can be measured against what was built. |
| Starter | Cut first, then two gates and one CapCut write. Gate 1 is the cut, the hook check, the overlay brief and the picture shortlist; gate 2 is one big review of a full preview video, a contact sheet and stills. | Notes that come one at a time mean many small rounds. More done before I look means fewer, bigger review cycles. |
| Starter | Gate 1 includes an m4a of the whole cut, not just clips of the toss-ups. | Hearing the cut is the main reason to open CapCut early, and an m4a covers it. |
| Starter | When I give notes on a line, its wording or how I say it, make a short m4a listen-back of each option with a sentence of context either side, before changing the draft. I pick by ear. | Choosing between versions of a line works far better by ear than from text. |
| Starter | Everything I need to review goes on my review page, with what to look for. The chat only says what's new on the page. | Losing track of what to review in the chat costs more time than the reviewing itself. |
| Starter | Keep editing the same draft every round, written on top of my latest CapCut save after a backup. | So edits I made in CapCut are kept, and the project in my list stays the same one. |
| Starter | My own moves in CapCut carry into every rebuild, at my exact positions. | Otherwise a rebuild quietly undoes my fixes. |
| Starter | Whenever I go into CapCut, every layer is locked except the ones I move myself (`scripts/capcut/lock_for_review.py`, last step of every write). | So I can adjust what I care about and can't knock anything else out of place. |
| Starter | If my edits don't make a note clear, ask me what I meant. | Guessing wrong costs a whole round. |
| Starter | Every agent's brief has a finish line: what done looks like, the checks, what to report. No time boxes. | Time boxes make agents skip steps; without a finish line they keep polishing. |
| Starter | Right first, then fast. Follow the flow fully, measure time, and don't skip checks to save it. | Speed comes once the error rate is low. |
| Starter | `work/<video>/HANDOFF.md` is updated at the end of every round. | Long sessions compact mid-edit, and the next session needs to know where things stand. |
| Starter | Every session ends with a cleanup report and my yes per group; approved items go to the Trash, never deleted for good. | One edit can leave tens of GB behind. |
| Starter | Never commit video, audio, images, CapCut project files, transcripts of my footage or file paths. The pre-commit guard enforces it and is never skipped. | This repo is about my style, and none of that belongs in git. |
| Starter | With GitHub, show me the exact pull request title and description and wait for my go. Without it, show me what changed and commit after my yes. | Nothing changes in my style, or goes out under my name, without my say. |
| Starter | Only a GitHub noreply address, or a placeholder ending in `.invalid` when this repo stays off GitHub, goes on commits, and every push is checked first. | My personal email never ends up in the history. |
| Starter | GitHub is optional. A home base that stays on this computer commits straight to `main` after my yes. | Most creators don't need GitHub, and setting it up was the hardest part for someone new. |
| Starter | Problems with the kit get logged as they happen, and at the end of each session Claude offers to report them on the kit's GitHub, grouped and stripped of anything personal, posted only after my yes. | The kit gets better for everyone, and I don't have to know GitHub to help. |
