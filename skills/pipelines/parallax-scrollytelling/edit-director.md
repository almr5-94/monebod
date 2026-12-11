# Edit Director — Parallax & Scrollytelling Pipeline

## Goal

Wire deterministic scroll choreography, single-rAF ticker coupling, and bounded `ImageBitmap` memory eviction into `edit_decisions`.

## Key Patterns

- **Lenis + GSAP Coupling**: Drive `lenis.raf(time * 1000)` exclusively inside `gsap.ticker.add(...)` with `gsap.ticker.lagSmoothing(0)`.
- **GPU Compositing Only**: Animate strictly `transform: translate3d()` and `opacity`; never mutate layout properties inside `ScrollTrigger.onUpdate`.
- **Ring-Buffer Scrubber**: Configure `CanvasSequenceScrubber` with `windowRadius: 10` (`21` active bitmaps) and synchronous `bmp.close()` on eviction.
- **Accessibility**: Disable parallax transforms cleanly under `prefers-reduced-motion: reduce`.
