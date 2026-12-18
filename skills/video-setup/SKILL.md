---
name: video-setup
description: Set up agent-edited video for a creator. Makes their private home base from the starter kit, picks the CapCut or FFmpeg route, and learns their editing style from 3 or 4 of their finished videos and a short interview. Use when someone wants to start editing their talking-head videos with Claude, set up video editing, or teach Claude their editing style.
---

# Set up video editing

The creator's home base is a private folder (and git repo) made from this kit's `starter/` folder. It holds their style guide, logs, playbook and scripts. Every later session works from it. This skill makes it and runs the first session.

## 1. Find or make the home base
- Look for an existing one first: a folder whose `CLAUDE.md` starts with `# My video editing home base`. Ask the creator if you can't find one. If it exists and its `style-guide.md` no longer says "Not learned yet", setup is done: tell them, and use the `edit-video` skill for new videos.
- Otherwise ask where it should go (suggest `~/Projects/my-video-style`) and copy the kit's starter folder there, `.githooks` and `.gitignore` included: `cp -R "${CLAUDE_PLUGIN_ROOT}/starter/." "<chosen folder>"`. If that folder doesn't exist or can't be read (the skill was installed on its own, or permissions block it), look for a clone of the kit the creator already has (a `capcut-style-editor` folder with `starter/` inside), or ask before cloning it with `git clone https://github.com/Lily-Tewolde/capcut-style-editor`, and copy its `starter/` folder. Never copy over an existing folder.
- The home base also uses the kit's public tools (`learn/`, `build/`, `scripts/transcribe.sh`, `scripts/store-index-guard.py`). The plugin's own folder moves when the plugin updates, so keep a clone of the kit for these (ask before cloning; suggest `~/Projects/capcut-style-editor`) and write its folder into the home base's `paths.local.md` as the public tools' location.
- In the new folder: `git init`, then `git config core.hooksPath .githooks` so the guard runs on every commit.
- The guard only accepts commits from a GitHub noreply address, so the creator's personal email never reaches GitHub. Explain that, ask for their noreply address (GitHub > Settings > Emails), and set it with `git config user.email` in that repo only.
- Copy `paths.local.md.example` to `paths.local.md` and fill it in with them: where their raw footage, exports, transcripts and pictures live. It's git-ignored and never committed.

## 2. Run the first session
Open the home base's `CLAUDE.md` and do its "First session" section exactly, in order: the setup check and route choice, the learning set, the learning scripts or the study of their exported videos, the style guide, the interview with test frames on their review page, presets, the layers they move themselves, and their go on the finished style guide.

## Rules that hold from the first minute
- Nothing of theirs gets uploaded: local transcription only, never `capcut caption --cloud`, no cloud renders.
- Their content folders and existing CapCut projects are read only.
- A file that's only in iCloud (`ls -lO` shows `dataless`) gets their OK before it's read, since reading it starts a download.
- Every personal choice (fonts, positions, sizes, pictures, sounds) is theirs: show options and let them pick. Nothing gets a value they haven't seen or chosen.
- Their docs are written in the first person, as theirs.
