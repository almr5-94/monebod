# Edit Director — Dynamic Relighting Pipeline

## Goal

Calibrate BRDF shading constants, shadow raymarch steps, and deterministic sweep keyframes into `edit_decisions`.

## Key Controls

- **Color Space**: Load `albedo.png` as `THREE.SRGBColorSpace`; load `normal.png`, `depth.png`, and `roughness.png` strictly as `THREE.NoColorSpace`.
- **Raymarch Shadow**: `32` steps jittered with Interleaved Gradient Noise (`ign`), `delta < 0.06`, tuned `uDepthScale` so foreground silhouettes cast crisp wall shadows without leaking light.
- **Deterministic Export**: Expose `window.__renderFrame(frameIdx, fps)` for sweep MP4 captures rather than free-running `requestAnimationFrame`.
