import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';

const WORDS = ['Ғоя', 'ва', 'AI', 'видео'];
const FONT = 'Arial, "Segoe UI", sans-serif';

export const MotionTitle: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const rot = interpolate(frame, [0, 240], [0, 360]);
  return (
    <AbsoluteFill style={{background: '#12163a', fontFamily: FONT, color: 'white', overflow: 'hidden'}}>
      {[0, 1, 2].map((k) => (
        <div key={k} style={{position: 'absolute', left: 540 - 260 - k * 70, top: 960 - 260 - k * 70, width: 520 + k * 140, height: 520 + k * 140, borderRadius: '50%', border: `10px solid ${['#7cf0c9', '#ffd93d', '#ff7b9c'][k]}`, opacity: 0.35, transform: `rotate(${rot * (k % 2 ? -1 : 1)}deg) scale(${1 + 0.05 * Math.sin(frame / 12 + k)})`}} />
      ))}
      <div style={{position: 'absolute', top: 700, width: '100%', textAlign: 'center'}}>
        {WORDS.map((w, i) => {
          const s = spring({frame: frame - i * 12, fps, config: {damping: 10, stiffness: 120}});
          return (
            <div key={w} style={{fontSize: 130, fontWeight: 900, lineHeight: 1.15, opacity: s, transform: `translateY(${(1 - s) * 120}px) scale(${0.6 + 0.4 * s})`}}>
              {w}
            </div>
          );
        })}
      </div>
      <div style={{position: 'absolute', bottom: 120, width: '100%', textAlign: 'center', fontSize: 42, color: '#cdd3ff', opacity: interpolate(frame, [150, 180], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})}}>
        Moonlight AI
      </div>
    </AbsoluteFill>
  );
};
