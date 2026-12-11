# Parallax Web Architecture, Scrollytelling & Thumbnail Engine (Layer 2 Master Guide)

This is the **Monebod** Layer 2 master guide for multi-plane RGBA parallax websites ("BRIO" architecture), scroll-scrubbed product scrollytelling ("Maison Crumb" pipeline), SVG layering, and dual-conditioned `@img1` + `@img2` thumbnail generation.

## 1. Multi-Plane RGBA Parallax Stack (5-Plane Optical Occlusion)

Using `gemini-nano-banana-3` (`background: "transparent"`, `output_mime_type: "image/png"`), generate pixel-registered `2560x1440` (16:9) planes so semantic DOM typography sits *between* rasterized planes for true optical occlusion:

| Plane | `z-index` | `data-depth` | Role | Format |
|---|---|---|---|---|
| `L0_BACKDROP` | `10` | `0.12–0.15` | Sky, plaster wall, cobalt backdrop | Opaque RGB (`4:2:0` AVIF / WebP) |
| `L1_MIDGROUND` | `15` | `0.34–0.35` | Architecture, grove, diners, press | 4-channel straight-alpha RGBA |
| `L2_TYPOGRAPHY` | `20` | `0.52–0.55` | Semantic DOM headings, copy, CTAs | HTML vector text occluded by `L3`/`L4` |
| `L3_HERO_PRODUCT` | `30` | `0.84–0.85` | Hero bottle/tin, liquid splash, counter | 4-channel straight-alpha RGBA |
| `L4_VIGNETTE` | `40` | `1.25` | Foreground foliage, bokeh props | 4-channel straight-alpha RGBA |

### Compression & Anti-Fringe Invariants
- Never use `4:2:0` chroma subsampling on alpha layers — it creates grey/white fringe around translucent splashes and leaves.
- Encode RGBA planes with `sharp.avif({ chromaSubsampling: "4:4:4", quality: 66 })` and `cwebp -q 82 -alpha_q 95 -m 6 -mt -sharp_yuv` (preserving straight un-premultiplied alpha).
- Anchor multi-scene continuity by passing Scene 01's `L3` product asset as `inlineData` reference to downstream scenes.

### Single-rAF Vite + GSAP ScrollTrigger + Lenis Engine
- Drive `lenis.raf(time * 1000)` exclusively inside `gsap.ticker.add(...)` with `gsap.ticker.lagSmoothing(0)` — separate `requestAnimationFrame` loops cause 1-frame scroll jitter.
- Apply `.p-layer { inset: -8% -4%; width: 108%; height: 116%; }` and clamp vertical parallax travel `<= 7.5vh` to prevent white edge flashes.
- Respect `prefers-reduced-motion: reduce` by disabling scroll transforms cleanly.

## 2. Scroll-Driven Product Scrollytelling (Maison Crumb Architecture)

### Two Delivery Architectures
1. **Multi-Layer RGBA DOM/Canvas Compositor (`pin: true, scrub: 0.6`)**: 6 narrative stages + transitions over `~5400px` pinned scroll distance, locking a persistent `"locked tripod camera"` base anchor across every Nano Banana 3 generation turn so FFmpeg `minterpolate` never suffers double-edge ghosting.
2. **High-FPS Image-Sequence `<canvas>` Scrubber with Bounded Ring Buffer**:
   - Pre-load only a sliding window (`windowRadius = 10`, i.e., `21` active `ImageBitmap`s) so mobile VRAM stays `<= 160 MB` (desktop `<= 320 MB`).
   - **MUST** call `bmp.close()` synchronously whenever a bitmap leaves the ring buffer — otherwise 180 decoded bitmaps (`~840 MB`) crash iOS Safari tabs mid-scroll.
- **Figma Replacement (`svg_layering`)**: Generate layered `<g id="card-...">` SVG overlays directly from Nano Banana 3 `task: "SVG_LAYERING"` instead of manual Figma slicing.

## 3. Core Web Vitals & GPU Budgets

| Metric | Target | Enforcement |
|---|---|---|
| **LCP** | `<= 1.8 s` (4G) | `<link rel="preload" as="image" fetchpriority="high">` on Hero `L0`/`L3`; inline critical CSS |
| **CLS** | `0.000` | Explicit `width="2560" height="1440"` on `<img>`; `.p-stage` locked `100vh` with `contain: layout style paint` |
| **INP** | `<= 100 ms` | Animate only `transform: translate3d()` and `opacity`; decode off-thread with `createImageBitmap()` |
| **Hero Payload** | `<= 650 KB` | `L0` 4:2:0 AVIF (`~45 KB` at 1440w), RGBA layers 4:4:4 AVIF (`~90–140 KB`) |

## 4. Reference + Sketch Multimodal Thumbnail Engine (`multimodal_thumbgen`)

- Enforce explicit delimiter ordering before `inlineData` parts:
  1. `@img1 (Style reference):` — transfers lighting, palette, and dramatic hierarchy without copying layout.
  2. `@img2 (Layout sketch):` — wireframe locking subject count, scale, and headroom.
- **YouTube Danger-Zone Guard**: Reject (`success=False`) if `hook_rect` overlaps the bottom-right timestamp badge (`x2 > 0.84 and y2 > 0.84`).
- Render exact `1280x720` MozJPEG stepping quality `[94, 90, 86, 82, 76]` until `byteLength <= 2,097,152` bytes (YouTube 2 MB hard cap).

## 5. Monebod Tools

- `parallax_site_builder` — 5-plane `L0..L4` RGBA generation, `cwebp`/AVIF compression, and Vite+GSAP+Lenis site bundle.
- `crumb_scrollytelling` — 6-stage choreography, `minterpolate` sequence script, `svg_layering` cards, and `ImageBitmap` ring-buffer scrubber.
- `multimodal_thumbgen` — `@img1`/`@img2` conditioning, danger-zone rejection, `1280x720 <= 2 MB` export.
