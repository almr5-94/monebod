# Compose & Render Director — Parallax & Scrollytelling Pipeline

## Goal

Build the production Vite + GSAP + Lenis parallax site, `<canvas>` scrollytelling scrubber, or thumbnail export set (`render_report`).

## Process

1. Assemble `index.html`, responsive `<picture>` AVIF/WebP planes, Vite config (`manualChunks: { motion: ["gsap", "lenis"] }`), and `src/utils/formatters.ts` (`ar-KW-u-nu-latn` Latin digits).
2. Run `npm run build` (Vite static `dist/`) — zero `vercel.json` or `@vercel/*` packages.
3. For thumbnails, emit `1280x720` MozJPEG deliverables (`<= 2 MB`) plus optional safe-zone QA overlay proof.
