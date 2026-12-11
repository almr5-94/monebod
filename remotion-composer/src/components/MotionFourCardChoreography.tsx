import React, { useEffect, useState } from 'react';
import { AnimatePresence, LayoutGroup, motion } from 'motion/react';
import { useCurrentFrame, useVideoConfig } from 'remotion';

interface StudioCard {
  id: string;
  label: string;
  color: string;
  barWidths: [string, string, string];
  featured: boolean;
}

const INITIAL_CARDS: StudioCard[] = [
  { id: 'card-orange', label: '01 · MOTION', color: '#E85D2A', barWidths: ['72%', '54%', '38%'], featured: true },
  { id: 'card-yellow', label: '02 · SPRING', color: '#D4A017', barWidths: ['64%', '82%', '44%'], featured: false },
  { id: 'card-blue', label: '03 · LAYOUT', color: '#2F6DB5', barWidths: ['78%', '48%', '60%'], featured: false },
  { id: 'card-red', label: '04 · FLIP', color: '#B3261E', barWidths: ['68%', '74%', '36%'], featured: false },
];

const BEAT_PERMUTATIONS: number[][] = [
  [0, 1, 2, 3],
  [1, 3, 0, 2],
  [3, 2, 1, 0],
  [2, 0, 3, 1],
];

/**
 * 2x2 four-card FLIP layout choreography with spring-driven layout reordering,
 * shared-element layoutId ring transitions, and deterministic activeBeat control (§4.5).
 */
export const MotionFourCardChoreography: React.FC<{ activeBeat?: number }> = ({
  activeBeat,
}) => {
  const [beat, setBeat] = useState<number>(activeBeat ?? 0);
  const [selectedId, setSelectedId] = useState<string>('card-orange');

  useEffect(() => {
    if (typeof activeBeat === 'number') {
      const normalized = ((activeBeat % BEAT_PERMUTATIONS.length) + BEAT_PERMUTATIONS.length) % BEAT_PERMUTATIONS.length;
      setBeat(normalized);
      setSelectedId(INITIAL_CARDS[normalized % INITIAL_CARDS.length].id);
      return;
    }
    const timer = window.setInterval(() => {
      setBeat((prev) => {
        const next = (prev + 1) % BEAT_PERMUTATIONS.length;
        setSelectedId(INITIAL_CARDS[next].id);
        return next;
      });
    }, 1800);
    return () => window.clearInterval(timer);
  }, [activeBeat]);

  const effectiveBeat =
    typeof activeBeat === 'number'
      ? ((activeBeat % BEAT_PERMUTATIONS.length) + BEAT_PERMUTATIONS.length) % BEAT_PERMUTATIONS.length
      : beat;
  const effectiveSelectedId =
    typeof activeBeat === 'number' ? INITIAL_CARDS[effectiveBeat % INITIAL_CARDS.length].id : selectedId;

  const orderedCards = BEAT_PERMUTATIONS[effectiveBeat].map((idx) => INITIAL_CARDS[idx]);

  return (
    <div
      style={{
        width: 1920,
        height: 1080,
        backgroundColor: '#13322D',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        fontFamily: 'Inter, system-ui, sans-serif',
      }}
    >
      <div
        style={{
          width: 920,
          height: 760,
          backgroundColor: '#EAE4D8',
          border: '32px solid #D94E1F',
          borderRadius: 16,
          padding: 72,
          boxSizing: 'border-box',
          boxShadow: '0 36px 80px rgba(0, 0, 0, 0.45)',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
        }}
      >
        <LayoutGroup id="pdf-page-49-grid">
          <motion.div
            layout
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(2, 1fr)',
              gap: 36,
            }}
          >
            <AnimatePresence mode="popLayout">
              {orderedCards.map((card, index) => {
                const isSelected = card.id === effectiveSelectedId;
                return (
                  <motion.div
                    key={card.id}
                    layout
                    initial={{ opacity: 0, scale: 0.84, y: 24 }}
                    animate={{ opacity: 1, scale: isSelected ? 1.04 : 1, y: 0 }}
                    exit={{ opacity: 0, scale: 0.8 }}
                    transition={{
                      layout: { type: 'spring', stiffness: 320, damping: 28, mass: 0.9 },
                      opacity: { duration: 0.3, delay: index * 0.06 },
                    }}
                    onClick={() => setSelectedId(card.id)}
                    style={{
                      position: 'relative',
                      height: 240,
                      borderRadius: 16,
                      backgroundColor: card.color,
                      padding: 28,
                      boxSizing: 'border-box',
                      cursor: 'pointer',
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'space-between',
                      boxShadow: '0 14px 28px rgba(0, 0, 0, 0.2)',
                    }}
                  >
                    {isSelected && (
                      <motion.div
                        layoutId="active-card-ring"
                        transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                        style={{
                          position: 'absolute',
                          inset: -8,
                          borderRadius: 22,
                          border: '5px solid #111827',
                          pointerEvents: 'none',
                        }}
                      />
                    )}

                    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                      {card.barWidths.map((w, i) => (
                        <motion.div
                          key={i}
                          layout
                          style={{
                            width: w,
                            height: 14,
                            borderRadius: 999,
                            backgroundColor: 'rgba(255, 255, 255, 0.85)',
                          }}
                        />
                      ))}
                    </div>

                    <div
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                      }}
                    >
                      <span
                        style={{
                          color: 'rgba(255, 255, 255, 0.92)',
                          fontSize: 16,
                          fontWeight: 700,
                          letterSpacing: 1.5,
                        }}
                      >
                        {card.label}
                      </span>
                      <span style={{ color: '#FFFFFF', fontSize: 28 }}>★</span>
                    </div>
                  </motion.div>
                );
              })}
            </AnimatePresence>
          </motion.div>
        </LayoutGroup>
      </div>
    </div>
  );
};

/**
 * Remotion composition adapter driving activeBeat deterministically from current frame.
 */
export const MotionFourCardComposition: React.FC<{ beatDurationSeconds?: number }> = ({
  beatDurationSeconds = 1.5,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const framesPerBeat = Math.max(1, Math.round(beatDurationSeconds * fps));
  const activeBeat = Math.floor(frame / framesPerBeat);
  return <MotionFourCardChoreography activeBeat={activeBeat} />;
};
