# Rebuilding a draft's timeline in place

When the cuts change after I've been in CapCut, the draft keeps its identity (its place in my project list, its folder, its id) and gets a new timeline. This is the order that keeps a draft opening cleanly. Every step runs with CapCut closed, on top of my latest save, and every write backs up first. The why behind each step is in `capcut-notes.md`.

Placeholders: `<draft>` is the draft folder, `<scratch>` a new folder in `$TMPDIR` (never in the drafts folder), `<work>` the video's build folder (`work/<video>/build`), `<backups>` my backups folder and `<drafts folder>`, `<desktop donor>` and `<public repo>` as in `paths.local.md`.

1. **CapCut closed.** Ask me to quit it, then `pgrep -il capcut` returns nothing.
2. **Index snapshot.** `python3 <public repo>/scripts/store-index-guard.py snapshot "<drafts folder>" "$TMPDIR/index-snapshot.json"`
3. **Compile to scratch.** `capcut compile <spec.json> --out "<scratch>"`. If it refuses because it seeded from a web project, add `--force-write`, for this scratch only.
4. **Migrate.** `capcut migrate "<scratch>" --like "<desktop donor>" --force-write` (the newest desktop project, so the scratch is stamped like one).
5. **Adopt the scratch timeline.** `python3 scripts/capcut/adopt_scratch.py "<scratch>" "<draft>" <work>/t1.json` copies new media into the draft's assets, points every path at the draft and keeps the draft's id.
6. **Write it.** `python3 scripts/capcut/write_timeline.py <work>/t1.json "<draft>" --backup-dir "<backups>"`
7. **File register.** `python3 scripts/capcut/fix_meta.py "<scratch>" "<draft>" --backup-dir "<backups>"`. CapCut 9.3+ finds local media through it.
8. **Fonts.** `capcut restyle "<draft>" --preset <style-only preset> --track-name <track>` for each text track (presets without `transform`, with an absolute font path; without `font_size` where each word keeps its own size). capcut-cli may refuse because the draft changed outside it; it was just written by step 6 with CapCut closed, so `--force-write` is right here and only here. restyle re-sorts the tracks, which step 11 puts back.
9. **Take the result.** `python3 scripts/capcut/latest_save.py "<draft>" <work>/t2.json`
10. **Masks** (if I'm cut out). Make them for the source ranges the cut-out plays (`scripts/vision/matte.swift`), then `python3 scripts/capcut/attach_masks.py <work>/t2.json <work>/t3.json "<draft>" <mask folder> --track <cut-out track> --template "<a draft that opens with my cut-out>"`. Look at one mask over its real frame.
11. **Layer order.** `python3 scripts/capcut/order_tracks.py <work>/t3.json <work>/t4.json --order "<my tracks, bottom to top>"`
12. **Locks.** `python3 scripts/capcut/lock_for_review.py <work>/t4.json <work>/t5.json --editable "<the tracks I move myself>"`
13. **The last write.** `python3 scripts/capcut/write_timeline.py <work>/t5.json "<draft>" --backup-dir "<backups>" --as-built "<backups>/<video> as built <date>"`. Nothing writes the draft after this, so the track order and locks stay.
14. **Confirm.** `capcut sync-timelines "<draft>" --nested` prints a plan without changing anything: "nothing to write" means every copy agrees. `capcut lint "<draft>"`: missing-file errors for CapCut library sounds and for CapCut's draft-path shorthand are expected; media-unlinked is not (step 7).
15. **Index check.** `python3 <public repo>/scripts/store-index-guard.py check "<drafts folder>" "$TMPDIR/index-snapshot.json" --repair`
16. Tell me the draft is ready to open.

If I trimmed or moved footage clips in CapCut myself, the spec has to carry that first: rebuild anything that mirrors the footage (the cut-out, an edge strip) to match, shift text and pictures by the time I added or removed, and make masks for any new frames.
