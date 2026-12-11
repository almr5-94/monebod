import React, { useMemo } from 'react';
import {
  AbsoluteFill,
  Audio,
  Easing,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { TransitionSeries, linearTiming } from '@remotion/transitions';
import { slide } from '@remotion/transitions/slide';
import { createTikTokStyleCaptions, Caption } from '@remotion/captions';
import { z } from 'zod';

const captionItemSchema = z.object({
  text: z.string(),
  startMs: z.number(),
  endMs: z.number(),
  timestampMs: z.number().nullable(),
  confidence: z.number().nullable(),
});

export const scene14Schema = z.object({
  sceneNumber: z.string(),
  headline: z.string(),
  browserUrl: z.string(),
  audioSrc: z.string(),
  accentColor: z.string(),
  frameColor: z.string(),
  transparentBackground: z.boolean().optional(),
  captions: z.array(captionItemSchema),
});

export type Scene14Props = z.infer<typeof scene14Schema>;

export const defaultScene14Props: Scene14Props = {
  sceneNumber: 'SCENE 14',
  headline: 'Hello!',
  browserUrl: 'studio.local/render-01',
  audioSrc: '',
  accentColor: '#2B5EA7',
  frameColor: '#D4A054',
  captions: [
    { text: 'Scene', startMs: 400, endMs: 720, timestampMs: 560, confidence: 0.99 },
    { text: ' fourteen:', startMs: 720, endMs: 1180, timestampMs: 950, confidence: 0.99 },
    { text: ' deterministic', startMs: 1220, endMs: 1850, timestampMs: 1535, confidence: 0.98 },
    { text: ' React', startMs: 1850, endMs: 2220, timestampMs: 2035, confidence: 0.99 },
    { text: ' video', startMs: 2220, endMs: 2600, timestampMs: 2410, confidence: 0.99 },
    { text: ' rendering.', startMs: 2600, endMs: 3200, timestampMs: 2900, confidence: 0.99 },
  ],
};

const ClapperboardSlate: React.FC<{ sceneNumber: string }> = ({ sceneNumber }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const stickAngle = interpolate(
    spring({
      frame: Math.max(0, frame - 12),
      fps,
      config: { damping: 14, stiffness: 220, mass: 0.6 },
    }),
    [0, 1],
    [-28, 0]
  );

  const entranceY = interpolate(
    spring({ frame, fps, config: { damping: 16, stiffness: 140 } }),
    [0, 1],
    [160, 0]
  );

  return (
    <div
      style={{
        position: 'absolute',
        left: 240,
        bottom: 165,
        width: 280,
        transform: `translateY(${entranceY}px)`,
        filter: 'drop-shadow(0 18px 28px rgba(0, 0, 0, 0.35))',
      }}
    >
      <div
        style={{
          height: 34,
          background:
            'repeating-linear-gradient(125deg, #161618 0px, #161618 22px, #F4F1EA 22px, #F4F1EA 44px)',
          borderRadius: '6px 6px 0 0',
          transformOrigin: 'left bottom',
          transform: `rotate(${stickAngle}deg)`,
          borderBottom: '3px solid #0B0B0D',
        }}
      />
      <div
        style={{
          height: 150,
          backgroundColor: '#1B1C20',
          borderRadius: '0 0 8px 8px',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          alignItems: 'center',
          border: '2px solid #2C2E35',
          fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
        }}
      >
        <span style={{ color: '#9CA3AF', fontSize: 14, letterSpacing: 3 }}>RENDER - 01</span>
        <span style={{ color: '#F9FAFB', fontSize: 32, fontWeight: 700, marginTop: 8 }}>
          {sceneNumber}
        </span>
      </div>
    </div>
  );
};

const BrowserHelloCard: React.FC<{
  headline: string;
  browserUrl: string;
  accentColor: string;
}> = ({ headline, browserUrl, accentColor }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const scale = spring({
    frame,
    fps,
    config: { damping: 15, stiffness: 130, mass: 0.85 },
  });

  const letterSpacing = interpolate(frame, [0, 45], [14, 0], {
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  const opacity = interpolate(frame, [0, 20], [0, 1], {
    extrapolateRight: 'clamp',
  });

  return (
    <div
      style={{
        position: 'absolute',
        right: 260,
        top: 230,
        width: 720,
        height: 410,
        backgroundColor: '#ECEBE6',
        borderRadius: 16,
        overflow: 'hidden',
        transform: `scale(${scale})`,
        opacity,
        boxShadow: '0 32px 60px rgba(0, 0, 0, 0.28)',
      }}
    >
      <div
        style={{
          height: 52,
          backgroundColor: '#B86E22',
          display: 'flex',
          alignItems: 'center',
          padding: '0 20px',
          gap: 10,
        }}
      >
        <div style={{ width: 14, height: 14, borderRadius: '50%', backgroundColor: '#FDE68A' }} />
        <div style={{ width: 14, height: 14, borderRadius: '50%', backgroundColor: '#FCD34D' }} />
        <div style={{ width: 14, height: 14, borderRadius: '50%', backgroundColor: '#F59E0B' }} />
        <span
          style={{
            marginLeft: 16,
            color: '#FFFBEB',
            fontFamily: 'ui-monospace, monospace',
            fontSize: 16,
            opacity: 0.9,
          }}
        >
          {browserUrl}
        </span>
      </div>
      <div
        style={{
          height: 358,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <h1
          style={{
            margin: 0,
            fontSize: 118,
            fontFamily: 'Georgia, Cambria, serif',
            fontWeight: 800,
            color: accentColor,
            letterSpacing: `${letterSpacing}px`,
            textShadow: '6px 6px 0px rgba(43, 94, 167, 0.14)',
          }}
        >
          {headline}
        </h1>
      </div>
    </div>
  );
};

const KineticCaptionBar: React.FC<{ captions: Caption[] }> = ({ captions }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentTimeMs = (frame / fps) * 1000;

  const { pages } = useMemo(
    () =>
      createTikTokStyleCaptions({
        captions,
        combineTokensWithinMilliseconds: 1200,
      }),
    [captions]
  );

  const activePage = pages.find(
    (p) => currentTimeMs >= p.startMs && currentTimeMs <= p.startMs + p.durationMs
  );

  if (!activePage) {
    return null;
  }

  return (
    <div
      style={{
        position: 'absolute',
        bottom: 64,
        width: '100%',
        display: 'flex',
        justifyContent: 'center',
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          backgroundColor: 'rgba(17, 24, 39, 0.88)',
          padding: '14px 28px',
          borderRadius: 12,
          display: 'flex',
          gap: 10,
          fontSize: 40,
          fontWeight: 700,
          fontFamily: 'Inter, system-ui, sans-serif',
        }}
      >
        {activePage.tokens.map((token, idx) => {
          const isActive = currentTimeMs >= token.fromMs && currentTimeMs <= token.toMs;
          return (
            <span
              key={`${token.fromMs}-${idx}`}
              style={{
                color: isActive ? '#FBBF24' : '#F3F4F6',
                transform: isActive ? 'scale(1.06)' : 'scale(1)',
                display: 'inline-block',
              }}
            >
              {token.text.trim()}
            </span>
          );
        })}
      </div>
    </div>
  );
};

const MainStageBeat: React.FC<Scene14Props> = ({
  sceneNumber,
  headline,
  browserUrl,
  accentColor,
  frameColor,
}) => {
  return (
    <AbsoluteFill>
      <div
        style={{
          position: 'absolute',
          left: 190,
          top: 120,
          width: 1540,
          height: 780,
          border: `34px solid ${frameColor}`,
          borderRadius: 12,
          boxShadow: 'inset 0 0 40px rgba(0, 0, 0, 0.25), 0 28px 64px rgba(0, 0, 0, 0.45)',
          boxSizing: 'border-box',
        }}
      />
      <Sequence from={0} durationInFrames={220}>
        <ClapperboardSlate sceneNumber={sceneNumber} />
      </Sequence>
      <Sequence from={24} durationInFrames={196}>
        <BrowserHelloCard
          headline={headline}
          browserUrl={browserUrl}
          accentColor={accentColor}
        />
      </Sequence>
    </AbsoluteFill>
  );
};

const OutroSpecCard: React.FC = () => {
  const frame = useCurrentFrame();
  const opacity = interpolate(frame, [0, 20], [0, 1], { extrapolateRight: 'clamp' });
  return (
    <AbsoluteFill
      style={{
        justifyContent: 'center',
        alignItems: 'center',
        opacity,
        fontFamily: 'ui-monospace, monospace',
        color: '#F3F4F6',
      }}
    >
      <div style={{ fontSize: 56, fontWeight: 700 }}>REMOTION 4 · 1920x1080 · 60 FPS</div>
      <div style={{ fontSize: 28, color: '#9CA3AF', marginTop: 14 }}>
        Deterministic React Video Pipeline
      </div>
    </AbsoluteFill>
  );
};

/**
 * Scene 14 clapperboard + browser card reveal with TikTok-style kinetic captions
 * and optional transparent alpha overlay mode (§4.1).
 */
export const Scene14ClapperReveal: React.FC<Scene14Props> = (props) => {
  const { fps } = useVideoConfig();

  return (
    <AbsoluteFill
      style={{
        backgroundColor: props.transparentBackground ? 'transparent' : '#11352F',
        backgroundImage: props.transparentBackground
          ? 'none'
          : 'linear-gradient(rgba(255,255,255,0.06) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.06) 1px, transparent 1px)',
        backgroundSize: '48px 48px',
      }}
    >
      {props.audioSrc ? (
        <Audio
          src={staticFile(props.audioSrc)}
          volume={(f) =>
            interpolate(f, [0, 15, 270, 300], [0, 1, 1, 0], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            })
          }
        />
      ) : null}

      <TransitionSeries>
        <TransitionSeries.Sequence durationInFrames={220}>
          <MainStageBeat {...props} />
        </TransitionSeries.Sequence>
        <TransitionSeries.Transition
          presentation={slide({ direction: 'from-right' })}
          timing={linearTiming({ durationInFrames: 20 })}
        />
        <TransitionSeries.Sequence durationInFrames={100}>
          <OutroSpecCard />
        </TransitionSeries.Sequence>
      </TransitionSeries>

      <Sequence from={0} durationInFrames={fps * 5}>
        <KineticCaptionBar captions={props.captions} />
      </Sequence>
    </AbsoluteFill>
  );
};

export const Scene14Composition = Scene14ClapperReveal;
