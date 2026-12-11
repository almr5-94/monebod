# Brief Director — Parallax & Scrollytelling Pipeline

## Goal

Capture brand narrative, target format (`parallax_site`, `scrollytelling_sequence`, or `thumbnail_engine`), languages (`rtl` + `ar-KW-u-nu-latn`), and deliverable constraints into `brief` / `print_brief`.

## Checklist

1. **Mode**: 5-plane RGBA parallax website (`L0..L4`), 6-stage `minterpolate`/ring-buffer product scrollytelling, or `@img1`+`@img2` `1280x720` thumbnail set.
2. **Copy & Language**: Exact headlines, CTAs, stage numbers (`01..06` in Latin `0-9`), and RTL flag if Arabic.
3. **Hero Product Anchor**: User product photos or hero reference image to lock geometry across scroll scenes.
4. **Deployment Target**: Static self-hosted Vite bundle (zero Vercel).
