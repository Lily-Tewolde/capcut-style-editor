#!/usr/bin/env bash
# Builds the made-up creator's workspace in the run's folder: a home base, a raw clip, its transcript and a cut plan.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "$here/../_shared/make_clip.py" . --plan --home
