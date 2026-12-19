import React from 'react';
import {Composition} from 'remotion';
import {Infographic} from './Infographic';
import {MotionTitle} from './MotionTitle';
import {StyleReel, STYLE_FRAMES, styleDefaults} from './StyleReel';
import {AutoReel, AUTO_FRAMES, autoDefaults} from './AutoReel';

// Ҳамма композиция 9:16 (1080x1920), 30 fps
export const Root: React.FC = () => (
  <>
    <Composition id="Infographic" component={Infographic} durationInFrames={300} fps={30} width={1080} height={1920} />
    <Composition id="MotionTitle" component={MotionTitle} durationInFrames={240} fps={30} width={1080} height={1920} />
    <Composition id="AutoReel" component={AutoReel} durationInFrames={AUTO_FRAMES} fps={30} width={1080} height={1920} defaultProps={autoDefaults} />
    <Composition id="StyleReel" component={StyleReel} durationInFrames={STYLE_FRAMES} fps={30} width={1080} height={1920} defaultProps={styleDefaults} />
  </>
);
