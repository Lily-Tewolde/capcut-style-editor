# Starter kit: your video editing home base

This folder becomes your private home base: the place an agent edits your talking-head videos from. It's the setup I use, with my own style taken out. The agent learns your style from a few of your finished videos and a short interview, edits each new raw clip the way you would, and hands it back as a CapCut project you can keep editing, or as a finished video if you don't use CapCut. Every fix you make gets written down, so the next edit starts closer to yours.

Everything I had to learn the slow way, over many rounds of fixes, is built in here as a check, a tool or a question, so you can skip most of those rounds.

## What's in it

| File | What it holds |
|---|---|
| `CLAUDE.md` | The rules and the route every video takes: transcribe on your own computer, plan the cut, check the first seconds, two review gates, one CapCut write or a finished render, then learn from what you changed. |
| `style-guide.md` | Your style guide. It starts blank, with the questions to answer. Anything personal (fonts, positions, sizes, pictures, sounds) gets asked, with options to pick from. |
| `decisions/playbook.md` | The order of work, stage by stage, with the tools and the checks. |
| `decisions/lessons-built-in.md` | Every mistake that cost me a round of fixes, and the check that catches it now. |
| `decisions/` | Logs for every decision and every error. The rows marked "Starter" are the process decisions I made, each with the reason. |
| `capcut-notes.md` | What makes a draft open cleanly when an agent writes it: masks for a cut-out of you, track order, transparency for overlays, library sounds, rebuilding a draft in place. |
| `scripts/cut/cut.py` | The splicing tool. It checks every cut against the real loudness (no cut inside a word, no stutter or retake left in, no dead air), fixes what's safe to fix, measures when each word really starts, and makes the m4a listen-backs and the hook preview. |
| `scripts/` | A review page on your own computer where you watch, listen and leave notes (you can speak them), picture cut-outs with an automatic check, cut-out masks, CapCut write tools, previews, the full-preview and final render, and an end-of-session cleanup report. Index: `scripts/README.md`. |
| `remotion/` | A small Remotion kit for animated overlays: smooth motion helpers, an example app-screen overlay and an opening that circles you. |
| `animated-visuals/` | Starting rules for overlays, and a shared brief for overlay agents. |
| `tools-to-try.md` | Other video tools that could fit in later, with their licences and what they send where. |
| `scripts/guard.sh` | A pre-commit guard that keeps footage, images, transcripts, file paths and your personal email out of git. |

There's none of my style in here: no fonts, colours, presets, layouts, sounds or positions of mine. The files are written in the first person, so once you copy them, "my style guide" and "ask me" mean you.

## Start

**With the Claude Code plugin** (recommended): install it as the [main README](../README.md#install) says, then ask Claude Code to _use `/video-setup` to set up my video editing_. It copies this folder to where you want it, sets up git and the guard, fills in your folders with you, picks your route and learns your style.

**By hand:**

1. Install what you need (`scripts/doctor.sh` in the public repo checks it all and says what's missing): `brew install node ffmpeg whisper-cpp uv`, `xcode-select --install`, and a [Whisper model](https://huggingface.co/ggerganov/whisper.cpp) in `~/.local/share/whisper-cpp/models/` (I use `ggml-large-v3-turbo-q5_0.bin`). For the CapCut route, CapCut 9.x for desktop plus `npm install -g capcut-cli` and `npx skills add renezander030/capcut-cli`. capcut-cli can't write CapCut 10 projects yet; on CapCut 10, or with no CapCut, the FFmpeg route renders the finished video instead.
2. Copy this folder somewhere of your own and make it a git repo. It stays on your computer unless you choose to put it on GitHub:

   ```bash
   cp -R capcut-style-editor/starter ~/Projects/my-video-style
   cd ~/Projects/my-video-style
   git init
   git config core.hooksPath .githooks
   ```

3. Set the name and email for this repo's history. If it will never go on GitHub, use a placeholder: an address ending in `.invalid` can't belong to anyone, and the guard accepts it.

   ```bash
   git config user.name "<your first name>"
   git config user.email "me@my-video-style.invalid"
   ```

   If you'll back it up on GitHub, use your GitHub noreply address instead (GitHub > Settings > Emails), so your personal email never ends up there: `git config user.email "<id>+<username>@users.noreply.github.com"`. Either way, write your choice into "GitHub" under "My setup" in `CLAUDE.md`.

4. Copy `paths.local.md.example` to `paths.local.md` and fill in your folders. It never gets committed.
5. Open Claude Code in the folder and paste this:

   ```
   This is my video editing home base. Read CLAUDE.md, then run the first session: check my setup and pick my route with me, ask me for 3 or 4 finished videos and their raw clips, learn my style from them, and show me the style guide before editing anything.
   ```

6. From then on, each video starts with: `New video: <raw clip name>. Start from the playbook.`

## How it gets better
After every edit you fix what's off: in CapCut on the CapCut route, or as notes on your review page on the FFmpeg route. The agent writes the differences into the learnings log, turns them into rules in your style guide, and shows you what changed for your yes (as a pull request, if you use GitHub). The error log shows which stage the slips come from, so that stage gets fixed first.

Nothing gets uploaded along the way. Transcription, cut-outs, previews and renders all run on your Mac, and the agent never uses CapCut's cloud captions.
