#!/usr/bin/env bash
# mask_check.sh <video> <mask folder> <source seconds> <out.png>
#
# Before handing a draft over: one cut-out mask tinted red over its real frame, so a mirrored, upside-down or
# shifted mask shows at a glance (the red should sit exactly on me). <mask folder> is the folder of CapCut-format
# masks (raw 8-bit grey 256x448, upright, one file per frame named by media time in microseconds), e.g. the mask/
# folder matte.swift writes. Needs ffmpeg.
set -euo pipefail
V=$1; M=$2; T=$3; OUT=$4
frame=$(python3 -c "import sys; print(round(round(float(sys.argv[1]) * 30) * 1000000 / 30))" "$T")
mask="$M/$frame"
[ -f "$mask" ] || { echo "No mask for $T s (expected $mask). Masks only exist for the ranges the edit uses." >&2; exit 1; }
ffmpeg -nostdin -v error -y -ss "$T" -i "$V" -f rawvideo -pix_fmt gray -s 256x448 -i "$mask" -filter_complex \
  "[0:v]scale=1080:1920,format=rgba[f];[1:v]scale=1080:1920:flags=bicubic,format=gray[m];color=c=red:s=1080x1920,format=rgba[r];[r][m]alphamerge,colorchannelmixer=aa=0.5[rm];[f][rm]overlay=format=auto[o]" \
  -map "[o]" -frames:v 1 "$OUT"
echo "$OUT: the red should cover me and nothing else"
