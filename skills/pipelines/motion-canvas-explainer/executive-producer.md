# Executive Producer — Motion Canvas Explainer Pipeline

## When to Use

Run the `motion-canvas-explainer` pipeline for technical explainers, math/transformer visualizations, 45-minute style halftone commercials (`Pocketsflow` pattern), and multi-act procedural vector animations built in Motion Canvas (`function*` + `yield*` + `createSignal`), Remotion + R3F, or HyperFrames.

Read `skills/core/motion-canvas-and-ffmpeg-mastering.md` before executing any stage.

## Stage Flow

| Stage | Director | Core Tools | Gate |
|---|---|---|---|
| `research` / `idea` | `research-director` / `idea-director` | — | Confirm topic, runtime (`motion_canvas`, `remotion`, `hyperframes`), and FPS (`30`/`60`) |
| `proposal` | `proposal-director` | `video_compose` | Lock `render_runtime`, voiceover plan, modular act split (`<= 450–1,100 LOC`), cost |
| `script` | `script-director` | — | Write narration with `waitUntil()` cue markers and sparse on-screen labels |
| `scene_plan` | `scene-director` | — | Map acts in `timelineRegistry.ts`, signal graphs, halftone/attention shaders |
| `assets` | `asset-director` | `tts_selector`, `video_compose`, `music_library` | Generate VO and **mandatory `48000 Hz pcm_s16le` stereo `.wav` conversion** |
| `edit` | `edit-director` | `video_compose` | Bind `waitUntil()` markers, `window.__STUDIO_SEEK__`, deterministic PRNG `mulberry32` |
| `compose` | `compose-director` | `video_compose`, `ffmpeg_mastering` | Render (`--workers 1` if WebGL/HF) + 2-pass `-14 LUFS` + `sidechaincompress` + `5x4` sheet |
| `review` | `review-director` | `visual_qa_gate` | Inspect `qa_contact_sheet_5x4.png`, verify zero `waitUntil()` drift & Latin digits `0-9` |
| `publish` | `publish-director` | `export_bundle` | Archive prior media to `components/` and export SHA-256 bundle |

## Governance Rules

- **Mandatory `.wav` Audio Pre-Sync**: NEVER pass `.mp3` or `.aac` into Motion Canvas `src/project.ts`; always convert via `prepare_motion_canvas_audio()` to `48000 Hz pcm_s16le` stereo `.wav`.
- **HyperFrames WebGL/Video Guard**: Force `--workers 1` whenever scenes include WebGL or `<video>`.
- **Zero Context Collapse**: Split multi-act compositions into isolated `<= 450–1,100 LOC` act files driven by `timelineRegistry.ts`.
- **Latin Digits `0-9`**: Pin ASCII `0-9` across all pricing cards, timecodes, counters, and captions.
