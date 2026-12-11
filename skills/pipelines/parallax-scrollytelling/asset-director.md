# Asset Director — Parallax & Scrollytelling Pipeline

## Goal

Generate and compress straight-alpha RGBA layers, SVG vector overlays, optical-flow WebP sequences, or `1280x720` thumbnails into `asset_manifest`.

## Process

1. Archive any prior assets into `components/` before regenerating.
2. Generate `L0..L4` layers via `parallax_site_builder` (`background="transparent"`, `outputMimeType="image/png"`) and audit alpha integrity via `rgba_asset_auditor`.
3. Compress RGBA planes with `cwebp -q 82 -alpha_q 95 -m 6 -mt -sharp_yuv` and `sharp.avif({ chromaSubsampling: "4:4:4" })` — never `4:2:0` on transparent planes.
4. For scrollytelling sequences, run `crumb_scrollytelling` to generate `minterpolate` WebP sequences and `svg_layering` `<g id="card-...">` overlays.
5. For thumbnails, invoke `multimodal_thumbgen` with `@img1` + `@img2` delimiters and MozJPEG ladder (`94 -> 76`) asserting `<= 2,097,152` bytes.
