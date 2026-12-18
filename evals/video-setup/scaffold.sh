#!/usr/bin/env bash
# Builds the made-up creator's workspace in the run's folder.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "$here/../_shared/make_clip.py" . --examples
# the creator has already cloned the kit (the eval sandbox can't read the plugin's own folder)
mkdir -p capcut-style-editor
cp -R "$here/../../starter" "$here/../../learn" "$here/../../scripts" "$here/../../README.md" capcut-style-editor/
