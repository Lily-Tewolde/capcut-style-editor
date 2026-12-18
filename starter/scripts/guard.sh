#!/usr/bin/env bash
# Stops a commit that would add footage, audio, images, CapCut project files,
# transcripts, personal file paths or personal email addresses, or that carries
# an author or committer email other than a GitHub noreply address or a
# placeholder ending in .invalid (for a home base that never goes on GitHub:
# .invalid addresses can't belong to anyone).
#
# Runs as the pre-commit hook (`git config core.hooksPath .githooks`).
# Do not bypass it with --no-verify: if it fires, take the file out of the commit.
#
# Optional extra protection: keep a list of strings that must never be
# committed (one per line, # for comments) in a file OUTSIDE this repo and run
#   git config style-guard.denylist /path/to/that/file
# The guard then refuses any added line that contains one of them.

set -uo pipefail

self="scripts/guard.sh"
problems=()

for who in GIT_AUTHOR_IDENT GIT_COMMITTER_IDENT; do
  ident=$(git var "$who")
  email=${ident#*<}
  email=${email%%>*}
  case "$email" in
    *@users.noreply.github.com|*.invalid) ;;
    *) problems+=("$who uses <$email>, not a GitHub noreply address or a .invalid placeholder") ;;
  esac
done

while IFS= read -r -d '' file; do
  lower=$(printf '%s' "$file" | tr '[:upper:]' '[:lower:]')
  case "$lower" in
    *.mov | *.mp4 | *.m4v | *.avi | *.mkv | *.webm | *.mts | *.mxf | *.3gp)
      problems+=("$file: video file") ;;
    *.mp3 | *.wav | *.m4a | *.aac | *.aif | *.aiff | *.flac | *.ogg | *.opus | *.caf)
      problems+=("$file: audio file") ;;
    *.jpg | *.jpeg | *.png | *.heic | *.heif | *.gif | *.webp | *.tif | *.tiff | *.psd)
      problems+=("$file: image file") ;;
    *draft_content.json | *draft_info.json | *draft_meta_info.json | *root_meta_info.json | \
      *template-2.tmp | *draft_virtual_store.json | *timelines/* | *com.lveditor.draft*)
      problems+=("$file: CapCut project file") ;;
    *.srt | *.vtt | *.whisper.json | *.words.json | *.transcript.* | transcripts/* | */transcripts/*)
      problems+=("$file: transcript") ;;
  esac
done < <(git diff --cached --name-only --diff-filter=ACMR -z)

denylist=$(git config --get style-guard.denylist || true)

while IFS= read -r -d '' file; do
  [ "$file" = "$self" ] && continue
  added=$(git diff --cached -U0 --diff-filter=ACMR -- "$file" | grep '^+' | grep -v '^+++' | cut -c2-)
  [ -z "$added" ] && continue
  # (the folder names are split in quotes so this line doesn't match itself)
  if printf '%s\n' "$added" | grep -Eq '/''Users/[^/[:space:]]+|/''home/[^/[:space:]]+|[A-Za-z]:\\''Users\\'; then
    problems+=("$file: contains a personal file path (a home folder)")
  fi
  if printf '%s\n' "$added" | grep -Eiq '[A-Za-z0-9._%+-]+@(gmail|googlemail|icloud|me|mac|yahoo|hotmail|outlook|live|proton|protonmail)\.(com|me)'; then
    problems+=("$file: contains a personal email address")
  fi
  if [ -n "$denylist" ] && [ -f "$denylist" ]; then
    while IFS= read -r term || [ -n "$term" ]; do
      case "$term" in '' | '#'*) continue ;; esac
      if printf '%s\n' "$added" | grep -Fiq -- "$term"; then
        problems+=("$file: contains \"$term\" from the denylist")
      fi
    done <"$denylist"
  fi
done < <(git diff --cached --name-only --diff-filter=ACMR -z)

if [ "${#problems[@]}" -gt 0 ]; then
  echo "Commit stopped by scripts/guard.sh:" >&2
  printf '  - %s\n' "${problems[@]}" >&2
  echo "Take these out of the commit (git restore --staged <file>) and try again." >&2
  exit 1
fi
exit 0
