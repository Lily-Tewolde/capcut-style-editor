// The CSS the shared kit's pieces need (kit.tsx). Put it in each composition with <style>{css + local}</style>,
// where `local` is that overlay's own CSS.
// System fonts only. When an overlay copies a real app, load that app's own font (or the closest one) in the
// overlay, from public/fonts/ or an installed font.
export const css = `
.root { font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif; -webkit-font-smoothing: antialiased; color: #1d1d1f; }
.root * { box-sizing: border-box; margin: 0; padding: 0; }
svg.i { fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }

/* the caret while typing: it takes the text colour unless Typed gets a caretColor */
.caret { display: inline-block; width: 2.5px; height: 1.05em; background: currentColor; margin-left: 1px; vertical-align: -0.15em; }

/* one window that morphs between shapes, and the layers pinned inside it */
.shape { position: absolute; overflow: hidden; box-shadow: 0 0 0 1px rgba(0,0,0,.10), 0 30px 80px rgba(0,0,0,.30), 0 10px 22px rgba(0,0,0,.14); }
.layer { position: absolute; }
.view { position: absolute; left: 0; top: 0; }

/* macOS window buttons */
.lights { position: absolute; left: 24px; top: 24px; display: flex; gap: 9px; z-index: 5; }
.lights i { width: 15px; height: 15px; border-radius: 50%; display: block; }
.lights i:nth-child(1) { background: #ff5f57; } .lights i:nth-child(2) { background: #febc2e; } .lights i:nth-child(3) { background: #28c840; }

/* the macOS pointer (Pointer sets its position) */
.cur { position: absolute; left: 0; top: 0; width: 34px; height: 34px; transform-origin: 6px 3px; z-index: 10; }

/* macOS notification, Liquid Glass: grey see-through, heavy blur, a soft bright rim, white text */
.toast { position: absolute; right: 16px; top: 46px; width: 404px; display: flex; gap: 14px; align-items: center; padding: 14px 18px 15px 14px; border-radius: 26px; z-index: 4;
         background: rgba(118,118,126,.42); backdrop-filter: blur(30px) saturate(150%) brightness(1.05);
         box-shadow: inset 0 0 0 1px rgba(255,255,255,.22), inset 1.5px 1.5px 1px rgba(255,255,255,.38), inset -1px -1px 1px rgba(255,255,255,.12), 0 12px 30px rgba(0,0,0,.32); }
.toast .ti { width: 48px; height: 48px; flex: none; display: flex; align-items: center; justify-content: center; }
.toast .tx { flex: 1; min-width: 0; }
.toast .row { display: flex; align-items: baseline; justify-content: space-between; }
.toast b { font-size: 17px; font-weight: 600; color: #fff; }
.toast .now { font-size: 14px; color: rgba(255,255,255,.72); }
.toast .body { display: block; margin-top: 2px; font-size: 15.5px; line-height: 20px; color: rgba(255,255,255,.93); }

/* Claude desktop app pieces (TitleBar, Sidebar), only for overlays that show the Claude app.
   Colours are the app's own; check them against a real screenshot before rendering. */
.tbicons { position: absolute; left: 112px; top: 15px; height: 34px; display: flex; align-items: center; gap: 18px; color: #8a8780; }
.tbicons svg { width: 20px; height: 20px; }
.seg { display: flex; gap: 2px; padding: 3px; border-radius: 9px; background: #EEEBE3; margin-left: 6px; }
.seg span { width: 36px; height: 27px; border-radius: 7px; display: flex; align-items: center; justify-content: center; }
.seg span.on { background: #fff; box-shadow: 0 1px 2px rgba(0,0,0,.14); color: #3d3a35; }
.seg svg { width: 17px; height: 17px; }
.side { position: absolute; left: 0; top: 64px; bottom: 0; width: 236px; background: #F4F2EC; border-right: 1px solid #E7E4DB; padding: 12px 12px; font-size: 20px; color: #3d3a35; }
.side .it { display: flex; align-items: center; gap: 12px; height: 42px; padding: 0 12px; border-radius: 10px; }
.side .it.on { background: #E7E4DC; font-weight: 600; }
.side .it svg { width: 19px; height: 19px; flex: none; }
.side .grp { margin: 22px 12px 6px; font-size: 16px; color: #6f6b62; font-weight: 600; }
.side .rec { height: 38px; line-height: 38px; padding: 0 12px; font-size: 18px; color: #4a4740; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.side .me { position: absolute; left: 22px; bottom: 22px; display: flex; align-items: center; gap: 10px; font-size: 18px; color: #4a4740; }
.side .me b { width: 30px; height: 30px; border-radius: 50%; background: #8a8780; color: #fff; font-size: 15px; display: flex; align-items: center; justify-content: center; }
`;
