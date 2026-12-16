#!/usr/bin/env bash
# Transcribe a video or audio file on this machine, with a start and end time
# for every word. Nothing leaves the machine: ffmpeg pulls the audio out and
# whisper.cpp transcribes it locally.
#
# Usage:
#   scripts/transcribe.sh <media-file> <output-folder> [language]
#
# Writes, next to nothing else:
#   <output-folder>/<name>.whisper.json  whisper.cpp full JSON, every token timed.
#                                        `capcut caption <project> --words <file>`
#                                        reads it as-is, so captions never need a
#                                        second transcription.
#   <output-folder>/<name>.txt           the plain text, for reading.
#
# Model: $WHISPER_MODEL, or ggml-large-v3-turbo-q5_0.bin in
# ~/.local/share/whisper-cpp/models/ when that is unset.
# Language defaults to English ("en"); pass "auto" to detect it.
#
# The script refuses to overwrite an existing transcript, and refuses to read a
# file that is only a cloud placeholder (an iCloud "dataless" file), because
# reading it would silently download it first.

set -euo pipefail

if [ "$#" -lt 2 ]; then
  sed -n '2,23p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
fi

media=$1
outdir=$2
lang=${3:-en}
model=${WHISPER_MODEL:-$HOME/.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin}

for tool in ffmpeg whisper-cli; do
  command -v "$tool" >/dev/null || { echo "Missing $tool (brew install ffmpeg whisper-cpp)." >&2; exit 1; }
done
[ -f "$media" ] || { echo "No such file: $media" >&2; exit 1; }
[ -d "$outdir" ] || { echo "No such folder: $outdir" >&2; exit 1; }
[ -f "$model" ] || { echo "No Whisper model at $model (set WHISPER_MODEL)." >&2; exit 1; }

if [ "$(uname)" = "Darwin" ] && stat -f '%Sf' "$media" | grep -q dataless; then
  echo "$media is only in iCloud right now. Download it first (Finder: right-click > Download Now), then run this again." >&2
  exit 1
fi

name=$(basename "$media")
name=${name%.*}
json_out="$outdir/$name.whisper.json"
txt_out="$outdir/$name.txt"
for f in "$json_out" "$txt_out"; do
  [ -e "$f" ] && { echo "Already exists, not overwriting: $f" >&2; exit 1; }
done

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

ffmpeg -nostdin -v error -i "$media" -vn -ac 1 -ar 16000 -c:a pcm_s16le "$work/audio.wav"

# DTW gives each token a sharper time (t_dtw, in hundredths of a second).
# whisper.cpp only computes it with flash attention off.
dtw=()
case "$(basename "$model")" in
  *large-v3-turbo*) dtw=(--dtw large.v3.turbo -nfa) ;;
  *large-v3*) dtw=(--dtw large.v3 -nfa) ;;
esac

whisper-cli -m "$model" -f "$work/audio.wav" -l "$lang" -ojf -otxt -np \
  ${dtw[@]+"${dtw[@]}"} -of "$work/out"

mv -n "$work/out.json" "$json_out"
mv -n "$work/out.txt" "$txt_out"
echo "$json_out"
echo "$txt_out"
