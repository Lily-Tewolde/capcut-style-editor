#!/usr/bin/env bash
# composite.sh <layers dir> <start> <seconds> <under.mov|-> <over.mov|-> <out.mp4>
#
# Watch an overlay over my edit before it goes into CapCut, stacked the way the draft stacks it:
#   base (my footage) < the "under" overlay < my cut-out < the "over" overlay, with my voice.
# <layers dir> comes from preview_layers.py (base.mp4 with my voice, me.mov with my cut-out; without me.mov the
# cut-out step is skipped). <start> and <seconds> pick the stretch of the edit, in edit seconds; each overlay
# starts at <start>. Pass - for an overlay you don't have. Overlays are full-frame video with alpha (the original
# ProRes 4444 render with straight alpha, not the premultiplied copy made for CapCut); one that ends early just
# stops. For watching only: the preview never goes into the draft. Needs ffmpeg.
set -euo pipefail
if [ $# -ne 6 ]; then
  sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
fi
L=$1; S=$2; D=$3; U=$4; O=$5; OUT=$6
[ -f "$L/base.mp4" ] || { echo "no $L/base.mp4: run preview_layers.py first" >&2; exit 1; }
IFS=x read -r W H < <(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0:s=x "$L/base.mp4")

ins=(-ss "$S" -t "$D" -i "$L/base.mp4")
fc=""; cur="0:v"; n=1
if [ "$U" != "-" ]; then
  ins+=(-t "$D" -i "$U")
  fc+="[$n:v]scale=$W:$H,format=rgba[u];[$cur][u]overlay=format=auto:eof_action=pass[b];"; cur="b"; n=$((n + 1))
fi
if [ -f "$L/me.mov" ]; then
  ins+=(-ss "$S" -t "$D" -i "$L/me.mov")
  fc+="[$cur][$n:v]overlay=format=auto:eof_action=pass[m];"; cur="m"; n=$((n + 1))
fi
if [ "$O" != "-" ]; then
  ins+=(-t "$D" -i "$O")
  fc+="[$n:v]scale=$W:$H,format=rgba[o];[$cur][o]overlay=format=auto:eof_action=pass[f];"; cur="f"; n=$((n + 1))
fi
fc+="[$cur]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[out]"
ffmpeg -nostdin -v error -y "${ins[@]}" -filter_complex "$fc" -map "[out]" -map 0:a -t "$D" \
  -c:v libx264 -crf 18 -preset fast -colorspace bt709 -color_primaries bt709 -color_trc bt709 \
  -c:a aac -b:a 192k -movflags +faststart "$OUT"
echo "$OUT"
