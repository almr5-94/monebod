# Proposal & Concept Director — Parallax & Scrollytelling Pipeline

## Goal

Lock the 5-plane z-stack, scroll architecture, asset compression settings, and Core Web Vitals budgets in `proposal_packet` / `studio_proposal`.

## Decisions to Lock

- **Parallax Z-Stack**: `L0_BACKDROP` (`z:10, depth:0.12`), `L1_MIDGROUND` (`z:15, depth:0.34`), `L2_TYPOGRAPHY` (`z:20, depth:0.52`), `L3_HERO_PRODUCT` (`z:30, depth:0.84`), `L4_VIGNETTE` (`z:40, depth:1.25`).
- **Scrollytelling Mode**: Multi-layer RGBA DOM/Canvas compositor OR `minterpolate` optical-flow WebP sequence + `ImageBitmap` ring buffer + `svg_layering` `<g id="card-...">` overlays.
- **Thumbnail Conditioning**: Explicit `@img1 (Style reference):` + `@img2 (Layout sketch):` delimiters, YouTube bottom-right danger-zone guard, `<= 2,097,152` bytes MozJPEG.
