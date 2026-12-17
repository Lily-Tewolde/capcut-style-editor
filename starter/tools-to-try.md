# Tools to try

Tools that could fit into my edits later. None of them are needed for the route in `CLAUDE.md`. Before adding one, check its licence and whether it sends anything off this computer, and log the decision in `decisions/tools.md`.

- **Remotion** (in the kit, `remotion/`): React components rendered to video on this computer. It builds the animated overlays, rendered as ProRes 4444 with transparency so each clip goes into CapCut as its own layer. It has an official Claude Code plugin. https://www.remotion.dev

- **HyperFrames** (HeyGen's open-source video editor, which renders HTML to video): https://hyperframes.heygen.com and https://github.com/heygen-com/hyperframes. Its skills worth a look are `/hyperframes`, `/media-use` (images, icons, logos, cut-outs, sound) and `/reverse-any-video` (rebuilds a finished video as an editable project). It was tried first for overlays in the edits this kit comes from, then replaced by Remotion for smoother motion (real spring curves and motion blur). Render locally only, with telemetry off; its cloud render and share features upload.

- **onetake**: https://github.com/feitangyuan/onetake. A Claude skill for motion films that never cut: each beat grows out of the one before, in one continuous camera move, and a checker measures the continuity. Made for product launches and feature demos. Free for noncommercial use only (PolyForm Noncommercial); commercial use needs a paid licence.

- **Collage B-roll**: https://github.com/MegaTroll222/VOX-COLLAGE-BROLL. A Claude Code skill that turns one spoken line into a 5-second, 9:16 paper-collage explainer clip, approving the idea, then the still, then the video. It needs the MaxFusion MCP (an account), or Google AI Studio and ElevenLabs keys, and sends text prompts to those services (never footage).

- **Claude Animation Base**: https://github.com/JohnHeibel/ClaudeAnimationBase. A starter kit for hand-painted cartoon animation with Claude (p5.js and p5.brush), with a character and 31 acted emotions. Renders locally with Node, Chrome and ffmpeg. MIT licence.

- **Lemo-Opuscar**: https://github.com/lemomo-ai/lemo-opuscar. A library of 99 film styles made in code, each with a demo film and a style prompt, installed as a Claude Code plugin. Useful for intros or explainer inserts. Gallery: https://lemomo-ai.github.io/lemo-opuscar/
