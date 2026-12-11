# Compose Director — 3D World & Film Pipeline

## Goal

Execute deterministic headless rendering and broadcast audio/video mastering (`render_report`).

## Execution Paths

1. **Blender 4.5 CLI**: Save `.blend` (never call `animation=True` over port `9876`!) and run detached `blender --background scene.blend --render-engine CYCLES|BLENDER_EEVEE_NEXT --render-anim` -> numbered PNG sequence.
2. **Playwright WebGL2/WebGPU Capture**: Launch Chromium with GPU/SwiftShader probe + `webglcontextlost` abort watchdog, step `__renderFrame`/`__captureFrame`/`__stepFrame`, and pipe RGBA frames via `drain`-safe `image2pipe` to FFmpeg.
3. **R3F + `@remotion/three`**: Render via Remotion with `--concurrency=2..4` to avoid WebGL context exhaustion.
4. **Audio Mux**: Combine rendered frames + `procedural_dsp_synth` / voiceover WAV via `ffmpeg_mastering` (`-pix_fmt yuv420p`, `crf 16`, `-movflags +faststart`, `-14 LUFS`).
