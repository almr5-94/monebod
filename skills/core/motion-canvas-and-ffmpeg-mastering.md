# Motion Canvas, Render Engines & FFmpeg Mastering (Layer 2 Master Guide)

This is the **Monebod** Layer 2 master guide for programmatic video rendering across **Remotion v4**, **HyperFrames v0.7+**, **Motion Canvas**, **FFmpeg broadcast mastering**, and **companion motion libraries** (Motion, GSAP, Anime.js, Lottie-web, Theatre.js).

## 1. Unified 4-Engine Render Architecture

`video_compose` supports four deterministic render engines locked at `proposal` in `proposal_packet.json`:
1. **`remotion`**: React JSX + `useCurrentFrame()` + `<ThreeCanvas>` (`@remotion/three`) + Bayer halftone shaders + `createTikTokStyleCaptions` + modular multi-act `timelineRegistry.ts` (`<= 450–1,100 LOC` per scene file to prevent LLM context collapse).
2. **`hyperframes`**: HTML/CSS/GSAP compositions with `data-composition-id`, `data-width`, `data-height`, `data-fps`, `data-start`, `data-duration`, `data-track` contracts.
3. **`motion_canvas`**: TypeScript generator coroutine engine (`function*`, `yield* circle().scale(2, 0.6)`, `createSignal`, `waitUntil()`) with `@motion-canvas/ffmpeg` exporter.
4. **`ffmpeg`**: Direct filtergraph composition, alpha compositing, `xfade` transitions, caption burn-in, raw RGBA stdin piping, and EBU R128 mastering.

## 2. Critical Engine Invariants

### Motion Canvas Mandatory `.wav` Audio Pre-Sync
- **NEVER** import `.mp3` or `.aac` into Motion Canvas `src/project.ts`. MP3 encoder priming padding (528–1,152 samples) and VBR seek approximation cause `waitUntil()` markers to drift 2–5 frames from rendered MP4 audio.
- Always transcode audio first via `prepare_motion_canvas_audio()` to uncompressed **48 kHz 16-bit stereo PCM `.wav`**:
  ```bash
  ffmpeg -y -i voiceover_raw.mp3 -acodec pcm_s16le -ar 48000 -ac 2 src/audio/voiceover.wav
  ```
- Register both `motionCanvas()` and `ffmpeg()` plugins in `vite.config.ts`.

### HyperFrames `--workers 1` WebGL / `<video>` Rule
- Multiple headless Chromium workers contend for GPU/shared memory (`/dev/shm`), producing black WebGL canvases or video seek desync.
- Whenever a composition contains WebGL/Three.js (`<canvas>`) or `<video>` tags, `hyperframes_worker_count(has_webgl=True, has_video=...)` **MUST** force `--workers 1`.
- Never use `Date.now()`, unseeded `Math.random()`, or free-running `requestAnimationFrame`; register seek hooks via `window.__hf.registerAdapter(seekFn)`.

### Remotion Determinism & Alpha Exports
- Derive all motion from `useCurrentFrame()`, `interpolate()`, and `spring()`, and all randomness from `random('seed-key')` or `mulberry32(seed)` — never CSS `transition`/`animation` or `Math.random()`.
- Vendor all fonts and media under `public/` using `staticFile()`; never fetch remote CDNs during render (`delayRender()` timeouts).
- For ProRes 4444 straight-alpha overlays: set root `backgroundColor: 'transparent'` and render `--codec=prores --prores-profile=4444 --image-format=png --pixel-format=yuva444p10le`.
- Keep GPU worker concurrency at `--concurrency=2..4` for R3F `<ThreeCanvas>` compositions.

### Companion Motion Libraries (`window.__STUDIO_SEEK__(frame, fps)`)
Pause all timelines and step deterministically per frame:
- **GSAP**: `gsap.ticker.lagSmoothing(0)`, `tl.pause()`, step via `tl.time(frame / fps)`.
- **Motion (`motion/react`)**: Drive layout choreography via deterministic `activeBeat` state / `useTime()` seek bindings (no wall-clock drift).
- **Anime.js v4**: `autoplay: false`, step via `anim.seek((frame / fps) * 1000)`.
- **Lottie-web**: `autoplay: false`, step via `anim.goToAndStop(frame, true)`.
- **Theatre.js**: Step via `sheet.sequence.position = frame / fps`.

## 3. FFmpeg Broadcast Mastering (`ffmpeg_mastering`)

### 2-Pass Linear EBU R128 + BGM Ducking
- **Target**: `-14 LUFS` integrated loudness, `-1.5 dBTP` true peak, `LRA = 7`.
- **Pass 1**: Measure `measured_I`, `measured_TP`, `measured_LRA`, `measured_thresh`, `offset` via `loudnorm=I=-14:TP=-1.5:LRA=7:print_format=json`.
- **Pass 2**: Apply `linear=true` with Pass 1 measurements for zero dynamic pumping, duck BGM `-12 dB` under voiceover using `sidechaincompress=threshold=0.02:ratio=8:attack=15:release=350:makeup=1`, and cap peaks with `alimiter=limit=0.95`.

### Multi-Clip `xfade`, Pixel Formats & Zero-Disk Stdin Piping
- Normalize all branches before `xfade` (`fps=60,scale=1920:1080,setsar=1,format=yuv420p,settb=AVTB`) to prevent `main timebase do not match` errors.
- Always emit `-pix_fmt yuv420p -movflags +faststart` (and `-tag:v hvc1` for H.265/HEVC) for Safari/QuickTime/iOS playback.
- When piping raw RGBA frames from Node.js/Playwright (`image2pipe` / `-f rawvideo -pix_fmt rgba`) or Python NumPy, await `drain` on backpressure and close `stdin` cleanly before awaiting process exit.

### Automated `5x4` Visual QA Contact Sheet
```bash
ffmpeg -y -i master.mp4 \
  -vf "fps=2,scale=320:180,drawtext=text='f=%{n} t=%{pts\:hms}':x=8:y=8:fontsize=14:fontcolor=yellow:box=1:boxcolor=black@0.65,tile=5x4" \
  -frames:v 1 qa_contact_sheet_5x4.png
```
Inspect `qa_contact_sheet_5x4.png` in a single multimodal review turn to verify typography safe zones, font loading, contrast, and zero blank/frozen spans.

## 4. Monebod Tools

- `video_compose` — Unified 4-engine render orchestrator (`ffmpeg`, `remotion`, `hyperframes`, `motion_canvas`).
- `ffmpeg_mastering` — `master_audio` (2-pass EBU R128 + `sidechaincompress`), `contact_sheet_5x4`, `normalized_xfade`, `prores_alpha_overlay`, `burn_ass_karaoke`, `pipe_raw_rgba_to_mp4`.
- `hyperframes_compose` — HyperFrames HTML timeline compiler and deterministic renderer.
- `remotion_caption_burn` — TikTok/editorial caption burn-in via Remotion.
