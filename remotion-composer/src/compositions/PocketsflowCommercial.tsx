import React from 'react';
import {
  AbsoluteFill,
  Sequence,
  useCurrentFrame,
  useVideoConfig,
  spring,
  interpolate,
} from 'remotion';
import { HalftoneCharacter } from '../components/HalftoneCharacter';

const CARDS = [
  {
    idx: '01',
    tag: '// course',
    title: 'Courses',
    price: '$149',
    bg: '#FFB71B',
    icon: 'M22,18 L96,24 L84,64 L16,56 Z M8,58 L106,68 L98,76 L4,66 Z',
  },
  {
    idx: '02',
    tag: '// ebook',
    title: 'Ebooks',
    price: '$29',
    bg: '#FF5E8E',
    icon: 'M20,22 h76 v16 h-76 Z M26,40 h76 v16 h-76 Z M18,58 h78 v16 h-78 Z',
  },
  {
    idx: '03',
    tag: '// presets',
    title: 'Presets',
    price: '$19',
    bg: '#14B8A6',
    icon: 'M24,24 h72 v48 h-72 Z',
  },
];

/**
 * Persistent top HUD displaying scene label and deterministic HH:MM:SS:FF timecode.
 */
export const TimecodeHUD: React.FC<{ label: string; dark: boolean }> = ({ label, dark }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const s = Math.floor(frame / fps);
  const pad = (n: number) => String(n).padStart(2, '0');
  const tc = `${pad(Math.floor(s / 3600))}:${pad(Math.floor((s % 3600) / 60))}:${pad(s % 60)}:${pad(frame % fps)}`;
  return (
    <div
      style={{
        position: 'absolute',
        top: 32,
        left: 44,
        right: 44,
        display: 'flex',
        justifyContent: 'space-between',
        fontFamily: '"JetBrains Mono", monospace',
        fontSize: 18,
        letterSpacing: '0.06em',
        color: dark ? 'rgba(20,24,34,0.45)' : 'rgba(12,24,62,0.42)',
        zIndex: 50,
      }}
    >
      <span>{label}</span>
      <span>POCKETSFLOW&nbsp;&nbsp;{tc}</span>
    </div>
  );
};

/**
 * 60 fps 420-frame commercial:
 * 0..89 = Beat A ("psst..."), 90..209 = Beat B ("Got something"), 210..419 = 3 product cards.
 */
export const PocketsflowCommercial: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const isScene2 = frame >= 210;
  const hookSp = spring({
    frame: Math.max(0, frame - 90),
    fps,
    config: { damping: 14, stiffness: 160 },
  });

  return (
    <AbsoluteFill style={{ backgroundColor: isScene2 ? '#2366F5' : '#FAFAFA' }}>
      <TimecodeHUD label={isScene2 ? '// 02 - anything' : '// 01 - hook'} dark={!isScene2} />

      <Sequence from={0} durationInFrames={210}>
        <div
          style={{
            position: 'absolute',
            left: 140,
            top: 290,
            fontFamily: '"JetBrains Mono", monospace',
            fontSize: 22,
            color: '#8890A0',
          }}
        >
          // for creators
        </div>
        {frame < 90 ? (
          <div
            style={{
              position: 'absolute',
              left: 820,
              top: 520,
              padding: '14px 36px',
              borderRadius: 999,
              border: '3px solid #14171F',
              backgroundColor: '#FFF',
              fontFamily: '"JetBrains Mono", monospace',
              fontSize: 30,
              fontWeight: 600,
              color: '#14171F',
            }}
          >
            psst...
          </div>
        ) : (
          <div
            style={{
              position: 'absolute',
              left: 140,
              top: 350,
              fontFamily: '"Inter", sans-serif',
              fontSize: 108,
              fontWeight: 800,
              letterSpacing: '-0.03em',
              color: '#0E1117',
              opacity: hookSp,
              transform: `translateY(${interpolate(hookSp, [0, 1], [36, 0])}px)`,
            }}
          >
            Got something
          </div>
        )}
        <div style={{ position: 'absolute', right: 80, bottom: 0 }}>
          <HalftoneCharacter
            pose={frame < 90 ? 'whisper' : 'grin'}
            width={820}
            height={880}
            startFrame={frame < 90 ? 0 : 90}
          />
        </div>
      </Sequence>

      <Sequence from={210} durationInFrames={210}>
        <div style={{ position: 'absolute', left: 30, bottom: 0 }}>
          <HalftoneCharacter pose="gestureCards" width={760} height={840} startFrame={0} />
        </div>
        <div
          style={{
            position: 'absolute',
            right: 110,
            top: 235,
            display: 'flex',
            gap: 28,
            zIndex: 20,
          }}
        >
          {CARDS.map((c, i) => {
            const p = spring({
              frame: Math.max(0, frame - (216 + i * 6)),
              fps,
              config: { damping: 12, stiffness: 150, mass: 0.85 },
            });
            return (
              <div
                key={c.idx}
                style={{
                  width: 310,
                  height: 540,
                  borderRadius: 24,
                  backgroundColor: c.bg,
                  padding: '26px 28px',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                  boxShadow: '0 24px 48px rgba(8,22,64,0.24)',
                  opacity: interpolate(p, [0, 0.25], [0, 1], { extrapolateRight: 'clamp' }),
                  transform: `translateY(${interpolate(p, [0, 1], [160, 0]) + Math.sin(frame * 0.06 + i * 1.4) * 6}px) scale(${interpolate(p, [0, 1], [0.84, 1])})`,
                }}
              >
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    fontFamily: '"JetBrains Mono", monospace',
                    fontSize: 18,
                    color: 'rgba(14,17,23,0.65)',
                  }}
                >
                  <span>{c.tag}</span>
                  <span>{c.idx}</span>
                </div>
                <svg viewBox="0 0 120 90" width="140" height="105" style={{ alignSelf: 'center' }}>
                  <path d={c.icon} fill="#0E1117" />
                </svg>
                <div>
                  <div
                    style={{
                      fontFamily: '"Inter", sans-serif',
                      fontSize: 38,
                      fontWeight: 700,
                      color: '#0E1117',
                    }}
                  >
                    {c.title}
                  </div>
                  <div
                    style={{
                      fontFamily: '"JetBrains Mono", monospace',
                      fontSize: 22,
                      fontWeight: 600,
                      color: 'rgba(14,17,23,0.72)',
                      marginTop: 8,
                    }}
                  >
                    {c.price}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </Sequence>
    </AbsoluteFill>
  );
};
