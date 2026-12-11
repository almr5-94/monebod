export interface SubtitleCue {
  startLocalFrame: number;
  endLocalFrame: number;
  markdownText: string; // *italic* spans highlight in warm serif
}

export interface ActManifest {
  id: string;
  eraLabel: string;
  durationFrames: number;
  subtitles: SubtitleCue[];
}

export const FILM_FPS = 30;

export const ACT_MANIFESTS: ActManifest[] = [
  {
    id: 'act01_perceptron',
    eraLabel: '1957 — PERCEPTRON',
    durationFrames: 720,
    subtitles: [
      {
        startLocalFrame: 30,
        endLocalFrame: 210,
        markdownText: 'A single weighted sum learned to draw *one* line.',
      },
    ],
  },
  {
    id: 'act02_backprop',
    eraLabel: '1986 — BACKPROPAGATION',
    durationFrames: 840,
    subtitles: [
      {
        startLocalFrame: 24,
        endLocalFrame: 240,
        markdownText: 'Gradients flowed backward, turning *mistakes* into geometry.',
      },
    ],
  },
  {
    id: 'act03_rnn_decay',
    eraLabel: '1997–2014 — RECURRENT DECAY',
    durationFrames: 900,
    subtitles: [
      {
        startLocalFrame: 45,
        endLocalFrame: 300,
        markdownText: 'Every word compressed into a single shrinking state vector.',
      },
    ],
  },
  {
    id: 'act04_self_attention',
    eraLabel: '2017 — SELF-ATTENTION',
    durationFrames: 1140,
    subtitles: [
      {
        startLocalFrame: 20,
        endLocalFrame: 320,
        markdownText: 'By the end, *it* forgot the beginning.',
      },
      {
        startLocalFrame: 340,
        endLocalFrame: 760,
        markdownText: 'Self-attention lets *it* reach directly back to *animal* and *tired*.',
      },
      {
        startLocalFrame: 780,
        endLocalFrame: 1110,
        markdownText: 'Every token attends to every other in constant path length.',
      },
    ],
  },
  {
    id: 'act05_scaling_laws',
    eraLabel: '2020–2023 — SCALING LAWS',
    durationFrames: 900,
    subtitles: [
      {
        startLocalFrame: 30,
        endLocalFrame: 300,
        markdownText: 'Power laws turned architecture into *industrial* intelligence.',
      },
    ],
  },
  {
    id: 'act06_agentic_era',
    eraLabel: '2025–2026 — AUTONOMOUS CODE',
    durationFrames: 900,
    subtitles: [
      {
        startLocalFrame: 30,
        endLocalFrame: 300,
        markdownText: 'Models stopped only predicting text and began *building* worlds.',
      },
    ],
  },
];

/**
 * Computes contiguous global frame ranges for an ordered list of act manifests.
 */
export function resolveTimeline(manifests: ActManifest[]) {
  let cursor = 0;
  const acts = manifests.map((m) => {
    const startFrame = cursor;
    cursor += m.durationFrames;
    return { ...m, startFrame, endFrame: cursor };
  });
  return { acts, totalFrames: cursor };
}
