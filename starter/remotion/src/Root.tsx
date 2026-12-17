import React from 'react';
import {Composition} from 'remotion';
import {Example, EXAMPLE_FRAMES} from './Example';
import {HookOrbitBack, HookOrbitFront, ORBIT, orbitMetadata} from './HookOrbit';

// My overlays: vertical, transparent, 30 fps. Each one goes over my footage in CapCut as its own layer.
// Register every new overlay here with its own id; the id is the name the render command uses.
export const RemotionRoot: React.FC = () => (
	<>
		<Composition id="Example" component={Example} durationInFrames={EXAMPLE_FRAMES} fps={30} width={1080} height={1920} />
		{/* The opening example: the back layer goes under my cut-out, the front layer over it. Their length comes
		    from the settings (orbitMetadata), so durationInFrames here is only a starting value. */}
		<Composition id="HookOrbitBack" component={HookOrbitBack} defaultProps={ORBIT} calculateMetadata={orbitMetadata} durationInFrames={150} fps={30} width={1080} height={1920} />
		<Composition id="HookOrbitFront" component={HookOrbitFront} defaultProps={ORBIT} calculateMetadata={orbitMetadata} durationInFrames={150} fps={30} width={1080} height={1920} />
	</>
);
