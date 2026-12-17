// A short example overlay that shows the pattern every overlay follows: a window morphs in on a cue, a line is
// typed with a caret, the pointer clicks a button, a notification slides in, then the window leaves. All the text
// is placeholder. To make a real overlay, copy this file, rename it, register it in Root.tsx, and swap the window's
// content for the real screen (looked up from a real screenshot first).
// 1080 x 1920, 30 fps, transparent: it goes over my footage in CapCut as its own layer.
import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {CameraMotionBlur} from '@remotion/motion-blur';
import {css} from './styles';
import {FPS, GlassToast, ICON, Layer, Lights, Pointer, Rect, Shape, Svg, Typed, press, rise, settle, span, tw} from './kit';

// Cue frames (30 fps), counted from this overlay's first frame. Each one comes from a word onset in the cut plan:
// frame = round((the word's start in the edit - the edit time this overlay starts at) x 30), so every change lands
// on the word that names it. Change these numbers, not the code below.
const OPEN = 3; // the window grows in on the first word about it
const TYPE_FROM = 15; // typing starts
const TYPE_TO = 57; // and finishes
const CLICK = 69; // the pointer clicks Save on the word that names it
const TOAST = 75; // the notification slides in
const LEAVE = 114; // the window leaves once the line is over
export const EXAMPLE_FRAMES = LEAVE + 12;

const s = (frame: number) => frame / FPS; // the kit works in seconds

// Where the window sits. It stays above my head (no window ever covers my face), clear of the top 240 px and the
// right 120 px where the platforms put their own buttons. Check it against a still of my own footage.
const CARD: Rect = {x: 400, y: 430, w: 280, h: 100}; // the blank card it grows from and folds back into
const WIN: Rect = {x: 140, y: 250, w: 800, h: 460};
const BUTTON = {x: WIN.x + 697, y: WIN.y + 402}; // the Save button's centre on the frame

const LINE = 'Placeholder text, typed as I say it.';

const local = `
.ex { width: ${WIN.w}px; height: ${WIN.h}px; color: #1d1d1f; }
.ex .bar { position: absolute; left: 0; right: 0; top: 0; height: 62px; background: #F6F6F6; border-bottom: 1px solid #E3E3E3; }
.ex .bar .lights { top: 23px; }
.ex .bar .title { position: absolute; left: 0; right: 0; top: 0; height: 62px; line-height: 62px; text-align: center; font-size: 19px; font-weight: 600; color: #4d4d4d; }
.ex .head { position: absolute; left: 44px; top: 96px; display: flex; align-items: center; gap: 14px; font-size: 34px; font-weight: 700; }
.ex .head svg { width: 34px; height: 34px; color: #8e8e93; }
.ex .body { position: absolute; left: 44px; right: 44px; top: 168px; font-size: 30px; line-height: 42px; }
.ex .btn { position: absolute; right: 28px; bottom: 28px; width: 150px; height: 60px; border-radius: 14px; background: #0A84FF; color: #fff; font-size: 23px; font-weight: 600; }
.ex .btn span { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; gap: 8px; }
.ex .btn svg { width: 22px; height: 22px; stroke-width: 2.4; }
`;

const Note: React.FC = () => {
	const frame = useCurrentFrame();
	const pressed = press(frame, s(CLICK), s(CLICK) + 0.15);
	const done = tw(frame, s(CLICK) + 0.05, 0.12);
	return (
		<div className="view ex">
			<div className="bar">
				<Lights />
				<div className="title">Untitled</div>
			</div>
			<div className="head" style={rise(settle(frame, s(OPEN) + 0.12, 0.4))}>
				<Svg d={ICON.doc} />
				Placeholder title
			</div>
			<div className="body">
				<Typed text={LINE} a={s(TYPE_FROM)} b={s(TYPE_TO)} caretUntil={s(CLICK)} caretColor="#0A84FF" />
			</div>
			<div className="btn" style={{transform: `scale(${(1 - 0.05 * pressed).toFixed(4)})`, filter: `brightness(${(1 - 0.12 * pressed).toFixed(3)})`}}>
				<span style={{opacity: 1 - done}}>Save</span>
				<span style={{opacity: done}}>
					<Svg d={ICON.tick} />
					Saved
				</span>
			</div>
		</div>
	);
};

const ToastIcon = () => (
	<div style={{width: 42, height: 42, borderRadius: 10, background: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#34C759'}}>
		<Svg d={ICON.check} style={{width: 30, height: 30, strokeWidth: 2.2}} />
	</div>
);

export const Example: React.FC = () => {
	const frame = useCurrentFrame();
	return (
		<AbsoluteFill className="root">
			<style>{css + local}</style>
			{/* motion blur on everything, since the window and the pointer travel */}
			<CameraMotionBlur shutterAngle={160} samples={6}>
				<AbsoluteFill className="root">
					<Shape
						stages={[
							{t: s(OPEN), rect: CARD, radius: 18, bg: '#FFFFFF'},
							{t: s(OPEN), rect: WIN, radius: 24, bg: '#FFFFFF'},
							{t: s(LEAVE), rect: CARD, radius: 18, bg: '#FFFFFF'},
						]}
						exitAt={s(LEAVE) + 0.1}
					>
						{(r) => (
							<Layer anchor={WIN} r={r} opacity={span(frame, s(OPEN) + 0.1, s(LEAVE) - 0.06)}>
								<Note />
							</Layer>
						)}
					</Shape>
					<GlassToast
						at={s(TOAST)}
						until={s(LEAVE) - 0.1}
						style={{top: WIN.y + 12, right: 1080 - (WIN.x + WIN.w) + 16, width: 330, background: 'rgba(60,60,67,.72)'}}
						icon={<ToastIcon />}
						title="Saved"
						body="Placeholder notification text"
					/>
					<Pointer
						path={[
							{t: 0, x: 760, y: 560},
							{t: s(CLICK) - 0.55, x: BUTTON.x, y: BUTTON.y, dur: 0.45},
						]}
						clicks={[s(CLICK)]}
						show={[s(CLICK) - 0.9, s(LEAVE) - 0.1]}
					/>
				</AbsoluteFill>
			</CameraMotionBlur>
		</AbsoluteFill>
	);
};
