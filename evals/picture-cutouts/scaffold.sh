#!/usr/bin/env bash
# Builds the made-up creator's workspace in the run's folder.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "$here/../_shared/make_clip.py" . --home --pictures
# a creator's first run fetches NumPy, Pillow and SciPy; do that here, since the eval run itself has no network
uv run -q "$here/../../starter/scripts/pictures/cutout.py" --help > /dev/null
