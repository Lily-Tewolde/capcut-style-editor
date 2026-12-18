# My video editing home base

This private repo holds my editing style and the way an agent edits my videos with me: the style guide, my caption presets and templates, the learnings log, the decision logs and the playbook. The building tools are in the public repo [capcut-style-editor](https://github.com/Lily-Tewolde/capcut-style-editor) ("the public repo" below). Start every session about my videos here.

@paths.local.md

`paths.local.md` lists my folders on this computer. It is never committed, because file paths never go in git. If it's missing, ask me for the folders and recreate it from `paths.local.md.example`.

## First session: learn my style before editing anything
If `style-guide.md` still says "Not learned yet", do this before any edit:
1. Check the setup with `<public repo>/scripts/doctor.sh` and tell me the result in plain words. If anything is missing, install it the way the kit's `video-setup` skill does: ask me first, and leave me only the steps that need my Mac password or a click. Then pick my route with me (if setup didn't already), run `doctor.sh --route <route>` until it passes, and write the route into "My setup" below:
   - **CapCut route:** CapCut 9.x desktop and capcut-cli (`capcut version`, `capcut doctor`). Every edit comes back as a CapCut draft I can keep editing by hand, and my fixes teach the agent my style. capcut-cli can't write CapCut 10 or newer, so on 10+ ask whether I'd rather install 9.x or take the FFmpeg route.
   - **FFmpeg route:** no CapCut, or CapCut 10+. The agent renders the finished video itself (`uv run scripts/preview/full_preview.py --final`), I review it on my review page, and my notes are the fixes. I can't drag things around by hand, so every change goes through a note. See "The FFmpeg route" below.
2. Ask me for 3 or 4 finished videos that are the kind I want made, and the raw clip each one was cut from: CapCut projects on the CapCut route, exported videos otherwise. Write them into the learning set table in `style-guide.md`.
3. Transcribe each raw clip (route step 2). On the CapCut route, run the public repo's read-only learning scripts on each project: `learn/style_summary.py <project>`, `learn/cut_report.py <project> <transcript.whisper.json>` and `learn/placement.py <project> <raw clip> <work folder>` (work folder in `$TMPDIR`, never in a repo). On the FFmpeg route, study each exported video: grids of stills at one frame a second, its transcript against the raw clip's (what was cut), and stills of each caption and title for fonts, sizes and positions. Measure what you can and mark the rest for the interview.
4. Fill in `style-guide.md` from what they show. Every rule says how sure it is.
5. Interview me on every question in `style-guide.md` the projects didn't answer, one section at a time, and on anything where I'd like to do something new. Quote my answers as "confirmed (my words)". For visual choices (fonts, sizes, positions, picture styles), start my review page (`scripts/review/serve.py`) and show two or three options as test frames over my real footage (`scripts/vision/preview4.swift`), so I pick by eye.
6. Save my caption and title styles into `caption-presets/` with `capcut make-preset` (read only on my project), and any sound combinations I reuse into `templates/`.
7. Fill in every placeholder in "My setup" below and in `paths.local.md` with me: the public repo's folder, the Whisper model, my drop-off second (from my analytics, for the hook check), and the font for each text style. Ask me for the font's name, the way my editing app shows it, and find its file yourself (`~/Library/Fonts`, `/Library/Fonts`, `/System/Library/Fonts`); only ask me to install it if it isn't on this Mac. The FFmpeg route renders text with those font files, so it can't run without them. On the CapCut route, also ask which layers I want to move myself, for `lock_for_review.py --editable`.
8. Show me the filled-in style guide and wait for my go before the first real edit.

## My setup
- Route: `<CapCut or FFmpeg>`.
- GitHub: `<yes or no>`. With no, this repo stays on this computer: commits use a placeholder email ending in `.invalid`, and changes are committed after my yes, with no pull requests (see "Commits" below).
- CapCut `<version, or none>` on macOS `<version>`, downloaded from `<where>`. capcut-cli refuses to write CapCut 10.x drafts, so on the CapCut route CapCut stays on 9.x until it supports 10. If `capcut version`, `capcut doctor` or a write warns about an app version change, stop and tell me before doing anything else.
- capcut-cli (`capcut`), whisper.cpp with `<model>`, FFmpeg, uv (for the Python scripts that need packages), Xcode command line tools (for the Apple Vision helpers in `scripts/vision/`). Remotion for animated overlays, if I use them.
- Layers I move myself in CapCut (everything else gets locked): `<track names, e.g. captions,big-*,images*>`.
- Font files for my text styles (the FFmpeg route renders with these): `<caption font file>`, `<title font file>`.

## Folder rules
- My content folders are read only. Never move, rename or delete anything in them. You write new files to my transcripts folder and, on the FFmpeg route, the finished render to my exports folder (always a new file), and nowhere else in my content.
- A file in iCloud Drive (or Dropbox, OneDrive) can be a placeholder that isn't on this computer. `ls -lO` shows `dataless`. Reading it starts a download, often over 1 GB, so ask me first.
- The CapCut drafts folder is the only place drafts get written. My existing projects are read only: read them, never change or save over one.
- Never use `capcut caption --cloud`. It uploads my audio to ByteDance. Nothing of mine gets uploaded anywhere: no cloud transcription, no cloud renders, no share links.
- Before anything that writes a CapCut project or the drafts folder, ask me to quit CapCut, then confirm with `pgrep -il capcut`. CapCut's autosave overwrites changes made while it's open.
- Copy footage and images into the draft before adding them. Never link to them on the Desktop or in Documents; CapCut often can't read those.
- Each video's working files live in `work/<video>/` in this repo, which is git-ignored, with a `HANDOFF.md` that says where the edit stands.

## The route every video takes
The order of work, with the tools and the checks at each stage, is in `decisions/playbook.md`. Start every new video from it. In short:
1. I drop a raw clip into my raw footage folder.
2. Transcribe it on this computer, every word timed: `<public repo>/scripts/transcribe.sh "<raw clip>" "<transcripts>"` writes `<name>.whisper.json` and `<name>.txt`. Then audit it (playbook stage 2): whisper's word times aren't precise enough to cut on, and it tidies stutters away.
3. Plan the cuts from the transcript and `style-guide.md`. Draft the plan in `work/<video>/` (`cut.py check --write` makes new versions as it fixes), one row per piece, in the format `scripts/cut/cut.py` reads. Once it's approved at gate 1, save it in my transcripts folder as `<name>.cutplan.md`; a later version is a new file (`<name>.cutplan-v2.md`), never written over. Run `cut.py check` on it until every piece starts and ends in a real pause, with no stutter or retake left in, and make the whole-cut m4a with `cut.py listen`.
4. Check the opening before anything visual gets made (the hook check below).
5. **Gate 1:** one pack for me: an m4a of the whole cut, listen-backs for real toss-ups only, the hook check, the overlay brief and the picture shortlist with its contact sheet. Wait for my go.
6. Build in parallel lanes (big text and pictures and sounds; overlays; background), then captions, the mix check and a full preview video. **Gate 2:** the preview, a contact sheet of every screen and a short list of choices, all at once. I give all my notes together and they're fixed in one pass.
7. One CapCut write with everything in it. The CapCut details that make a draft open cleanly are in `capcut-notes.md`. As the last step of every write, lock every track except the ones I move myself (`scripts/capcut/lock_for_review.py`). Keep an as-built copy of `draft_content.json` for step 9. Tell me the draft is ready.
8. I open it in CapCut, fix what's off, and save.
9. Compare my save with the as-built copy: `capcut diff "<as-built copy>" "<draft>" -H`, then drill in with `capcut segments` and `capcut texts`. Write what I changed into `learnings-log.md`, turn it into rules in `style-guide.md` (and the presets or templates), log the decisions, and commit it the way "Commits" below says for my GitHub setting.

### The hook check
Most short videos lose their viewers in the first 2 or 3 seconds, so the opening gets checked before anything is built. My own drop-off point (from my analytics) is `<second>`.
1. `python3 scripts/cut/cut.py hook "<raw clip>" "<cutplan.md>" "work/<video>/hook" --words "<name>.whisper.json"` renders a rough preview of the first 15 seconds of the cut (no captions or titles), lays the first 3 seconds out as one 4 x 3 grid, the way a fast scroller with the sound off sees them, makes a second grid of all 15 seconds at one frame a second, and lists each word's time in the edit.
2. Line the grids up against the word times. It also prints the cuts in the first 8 seconds and any stretch over 1.5 s without one.
3. Answer these under `## Hook check` in the cut plan:
   - **Hook line:** does the first good take of the hook start at 0:00 and finish by 0:03?
   - **Result:** what's the proof the video is about (a number, a finished screen, a before and after), and when is it first said or shown? If that's after my drop-off point, say what should show it earlier without me saying it. That's the brief for the opening visuals.
   - **Sound off:** would someone who only sees the first frame know what the video is about? If not, say what goes on it.
   - **Pace:** in the first 8 seconds, does something change about once a second? Count the cuts plus the words and images I plan to add. List any gap longer than 1.5 seconds.
   - **Readable:** is the background where text will sit so light that white text would disappear? Nothing goes in the bottom 20% or the right 15% of the frame, where TikTok and Instagram put the caption, username and buttons (a rule of thumb, not official figures).
4. The 3-second grid and the answers go in the gate 1 pack.

## The FFmpeg route
For when I don't use CapCut. Everything up to gate 2 is the same: the transcript, the cut, the hook check, gate 1, the lanes and the full preview. What changes:
- **No draft.** The full preview's plan becomes the edit. `uv run scripts/preview/full_preview.py <plan.json> <out.mp4> --final` renders it at full quality straight from the raw clip and the cut plan, with captions burned in, my voice at my loudness target and the sounds mixed under it. CapCut's own rules (closing it, locks, track order, masks) don't apply.
- **Text, pictures and captions are rendered to transparent PNGs** (`scripts/vision/preview4.swift` or the full preview's own layer renderer) in my fonts, which have to be installed on this computer.
- **Captions come from the measured word onsets:** `uv run scripts/preview/captions_plan.py <onsets.json> <the edit's voice> --into <plan.json> ...` groups the words from `cut.py onsets --json` into captions my way (words per caption, width, breaks at pauses, timing, style) and adds them to the plan. The edit's voice is the whole-cut m4a from `cut.py listen` (or `voice.wav` from `preview_layers.py`).
- **The render's working files stay in `work/<video>/`** (`--parts-dir`), and only the finished MP4 is copied into my exports folder.
- **Gate 2 is the final review.** I watch the render on my review page and leave notes per moment. Every note gets fixed in the plan, re-rendered, and logged. The playbook's "FFmpeg route" section has the stage-by-stage version.
- **Learning loop:** with no CapCut save to compare, my notes are the corrections. Each one goes into `learnings-log.md` ("what was built -> what I asked for") and becomes a rule in `style-guide.md`, so the next video starts closer.
- The finished video goes into my exports folder (a new file, never over an existing one).

## Learning my style
- `style-guide.md` holds the rules. Each says how sure it is: *seen once*, *seen often*, or *confirmed* (I said so, or corrected an edit to match it).
- No rule yet? Ask first. Before building anything `style-guide.md` has no rule for (a new kind of screen, a font, a position, a kind of picture, a sound), show me two or three options as test frames or listen-backs on my review page and let me pick. Then write my pick into the style guide, so I'm only asked once.
- To learn from another finished project, use the public repo's read-only `learn/` scripts (work folder in `$TMPDIR`) and record what they show in `style-guide.md`.
- After every edit, my corrections update the style guide, so the next edit starts closer to mine.

## Reviewing with me
- Everything I need to review goes on my review page, not in the chat: start `python3 scripts/review/serve.py work/<video>` at intake, open http://127.0.0.1:8765, and put each test, sheet and question on it with `scripts/review/add.py`, saying what to look for. Read my notes back with `add.py notes`. In the chat, say only what's new on the page.
- When I give notes on a line, its wording or how I say it, make a short m4a listen-back of each option, with a sentence of context either side, before changing anything. I pick by ear.
- If my edits in CapCut don't make a note clear, ask me what I meant.
- Keep editing the same draft every round. Each round writes on top of my latest CapCut save, after a backup, and leaves a new as-built copy.

## Logging
- Log every decision as we make it, in the right file under `decisions/` (date, decision, why in my words, or "Not recorded"). Animated-visual decisions go in `animated-visuals/decision-log.md`. Turn the lasting ones into rules in `style-guide.md` or `animated-visuals/style.md`.
- Log every error I catch in `decisions/error-log.md`, with the stage it came from, and fill in the session summary at the end.
- Keep `decisions/playbook.md` in step with how we actually work.
- Update `work/<video>/HANDOFF.md` at the end of every round. A new session reads it, my notes, `style-guide.md` and this file before carrying on.

## When the kit itself gets something wrong
This home base comes from a public kit, [capcut-style-editor](https://github.com/Lily-Tewolde/capcut-style-editor), and every problem I hit with it can make the next version better for everyone. I don't need to know GitHub for this: you handle it, and I only say yes or no.
- **Log it as it happens.** Whenever a kit script fails or gives a wrong result, a doc is wrong, unclear or missing, a check misses something, or CapCut does something `capcut-notes.md` doesn't cover, add a line to `work/kit-issues.md` (git-ignored): what happened, the script or doc, the error, and what got us past it.
- **At the end of every session, offer to report them, without waiting for me to ask,** if that file has anything not yet reported:
  1. Group them by kind: script bugs, wrong or missing docs, CapCut behaviour, ideas. A kind with several problems gets one issue listing them; a lone problem gets its own.
  2. Search the kit's open issues first (`gh issue list --repo Lily-Tewolde/capcut-style-editor --state open --search "<key words>"`). When one already covers a problem, add to it as a comment instead of opening a new one.
  3. Strip everything personal: no file paths, usernames, emails, footage or transcript text, video names, and nothing from my style guide, presets or `public-denylist.txt`. Use placeholders like `<raw clip>` and the kit's own file names.
  4. Show me the exact title and text of each issue or comment and wait for my yes. It's public, and it goes up under my GitHub account.
  5. Post it with `gh issue create --repo Lily-Tewolde/capcut-style-editor --title "..." --body-file <file>` (or `gh issue comment`). If `gh` isn't installed or signed in, give me the text and the link to the new-issue page instead, and tell me what to paste where. Posting needs a free GitHub account; if I don't have one, I can make one or skip it, and the lines stay in `work/kit-issues.md`.
  6. Mark each reported line in `work/kit-issues.md` with its issue link, so nothing is reported twice.

## End-of-session cleanup
One edit can leave tens of GB behind (footage copies, test renders, backups), so every session ends with a cleanup report and my yes before anything moves.
- `python3 scripts/cleanup_report.py <draft> <work/video folder> <session temp folder>` only reports: draft files nothing on the timeline uses, byte-identical copies of the draft's files, and the biggest items.
- Show me one list in groups, with sizes. Never on it: my content folders, my other CapCut projects, this repo, anything the draft plays, CapCut's own cache.
- Move only what I approve to the Trash, never delete for good: `/usr/bin/trash -v <full path>`, so Put Back works. I empty the Trash myself. Then check that every clip in the draft still has its file.
- Tell me how much space emptying the Trash will free, and check `tmutil listlocalsnapshots /`: a Time Machine snapshot keeps moved files on disk until macOS removes it.
- Then the kit report (above), if anything went wrong with the kit this session.

## Writing
- My docs are first person ("I cut", "I keep"). Never refer to me in the third person.
- Learnings describe patterns ("I cut false starts even mid-sentence") and quote at most a few words of what I said. Never paste transcript passages into this repo.

## Commits, branches and pull requests
This repo's history means any change to my style can be undone. How changes get in depends on "GitHub" in "My setup".

**GitHub: no.** Everything stays on this computer.
- After each video edit (route step 9) and each change to these rules, show me a short summary of what changed in my style files, in plain words, and commit it on `main` once I say yes. No branches or pull requests.

**GitHub: yes.**
- Changes reach `main` through pull requests: one per video edit (`edit/<video>`, opened after route step 9) and one per change to these rules (`rules/<what>`). Only tiny housekeeping goes straight to `main`.
- Title: the outcome and where it sits in the work, not the mechanism. Description: first person, what changed and why first, then how.
- Show me the exact title and description and wait for my go before opening a pull request. I merge it, or tell you to.
- Before every push, run `git log --format='%h %ae %ce %s' @{upstream}..HEAD` (or `origin/main..HEAD` for a new branch) and check every email is my noreply address. If one is wrong, stop and tell me.

**Either way.**
- Never commit video, audio, images, CapCut project folders or files, transcripts of my footage, or file paths. `scripts/guard.sh` enforces this as the pre-commit hook (`git config core.hooksPath .githooks`); never use `--no-verify`.
- The guard also refuses a commit whose author or committer email isn't a GitHub noreply address or a placeholder ending in `.invalid`, so my personal email never ends up in the history.

## If I contribute to public tools
Every distinctive value from my style (font names, colours, preset names, sizes and positions I always use) also goes into `public-denylist.txt`. Point a public clone's guard at it (`git config style-guard.denylist <path to this file>`) and none of it can be committed there.
