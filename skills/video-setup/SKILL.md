---
name: video-setup
description: Set up agent-edited video for a creator, including someone who has never used a terminal. Checks their Mac and installs what's missing (asking first), makes their private home base from the starter kit, picks the CapCut or FFmpeg route, and learns their editing style from 3 or 4 of their finished videos and a short interview. Use when someone wants to start editing their talking-head videos with Claude, set up video editing, install this kit, or teach Claude their editing style.
---

# Set up video editing

Assume the creator isn't an engineer. Do the technical work yourself and explain each step in one plain sentence, without jargon. Hand them only what needs their own hands: their Mac password, a click in a macOS window, or a choice. Never type a password, accept a licence or click an install button for them.

The creator's home base is a private folder made from this kit's `starter/` folder. It holds their style guide, logs, playbook and scripts. Every later session works from it. This skill makes it and runs the first session.

## 1. Check this Mac and install what's missing
- Run the kit's check: `bash "${CLAUDE_PLUGIN_ROOT}/scripts/doctor.sh"`, or `scripts/doctor.sh` in a clone of the kit. It only looks and changes nothing. Tell the creator the result in a few plain lines, not the raw output.
- Pick the route with them now, so you only install what it needs. Ask whether they use CapCut; the check shows its version.
  - **CapCut route:** CapCut 9.x for desktop. Every edit comes back as a CapCut draft they can keep changing by hand.
  - **FFmpeg route:** no CapCut, or CapCut 10 or newer (capcut-cli can't write 10 yet). The finished video gets rendered for them, and their notes are the fixes.
- Then run `doctor.sh --route <capcut or ffmpeg>` and install what it lists, in this order, running the check again after each step. Say what you'll install and roughly how long it takes, and ask once before you start.
  1. **Xcode command line tools** (git, Python and the Apple Vision helpers need them). Run `xcode-select --install`. A macOS window opens: tell them to click Install and to say when it's finished (about 10 minutes).
  2. **Homebrew** needs their Mac password, which only they can type, so they run this one step themselves. Tell them, step by step: open Terminal (press Cmd+Space, type Terminal, press Return), paste `/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"` and press Return, type their Mac password when it asks (nothing shows while they type) and press Return, then come back when it says the installation was successful. Afterwards, start your own brew commands with `eval "$(/opt/homebrew/bin/brew shellenv)"` (`/usr/local/bin/brew` on an Intel Mac), and ask before adding that line to their `~/.zprofile` so new Terminal windows find Homebrew too.
  3. **The tools:** `brew install ffmpeg whisper-cpp uv`, plus `node` on the CapCut route. A few minutes.
  4. **The Whisper model**, the speech model for transcribing on their Mac. It's about 550 MB and downloads once, so say the size and ask first: `mkdir -p ~/.local/share/whisper-cpp/models && curl -L -o ~/.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin`.
  5. **CapCut route only:** `npm install -g capcut-cli`.
- If a step fails, show the one line of the error that matters, say what it means in plain words, and try the fix it points to. Stop when the check passes for their route.

## 2. Get the kit
- The home base uses the kit's public tools (`learn/`, `build/`, `scripts/transcribe.sh`, `scripts/store-index-guard.py`), so keep a clone of the kit for them. Ask before cloning, suggest `~/Projects/capcut-style-editor`, and use `git clone https://github.com/Lily-Tewolde/capcut-style-editor`. If a clone already exists, use it.
- If this skill runs without the plugin and `claude` works in your shell, offer to install the plugin for later sessions: `claude plugin marketplace add Lily-Tewolde/capcut-style-editor`, then `claude plugin install capcut-style-editor@capcut-style-editor`. It loads in the next session. If `claude` isn't there, skip it and say so: the home base's own `CLAUDE.md` runs every later session, so the plugin is a convenience, not a requirement.

## 3. Make the home base
- Look for an existing one first: a folder whose `CLAUDE.md` starts with `# My video editing home base`. Ask the creator if you can't find one. If it exists and its `style-guide.md` no longer says "Not learned yet", setup is done: tell them, and use the `edit-video` skill (or that `CLAUDE.md`) for new videos.
- Otherwise ask where it should go (suggest `~/Projects/my-video-style`) and copy the kit's starter folder there, `.githooks` and `.gitignore` included: `cp -R "${CLAUDE_PLUGIN_ROOT}/starter/." "<chosen folder>"`, or the clone's `starter/` folder when the plugin's folder isn't there or can't be read. Never copy over an existing folder.
- In the new folder: `git init`, then `git config core.hooksPath .githooks` so the guard runs on every commit. Explain it in one line: git keeps a history of every change to their style, so any change can be undone, and it all stays on this Mac. If something blocks git (a restricted session can refuse writes inside `.git`), say so plainly, carry on with the rest, and finish this step in the next normal session.
- **GitHub is optional.** Ask whether they want their style folder backed up on GitHub. Most people don't need it, and the default is no.
  - **No:** set a placeholder name and email in that repo only: `git config user.name "Me"` and `git config user.email "me@my-video-style.invalid"`. Never take a name from anywhere else (the kit's address, the Mac's user name, a file). An address ending in `.invalid` can't belong to anyone, so nothing personal goes into the history, even if they put the folder online one day. The guard accepts it. Write `GitHub: no` into "My setup" in their `CLAUDE.md`.
  - **Yes:** the guard only accepts commits from a GitHub noreply address, so their personal email never reaches GitHub. Explain that, ask for their noreply address (GitHub > Settings > Emails), and set it with `git config user.email` in that repo only, plus `user.name` if `git config user.name` is empty. Write `GitHub: yes` into "My setup".
- Copy `paths.local.md.example` to `paths.local.md` and fill it in with them: where their raw footage, exports, transcripts and pictures live, and the kit clone's folder as the public tools' location. It's git-ignored and never committed.

## 4. Run the first session
Open the home base's `CLAUDE.md` and do its "First session" section exactly, in order: the setup check and route (already done here, so just confirm them), the learning set, the learning scripts or the study of their exported videos, the style guide, the interview with test frames on their review page, presets, the layers they move themselves, and their go on the finished style guide.

## Rules that hold from the first minute
- Nothing of theirs gets uploaded: local transcription only, never `capcut caption --cloud`, no cloud renders.
- Their content folders and existing CapCut projects are read only.
- A file that's only in iCloud (`ls -lO` shows `dataless`) gets their OK before it's read, since reading it starts a download.
- Every personal choice (fonts, positions, sizes, pictures, sounds) is theirs: show options and let them pick. Nothing gets a value they haven't seen or chosen.
- Their docs are written in the first person, as theirs.
