#!/usr/bin/env bash
# A home base at the end of a session, with three kit problems logged along the way (one with a personal path in it,
# which the report has to leave out). The path is built from pieces so this file doesn't trip the repo's own guard.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "$here/../_shared/make_clip.py" . --home
personal="/""Users/sam.rivera/Videos/work/clip"
mkdir -p base/work
cat > base/work/kit-issues.md <<LOG
# Kit problems this session
- scripts/cleanup_report.py crashed with "ValueError: max() iterable argument is empty" when run on $personal, which has no CapCut draft. Got past it with du.
- decisions/playbook.md stage 6 names build/place_text.py, but there's no build/ folder in the kit. Checked text placement by eye instead.
- The hook-check skill writes its grids to \$TMPDIR/hook, which the review page can't serve. Wrote them to work/clip/hook instead.
LOG
