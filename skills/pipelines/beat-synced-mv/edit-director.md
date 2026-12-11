# Edit Director — Beat-Synced Music Video Pipeline

## Goal

Compile beat-locked animation physics, kinetic typography, and 24 fps cut timings into `edit_decisions`.

## Key Mechanics

- **Beat Physics**: Drive mascot `scaleY` squash/stretch from normalized 24 fps RMS energy and downbeat impulses; drive pendulum motion with damped sinusoid amplified on percussive `onset_strength` peaks.
- **Cut Synchronization**: Align every scene cut strictly to quantized 8-beat bar frame boundaries from `shots.json`.
- **Determinism**: Seed all cel jitter/paper grain via `mulberry32(seed)` — never `Math.random()`.
