import React from 'react';
import {AbsoluteFill, Easing, Sequence, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';

// Uslubli Reels: variant = "cartoon" (2D multfilm) | "3d" (CSS 3D: perspektiva, chuqurlik, aylanuvchi kub).
// Matn va ranglar props orqali (o'quvchining style_profile'idan). Hammasi lokal render, pullik xizmatsiz.
const F = 'Arial, "Segoe UI", sans-serif';
const FPS = 30;
const s2f = (s: number) => Math.round(s * FPS);
export type Palette = {bg1: string; bg2: string; accent: string; ink: string};
export type StyleProps = {variant: 'cartoon' | '3d'; hook: string; points: {title: string; text: string}[]; cta: string; brand: string; palette: Palette};
export const styleDefaults: StyleProps = {
  variant: 'cartoon', hook: 'AI biznesingizga qanday yordam beradi?',
  points: [{title: 'Vaqt', text: 'Takroriy ishlarni AI qiladi'}, {title: "G'oya", text: "Kontent g'oyalari soniyalarda"}, {title: 'Mijoz', text: 'Savollarga tez javob'}],
  cta: 'Bugun boshlang', brand: 'AI Office', palette: {bg1: '#ffd93d', bg2: '#ff7b9c', accent: '#2b2bd9', ink: '#1a1a2e'},
};
const fs = (t: string, big: number) => (t.length <= 24 ? big : t.length <= 40 ? big * 0.8 : t.length <= 60 ? big * 0.64 : big * 0.52);
const sp = (f: number, d = 0, damping = 11, stiffness = 140) => spring({frame: f - d, fps: FPS, config: {damping, stiffness}});

type Slide = {kind: 'hook' | 'point' | 'cta'; n?: number; title?: string; text: string};

/* ---------------- CARTOON ---------------- */
const Mascot: React.FC<{p: Palette; talk: boolean}> = ({p, talk}) => {
  const f = useCurrentFrame();
  const bounce = Math.abs(Math.sin(f / 7)) * 40;
  const blink = f % 90 < 5 ? 0.1 : 1;
  const mouth = talk ? 18 + Math.abs(Math.sin(f / 3)) * 34 : 22;
  const ent = sp(f, 0, 9, 110);
  return (
    <div style={{position: 'absolute', left: 340, top: 1010 - bounce, width: 400, height: 460, transform: `scale(${ent})`, transformOrigin: '50% 100%'}}>
      <div style={{position: 'absolute', left: 90, top: 330, width: 220, height: 110, borderRadius: '110px 110px 40px 40px', background: p.accent, border: `10px solid ${p.ink}`}} />
      <div style={{position: 'absolute', left: 0, top: 0, width: 400, height: 380, borderRadius: '50%', background: '#fff3d6', border: `12px solid ${p.ink}`}}>
        {[110, 250].map((x) => <div key={x} style={{position: 'absolute', left: x, top: 120, width: 44, height: 64 * blink, borderRadius: '50%', background: p.ink}} />)}
        <div style={{position: 'absolute', left: 60, top: 220, width: 50, height: 30, borderRadius: '50%', background: p.bg2, opacity: 0.7}} />
        <div style={{position: 'absolute', left: 290, top: 220, width: 50, height: 30, borderRadius: '50%', background: p.bg2, opacity: 0.7}} />
        <div style={{position: 'absolute', left: 160, top: 250, width: 80, height: mouth, borderRadius: '0 0 80px 80px', background: p.ink}} />
      </div>
    </div>
  );
};
const CartoonSlide: React.FC<{s: Slide; p: Palette}> = ({s, p}) => {
  const f = useCurrentFrame();
  const b = sp(f, 4, 8, 120);
  return (
    <AbsoluteFill>
      <div style={{position: 'absolute', left: 70, top: 300, width: 940, minHeight: 560, borderRadius: 70, background: 'white', border: `14px solid ${p.ink}`, boxShadow: `18px 18px 0 ${p.ink}`, padding: '60px 56px', boxSizing: 'border-box', transform: `scale(${b}) rotate(${(1 - b) * -6}deg)`, fontFamily: F, color: p.ink}}>
        {s.kind === 'point' && <div style={{display: 'inline-block', background: p.accent, color: 'white', borderRadius: 40, padding: '8px 36px', fontSize: 64, fontWeight: 900, marginBottom: 24}}>{s.n}. {s.title}</div>}
        <div style={{fontSize: fs(s.text, s.kind === 'hook' ? 100 : 82), fontWeight: 900, lineHeight: 1.12}}>{s.text}</div>
      </div>
      <div style={{position: 'absolute', left: 250, top: 850, width: 0, height: 0, borderLeft: '50px solid transparent', borderRight: '50px solid transparent', borderTop: `110px solid ${p.ink}`}} />
      <Mascot p={p} talk={f < 70} />
    </AbsoluteFill>
  );
};
const CartoonBg: React.FC<{p: Palette}> = ({p}) => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{background: `linear-gradient(160deg, ${p.bg1}, ${p.bg2})`}}>
      {Array.from({length: 16}, (_, i) => <div key={i} style={{position: 'absolute', left: (i * 211) % 1080, top: ((i * 317 + f * (2 + (i % 3))) % 2100) - 100, fontSize: 60 + (i % 3) * 24, color: p.ink, opacity: 0.18, transform: `rotate(${f * 2 + i * 30}deg)`}}>★</div>)}
    </AbsoluteFill>
  );
};

/* ---------------- 3D (CSS 3D) ---------------- */
const Cube: React.FC<{p: Palette}> = ({p}) => {
  const f = useCurrentFrame();
  const S = 260;
  const faces = [`rotateY(0deg)`, `rotateY(90deg)`, `rotateY(180deg)`, `rotateY(-90deg)`, `rotateX(90deg)`, `rotateX(-90deg)`];
  return (
    <div style={{position: 'absolute', left: 540 - S / 2, top: 360, width: S, height: S, transformStyle: 'preserve-3d', transform: `translateZ(-130px) rotateX(${-24 + Math.sin(f / 25) * 8}deg) rotateY(${f * 2.4}deg)`}}>
      {faces.map((t, i) => <div key={i} style={{position: 'absolute', inset: 0, background: i % 2 ? p.accent : p.bg2, opacity: 0.92, border: '6px solid rgba(255,255,255,0.8)', transform: `${t} translateZ(${S / 2}px)`, boxShadow: 'inset 0 0 60px rgba(0,0,0,0.35)'}} />)}
    </div>
  );
};
const D3Slide: React.FC<{s: Slide; p: Palette}> = ({s, p}) => {
  const f = useCurrentFrame();
  const e = sp(f, 0, 14, 90);
  const rot = interpolate(e, [0, 1], [-70, -12]) + Math.sin(f / 30) * 4;
  return (
    <AbsoluteFill style={{perspective: 1400, perspectiveOrigin: '50% 40%'}}>
      <Cube p={p} />
      <div style={{position: 'absolute', left: 90, top: 760, width: 900, minHeight: 620, transformStyle: 'preserve-3d', transform: `rotateY(${rot}deg) rotateX(8deg) translateZ(${e * 60}px)`}}>
        <div style={{position: 'absolute', inset: 0, transform: 'translateZ(-50px)', borderRadius: 50, background: 'rgba(0,0,0,0.45)', filter: 'blur(26px)'}} />
        <div style={{position: 'absolute', inset: 0, borderRadius: 50, background: `linear-gradient(145deg, rgba(255,255,255,0.22), rgba(255,255,255,0.06))`, border: '3px solid rgba(255,255,255,0.45)', boxShadow: `0 0 0 14px ${p.accent}55, 0 40px 90px rgba(0,0,0,0.55)`, padding: '56px 56px', boxSizing: 'border-box', fontFamily: F, color: 'white'}}>
          {s.kind === 'point' && <div style={{fontSize: 60, fontWeight: 900, color: p.bg1, marginBottom: 22, transform: 'translateZ(40px)'}}>{s.n}. {s.title}</div>}
          <div style={{fontSize: fs(s.text, s.kind === 'hook' ? 100 : 80), fontWeight: 900, lineHeight: 1.12, textShadow: '0 10px 30px rgba(0,0,0,0.6)', transform: 'translateZ(60px)'}}>{s.text}</div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
const D3Bg: React.FC<{p: Palette}> = ({p}) => {
  const f = useCurrentFrame();
  return <AbsoluteFill style={{background: `radial-gradient(circle at 50% ${30 + Math.sin(f / 40) * 6}%, ${p.accent}, ${p.ink} 75%)`}} />;
};

export const STYLE_FRAMES = 450;
export const StyleReel: React.FC<StyleProps> = (props) => {
  const f = useCurrentFrame();
  const {variant, hook, points, cta, brand, palette} = {...styleDefaults, ...props};
  const slides: Slide[] = [{kind: 'hook', text: hook}, ...points.slice(0, 3).map((q, i) => ({kind: 'point' as const, n: i + 1, title: q.title, text: q.text})), {kind: 'cta', text: cta}];
  const times: [number, number][] = [[0, 3.8], [3.6, 6.7], [6.5, 9.6], [9.4, 12.5], [12.2, 15]];
  const Bg = variant === '3d' ? D3Bg : CartoonBg;
  const Sl = variant === '3d' ? D3Slide : CartoonSlide;
  const ink = variant === '3d' ? 'white' : palette.ink;
  return (
    <AbsoluteFill style={{fontFamily: F}}>
      <Bg p={palette} />
      {slides.map((s, i) => {
        const dur = s2f(times[i][1] - times[i][0]);
        const o = interpolate(f - s2f(times[i][0]), [0, 6, dur - 6, dur], [0, 1, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
        return <Sequence key={i} from={s2f(times[i][0])} durationInFrames={dur}><AbsoluteFill style={{opacity: o}}><Sl s={s} p={palette} /></AbsoluteFill></Sequence>;
      })}
      <div style={{position: 'absolute', top: 110, left: 60, right: 60, height: 12, borderRadius: 6, background: 'rgba(255,255,255,0.35)'}}><div style={{width: `${(f / STYLE_FRAMES) * 100}%`, height: '100%', borderRadius: 6, background: variant === '3d' ? palette.bg1 : palette.ink}} /></div>
      <div style={{position: 'absolute', top: 145, left: 60, fontFamily: F, fontWeight: 900, fontSize: 40, color: ink}}>{brand}</div>
    </AbsoluteFill>
  );
};
