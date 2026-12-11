# Edit Director — 3D World & Film Pipeline

## Goal

Compile deterministic animation curves, camera splines, and synchronized telemetry timelines into `edit_decisions`.

## Key Rules

- **Blender**: Keyframe camera dollies and practical lights using `BEZIER` interpolation with `AUTO_CLAMPED` handles; verify frame 1 differs cleanly from frame 2+.
- **Three.js / Babylon.js**: Wire `window.__renderFrame(frameIdx, fps)`, `window.__captureFrame(frameIdx, fps)`, or `window.__stepFrame(frameIdx, fps)` with fixed `dt = 1 / fps` — never `requestAnimationFrame` wall-clock deltas.
- **R3F / Remotion**: Drive all motion inside `<ThreeCanvas>` from `useCurrentFrame()` and mutable Zustand state (`useSceneStore.getState()`).
