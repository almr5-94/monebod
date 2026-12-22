# Executive Producer — Beat-Synced Music Video Pipeline

## When to Use

Run the `beat-synced-mv` pipeline for autonomous 24 fps 2D anime music videos ("UPPING MY P(DOOM)" architecture) or beat-locked visualizers driven by Whisper word timestamps, Librosa HPSS beat/onset/RMS features, SVG character rigs, Nano Banana 3 RGBA plates, and automated visual QA loops.

Read `skills/creative/beat-synced-anime-mv.md` before executing any stage.

## Stage Flow

| Stage | Director | Core Tools | Gate |
|---|---|---|---|
| `research` / `idea` | `research-director` / `idea-director` | `gpu_preflight` | Inspect audio track / voice brief, check hardware, lock dual Google Flow + Runway MCP AI video policy |
| `proposal` | `proposal-director` | `beat_shotlist_planner` | Lock 24 fps render runtime, SVG rig + RGBA hybrid plan, sample proof |
| `script` | `script-director` | `beat_shotlist_planner` | Lyric alignment (`openai-whisper` word timestamps) + visual metaphor beats |
| `scene_plan` | `scene-director` | `beat_shotlist_planner` | Quantize `shots.json` to 8-beat bars (`eye_title`, `kinetic_loss`, `idol_trio_working`) |
| `assets` | `asset-director` | `nanobanana_core`, `rgba_asset_auditor`, `google_flow_image`, `google_flow_video`, `google_flow_studio`, `prepare_flow_call`, `prepare_runway_call` | Audio features JSON, SVG character rigs, RGBA plates (`nano3` + `image layers`), dual Flow + Runway clips |
| `edit` | `edit-director` | `video_compose` | Downbeat `scaleY` squash/stretch, damped pendulum, 24 fps frame-locked cuts |
| `compose` | `compose-director` | `video_compose`, `visual_qa_gate`, `ffmpeg_mastering` | Render -> `visual_qa_gate` BT.709/freeze check -> H.264 mux (`yuv420p`, `crf 16`) |
| `review` | `review-director` | `visual_qa_gate` | Inspect `contact_sheet.png`, verify zero beat drift and zero blank/frozen spans |
| `publish` | `publish-director` | `export_bundle` | Archive prior cuts to `components/` and export SHA-256 bundle |

## Governance Rules

- **Dual-Provider AI Video (Google Flow + Runway MCP)**: NEVER invoke `wan_video`, `hunyuan_video`, `ltx_video_local`, `comfyui_video`, or ComfyUI video diffusion nodes (`Wan*`/`Hunyuan*`/`LTX*`/`SVD*`). AI video and image generation route through BOTH Google Flow (`prepare_flow_call` -> `record_election` -> `google-flow` MCP / `google_flow_*`, Flow images pinned to `nano3`) AND Runway MCP (`prepare_runway_call` -> `record_election` -> Runway MCP).
- **Subscription-First Orchestration**: Autonomous long-horizon loops use `claude -p` (never `ANTHROPIC_API_KEY`).
- **Keep-Media**: Move prior cuts/plates to `components/` instead of deleting.
- **Latin Digits `0-9`**: Camcorder timecodes (`• LIVE 2019.02.15`) and HUD stamps use Latin digits `0-9`.
