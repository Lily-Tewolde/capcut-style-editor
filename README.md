<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/readme/logo-light.svg">
    <img alt="capcut-style-editor" src="docs/readme/logo-light.svg" width="340">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/Lily-Tewolde/capcut-style-editor/actions/workflows/tests.yml"><img src="https://github.com/Lily-Tewolde/capcut-style-editor/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <a href="#install"><img src="https://img.shields.io/badge/Claude%20Code-plugin-6D4AFF" alt="Claude Code plugin"></a>
  <img src="https://img.shields.io/badge/platform-macOS-555" alt="macOS">
  <img src="https://img.shields.io/badge/uploads-none-2ea043" alt="Nothing is uploaded">
  <img src="https://img.shields.io/badge/CapCut%209-or%20FFmpeg-555" alt="CapCut 9 or FFmpeg">
</p>

<p align="center"><b>Stop editing every short by hand: an AI video editor that learns your style from 3 of your videos.</b></p>

<p align="center">capcut-style-editor is an open-source Claude Code plugin that edits your talking-head TikToks, Reels and Shorts the way you would: clean cuts, captions, text and pictures, as a CapCut project or a finished video. It runs on your Mac.</p>

<p align="center">
  <a href="#install"><img src="docs/readme/button-install.svg" height="56" alt="Install in Claude Code"></a>&nbsp;&nbsp;
  <a href="starter/"><img src="docs/readme/button-starter.svg" height="56" alt="Start your own style"></a>
</p>

<p align="center">
  <a href="#start-here-no-coding-needed">Start here</a> ·
  <a href="#install">Install</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#skills-and-agents">Skills and agents</a> ·
  <a href="starter/">Starter kit</a> ·
  <a href="starter/decisions/lessons-built-in.md">Lessons built in</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/hero-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/readme/hero-light.svg">
    <img alt="Raw clip, transcribed, cut and checked, hook and review, your edit; your fixes become your style guide" src="docs/readme/hero-light.svg" width="820">
  </picture>
</p>

I edit my videos by hand in CapCut, and my edits follow habits I could describe but had never written down: which pauses go, how a long-winded part gets condensed, where the text sits, when a picture comes in. This learns those habits from a creator's own finished videos and a short interview, edits each new raw clip the way they would, and gets closer every time they correct it.

It holds no style of its own. Everything it learns about you lives in your own private folder, made from the [starter kit](starter/). What's in here is the process and the tools, with every mistake that cost me a round of fixes built in as a check, a tool or a question.

## Start here: no coding needed

You don't need to know Terminal, git or GitHub. Claude does the setup with you, asks before it installs anything, and everything stays on your Mac.

1. Get the [Claude app for Mac](https://claude.com/download) and sign in. Claude Code, which runs this, comes with a paid Claude plan.
2. Open the **Code** tab and pick a folder to work in. Your home folder is fine.
3. Paste this and press Return:

   ```text
   Set up video editing for me. Follow the steps in https://github.com/Lily-Tewolde/capcut-style-editor/blob/main/skills/video-setup/SKILL.md
   ```

Claude checks your Mac and installs what's missing. You do two things yourself: click Install when macOS offers Apple's developer tools, and type your Mac password once, for Homebrew. Then it asks whether you edit in CapCut and learns your style from 3 or 4 of your finished videos and the raw clips they came from, so have those ready.

## Three ways to use it

| | Best for | Start |
|---|---|---|
| **Claude Code plugin** | The full setup: four skills and four lane agents, plus the starter kit and tools. | `/plugin marketplace add Lily-Tewolde/capcut-style-editor` |
| **Skills only** | Claude Code or another agent that reads skills. | `npx skills add Lily-Tewolde/capcut-style-editor` |
| **By hand** | Reading the playbook, or taking only the tools you need. | Clone this repo and copy [`starter/`](starter/) |

## What it does

| Job | How |
|---|---|
| Learn your style from 3 or 4 of your finished videos, then ask you about the rest with test frames to pick from | [`/video-setup`](skills/video-setup) |
| Edit a new raw clip in your style, from transcript to finished edit | [`/edit-video`](skills/edit-video) |
| A clean cut: no cut inside a word, no stutter or retake left in, no dead air, with m4a listen-backs of every toss-up | `starter/scripts/cut/cut.py` |
| Check the first 3 seconds the way a fast scroller with the sound off sees them | [`/hook-check`](skills/hook-check) |
| Cut stickers, logos, pixel art and photos out of their backgrounds in seconds, each one checked | [`/picture-cutouts`](skills/picture-cutouts) |
| Big text and pictures placed so every word reads, landing on the frame you say it | the `screens-lane` agent |
| Animated app screens and openings, built in Remotion with real fonts and smooth motion | the `overlay-lane` agent |
| Centre yourself without zooming, clean a wall where light washes out text, cut yourself out so text sits behind you | the `background-lane` agent |
| Review everything on one page on your Mac: videos, stills, listen-backs, choices, spoken notes | `starter/scripts/review/` |
| Get a CapCut project you keep editing by hand, or a finished video with no CapCut at all | the CapCut route or the FFmpeg route |

## Install

### Claude Code plugin (recommended)

```bash
claude plugin marketplace add Lily-Tewolde/capcut-style-editor
claude plugin install capcut-style-editor@capcut-style-editor
```

Then, in Claude Code: _Use `/video-setup` to set up my video editing._ It makes your private home base from the starter kit, picks your route, and learns your style before it edits anything. After that, each video starts with _New video: `<raw clip>`._

### Skills only

```bash
npx skills add Lily-Tewolde/capcut-style-editor
```

The lane agents come with the plugin, so with skills only, the lanes run as general subagents with the same briefs.

### What you need
Setup checks all of this with `scripts/doctor.sh` and installs what's missing with you, so you don't need to do it by hand.
- A Mac. The face, eye and cut-out tools use Apple Vision, and nothing leaves your computer.
- [Claude Code](https://claude.com/claude-code): the Code tab in the Claude app, or the terminal version.
- `brew install node ffmpeg whisper-cpp uv`, Xcode's command line tools (`xcode-select --install`), and a [Whisper model](https://huggingface.co/ggerganov/whisper.cpp) in `~/.local/share/whisper-cpp/models/` (I use `ggml-large-v3-turbo-q5_0.bin`).
- For the CapCut route: CapCut 9.x for desktop and `npm install -g capcut-cli`. [capcut-cli](https://github.com/renezander030/capcut-cli) can't write CapCut 10 projects yet. On CapCut 10, or with no CapCut, the FFmpeg route renders the finished video instead.
- 3 or 4 finished videos of the kind you want made, and the raw clips they were cut from.
- GitHub is optional. Your home base can stay on your Mac for good.

## How it works

Every video takes the same route, from your home base's [playbook](starter/decisions/playbook.md):

1. **Transcribe on your Mac**, every word timed. Whisper's times aren't precise enough to cut on and it tidies stutters away, so the cut is checked against the real loudness.
2. **Cut first.** The cut plan is checked until every piece starts and ends in a real pause, with no stutter or retake left in. You hear the whole cut as one m4a.
3. **Hook check.** The first 3 seconds as one grid, with five questions about the hook, the proof, the first frame, the pace and readability.
4. **Gate 1:** you approve the cut, the hook, the overlay ideas and the picture shortlist in one pack.
5. **Lanes in parallel:** screens (big text, pictures, sounds), one agent per animated overlay, and the background when needed.
6. **Gate 2:** a full preview with sound, a contact sheet and a short list of choices. You give all your notes at once.
7. **One write:** a CapCut draft with everything locked except what you move yourself, or the finished video on the FFmpeg route.
8. **Learn:** what you changed goes into your learnings log and style guide, so the next edit starts closer.

Anything your style guide doesn't cover yet gets two or three options to pick from, never a guess. [Lessons built in](starter/decisions/lessons-built-in.md) lists every mistake this process has already made and what catches it now.

## Skills and agents

| | What it does |
|---|---|
| [`video-setup`](skills/video-setup) | Makes your private home base from the starter kit, picks the CapCut or FFmpeg route, and learns your style. |
| [`edit-video`](skills/edit-video) | Runs the playbook on a new raw clip, starting the lane agents after gate 1. |
| [`hook-check`](skills/hook-check) | The opening check, on its own. |
| [`picture-cutouts`](skills/picture-cutouts) | Picture cut-outs with an automatic check and a contact sheet, on their own. |
| [`screens-lane`](agents/screens-lane.md) | Big text, pictures and their sounds on every screen, previewed over the real footage. |
| [`overlay-lane`](agents/overlay-lane.md) | One animated overlay in Remotion, from its line in the approved brief. |
| [`images-lane`](agents/images-lane.md) | Picture shortlist from your sources, then cut-outs once you say go. |
| [`background-lane`](agents/background-lane.md) | Centring, a clean wall and the cut-out masks, only when a video needs them. |

## Nothing gets uploaded

Transcription, cut-outs, previews and renders all run on your Mac. It never uses CapCut's cloud captions (`capcut caption --cloud` uploads your audio), never renders in the cloud, and only ever writes new CapCut drafts: your existing projects and your content folders are read only. A pre-commit guard keeps footage, images, transcripts, file paths and your personal email out of git.

<details>
<summary>The tools in this repo, for developers</summary>

### Learning a style
These only read; they never change a project.

| Script | What it measures |
|---|---|
| `learn/style_summary.py <project>` | Length, captions (template, words and seconds per caption, position), titles, images, B-roll, sound effects, zooms, masks. |
| `learn/cut_report.py <project> <transcript.whisper.json>` | How much of the recording was kept, how much of the removed speech was a retake of a kept line and how much was condensed away, and whether any "um" survived. |
| `learn/placement.py <project> <raw-clip> <work-folder>` | Where every title, image and caption sits relative to the creator's head, and which side of the creator's cut-out layer it is on (Apple Vision, `learn/headpos.swift`). |

### Setup, safety and transcription
| Script | What it is for |
|---|---|
| `scripts/doctor.sh [--route ffmpeg\|capcut]` | Checks the Mac for everything the kit needs and says in plain words what's missing and how to get it. It installs nothing. |
| `scripts/transcribe.sh <media> <out-folder> [lang]` | Local transcript with word timings: `<name>.whisper.json` (feeds `capcut caption --words` directly) and `<name>.txt`. Refuses to overwrite, and refuses iCloud placeholder files instead of silently downloading them. |
| `scripts/store-index-guard.py snapshot\|check` | Protects CapCut's project index. capcut-cli 0.39.1 rounds the long cloud IDs in `root_meta_info.json` whenever it registers a new draft; this puts the exact digits back. |
| `scripts/guard.sh` | The pre-commit guard. Turn it on with `git config core.hooksPath .githooks`; `git config style-guard.denylist <file>` adds a private list of strings it refuses. |

### Building an edit
These help build a draft that needs less fixing. They read the raw clip and never touch a CapCut project.

| Script | What it is for |
|---|---|
| `build/find_lookdowns.py <video> <pieces.txt> <out-dir>` | Finds where the creator glances down in a cut, so those moments can go or be swapped for another take of the same line. The head barely tilts on a glance, so it reads how open the eyes are (Apple Vision face landmarks), against that video's own median. Each stretch it flags gets a strip of face crops to check by eye, because a big smile narrows the eyes too. |
| `build/place_text.py <groups.json> <placed.json> [--preview <dir>]` | Places big on-screen words so every one reads: off bright patches of wall, inside the frame, never touching each other, and not hidden behind the creator's cut-out layer. Sizes and suggested spots come from the creator's style files. Each group moves as one piece, keeping its layout, only as far as it has to, checking the frames from the moment the words are on screen; then a single word can nudge a little on its own. It checks letter by letter, so a patch that catches only the tops of a few letters still counts. `placed.json` gives each group a `cost` (0 when every letter reads, 1 or more for each word still on bright wall or behind the creator) and how far it `moved`. `--preview` draws every group over the real frame with the creator cut out on top: look at them before building. |

The Swift helpers they call (`eyes`, `measure`, `wallmap`, `preview`) compile on first use into `~/.cache/capcut-style-editor` and need Xcode's command line tools.

Two CapCut facts the placer relies on, measured on a 9:16 project: text at font size S and scale 1 comes out about (its width at 100pt) x S/100 x 0.0058 of the frame wide, and CapCut wraps a line wider than 0.82 of the frame, measured before scale. So a long phrase needs a smaller font size and a bigger scale to stay on one line; `placed.json` gives the largest font size that keeps each phrase on one line.

The editing tools (the cut tool, the review page, picture cut-outs, masks, previews, the CapCut write tools) live in [`starter/scripts/`](starter/scripts/), so every creator's home base carries its own copy. Their index is [`starter/scripts/README.md`](starter/scripts/README.md).

</details>

## Made something with it?

I'd love to see it. [Share the link to your finished video](https://github.com/Lily-Tewolde/capcut-style-editor/issues/new?template=share-your-video.yml), and say whether it can go in a "Made with" gallery here. Links only, please: video files don't go in this repo.

## Testing

`python3 -m unittest discover -s tests -v` runs the tests on your Mac: the cut tool on a spoken clip made with `say`, preview frames checked one by one, the CapCut tools on an anonymized test project, picture cut-outs, the review page, the guard, the setup check on made-up Macs, every Swift helper compiling, and every script the docs name. They run on every push too. `evals/` holds the plugin evals: `claude plugin eval . --scaffold --ablation none --no-publish` runs the skills end to end on made-up clips (each run is a real Claude Code session on your account).

## License

MIT. Not affiliated with CapCut or ByteDance. Built on [capcut-cli](https://github.com/renezander030/capcut-cli), which reads and writes CapCut's project files.
