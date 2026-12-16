# capcut-style-editor

Raw talking-head footage in, an edit in your own style out, as a normal CapCut project you can open and keep editing.

I built this because I edit my videos in CapCut by hand, and the edits follow habits I could describe but never wrote down: which pauses go, how long-winded parts get condensed, where captions sit, when a zoom or an image comes in. This tool learns those habits from a creator's own finished CapCut projects, builds new edits from them, and gets closer each time the creator corrects one.

It holds no style of its own. Everything it learns about a creator lives in that creator's private files, outside this repo.

**Status:** setup. The transcription step and the safety checks work. Planning and building edits come next.

## How an edit gets made

1. **Transcribe on your own machine.** `scripts/transcribe.sh` pulls the audio out with FFmpeg and transcribes it with whisper.cpp, keeping a start and end time for every word. Nothing is uploaded.
2. **Plan the cuts.** From the transcript and the creator's style guide: dead space goes, long-winded parts get condensed the way the creator would, sections get reordered if that is what they would do.
3. **Build a CapCut draft.** [capcut-cli](https://github.com/renezander030/capcut-cli) writes a new project with captions, zooms and image placement. Footage and images are copied into the project, so CapCut never has to reach into protected folders like the Desktop.
4. **The creator fixes it in CapCut** and saves.
5. **Learn from the fix.** `capcut diff --since-write` shows exactly what the creator changed after the tool's last write. Those changes go into the creator's learnings log and style guide, so the next edit starts closer.

## What it never does

- Upload footage or audio. It never uses `capcut caption --cloud`, which sends audio to ByteDance.
- Write into an existing CapCut project. It only creates new drafts.
- Write while CapCut is open. CapCut's autosave would overwrite the change.
- Keep a creator's style in this repo. A pre-commit guard refuses footage, audio, images, CapCut project files, transcripts, home-folder paths and personal email addresses, and can also refuse any strings you list in a private denylist.

## Scripts

| Script | What it is for |
|---|---|
| `scripts/transcribe.sh <media> <out-folder> [lang]` | Local transcript with word timings: `<name>.whisper.json` (feeds `capcut caption --words` directly) and `<name>.txt`. Refuses to overwrite, and refuses iCloud placeholder files instead of silently downloading them. |
| `scripts/store-index-guard.py snapshot\|check` | Protects CapCut's project index. capcut-cli 0.39.1 rounds the long cloud IDs in `root_meta_info.json` whenever it registers a new draft; this puts the exact digits back. |
| `scripts/guard.sh` | The pre-commit guard described above. |

## Setup (macOS)

```bash
brew install node ffmpeg whisper-cpp
npm install -g capcut-cli
npx skills add renezander030/capcut-cli        # the capcut-edit skill for coding agents
capcut doctor
```

Download a Whisper model from [ggerganov/whisper.cpp](https://huggingface.co/ggerganov/whisper.cpp) (I use `ggml-large-v3-turbo-q5_0.bin`, 574 MB) into `~/.local/share/whisper-cpp/models/`, or point `WHISPER_MODEL` at it.

After cloning, turn the guard on:

```bash
git config core.hooksPath .githooks
git config style-guard.denylist /path/outside/this/repo/denylist.txt   # optional
```

Tested with CapCut 9.5.0 on macOS. capcut-cli refuses to write CapCut 10.x projects, so keep CapCut on 9.x for now.

## Style files

`docs/style-guide-template.md` lists what a style guide records: captions, zooms, images, cuts, pacing. A creator keeps the filled-in version, with their presets and learnings log, in a private repo of their own.

## License

MIT
