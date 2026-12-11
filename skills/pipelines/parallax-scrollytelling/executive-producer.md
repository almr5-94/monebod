# Executive Producer — Parallax & Scrollytelling Pipeline

## When to Use

Run the `parallax-scrollytelling` pipeline when building multi-plane RGBA optical-occlusion parallax websites ("BRIO" pattern), scroll-scrubbed product scrollytelling narratives ("Maison Crumb" / "Goodbye Figma" pattern), or `@img1` + `@img2` dual-conditioned `1280x720` thumbnails.

Read `skills/creative/parallax-and-scrollytelling.md` before executing any stage.

## Stage Flow

| Stage | Director | Core Tools | Gate |
|---|---|---|---|
| `brief` / `idea` | `brief-director` / `idea-director` | — | Lock format (`parallax_site`, `scrollytelling_sequence`, `thumbnail_engine`) |
| `research` / `proposal` / `concept` | `research-director` / `proposal-director` / `concept-director` | `nanobanana_core` | Approve scene count, z-stack planes, and Core Web Vitals budget |
| `script` | `script-director` | — | Lock editorial copy per scroll stage or thumbnail hook text |
| `scene_plan` / `layout` | `scene-director` / `layout-director` | `parallax_site_builder`, `crumb_scrollytelling` | Verify `L0..L4` optical occlusion (`L2_TYPOGRAPHY` behind `L3`) & YT safe zone |
| `assets` | `asset-director` | `parallax_site_builder`, `crumb_scrollytelling`, `multimodal_thumbgen`, `rgba_asset_auditor` | `4:4:4` AVIF / `cwebp -alpha_q 95` RGBA survival, `svg_layering` cards |
| `edit` | `edit-director` | `parallax_site_builder`, `crumb_scrollytelling` | Single-rAF GSAP+Lenis (`lagSmoothing(0)`), `ImageBitmap` ring buffer + `bmp.close()` |
| `compose` / `render` | `compose-director` / `render-director` | `parallax_site_builder`, `crumb_scrollytelling`, `multimodal_thumbgen` | Static Vite bundle (zero Vercel) or `<= 2MB` MozJPEG thumbnail |
| `review` | `review-director` | `web_qa_gate` | LCP `<= 1.8s`, CLS `0.000`, INP `<= 100ms`, zero alpha fringe, Latin digits `0-9` |
| `publish` | `publish-director` | `web_package_deploy`, `export_bundle` | Self-hosted `dist/` tarball (zero Vercel) + SHA-256 manifest |

## Governance Rules

- **Zero Vercel**: Never generate `vercel.json` or `@vercel/*` dependencies.
- **Keep-Media**: Archive superseded renders to `components/` instead of deleting.
- **Latin Digits `0-9` Only**: Pin `ar-KW-u-nu-latn` in any Arabic/RTL editorial copy.
- **VRAM Guard**: `ImageBitmap` scrubber MUST use `windowRadius <= 12` and call `bmp.close()` synchronously on eviction.
