// One example of an opening, not a rule: app icons come up from one point, circle me once round my waist, and go
// back one at a time. It suits a video about the apps or tools I use; a different hook wants a different opening,
// and the hook check in the cut plan says what the first seconds need to show.
//
// Two layers render from the same motion: HookOrbitBack (the icons while they're behind me) goes just under my
// cut-out in CapCut, and HookOrbitFront (while they're in front of me) goes just over it, so they really pass
// behind me. An icon only switches layers at the far left or right of the circle, where nothing overlaps me.
//
// Everything is a setting (ORBIT below, or --props on the command line): the icons, the timing and the circle.
// Put the icons in public/icons/ (real app icons, never stand-ins: tools/app_icons.py makes them), set `start`
// from the hook's word onsets in the cut plan, and set the circle's centre and size from a still of my footage.
//
// The motion: each icon follows one continuous path (out, round, back), never stop-start. They travel as one group
// on one shared speed curve, so they never bunch up, and leave and come back one at a time, evenly spaced, in the
// same order. The circle can ease almost to a stop while the icons are spread across my front, where they can be
// seen, and an icon hurries while it's behind me, where it can't.
import React from 'react';
import {AbsoluteFill, Img, staticFile, useCurrentFrame} from 'remotion';
import type {CalculateMetadataFunction} from 'remotion';
import {CameraMotionBlur} from '@remotion/motion-blur';
import {FPS, SNAP, tw} from './kit';

// Angles on the circle: 0 is straight in front of me (the bottom of the ellipse), 90 the right of the frame, 180
// straight behind me, 270 the left of the frame. Icons travel 0 -> 90 -> 180 -> 270.
export type OrbitIcon = {file: string; size?: number};
export type OrbitProps = {
	icons: OrbitIcon[]; // file names in public/icons/, in the order they come out; size in px (default 124)
	start: number; // seconds: the first icon sets off (just before the word it belongs to)
	step: number; // seconds between icons, setting off and coming back
	travel: number; // seconds each icon takes to come out to the circle, and the same to go back
	speed: number; // degrees a second round the circle
	cruise: number; // share of `speed` while the circle eases almost to a stop (1 = it never slows)
	slowFrom: number; // seconds: it starts easing down
	slowUntil: number; // seconds: it starts picking up again
	behindSpeed: number; // degrees a second while an icon is behind me
	returnAt: number; // degrees round the circle where each icon heads back (below 360: they circle once)
	startAngle: number | null; // degrees where each icon joins the circle; null centres the group in front of me while it's slow
	centre: {x: number; y: number}; // the circle's centre on the 1080 x 1920 frame, round my waist
	radius: {x: number; y: number}; // half its width and half its height (a flat ellipse reads as a circle seen from the front)
	from: {x: number; y: number}; // where the icons come from and go back to (here, just below the frame)
	check: boolean; // a green tick pops on each icon as it first crosses in front of me
};

// The settings for my video. Placeholder icon names: put my own files in public/icons/ and list them here.
export const ORBIT: OrbitProps = {
	icons: [{file: 'icon-1.png'}, {file: 'icon-2.png'}, {file: 'icon-3.png'}, {file: 'icon-4.png'}, {file: 'icon-5.png'}],
	start: 0.1,
	step: 0.2,
	travel: 0.6,
	speed: 170,
	cruise: 0.08,
	slowFrom: 0.6,
	slowUntil: 1.6,
	behindSpeed: 480,
	returnAt: 280,
	startAngle: null,
	centre: {x: 540, y: 1250},
	radius: {x: 345, y: 125},
	from: {x: 540, y: 2060},
	check: false,
};

const DT = 1 / 600; // the paths are worked out in steps of 1/600 s
const MAX_T = 20; // seconds: an icon that never reaches returnAt goes back here
const EASE_LEN = 0.4; // every change of speed takes 0.4 s, so nothing jerks
const BEHIND_ZONE = [85, 230]; // where on the circle the hurry starts, and where it eases off again
const BEHIND_EASE = 40; // degrees each of those changes takes
const rad = (d: number) => (d * Math.PI) / 180;
// smootherstep: zero speed at both ends, no kinks
const smooth = (x: number) => {
	const t = Math.min(1, Math.max(0, x));
	return t * t * t * (t * (6 * t - 15) + 10);
};

type Paths = {angle: Float64Array[]; launch: number[]; back: number[]; checkAt: number[]; end: number};
const cache = new Map<string, Paths>();

// Every icon's angle over time, and when it sets off, crosses my front and heads back.
const paths = (p: OrbitProps): Paths => {
	const key = JSON.stringify(p);
	const hit = cache.get(key);
	if (hit) return hit;
	const steps = Math.round(MAX_T / DT);
	const gap = p.speed * p.step; // degrees between icons, so each one joins the circle at the same spot
	// the shared speed curve: how far the circle has turned by each step
	const pace = (t: number) => {
		if (t < p.start) return 0;
		const slow = smooth((t - p.slowFrom) / EASE_LEN) * (1 - smooth((t - p.slowUntil) / EASE_LEN));
		return p.speed * (1 - (1 - p.cruise) * slow);
	};
	const turned = new Float64Array(steps + 1);
	for (let j = 1; j <= steps; j++) turned[j] = turned[j - 1] + pace((j - 1) * DT) * DT;
	const middle = Math.min(steps, Math.round((p.slowFrom + EASE_LEN + p.slowUntil) / 2 / DT));
	const a0 = p.startAngle ?? (gap * (p.icons.length - 1)) / 2 - turned[middle];
	// the hurry behind me: only once an icon has set off, so each still joins the circle at the same spot
	const boost = (a: number) => {
		const m = ((a % 360) + 360) % 360;
		const behind = smooth((m - BEHIND_ZONE[0]) / BEHIND_EASE) * (1 - smooth((m - BEHIND_ZONE[1]) / BEHIND_EASE));
		return 1 + (p.behindSpeed / p.speed - 1) * behind;
	};
	const launch = p.icons.map((_, i) => p.start + p.step * i);
	const angle = p.icons.map((_, i) => {
		const tab = new Float64Array(steps + 1);
		let a = a0 - gap * i;
		for (let j = 0; j <= steps; j++) {
			tab[j] = a;
			if (j < steps) a += (turned[j + 1] - turned[j]) * (j * DT >= launch[i] ? boost(a) : 1);
		}
		return tab;
	});
	const back = angle.map((tab, i) => {
		for (let j = Math.ceil(launch[i] / DT); j <= steps; j++) if (tab[j] >= p.returnAt) return j * DT;
		return MAX_T;
	});
	const checkAt = angle.map((tab, i) => {
		const j0 = Math.min(steps, Math.ceil(launch[i] / DT));
		const front = 360 * Math.ceil(tab[j0] / 360); // the next time it's straight in front of me
		for (let j = j0; j <= steps && j * DT < back[i]; j++) if (tab[j] >= front) return j * DT;
		return launch[i] + 0.7 * p.travel;
	});
	const end = Math.max(0.1, ...back.map((b) => b + p.travel));
	const out = {angle, launch, back, checkAt, end};
	cache.set(key, out);
	return out;
};

// When each icon sets off and heads back, for timing sounds to them. Seconds.
export const orbitTimes = (p: OrbitProps) => {
	const {launch, back, end} = paths(p);
	return {launch, back, end};
};
// The compositions last until the last icon is back.
export const orbitMetadata: CalculateMetadataFunction<OrbitProps> = ({props}) => ({
	durationInFrames: Math.ceil(paths(props).end * FPS) + 1,
});

const place = (p: OrbitProps, i: number, t: number) => {
	const P = paths(p);
	const out = t - P.launch[i];
	const down = P.back[i];
	if (out <= 0 || t >= down + p.travel) return null;
	const k = smooth(out / p.travel) * (1 - smooth((t - down) / p.travel)); // 0 at the start point, 1 on the circle
	const f = Math.min(P.angle[i].length - 2, Math.max(0, t / DT));
	const j = Math.floor(f);
	const a = P.angle[i][j] + (P.angle[i][j + 1] - P.angle[i][j]) * (f - j);
	const cx = p.from.x + (p.centre.x - p.from.x) * k;
	const cy = p.from.y + (p.centre.y - p.from.y) * k;
	const z = Math.cos(rad(a)); // 1 in front of me, -1 behind
	const depth = 0.68 + 0.32 * ((z + 1) / 2);
	return {
		x: cx + p.radius.x * k * Math.sin(rad(a)),
		y: cy + p.radius.y * k * Math.cos(rad(a)),
		z,
		front: z >= 0,
		s: (0.32 + 0.68 * k) * depth,
		check: p.check ? tw(t * FPS, P.checkAt[i], 0.18, SNAP) : 0,
		dim: 0.82 + 0.18 * ((z + 1) / 2),
	};
};

const Check: React.FC<{p: number; size: number}> = ({p, size}) => {
	if (p <= 0) return null;
	const d = (48 * size) / 124;
	return (
		<div
			style={{
				position: 'absolute', right: -d * 0.3, top: -d * 0.3, width: d, height: d, borderRadius: d / 2, background: '#34C759',
				border: `${(d * 0.073).toFixed(2)}px solid #fff`, boxShadow: '0 4px 10px rgba(0,0,0,.28)', display: 'flex', alignItems: 'center', justifyContent: 'center',
				transform: `scale(${p.toFixed(3)})`,
			}}
		>
			<svg width={d * 0.52} height={d * 0.52} viewBox="0 0 24 24">
				<path d="M5 12.5l4.3 4.3L19 7.5" fill="none" stroke="#fff" strokeWidth={3.4} strokeLinecap="round" strokeLinejoin="round" strokeDasharray={22} strokeDashoffset={22 * (1 - Math.min(1, p * 1.3))} />
			</svg>
		</div>
	);
};

const Icons: React.FC<{settings: OrbitProps; layer: 'front' | 'back'}> = ({settings, layer}) => {
	const frame = useCurrentFrame();
	const t = frame / FPS;
	const items = settings.icons
		.map((icon, i) => ({icon, i, at: place(settings, i, t)}))
		.filter((o) => o.at !== null && o.at.front === (layer === 'front'));
	items.sort((a, b) => a.at!.z - b.at!.z); // nearer icons on top
	return (
		<AbsoluteFill>
			{items.map(({icon, i, at}) => {
				const size = icon.size ?? 124;
				return (
					<div
						key={i}
						style={{
							position: 'absolute', left: at!.x - size / 2, top: at!.y - size / 2, width: size, height: size,
							transform: `scale(${at!.s.toFixed(4)})`, filter: `brightness(${at!.dim.toFixed(3)}) drop-shadow(0 10px 16px rgba(0,0,0,.26))`,
						}}
					>
						<Img src={staticFile(`icons/${icon.file}`)} style={{width: size, height: size, objectFit: 'contain'}} />
						<Check p={at!.check} size={size} />
					</div>
				);
			})}
		</AbsoluteFill>
	);
};

// Motion blur, since the icons travel.
const Blurred: React.FC<{settings: OrbitProps; layer: 'front' | 'back'}> = ({settings, layer}) => (
	<CameraMotionBlur shutterAngle={160} samples={6}>
		<Icons settings={settings} layer={layer} />
	</CameraMotionBlur>
);
export const HookOrbitFront: React.FC<OrbitProps> = (props) => <Blurred settings={props} layer="front" />;
export const HookOrbitBack: React.FC<OrbitProps> = (props) => <Blurred settings={props} layer="back" />;
