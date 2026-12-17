// The shared motion kit for my overlays: timing helpers, the window that morphs between shapes, typing with a
// caret, the pointer and the macOS notification. Every overlay builds from these, so they all look and move the
// same. Their CSS is in styles.ts.
//
// Times are in seconds from the overlay's first frame, so cue times come straight from the word onsets in the
// cut plan. Every easing here lands softly with no overshoot.
import React from 'react';
import {Easing, interpolate, interpolateColors, spring, useCurrentFrame} from 'remotion';

export const FPS = 30;
export const SNAP = Easing.bezier(0.16, 1, 0.3, 1); // fast start, soft landing
export const GLIDE = Easing.bezier(0.45, 0, 0.15, 1); // slow out and slow in, for things travelling across the frame
export const EASE = Easing.bezier(0.25, 0.1, 0.25, 1);

// 0 -> 1 between a and b seconds.
export const ramp = (frame: number, a: number, b: number, easing = EASE) =>
	interpolate(frame, [a * FPS, b * FPS], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing});
// 0 -> 1 starting at a, over dur seconds.
export const tw = (frame: number, a: number, dur: number, easing = SNAP) => ramp(frame, a, a + dur, easing);
// 0 -> 1 as a spring with no overshoot (damping 200), starting at `at` seconds. Pass dur to make it take exactly
// that long.
export const settle = (frame: number, at: number, dur?: number) =>
	spring({
		frame: Math.max(0, frame - at * FPS),
		fps: FPS,
		config: {damping: 200},
		durationInFrames: dur === undefined ? undefined : Math.max(1, Math.round(dur * FPS)),
	});
export const blur = (v: number) => (v > 0.02 ? `blur(${v.toFixed(2)}px)` : 'none');
// A fade with a small rise and a little blur: the default way anything appears.
export const rise = (p: number, dy = 10, b = 2): React.CSSProperties => ({
	opacity: p,
	transform: `translateY(${((1 - p) * dy).toFixed(2)}px)`,
	filter: blur((1 - p) * b),
});
// A small scale-up with the fade, for icons and cards popping in.
export const pop = (p: number): React.CSSProperties => ({opacity: p, transform: `scale(${(0.9 + 0.1 * p).toFixed(4)})`});
// 0 -> 1 -> 0 between a and b: a button press, a flash.
export const press = (frame: number, a: number, b: number) => Math.sin(Math.PI * ramp(frame, a, b, Easing.linear));
export const bez = (p: number, a: number, c: number, b: number) => (1 - p) * (1 - p) * a + 2 * (1 - p) * p * c + p * p * b;
export const lerp = (a: number, b: number, p: number) => a + (b - a) * p;
export type Rect = {x: number; y: number; w: number; h: number};
export const lerpR = (A: Rect, B: Rect, p: number): Rect => ({x: lerp(A.x, B.x, p), y: lerp(A.y, B.y, p), w: lerp(A.w, B.w, p), h: lerp(A.h, B.h, p)});
// A number counting up from `from` to `to`, starting at a, over dur seconds.
export const count = (frame: number, a: number, dur: number, to: number, from = 0) => Math.round(lerp(from, to, tw(frame, a, dur, EASE)));
// Fade a layer in at a and out at b (each over two or three frames).
export const span = (frame: number, a: number, b = 99) => ramp(frame, a, a + 0.08, Easing.linear) * (1 - ramp(frame, b, b + 0.06, Easing.linear));

// Typing with a human rhythm: letters land a little unevenly, and spaces take a beat longer. The text is fully
// typed by b; the caret blinks until caretUntil.
const rand = (i: number) => {
	const x = Math.sin(i * 12.9898 + 78.233) * 43758.5453;
	return x - Math.floor(x);
};
const typedCount = (frame: number, text: string, a: number, b: number) => {
	const w = [...text].map((c, i) => (c === ' ' ? 1.6 : 1) * (0.7 + 0.6 * rand(i + text.length)));
	const total = w.reduce((s, x) => s + x, 0);
	const t = frame / FPS;
	let acc = 0;
	for (let i = 0; i < w.length; i++) {
		acc += w[i];
		if (a + (b - a) * (acc / total) > t) return i;
	}
	return w.length;
};
export const Typed: React.FC<{text: string; a: number; b: number; caretUntil?: number; caretColor?: string}> = ({text, a, b, caretUntil, caretColor}) => {
	const frame = useCurrentFrame();
	const t = frame / FPS;
	const n = typedCount(frame, text, a, b);
	const typing = t >= a - 0.04 && t < b;
	const resting = caretUntil !== undefined && t >= b && t < caretUntil && Math.floor((t - b) / 0.5) % 2 === 0;
	return (
		<>
			{[...text].slice(0, n).join('')}
			<span className="caret" style={{opacity: typing || resting ? 1 : 0, background: caretColor}} />
		</>
	);
};

// Line icons (24 x 24, drawn with the text colour).
export const Svg: React.FC<{d: string; vb?: string; className?: string; style?: React.CSSProperties}> = ({d, vb = '0 0 24 24', className = 'i', style}) => (
	<svg className={className} viewBox={vb} style={style}>
		<path d={d} />
	</svg>
);
export const ICON = {
	doc: 'M6 3h6l3 3v11H6zM12 3v3h3',
	folder: 'M3 7.5A1.5 1.5 0 0 1 4.5 6h4l2 2h9A1.5 1.5 0 0 1 21 9.5v8a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z',
	check: 'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M8 12.5l2.8 2.8L16.5 9',
	tick: 'M6 12.5l4 4L18 8',
	plus: 'M12 5v14M5 12h14',
	mic: 'M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21',
	mail: 'M3.5 6h17v12h-17zM4 6.5l8 6.5 8-6.5',
	cal: 'M4 6h16v14H4zM4 10h16M8 3.5V7M16 3.5V7',
	repeat: 'M17 3l3 3-3 3M4 11V9a3 3 0 0 1 3-3h13M7 21l-3-3 3-3M20 13v2a3 3 0 0 1-3 3H4',
	plug: 'M9 3v5M15 3v5M6.5 8h11v3a5.5 5.5 0 0 1-11 0zM12 16.5V21',
	search: 'M10.5 4a6.5 6.5 0 1 0 0 13a6.5 6.5 0 1 0 0-13M15.5 15.5L20 20',
};

// macOS window buttons, top left of a window.
export const Lights = ({style}: {style?: React.CSSProperties}) => (
	<div className="lights" style={style}>
		<i />
		<i />
		<i />
	</div>
);

// One window that morphs between shapes. Each stage starts at its time t and takes about five frames (dur 0.17),
// growing from a blank card into the full window, or folding down to a smaller one when the scene changes.
export type Stage = {t: number; rect: Rect; radius: number; bg: string; dur?: number};
export const useMorph = (stages: Stage[]) => {
	const frame = useCurrentFrame();
	let r = stages[0].rect;
	let radius = stages[0].radius;
	let bg = stages[0].bg;
	for (let i = 1; i < stages.length; i++) {
		const p = tw(frame, stages[i].t, stages[i].dur ?? 0.17);
		if (p <= 0) break;
		r = lerpR(r, stages[i].rect, p);
		radius = lerp(radius, stages[i].radius, p);
		bg = interpolateColors(p, [0, 1], [bg, stages[i].bg]);
	}
	return {r, radius, bg, visible: frame >= stages[0].t * FPS};
};
// The window itself. It appears at the first stage's time and fades out at exitAt. children gets the window's
// current rectangle, for pinning layers inside it.
export const Shape: React.FC<{stages: Stage[]; exitAt: number; children: (r: Rect) => React.ReactNode}> = ({stages, exitAt, children}) => {
	const frame = useCurrentFrame();
	const {r, radius, bg, visible} = useMorph(stages);
	if (!visible) return null;
	const exit = ramp(frame, exitAt, exitAt + 0.14, Easing.in(Easing.quad));
	if (exit >= 1) return null;
	return (
		<div className="shape" style={{left: r.x, top: r.y, width: r.w, height: r.h, borderRadius: radius, background: bg, opacity: 1 - exit}}>
			{children(r)}
		</div>
	);
};
// A layer pinned to one of the window's shapes (its rectangle on the frame), so its content stays put while the
// window morphs around it.
export const Layer: React.FC<{anchor: Rect; r: Rect; opacity: number; children: React.ReactNode}> = ({anchor, r, opacity, children}) =>
	opacity > 0.001 ? (
		<div className="layer" style={{left: anchor.x - r.x, top: anchor.y - r.y, width: anchor.w, height: anchor.h, opacity}}>
			{children}
		</div>
	) : null;

// The macOS pointer, moving between points on soft curves, with clicks. Each point is where the pointer arrives,
// starting to move at t over dur seconds. clicks are times; show is when it fades in and out.
export const Pointer: React.FC<{path: {t: number; x: number; y: number; dur?: number}[]; clicks: number[]; show: [number, number]}> = ({path, clicks, show}) => {
	const frame = useCurrentFrame();
	let x = path[0].x;
	let y = path[0].y;
	for (let i = 1; i < path.length; i++) {
		const p = ramp(frame, path[i].t, path[i].t + (path[i].dur ?? 0.45), Easing.bezier(0.3, 0, 0.2, 1));
		const dx = path[i].x - path[i - 1].x;
		const dy = path[i].y - path[i - 1].y;
		x += bez(p, 0, dx * 0.5 + dy * 0.15, dx);
		y += bez(p, 0, dy * 0.5 - dx * 0.15, dy);
	}
	const opacity = ramp(frame, show[0], show[0] + 0.1) * (1 - ramp(frame, show[1], show[1] + 0.1));
	const click = Math.max(0, ...clicks.map((c) => press(frame, c, c + 0.15)));
	if (opacity <= 0) return null;
	return (
		<svg className="cur" viewBox="0 0 24 24" style={{opacity, transform: `translate(${(x - 5.7).toFixed(2)}px, ${(y - 2.8).toFixed(2)}px) scale(${(1 - 0.12 * click).toFixed(4)})`}}>
			<path d="M4 2 L4 19 L8.4 15.2 L11.4 22 L14 20.9 L11.1 14.3 L17 14.3 Z" fill="#111" stroke="#fff" strokeWidth={1.5} strokeLinejoin="round" />
		</svg>
	);
};

// macOS notification (Liquid Glass), sliding in from the right at `at`, and fading away at `until` if given.
// Over a white window, pass a darker background in style so the white text stays readable.
export const GlassToast: React.FC<{
	at: number;
	until?: number;
	icon: React.ReactNode;
	title: string;
	body: string;
	time?: string;
	style?: React.CSSProperties;
}> = ({at, until, icon, title, body, time = 'now', style}) => {
	const frame = useCurrentFrame();
	const p = tw(frame, at, 0.32);
	const q = until === undefined ? 0 : tw(frame, until, 0.16, EASE);
	if (p <= 0 || q >= 1) return null;
	return (
		<div className="toast" style={{opacity: p * (1 - q), transform: `translateX(${((1 - p) * 24).toFixed(2)}px)`, ...style}}>
			<div className="ti">{icon}</div>
			<div className="tx">
				<div className="row">
					<b>{title}</b>
					<span className="now">{time}</span>
				</div>
				<span className="body">{body}</span>
			</div>
		</div>
	);
};

// Claude desktop app pieces, for overlays that show the Claude app: the title bar with its Chat/Code toggle, and
// the sidebar. The text is placeholder: put in what my own screen shows, or leave the recents empty. Apps change,
// so check these against a screenshot of the app as it is now before rendering.
// Spark is a drawn version of Claude's mark, in Claude's own colour. Use the real app icon when it's shown large.
const SPARK = Array.from({length: 10}, (_, i) => {
	const a = ((i * 36 - 90) * Math.PI) / 180;
	const r = i % 2 ? 10.5 : 14;
	return [3 * Math.cos(a), 3 * Math.sin(a), r * Math.cos(a), r * Math.sin(a)];
});
export const Spark: React.FC<{style?: React.CSSProperties}> = ({style}) => (
	<svg viewBox="-16 -16 32 32" style={style}>
		<g stroke="#D97757" strokeWidth={3.6} strokeLinecap="round">
			{SPARK.map(([x1, y1, x2, y2], i) => (
				<line key={i} x1={x1} y1={y1} x2={x2} y2={y2} />
			))}
		</g>
	</svg>
);
export const TitleBar: React.FC<{code: boolean}> = ({code}) => (
	<div className="tbicons">
		<Svg d="M6 4.5h12a3 3 0 0 1 3 3v9a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3v-9a3 3 0 0 1 3-3zM9 4.5v15" />
		<Svg d="M15 5l-7 7 7 7" />
		<Svg d="M9 5l7 7-7 7" />
		<div className="seg">
			<span className={code ? '' : 'on'}>
				<Svg d="M4 5h16v11H9l-5 4z" />
			</span>
			<span className={code ? 'on' : ''}>
				<Svg d="M8.5 7L3.5 12l5 5M15.5 7l5 5-5 5" />
			</span>
		</div>
	</div>
);
export const Sidebar: React.FC<{active?: string; recents?: string[]; user?: string}> = ({
	active = 'New',
	recents = ['Recent chat', 'Recent chat', 'Recent chat'],
	user = 'Name',
}) => (
	<div className="side">
		{[
			['New', 'M10 4v12M4 10h12'],
			['Search', 'M9 3.5a5.5 5.5 0 1 0 0 11a5.5 5.5 0 1 0 0-11M13 13l4 4'],
			['Projects', 'M3 6.5A1.5 1.5 0 0 1 4.5 5H8l2 2h5.5A1.5 1.5 0 0 1 17 8.5v6a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 3 14.5z'],
			['Artifacts', ICON.doc],
			['Scheduled', 'M10 3.5a6.5 6.5 0 1 0 0 13a6.5 6.5 0 1 0 0-13M10 6.5V10l2.5 1.5'],
			['Plugins', 'M7.5 3v4M12.5 3v4M5 7h10v3a5 5 0 0 1-10 0zM10 15v3'],
		].map(([name, d]) => (
			<div className={name === active ? 'it on' : 'it'} key={name}>
				<Svg vb="0 0 20 20" d={d} />
				{name}
			</div>
		))}
		{recents.length ? <div className="grp">Recents</div> : null}
		{recents.map((r, i) => (
			<div className="rec" key={i}>
				{r}
			</div>
		))}
		<div className="me">
			<b>{user.slice(0, 1).toUpperCase()}</b>
			{user}
		</div>
	</div>
);
