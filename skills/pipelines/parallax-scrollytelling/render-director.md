# Render Director — Parallax & Scrollytelling Pipeline

## Goal

Produce the compiled static `dist/` Vite bundle, WebP sequence frames, or compressed `1280x720` thumbnails (`print_render` / `render_report`).

## Render Checks

- Verify `<link rel="preload" as="image" fetchpriority="high">` on Hero `L0`/`L3` AVIFs.
- Verify Hero transfer payload `<= 650 KB`.
- Verify every thumbnail file is `1280x720` JPEG `<= 2,097,152` bytes.
- Verify zero external `fonts.googleapis.com` or `vercel` references in `dist/`.
