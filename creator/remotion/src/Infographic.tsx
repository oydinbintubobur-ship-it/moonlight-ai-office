import React from 'react';
import {AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';

// ТЕСТ МАЪЛУМОТ: бу рақамлар намуна, ҳақиқий статистика эмас.
const DATA = [
  {label: 'Намуна A', value: 35, color: '#7cf0c9'},
  {label: 'Намуна B', value: 58, color: '#ffd93d'},
  {label: 'Намуна C', value: 82, color: '#ff7b9c'},
  {label: 'Намуна D', value: 96, color: '#9fb4ff'},
];
const FONT = 'Arial, "Segoe UI", sans-serif';

export const Infographic: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const bg = interpolate(frame, [0, 300], [0, 1]);
  const titleIn = spring({frame, fps, config: {damping: 12}});
  return (
    <AbsoluteFill style={{background: `linear-gradient(${160 + bg * 30}deg, #0a1030, #3b2a7a)`, fontFamily: FONT, color: 'white'}}>
      <div style={{position: 'absolute', top: 150, width: '100%', textAlign: 'center', transform: `scale(${titleIn})`, fontSize: 78, fontWeight: 800, padding: '0 70px', boxSizing: 'border-box'}}>
        Инфографика: чизиқли ўсиш
      </div>
      <div style={{position: 'absolute', top: 440, width: '100%', textAlign: 'center', fontSize: 40, color: '#cdd3ff', opacity: interpolate(frame, [20, 40], [0, 1], {extrapolateRight: 'clamp'})}}>
        ТЕСТ МАЪЛУМОТ · намуна рақамлар
      </div>
      {DATA.map((d, i) => {
        const start = 50 + i * 25;
        const p = interpolate(frame, [start, start + 55], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
        const barH = 900 * (d.value / 100) * p;
        const x = 110 + i * 220;
        return (
          <React.Fragment key={d.label}>
            <div style={{position: 'absolute', left: x, bottom: 330, width: 170, height: barH, background: d.color, borderRadius: '24px 24px 8px 8px'}} />
            <div style={{position: 'absolute', left: x, bottom: 330 + barH + 14, width: 170, textAlign: 'center', fontSize: 52, fontWeight: 800}}>
              {Math.round(d.value * p)}
            </div>
            <div style={{position: 'absolute', left: x - 10, bottom: 260, width: 190, textAlign: 'center', fontSize: 34, color: '#e6e9ff'}}>
              {d.label}
            </div>
          </React.Fragment>
        );
      })}
      <div style={{position: 'absolute', bottom: 110, width: '100%', textAlign: 'center', fontSize: 40, opacity: interpolate(frame, [230, 260], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})}}>
        Moonlight AI
      </div>
    </AbsoluteFill>
  );
};
