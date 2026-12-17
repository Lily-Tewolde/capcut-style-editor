# capcut-style-editor: rules for working in this repo

This repo is public. It is the generic method: learn a creator's editing style from their own CapCut projects and build new edits as editable CapCut drafts. My own style lives in my private style repo, never here.

## What's where
- `starter/`: the home base a creator copies to start their own private style repo. It stays blank of any creator's style, and its files are written in the creator's first person ("my style guide", "ask me").
- `skills/`, `agents/`, `.claude-plugin/`: the Claude Code plugin and its marketplace. Run `claude plugin validate .` after changing any of them.
- `learn/`, `build/`, `scripts/`: the public tools the starter's playbook calls.
- `docs/readme/`: the README's SVG logo, buttons and diagram.

## Never in this repo
- Anything specific to me or any one creator: fonts, colours, positions, sizes, timings, presets, templates, example values copied from a real project, or anything from a learnings log. Examples use obvious placeholders (`<caption font>`), never a real value.
- Video, audio, images, CapCut project folders or project files, transcripts of real footage.
- File paths from a real machine (home folders, usernames) and personal email addresses.

`scripts/guard.sh` enforces most of this as the pre-commit hook (`core.hooksPath=.githooks`). If it fires, remove the file from the commit; never use `--no-verify`. If `git config style-guard.denylist` is not set in this clone, ask me for the denylist path before committing.

## CapCut safety
- Never use `capcut caption --cloud`. It uploads audio to ByteDance. Transcribe locally with `scripts/transcribe.sh`.
- Never change or save over an existing CapCut project. Read them; only create new drafts.
- Before any command that writes a CapCut project or the drafts folder, ask me to quit CapCut, then confirm with `pgrep -il capcut` that it is closed.
- Copy footage and images into the new draft (`<draft>/assets/...`) before adding them. Never link media from the Desktop, Documents or Downloads; CapCut is sandboxed and often cannot read them.
- Wrap every `capcut init`, `quickstart`, `compile` or `register` with `scripts/store-index-guard.py snapshot` before and `check --repair` after (capcut-cli 0.39.1 rounds long cloud IDs in `root_meta_info.json`).
- `capcut init` with the default `--template auto` can seed a desktop draft from a CapCut web project (os `web`, app_version 15.x), which capcut-cli's own version guard then refuses to edit. Check the `template` block in init's output. If the donor is not a desktop project, restamp the new draft from the newest desktop project with `capcut migrate <new-draft> --like <desktop-project> --force-write`. `--force-write` is only ever acceptable on a draft this route created minutes earlier, never on anything else.
- Media in iCloud Drive can be a placeholder ("dataless" in `ls -lO`). Reading it starts a download. Ask before reading a placeholder.
- Never pass `--force-write` in any other situation without my explicit yes.

## Writing
- READMEs and docs are first person ("I built", "I use") or neutral. Never refer to me in the third person.
- Lead with what a change means for the person using the tool; mechanism comes second.

## Commits, branches and pull requests
- Every change reaches `main` through a pull request, one per piece of work. Only tiny housekeeping (a typo, a broken link) goes straight to `main`.
- Branch off an up-to-date `main` with a name that says what it is for (`feat/<what>`, `fix/<what>`, `docs/<what>`, `rules/<what>`). Commit with short messages that say what changed.
- **Title:** the outcome for the person using the tool, and where the change sits in the work, not the mechanism.
- **Description:** first person or neutral, never third person about me. What changed and why first, then how, then how it was tested. Run it through my writing-style skill.
- Before opening a pull request, check every changed line for anything specific to my style (the guard and my denylist catch most of it; read the diff anyway). Then show me the exact title, description and list of changed files, and wait for my go. I merge it, or tell you to. Never turn on auto-merge.
- When I say merge, merge on this Mac, not on GitHub. A merge made on GitHub can take its email from my account settings; a local merge uses my noreply address:
  1. `git checkout main && git pull --ff-only`
  2. `git merge --no-ff <branch> -m "Merge pull request #<n> from Lily-Tewolde/<branch>" -m "<pull request title>"`
  3. Run the email check below on `origin/main..HEAD`, then `git push origin main`. GitHub marks the pull request merged.
  4. Delete the branch on GitHub (`git push origin --delete <branch>`) and on this Mac (`git branch -d <branch>`).
- Before every push, run `git log --format='%h %ae %ce %s' @{upstream}..HEAD` (or `origin/main..HEAD` for a new branch) and check every author and committer email is the GitHub noreply address. If one is not, stop and tell me; do not rewrite history unless I say so.
- Never open an issue, pull request or comment anywhere (here or upstream) without showing me the exact text first and waiting for me to say go.
