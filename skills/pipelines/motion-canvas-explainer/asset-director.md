# Asset Director — Motion Canvas Explainer Pipeline

## Goal

Generate voiceover, transcode to zero-drift `48000 Hz pcm_s16le .wav`, source/prepare BGM, and vendor all fonts/SVG/shader assets into `asset_manifest`.

## Critical Steps

1. Archive any prior audio or render versions under `components/` (never delete media).
2. Generate voiceover via `tts_selector`, then run `prepare_motion_canvas_audio(src, dst)` (`ffmpeg -i src -acodec pcm_s16le -ar 48000 -ac 2 dst.wav`). Verify with `ffprobe` that codec is `pcm_s16le` and sample rate is `48000`.
3. Never import `.mp3` or `.aac` into `src/project.ts` (priming samples cause 2–5 frame `waitUntil()` drift).
4. Vendor all fonts and media under `public/` (no remote CDN fetches during headless render).
