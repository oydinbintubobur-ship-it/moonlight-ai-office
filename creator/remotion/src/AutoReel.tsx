import React from 'react';
import {AbsoluteFill, Easing, Sequence, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';

// AI Creator: параметрик Reels (ҳук + 3 та фикр + CTA). Матнни AI ёзади (props), дизайн шу ерда.
const F = 'Arial, "Segoe UI", sans-serif';
const C = {mint: '#7cf0c9', yellow: '#ffd93d', pink: '#ff7b9c', blue: '#9fb4ff', navy: '#0a1030'};
const ACC = [C.mint, C.yellow, C.pink];
const FPS = 30;
const s2f = (s: number) => Math.round(s * FPS);

export type Point = {title: string; text: string};
export type AutoProps = {hook: string; points: Point[]; cta: string; brand: string};
export const autoDefaults: AutoProps = {
  hook: 'AI бизнесингизга қандай ёрдам беради?',
  points: [{title: 'Вақт', text: 'Такрорий ишларни AI қилади'}, {title: 'Ғоя', text: 'Контент ғоялари секундларда'}, {title: 'Мижоз', text: 'Саволларга тез жавоб'}],
  cta: 'Ўрганишни бугун бошланг',
  brand: 'Moonlight AI',
};

const fs = (t: string, big: number) => (t.length <= 28 ? big : t.length <= 48 ? big * 0.82 : t.length <= 70 ? big * 0.68 : big * 0.56);

const useSp = (delay = 0, damping = 12, stiffness = 130) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  return spring({frame: f - delay, fps, config: {damping, stiffness}});
};

const Scene: React.FC<{dur: number; children: React.ReactNode}> = ({dur, children}) => {
  const f = useCurrentFrame();
  const o = interpolate(f, [0, 8, dur - 8, dur], [0, 1, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const sc = interpolate(f, [0, 10], [0.94, 1], {extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  return <AbsoluteFill style={{opacity: o, transform: `scale(${sc})`}}>{children}</AbsoluteFill>;
};

const Background: React.FC<{total: number}> = ({total}) => {
  const f = useCurrentFrame();
  const hue = interpolate(f, [0, total], [0, 1]);
  const dots = Array.from({length: 22}, (_, i) => {
    const x = (i * 163) % 1080;
    const sp = 0.6 + (i % 5) * 0.35;
    const y = 1920 - ((i * 211 + f * sp * 2.2) % 2000);
    const r = 6 + (i % 4) * 5;
    return <div key={i} style={{position: 'absolute', left: x, top: y, width: r, height: r, borderRadius: '50%', background: [C.mint, C.yellow, C.pink, C.blue][i % 4], opacity: 0.25}} />;
  });
  return <AbsoluteFill style={{background: `linear-gradient(${165 + hue * 25}deg, #0a1030, #2a1f6b ${60 + hue * 20}%, #4b2a86)`}}>{dots}</AbsoluteFill>;
};

const Orb: React.FC<{size: number; top: number}> = ({size, top}) => {
  const f = useCurrentFrame();
  const o = useSp(0, 9, 90);
  return (
    <div style={{position: 'absolute', left: 540 - size / 2, top, width: size, height: size, transform: `scale(${o * (1 + 0.04 * Math.sin(f / 4))})`}}>
      <div style={{position: 'absolute', inset: 0, borderRadius: '50%', background: 'radial-gradient(circle at 35% 30%, #c9d6ff, #7a63ff 55%, #2a1f6b)', boxShadow: '0 0 120px 30px rgba(124,240,201,0.45)'}} />
      <div style={{position: 'absolute', inset: -28, borderRadius: '50%', border: '8px dashed rgba(255,255,255,0.45)', transform: `rotate(${f * 2}deg)`}} />
      <div style={{position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'white', fontFamily: F, fontWeight: 900, fontSize: size * 0.45}}>AI</div>
    </div>
  );
};

const Hook: React.FC<{text: string}> = ({text}) => {
  const f = useCurrentFrame();
  const words = text.split(/\s+/);
  const size = fs(text, 104);
  return (
    <AbsoluteFill>
      <Orb size={360} top={380} />
      <div style={{position: 'absolute', top: 860, width: '100%', padding: '0 70px', boxSizing: 'border-box', display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: '8px 22px', fontFamily: F, fontWeight: 900, lineHeight: 1.08}}>
        {words.map((w, i) => {
          const p = spring({frame: f - 6 - i * 4, fps: FPS, config: {damping: 10, stiffness: 160}});
          const last = i >= words.length - 2;
          return <span key={i} style={{display: 'inline-block', opacity: Math.min(1, p * 1.5), transform: `translateY(${(1 - p) * 70}px) scale(${0.7 + 0.3 * p})`, fontSize: size, color: last ? C.yellow : 'white', textShadow: '0 8px 30px rgba(0,0,0,0.45)'}}>{w}</span>;
        })}
      </div>
    </AbsoluteFill>
  );
};

const PointScene: React.FC<{n: number; p: Point}> = ({n, p}) => {
  const f = useCurrentFrame();
  const card = useSp(0);
  const badge = useSp(6, 7, 150);
  const t1 = useSp(14, 10, 120);
  const t2 = useSp(24, 10, 120);
  const acc = ACC[(n - 1) % 3];
  const line = interpolate(f, [10, 40], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  return (
    <AbsoluteFill>
      <div style={{position: 'absolute', left: 90, top: 430, width: 900, height: 900, borderRadius: 56, background: 'rgba(18,22,58,0.88)', border: '3px solid rgba(255,255,255,0.18)', transform: `scale(${card}) translateY(${(1 - card) * 60}px)`, boxShadow: '0 30px 80px rgba(0,0,0,0.45)'}}>
        <div style={{position: 'absolute', left: 60, top: 60, width: 150, height: 150, borderRadius: '50%', background: acc, color: C.navy, fontFamily: F, fontWeight: 900, fontSize: 100, display: 'flex', alignItems: 'center', justifyContent: 'center', transform: `scale(${badge})`}}>{n}</div>
        <div style={{position: 'absolute', left: 60, right: 60, top: 270, fontFamily: F, fontWeight: 900, fontSize: fs(p.title, 96), color: acc, opacity: t1, transform: `translateY(${(1 - t1) * 40}px)`}}>{p.title}</div>
        <div style={{position: 'absolute', left: 60, top: 400, width: 780 * line, height: 10, borderRadius: 5, background: acc}} />
        <div style={{position: 'absolute', left: 60, right: 60, top: 450, fontFamily: F, fontWeight: 800, fontSize: fs(p.text, 78), lineHeight: 1.18, color: 'white', opacity: t2, transform: `translateY(${(1 - t2) * 40}px)`}}>{p.text}</div>
      </div>
      <div style={{position: 'absolute', top: 1380, width: '100%', display: 'flex', justifyContent: 'center', gap: 22}}>
        {[1, 2, 3].map((i) => <div key={i} style={{width: i === n ? 70 : 26, height: 26, borderRadius: 13, background: i === n ? acc : 'rgba(255,255,255,0.3)'}} />)}
      </div>
    </AbsoluteFill>
  );
};

const Finale: React.FC<{cta: string; brand: string}> = ({cta, brand}) => {
  const f = useCurrentFrame();
  const t1 = useSp(14, 10, 120);
  const t2 = useSp(28, 10, 120);
  const burst = Array.from({length: 14}, (_, i) => {
    const a = (i / 14) * Math.PI * 2;
    const r = interpolate(f, [0, 40], [0, 360 + (i % 3) * 60], {extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
    return <div key={i} style={{position: 'absolute', left: 540 + Math.cos(a) * r - 10, top: 700 + Math.sin(a) * r - 10, width: 20, height: 20, borderRadius: '50%', background: [C.mint, C.yellow, C.pink, C.blue][i % 4], opacity: interpolate(f, [0, 10, 50], [0, 1, 0.2], {extrapolateRight: 'clamp'})}} />;
  });
  return (
    <AbsoluteFill>
      {burst}
      <Orb size={420} top={490} />
      <div style={{position: 'absolute', top: 1010, width: '100%', padding: '0 70px', boxSizing: 'border-box', textAlign: 'center', fontFamily: F, fontWeight: 900, fontSize: fs(cta, 86), color: 'white', transform: `translateY(${(1 - t1) * 60}px)`, opacity: t1, textShadow: '0 8px 30px rgba(0,0,0,0.45)'}}>{cta}</div>
      <div style={{position: 'absolute', top: 1260, width: '100%', textAlign: 'center', fontFamily: F, fontWeight: 800, fontSize: 56, color: C.mint, opacity: t2, transform: `translateY(${(1 - t2) * 40}px)`}}>{brand}</div>
    </AbsoluteFill>
  );
};

export const AUTO_FRAMES = 450;
export const AutoReel: React.FC<AutoProps> = (props) => {
  const f = useCurrentFrame();
  const {hook, points, cta, brand} = {...autoDefaults, ...props};
  const pts = (points && points.length ? points : autoDefaults.points).slice(0, 3);
  const sc = (a: number, b: number, el: React.ReactNode) => (
    <Sequence from={s2f(a)} durationInFrames={s2f(b - a)}>
      <Scene dur={s2f(b - a)}>{el}</Scene>
    </Sequence>
  );
  return (
    <AbsoluteFill style={{fontFamily: F}}>
      <Background total={AUTO_FRAMES} />
      {sc(0, 3.8, <Hook text={hook} />)}
      {pts.map((p, i) => sc(3.6 + i * 2.9, 6.7 + i * 2.9, <PointScene key={i} n={i + 1} p={p} />))}
      {sc(12.2, 15, <Finale cta={cta} brand={brand} />)}
      <div style={{position: 'absolute', top: 120, left: 60, right: 60, height: 10, borderRadius: 5, background: 'rgba(255,255,255,0.2)'}}>
        <div style={{width: `${(f / AUTO_FRAMES) * 100}%`, height: '100%', borderRadius: 5, background: C.mint}} />
      </div>
      <div style={{position: 'absolute', top: 150, left: 60, fontFamily: F, fontWeight: 800, fontSize: 38, color: 'rgba(255,255,255,0.85)'}}>{brand}</div>
    </AbsoluteFill>
  );
};
