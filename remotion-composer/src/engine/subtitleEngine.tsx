import React from 'react';
import { interpolate } from 'remotion';
import type { SubtitleCue } from '../config/timelineRegistry';

/**
 * Renders editorial serif subtitles with *italic* spans highlighted in warm gold (#E8C594).
 */
export const EditorialSubtitle: React.FC<{ localFrame: number; cues: SubtitleCue[] }> = ({
  localFrame,
  cues,
}) => {
  const cue = cues.find((c) => localFrame >= c.startLocalFrame && localFrame <= c.endLocalFrame);
  if (!cue) return null;

  const op = Math.min(
    interpolate(localFrame, [cue.startLocalFrame, cue.startLocalFrame + 14], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    }),
    interpolate(localFrame, [cue.endLocalFrame - 14, cue.endLocalFrame], [1, 0], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    })
  );

  return (
    <div
      style={{
        position: 'absolute',
        left: 160,
        right: 160,
        bottom: 138,
        textAlign: 'center',
        opacity: op,
        pointerEvents: 'none',
        fontFamily: '"Newsreader","Georgia",serif',
        fontSize: 44,
        color: '#D8DCE6',
        textShadow: '0 4px 28px rgba(5,7,14,0.95), 0 0 22px rgba(190,208,240,0.25)',
      }}
    >
      {cue.markdownText.split(/(\*[^*]+\*)/g).map((seg, i) =>
        seg.startsWith('*') && seg.endsWith('*') ? (
          <em
            key={i}
            style={{
              fontStyle: 'italic',
              color: '#E8C594',
              textShadow: '0 0 18px rgba(232,197,148,0.45)',
            }}
          >
            {seg.slice(1, -1)}
          </em>
        ) : (
          <React.Fragment key={i}>{seg}</React.Fragment>
        )
      )}
    </div>
  );
};
