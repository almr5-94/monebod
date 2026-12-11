import React, { useEffect, useRef } from 'react';
import { AbsoluteFill, Easing, interpolate, useCurrentFrame } from 'remotion';
import { ACT_MANIFESTS } from '../config/timelineRegistry';
import { EditorialSubtitle } from '../engine/subtitleEngine';

const VOCAB = [
  'which', 'near', 'evening', 'over', 'write', 'machine', 'end', 'this', 'where', 'snow',
  'maybe', 'rain', 'window', 'every', 'reason', 'there', 'night', 'under', 'light', 'road',
  'at', 'but', 'how', 'why',
];
const TOKENS = ['The', 'animal', "didn't", 'cross', 'the', 'street', 'because', 'it', 'was', 'too', 'tired'];
const ARCS = [
  { from: 7, to: 1, w: 0.78, color: '#F5B971', h: -215 }, // it -> animal
  { from: 7, to: 10, w: 0.54, color: '#7DD3FC', h: -140 }, // it -> tired
  { from: 7, to: 3, w: 0.21, color: '#A78BFA', h: -105 }, // it -> cross
];

export function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const BG_WORDS = (() => {
  const rng = mulberry32(58042017);
  return Array.from({ length: 110 }, (_, i) => {
    const x = rng() * 1920;
    const rawY = rng() * 1080;
    const y =
      rawY > 470 && rawY < 610 && x > 140 && x < 1780
        ? rawY < 540
          ? rawY - 135
          : rawY + 135
        : rawY;
    return {
      text: VOCAB[i % VOCAB.length],
      x,
      y,
      depth: 0.4 + rng() * 0.9,
      alpha: 0.05 + rng() * 0.14,
      speed: (rng() - 0.5) * 0.35,
    };
  });
})();

/**
 * 11-token transformer self-attention canvas visualization with quadratic Bezier
 * attention arcs, mulberry32-seeded background vocabulary void, and editorial subtitles (§6.5).
 */
export const Act04_SelfAttention: React.FC<{ localFrame?: number }> = ({ localFrame = 0 }) => {
  const ref = useRef<HTMLCanvasElement | null>(null);
  const meta = ACT_MANIFESTS.find((a) => a.id === 'act04_self_attention')!;

  useEffect(() => {
    const ctx = ref.current?.getContext('2d');
    if (!ctx) return;
    const W = 1920;
    const H = 1080;
    ctx.fillStyle = '#05070E';
    ctx.fillRect(0, 0, W, H);

    const spot = ctx.createRadialGradient(W * 0.52, H * 0.52, 60, W * 0.52, H * 0.52, 920);
    spot.addColorStop(0, 'rgba(30,44,78,0.34)');
    spot.addColorStop(1, 'rgba(5,7,14,0)');
    ctx.fillStyle = spot;
    ctx.fillRect(0, 0, W, H);

    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    for (const w of BG_WORDS) {
      const wx = (((w.x + localFrame * w.speed) % W) + W) % W;
      const a = Math.max(
        0.02,
        w.alpha * (1.15 - (Math.hypot(wx - W * 0.5, w.y - H * 0.5) / 960) * 0.75)
      );
      ctx.font = `400 ${Math.round(14 + w.depth * 8)}px "JetBrains Mono",monospace`;
      ctx.fillStyle = `rgba(176,196,232,${a.toFixed(3)})`;
      ctx.fillText(w.text, wx, w.y);
    }

    const attn = interpolate(localFrame, [320, 430], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    });
    const cy = 538;
    const step = 1500 / (TOKENS.length - 1);
    const pos = TOKENS.map((_, i) => ({ x: 210 + i * step, y: cy }));

    if (attn > 0.001) {
      for (const arc of ARCS) {
        const p0 = pos[arc.from];
        const p3 = pos[arc.to];
        const mx = (p0.x + p3.x) * 0.5;
        const ky = cy + arc.h;
        ctx.save();
        ctx.beginPath();
        for (let s = 0; s <= 48; s++) {
          const t = (s / 48) * attn;
          const u = 1 - t;
          const bx = u * u * p0.x + 2 * u * t * mx + t * t * p3.x;
          const by = u * u * (p0.y - 24) + 2 * u * t * ky + t * t * (p3.y - 24);
          if (s === 0) ctx.moveTo(bx, by);
          else ctx.lineTo(bx, by);
        }
        ctx.strokeStyle = arc.color;
        ctx.lineWidth = 1.8 + arc.w * 4.2;
        ctx.shadowColor = arc.color;
        ctx.shadowBlur = 18 * arc.w;
        ctx.globalAlpha = 0.25 + 0.72 * arc.w * attn;
        ctx.stroke();
        if (attn > 0.75) {
          ctx.shadowBlur = 0;
          ctx.globalAlpha = interpolate(attn, [0.75, 1], [0, 1]);
          ctx.font = '600 17px "JetBrains Mono",monospace';
          ctx.fillStyle = arc.color;
          ctx.fillText(
            `α=${arc.w.toFixed(2)}`,
            mx,
            0.25 * (p0.y - 24) + 0.5 * ky + 0.25 * (p3.y - 24) - 14
          );
        }
        ctx.restore();
      }
    }

    TOKENS.forEach((tok, i) => {
      const rnnA = i >= 9 ? 0.88 : i >= 7 ? 0.36 : 0.14 + i * 0.018;
      const targetA = i === 7 || i === 1 ? 1.0 : i === 10 ? 0.92 : 0.32;
      const a = rnnA + (targetA - rnnA) * attn;
      const hi = (i === 1 || i === 7 || i === 10) && attn > 0.3;
      ctx.save();
      ctx.font = '500 30px "JetBrains Mono",monospace';
      ctx.fillStyle = hi
        ? `rgba(248,224,178,${a.toFixed(3)})`
        : `rgba(218,226,240,${a.toFixed(3)})`;
      if (hi || i >= 9) {
        ctx.shadowColor = hi ? 'rgba(245,185,113,0.55)' : 'rgba(200,218,255,0.35)';
        ctx.shadowBlur = 14;
      }
      ctx.fillText(tok, pos[i].x, pos[i].y);
      ctx.restore();
    });
  }, [localFrame]);

  return (
    <AbsoluteFill style={{ backgroundColor: '#05070E' }}>
      <canvas ref={ref} width={1920} height={1080} />
      <EditorialSubtitle localFrame={localFrame} cues={meta.subtitles} />
    </AbsoluteFill>
  );
};

/**
 * Remotion composition wrapper feeding deterministic current frame into Act04_SelfAttention.
 */
export const Act04SelfAttentionComposition: React.FC = () => {
  const frame = useCurrentFrame();
  return <Act04_SelfAttention localFrame={frame} />;
};
