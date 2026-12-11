# Beat-Synced 2D Anime MV, Studio QA & AI Video Policy (Layer 2 Master Guide)

This is the **Monebod** Layer 2 master guide for autonomous long-horizon production harnesses (Claude Code `CLAUDE.md` studio constitution), beat-locked 2D anime music videos ("UPPING MY P(DOOM)" architecture), GPU preflight, visual QA gates, and Monebod's **Runway-MCP-only AI video policy**.

## 1. Mandatory AI Video Policy (Runway-MCP-Only)

- **Runway MCP Connector ONLY**: All AI video generation in Monebod **MUST** route through `prepare_runway_call` -> `record_election` -> Runway MCP (`runway_video`).
- **Local Video Diffusion Blocked**: `wan_video`, `hunyuan_video`, `ltx_video_local`, `comfyui_video`, and ComfyUI video-diffusion node graphs (`Wan*`, `Hunyuan*`, `LTX*`, `SVD*`, `VHS_VideoCombine` in diffusion video graphs) are **hard-blocked by policy** (`validate_workflow_policy()` raises `PermissionError`, `execute()` returns `success=False`).
- **Allowed Local Uses**:
  - `gpu_preflight` (`tools/analysis/gpu_preflight.py`) — audits `torch.cuda`, `nvidia-smi` SM version (e.g., SM 12.0 Blackwell), `bf16`, `fp8_hw`, VRAM, `ffmpeg`, and `blender`.
  - ComfyUI for **still image / LoRA / relight / upscale** workflows only (RTX 5060 Ti 16GB safe flags: `--lowvram --fast fp8_matrix_mult --cache-lru 1 --offline --disable-partner-nodes`).
  - Subscription-first `claude -p` for autonomous orchestration (never `ANTHROPIC_API_KEY`).

## 2. Beat-Synced 2D Anime Music Video Pipeline (`beat_shotlist_planner`)

Splits production into four deterministic stages to prevent beat drift and character identity collapse across multi-minute MVs:

1. **Stage 1 — Audio & Voice Brief Ingestion (`openai-whisper` + `librosa`)**:
   - `whisper.load_model("medium")` extracts word-level timestamps (`word`, `start_sec`, `end_sec`, `prob`).
   - `librosa` runs Harmonic-Percussive Source Separation (HPSS) + `beat_track` + `onset_strength` + 24 fps RMS envelope interpolation into `audio_features.json`.
2. **Stage 2 — 8-Beat Bar-Quantized Storyboard (`shots.json`)**:
   - `beat_shotlist_planner` quantizes shots strictly to 8-beat musical bars (`eye_title`, `kinetic_loss`, `idol_trio_working`, etc.) with exact frame boundaries (`24 fps`), camcorder HUD stamps, and onset triggers.
3. **Stage 3 — Programmatic 2D Anime Renderer**:
   - Combines SVG character rigging (data-driven poses + downbeat `scaleY` squash/stretch + damped sinusoidal pendulum physics), Nano Banana 3 RGBA plates, cel exposure-sheet grids (`1px`), and subtle paper grain.
   - Modularize multi-act codebases into `<= 450–1,100 LOC` files driven by a declarative `timelineRegistry.ts` and seeded PRNG (`mulberry32(seed)` / `random.Random(seed)`) to prevent LLM context collapse.
4. **Stage 4 — Unattended Visual QA Loop & Master Mux**:
   - Render -> `visual_qa_gate` -> FFmpeg `tile=5x4` / `4x3` contact sheet -> fix -> re-render, then mux master H.264 (`yuv420p`, `crf 16`, `-ar 48000`).

## 3. Automated Visual QA Gate (`visual_qa_gate`)

Before any scene or render passes to `publish`:
- Sample frames via FFmpeg and compute BT.709 luminance: `Y = 0.2126*R + 0.7152*G + 0.722*B`.
- **Blank / Clipped Frame Gate**: Fail if `min(std(Y)) < 3.5` or `> 96%` of pixels are clipped/saturated.
- **Frozen Sequence Gate**: Fail if inter-frame `mean_diff < 1.2` across animated spans.
- Emit `contact_sheet.png` so a vision review verifies typography legibility, zero overlap, and transition timing in one pass.

## 4. Monebod Tools

- `beat_shotlist_planner` — Whisper word timestamps + Librosa HPSS beat/onset/RMS -> 8-beat quantized `shots.json`.
- `visual_qa_gate` — BT.709 blank/clipping/freeze detector + contact sheet generator.
- `gpu_preflight` — CUDA/SM/BF16/FP8/VRAM/FFmpeg/Blender workstation audit.
- `prepare_runway_call` / `runway_video` — Governed AI video generation path when B-roll/hero AI shots are needed.
