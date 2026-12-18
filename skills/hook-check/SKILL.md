---
name: hook-check
description: Check the first seconds of a short video before anything visual is built, the way a fast scroller with the sound off sees them. Renders the opening of the cut, grids of its first 3 and 15 seconds, and each word's time, then answers five questions about the hook, the proof, the first frame, the pace and readability. Use for "check my hook", "is the opening strong", or on every new cut plan.
---

# Hook check

Most short videos lose their viewers in the first 2 or 3 seconds, so the opening gets checked from the cut plan, before titles, pictures or overlays exist.

1. From the creator's home base: `python3 scripts/cut/cut.py hook "<raw clip>" "<cutplan.md>" "work/<video>/hook" --words "<name>.whisper.json"` (inside the work folder, so the review page can show it). It writes `hook_preview.mp4` (the first 15 seconds of the cut, no text), `hook_sheet.png` (the first 3 seconds at 4 frames a second), `hook_sheet_15s.png` (1 a second), `hook_words.txt` (each word's edit time), and prints the cuts in the first 8 seconds and any stretch over 1.5 s without one.
2. Look at both grids next to the word times.
3. Answer, under `## Hook check` in the cut plan:
   - **Hook line:** does the first good take of the hook start at 0:00 and finish by 0:03?
   - **Result:** what's the proof the video is about (a number, a finished screen, a before and after), and when is it first said or shown? If that's after the creator's drop-off point (in their style guide), say what should show it earlier without them saying it. That's the brief for the opening visuals.
   - **Sound off:** would someone who only sees the first frame know what the video is about? If not, say what goes on it.
   - **Pace:** in the first 8 seconds, does something change about once a second? Count the cuts plus the words and pictures planned. List any gap longer than 1.5 seconds.
   - **Readable:** is the background where text will sit so light that white text would disappear? Nothing goes in the bottom 20% or the right 15% of the frame, where TikTok and Instagram put the caption, username and buttons (a rule of thumb, not official figures).
4. Put the 3-second grid and the answers on the review page, in the gate 1 section.
