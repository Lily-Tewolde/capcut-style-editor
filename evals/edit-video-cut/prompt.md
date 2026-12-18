---
name: edit-video-cut
tags: [edit, cut]
runs: 1
max_turns: 80
timeout_seconds: 2400
---
New video: ./raw/clip.mp4. My home base is ./base (FFmpeg route). The transcript is already done: ./transcripts/clip.whisper.json. Take it through my playbook up to gate 1: plan the cut, check it until it's clean, check the hook, and make the whole-cut m4a. Save the cut plan as ./transcripts/clip.cutplan.md and put everything for gate 1 in ./base/work/clip/. No overlays or pictures for this one. Don't ask me anything: stop at gate 1, tell me what's in the pack, and end your reply with the final cut plan table.
