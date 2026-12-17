# My animated overlays (Remotion)

The overlays that play while I explain something: app screens, typing, clicks, notifications, an opening. Each one is built in code here, rendered on this computer as a see-through video, and laid over my footage in CapCut on its own track. The rules they follow are in `animated-visuals/style.md`.

## What's here
| File | What it is |
|---|---|
| `src/kit.tsx` | The shared motion kit every overlay builds from: timing helpers, the window that morphs between shapes, typing with a caret, the pointer, the macOS notification, line icons, and a few Claude app pieces. |
| `src/styles.ts` | The CSS those pieces need. |
| `src/Example.tsx` | A short example of the pattern: a window morphs in on a cue, a line types itself, the pointer clicks, a notification slides in, the window leaves. Placeholder text only. |
| `src/HookOrbit.tsx` | One example of an opening: app icons circle me, in two layers (one under my cut-out, one over it). One idea, not a rule. |
| `src/Root.tsx` | Where every overlay is registered by name. |
| `tools/app_icons.py` | Makes real app icons as see-through PNGs from apps on this computer, or a logo on a white app tile. |

## Set up
1. Install Node.js, then run `npm install` in this folder.
2. Assets go in `public/`: icons in `public/icons/`, fonts in `public/fonts/`, pictures wherever the overlay expects them. They never go in git (the repo's `.gitignore` keeps `public/` and `out/` out).
3. Fonts: when an overlay copies a real app, it uses that app's own font or the closest one, installed on this computer or loaded from `public/fonts/`.
4. Remotion is free for individuals and small companies. A bigger company needs a company license (remotion.dev/license).

## Try it
`npx remotion studio src/index.ts` opens a preview in my browser, on this computer. Pick a composition and scrub through it.

## Render
```
npx remotion render src/index.ts <Composition> out/<name>.mov --codec=prores --prores-profile=4444 --pixel-format=yuva444p10le --image-format=png
```
Compositions: `Example`, `HookOrbitBack` and `HookOrbitFront`. All 1080 x 1920 at 30 fps, with a see-through background. Everything renders here; nothing goes to a cloud renderer.

Renders come out with straight alpha. CapCut reads ProRes 4444 as premultiplied, so a straight render shows soft shadows as light rings. Before anything goes into CapCut, re-save each render premultiplied: the command is in `capcut-notes.md` > Pictures and overlays. Keep the original for previews.

For a two-layer overlay like the opening, `scripts/capcut/opening_layers.py` does that for both layers in one go, and also cuts out anything in my footage that has to stay in front of them (a laptop lid, a desk edge). `scripts/capcut/add_overlays.py` then puts overlays into the draft, each on its own track: the opening's back layer with `"below": "cutout"` (under my cut-out) and its front layer with `"above": "cutout"` (over it).

## Motion defaults
- Every move is a spring with no overshoot (damping 200): `settle` in the kit. The kit's eased ramps (`tw`, `ramp`) land softly too.
- Things appear with a fade, a small rise and a little blur: `rise`.
- Anything that travels gets motion blur from `@remotion/motion-blur` (`CameraMotionBlur`, as in the example). It renders each frame several times, so renders take longer.
- Each change lands on the word that names it. Cue times come from the word onsets in my cut plan.

These are starting points. When I settle on my own, they go in `animated-visuals/style.md`.

## Making a new overlay
1. Copy `src/Example.tsx`, rename it, and register it in `src/Root.tsx` with its own id.
2. Set the cue frames at the top from the word onsets in the cut plan.
3. Make the screen look like the real app: check a real screenshot first.
4. Render a test and watch it over my footage (`scripts/preview/composite.sh`). No window may cover my face at any frame: check a contact sheet of the whole preview, not only a few stills.
5. Show me the test, and only put it into a draft after my yes.

## The opening example
Its settings are `ORBIT` in `src/HookOrbit.tsx`: which icons, when they start, how fast they go, and where the circle sits. Put my icons in `public/icons/` and list their file names there. To try a value without editing the file, pass it on the command line, for example `--props='{"start":0.3,"check":true}'`.

Real app icons, never stand-ins. From an app on this computer:
```
uv run --with pillow --with numpy python tools/app_icons.py app /Applications/<App>.app public/icons/<app>.png
```
For a logo on a white app tile: `tools/app_icons.py tile <logo.png> public/icons/<app>.png`. Use a company's logo only the way its brand guidelines allow.
