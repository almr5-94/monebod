# Edit Director — Motion Canvas Explainer Pipeline

## Goal

Author generator coroutines (`yield*`), signal choreography, `waitUntil()` cue timings, and subtitle intervals into `edit_decisions`.

## Key Rules

- **Motion Canvas**: Use `yield* waitUntil('marker')` tied to the `.wav` timeline; drive dependent geometry and labels via `createSignal`.
- **Remotion / R3F**: Drive all animations from `useCurrentFrame()`, `interpolate()`, and `spring()`, with `random('seed')` / `mulberry32(seed)` — zero CSS transitions or `Math.random()`.
- **Companion Libraries**: Pause timelines (`gsap.ticker.lagSmoothing(0)`, `autoplay: false`) and step deterministically via `window.__STUDIO_SEEK__(frame, fps)`.
