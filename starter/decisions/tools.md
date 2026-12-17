# Decision log: tools

Which tools I use for an edit, which I tried and dropped, and what I never use; how to run them is in `CLAUDE.md` and the playbook. The "Starter" rows came with the starter kit.

| Date | Decision | Why |
|---|---|---|
| Starter | CapCut 9.x on macOS. Never install or accept 10.x, and stop if anything warns about a version change. | capcut-cli refuses to write 10.x drafts. |
| Starter | Two routes. CapCut route: capcut-cli builds CapCut 9.x drafts I keep editing by hand. FFmpeg route (no CapCut, or CapCut 10+): the agent renders the finished video itself. | capcut-cli can't write CapCut 10+ drafts, and not everyone edits in CapCut. |
| Starter | capcut-cli (`capcut`) builds and edits drafts from the terminal, with FFmpeg alongside. | It reads and writes CapCut's own project files, so every draft stays a normal CapCut project I can keep editing. |
| Starter | Transcribe on this computer with whisper.cpp, every word timed. | Nothing gets uploaded, and word timings drive every cut and every caption. |
| Starter | Never use `capcut caption --cloud`. | It uploads my audio to ByteDance. |
| Starter | Build each draft from one spec with `capcut compile`, then `capcut migrate --like` a desktop project when compile seeds from a web project. | It's the route proven to open cleanly (`capcut-notes.md`). |
| Starter | Snapshot CapCut's project index before a build and check it after with `store-index-guard.py --repair`. | Registering a draft rounds the long cloud IDs in CapCut's index; the guard restores them. |
| Starter | Apple Vision on this computer finds my face, eyes and outline: for placement, glances down, cut-out masks and picture cut-outs. | It runs locally and needs nothing installed beyond Xcode's command line tools. |
| Starter | Pictures are cut out with `scripts/pictures/cutout.py` as soon as they're downloaded, and its contact sheet goes into the gate 1 review. | Fixing bad cut-outs by hand after the build is slow; the script picks a method per picture and flags only the failures. |
| Starter | Animated overlays are built in Remotion and rendered on this computer as ProRes 4444 with transparency. | Real spring curves and motion blur, and each clip goes into CapCut as its own see-through layer, so everything under it stays editable. |
| Starter | Never a cloud render or a share link for anything of mine. | Nothing of mine gets uploaded. |
