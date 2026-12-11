# Scene Director — Motion Canvas Explainer Pipeline

## Goal

Architect the declarative act registry (`timelineRegistry.ts`), reactive signal graph, and per-act component breakdown (`scene_plan`).

## Specifications

- **Modular Act Isolation**: Split long films into `<= 450–1,100 LOC` act modules (`Act01..ActN`) dispatched purely from `timelineRegistry.ts`.
- **Visual Primitives**: Define Motion Canvas `createSignal` bindings, Three.js `BayerHalftoneMaterial` (4x4 ordered Bayer dithering, Fresnel rim ink cut), or Bezier coreference arcs (`mulberry32` seeded tokens).
- **Seek Bridge**: Specify `window.__STUDIO_SEEK__(frame, fps)` adapters if combining GSAP, Motion, Anime.js, Lottie, or Theatre.js.
