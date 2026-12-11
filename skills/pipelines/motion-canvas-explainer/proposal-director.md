# Proposal Director — Motion Canvas Explainer Pipeline

## Goal

Lock the render engine (`motion_canvas`, `remotion`, or `hyperframes`), audio sync contract, modular file layout, and sample preview plan in `proposal_packet`.

## Key Decisions

- **Engine Election**:
  - `motion_canvas`: Procedural 2D generator coroutines (`yield*`, `createSignal`, `waitUntil()`) + `@motion-canvas/ffmpeg`.
  - `remotion`: Multi-act React + R3F `<ThreeCanvas>` + `BayerHalftoneMaterial` + `EditorialSubtitle`.
  - `hyperframes`: HTML/CSS/GSAP `data-*` timelines (must pass `--workers 1` if WebGL/video is present).
- **Audio Contract**: Voiceover normalized to `-14 LUFS` and converted to `48000 Hz pcm_s16le` stereo `.wav` before Motion Canvas import.
- **Determinism**: Seeded PRNG (`mulberry32(seed)`) only — zero `Math.random()` or wall-clock `Date.now()`.
