#!/usr/bin/env bash
# Checks this Mac for everything the kit needs and says, in plain words, what is
# missing and how to get it. It only looks: it installs nothing and changes
# nothing.
#
# Usage:
#   scripts/doctor.sh                 everything, with each route's needs marked
#   scripts/doctor.sh --route ffmpeg  only what the FFmpeg route needs
#   scripts/doctor.sh --route capcut  only what the CapCut route needs
#
# Exit code: 0 when everything the chosen route needs is there, otherwise the
# number of missing things. Optional things never fail the check.
#
# Overrides (for tests, or a non-standard setup):
#   WHISPER_MODEL_DIR  where to look for the Whisper model
#                      (default ~/.local/share/whisper-cpp/models)
#   CAPCUT_APP         the CapCut app (default /Applications/CapCut.app)
#   DOCTOR_BREW        the Homebrew program, when it isn't on PATH

set -uo pipefail

route=all
if [ "${1:-}" = "--route" ]; then
  route=${2:-}
  case "$route" in ffmpeg|capcut) ;; *) echo "Route must be ffmpeg or capcut." >&2; exit 2 ;; esac
elif [ "$#" -gt 0 ]; then
  sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
fi

missing=0
ok()   { printf '  ok       %s\n' "$1"; }
gap()  { # $1 what, $2 needed by (both|capcut|ffmpeg|optional), $3 what it's for, $4 how to get it
  local need=$2
  if [ "$need" = optional ]; then
    printf '  not yet  %s: %s\n' "$1" "$3"
  elif [ "$route" != all ] && [ "$need" != both ] && [ "$need" != "$route" ]; then
    printf '  not yet  %s (not needed on the %s route): %s\n' "$1" "$route" "$3"
  elif [ "$route" = all ] && [ "$need" = capcut ]; then
    printf '  MISSING  %s (CapCut route only): %s\n' "$1" "$3"
    missing=$((missing + 1))
  else
    printf '  MISSING  %s: %s\n' "$1" "$3"
    missing=$((missing + 1))
  fi
  printf '           To get it: %s\n' "$4"
}
has() { command -v "$1" >/dev/null 2>&1; }

echo "This Mac: macOS $(sw_vers -productVersion 2>/dev/null || echo '?'), $(uname -m)"
echo

# Homebrew can be installed but not on PATH (a fresh install on Apple silicon).
brew=""
for b in "${DOCTOR_BREW:-}" "$(command -v brew 2>/dev/null)" /opt/homebrew/bin/brew /usr/local/bin/brew; do
  if [ -n "$b" ] && [ -x "$b" ]; then brew=$b; break; fi
done

echo "Needed for every route:"
clt=no
if xcode-select -p >/dev/null 2>&1; then clt=yes; ok "Xcode command line tools (git, swiftc)"
else gap "Xcode command line tools" both "git and the Apple Vision helpers (face, eyes, cut-outs) need them" \
  "run xcode-select --install, then click Install in the window that opens (about 10 minutes)"; fi

if [ -z "$brew" ]; then
  gap "Homebrew" both "it installs FFmpeg, whisper and uv" \
    "open Terminal, paste the install line from https://brew.sh, and type your Mac password when it asks (nothing shows while you type)"
elif has brew; then ok "Homebrew"
else
  ok "Homebrew ($brew)"
  echo "           It isn't on PATH in this shell yet. Run: eval \"\$($brew shellenv)\""
fi

if has ffmpeg; then ok "FFmpeg"
else gap "FFmpeg" both "cuts, previews, sound levels and the final render" "brew install ffmpeg"; fi

if has whisper-cli; then ok "whisper.cpp (whisper-cli)"
else gap "whisper.cpp" both "transcribes your clips on this Mac, every word timed" "brew install whisper-cpp"; fi

model_dir=${WHISPER_MODEL_DIR:-$HOME/.local/share/whisper-cpp/models}
model=""
for m in "$model_dir"/ggml-*.bin; do [ -f "$m" ] && { model=$m; break; }; done
if [ -n "${WHISPER_MODEL:-}" ] && [ -f "$WHISPER_MODEL" ]; then ok "Whisper model ($(basename "$WHISPER_MODEL"))"
elif [ -n "$model" ]; then ok "Whisper model ($(basename "$model"))"
else gap "a Whisper model" both "the speech model whisper uses (about 550 MB, downloaded once)" \
  "download ggml-large-v3-turbo-q5_0.bin from https://huggingface.co/ggerganov/whisper.cpp into $model_dir"; fi

if has uv; then ok "uv"
else gap "uv" both "runs the Python scripts that need extra packages" "brew install uv"; fi

# Without the command line tools, /usr/bin/python3 is only a stub that opens the installer.
if has python3 && { [ "$clt" = yes ] || [ "$(command -v python3)" != /usr/bin/python3 ]; }; then ok "Python 3"
else gap "Python 3" both "runs the kit's scripts" "comes with the Xcode command line tools"; fi

echo
echo "CapCut route only:"
app=${CAPCUT_APP:-/Applications/CapCut.app}
version=""
if [ -d "$app" ]; then
  version=$(/usr/bin/defaults read "$app/Contents/Info" CFBundleShortVersionString 2>/dev/null || echo "")
fi
case "$version" in
  9.*) ok "CapCut $version" ;;
  "")
    if [ -d "$app" ]; then ok "CapCut (version unknown: check CapCut > About)"
    else gap "CapCut desktop" capcut "the CapCut route edits real CapCut drafts" \
      "install CapCut 9.x for Mac, or use the FFmpeg route instead"; fi ;;
  *) gap "CapCut 9.x" capcut "this Mac has CapCut $version, and capcut-cli can't write CapCut 10 or newer yet" \
    "use the FFmpeg route, or install CapCut 9.x" ;;
esac

if has node && has npm; then ok "Node.js"
else gap "Node.js" capcut "capcut-cli runs on it" "brew install node"; fi

if has capcut; then ok "capcut-cli ($(capcut --version 2>/dev/null || echo '?'))"
else gap "capcut-cli" capcut "reads and writes CapCut drafts" "npm install -g capcut-cli"; fi

echo
echo "Optional:"
if has gh; then ok "GitHub CLI (gh), for reporting kit problems"
else gap "GitHub CLI (gh)" optional "only for backing up on GitHub or reporting kit problems yourself" "brew install gh"; fi
if has npx; then ok "npx, for Remotion overlays"
else gap "npx" optional "only for animated overlays made in Remotion" "brew install node"; fi

echo
if [ "$missing" -eq 0 ]; then
  echo "Everything the $( [ "$route" = all ] && echo kit || echo "$route route" ) needs is here."
else
  echo "$missing thing(s) missing for the $( [ "$route" = all ] && echo "routes above" || echo "$route route" )."
fi
exit "$missing"
