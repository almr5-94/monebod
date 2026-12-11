# Compose Director — Geospatial Strategy Map Pipeline

## Goal

Build the interactive MapLibre GL JS web bundle and record the deterministic 60 fps Playwright flyover MP4 (`render_report`).

## Process

1. Build the static MapLibre GL JS 4.7 + Vite bundle (zero Vercel).
2. Run `capture_flyover.mjs` stepping the camera deterministically at `60 fps` and piping/encoding frames to H.264 MP4 (`yuv420p`, `crf 16`, `-movflags +faststart`).
3. Optionally mux ambient score/narration via `ffmpeg_mastering` (`-14 LUFS`) and emit `qa_contact_sheet_5x4.png`.
