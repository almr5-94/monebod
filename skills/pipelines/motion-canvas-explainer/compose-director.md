# Compose Director — Motion Canvas Explainer Pipeline

## Goal

Execute deterministic rendering (`motion_canvas`, `remotion`, or `hyperframes`) and broadcast EBU R128 mastering (`render_report`).

## Process

1. **Typecheck**: Run `npx tsc --noEmit` (must exit `0` before rendering).
2. **Render**:
   - `motion_canvas`: Ensure `motionCanvas()` + `ffmpeg()` are registered in `vite.config.ts` and render via `_render_via_motion_canvas()` / `@motion-canvas/ffmpeg`.
   - `hyperframes`: Enforce `--workers 1` whenever `has_webgl` or `has_video` is true.
   - `remotion`: Render H.264 (`yuv420p`, `crf 16`, `-movflags +faststart`) or ProRes 4444 alpha (`yuva444p10le`, `--image-format=png`).
3. **Audio Master (`ffmpeg_mastering`)**: Run 2-pass linear EBU R128 (`I=-14:TP=-1.5:LRA=7`, `linear=true`) + `sidechaincompress=threshold=0.02:ratio=8:attack=15:release=350` BGM ducking + `alimiter=limit=0.95`.
4. **Contact Sheet**: Generate `qa_contact_sheet_5x4.png` (`tile=5x4`).
