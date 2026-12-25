# Monebod - Shared Project Context

This is the single source of truth for project architecture and conventions. All platform-specific agent files (`CLAUDE.md`, `CODEX.md`, `CURSOR.md`, `COPILOT.md`, `AGENTS.md`) point here and to `AGENT_GUIDE.md` instead of duplicating this content.

## Identity

**Monebod** is an agent-orchestrated omnimedia, 3D, interactive web, print, and mobile application production platform spanning **31 declarative pipelines**, **7 Master Guide technical stacks**, **136+ registry tools**, the **`monebod` CLI**, the **`monebod` MCP server**, and **`Monebod Studio` (`http://127.0.0.1:4750`)**.

> **Legacy compatibility note:** `om` (`bin/om`, `cli/om.py`) and `openmontage-mcp` (`mcp_server/openmontage_mcp.py`) are preserved as thin backwards-compatibility shims forwarding to the `monebod` CLI and `mcp_server/monebod_mcp.py`.

## Architecture: Instruction-Driven (Agent-First)

The AI agent IS the intelligence. Python exists only for tools and persistence. Everything else — orchestration, creative decisions, review, stage transitions — lives in instructions (YAML manifests + markdown skills) the agent follows.

```
Agent reads pipeline manifest (YAML) → reads stage director skill (MD)
→ uses tools (Python BaseTool / MCP workbench) → self-reviews (meta skill)
→ checkpoints (Python utility) → presents to human for approval
```

**No Python orchestrator, no Python reviewer, no Python handlers.** The agent drives the pipeline.

## Mandatory Owner Rules

1. **Dual-Provider AI Image & Video Generation (Google Flow + Runway MCP)**: All AI image and video generation routes through **BOTH Google Flow (`prepare_flow_call` → user approval → `record_election` → `google-flow` MCP / `google_flow_image` / `google_flow_video`) AND Runway MCP (`prepare_runway_call` → user approval → `record_election` → Runway MCP)**. Flow image generation is strictly pinned to **Nano Banana 3 (`nano3` / `BELUGA_THINKING_MED`)** and utilizes the full Flow stack (`image layers`, `image svg`, `@Character` entities, Agent-Mode `instructions`, Omni 1.2 Flash / Veo 3.1 Lite, `video extend`, `video edit`, `scene`, `movie`). Local video-diffusion models (`wan_video`, `hunyuan_video`, `ltx_video_local`, `comfyui_video` diffusion graphs) remain policy-blocked (`validate_workflow_policy()`).
2. **Subscription-first `claude -p`**: Long-horizon autonomous orchestration uses subscription-first `claude -p` (never `ANTHROPIC_API_KEY` in runtime).
3. **Never delete media (`components/`)**: Superseded, rejected, or prior media assets are archived under `components/` beside the work — never deleted.
4. **Latin digits `0-9` only (`ar-KW-u-nu-latn`)**: Never emit Arabic-Indic (`٠-٩`) or Extended Arabic-Indic (`۰-۹`) numerals in Arabic/RTL videos, print PDFs, web apps, mobile apps, or Monebod Studio UI; always pin `ar-KW-u-nu-latn`.
5. **Zero Vercel**: Never emit `vercel.json`, `@vercel/*` packages, or Vercel deployment instructions. Target self-hosted static `dist/` tarballs, `nginx`, Docker, `systemd`, or non-Vercel object/edge hosting.
6. **Related-tests-only**: Never run the full `pytest` or `vitest` test suite. Run only tests covering the modules and files changed.

## Source of Truth

- **Agent guide & contract:** [`AGENT_GUIDE.md`](AGENT_GUIDE.md) (tool inventory, 30-pipeline selection, stage agents, protocols)
- **Quick start:** [`START_HERE.md`](START_HERE.md)
- **Skill index:** `skills/INDEX.md`
- **Tool registry:** `tools/tool_registry.py`
- **Pipeline manifests (30 total):** `pipeline_defs/*.yaml`
- **Artifact schemas:** `schemas/artifacts/*.schema.json`
- **Style playbooks:** `styles/*.yaml` (schema: `schemas/styles/playbook.schema.json`)
- **Stage director skills:** `skills/pipelines/<pipeline>/<stage>-director.md`
- **Meta skills:** `skills/meta/*.md` (`reviewer`, `checkpoint-protocol`, `taste-direction`, `print-production`, `skill-creator`)
- **Architecture deep-dive:** [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

## Knowledge Architecture (3 Layers)

```
Layer 1: tools/tool_registry.py     → "What tools exist" (runtime capabilities, status, cost)
Layer 2: skills/                    → "How Monebod uses them" (project conventions + 7 Master Guide skills)
Layer 3: .agents/skills/            → "How the technology works" (vendor API rules, skills.sh)
```

Each tool's `agent_skills[]` field bridges Layer 1 → Layer 3. See `skills/INDEX.md` for the full mapping.

## Control Surfaces & Studio (`:4750`)

- **`monebod` CLI** (`bin/monebod` / `monebod` console script; legacy `bin/om` / `om` shim): invokes `lib/studio_api.py` (`actor="human"`).
- **`monebod` MCP server** (`mcp_server/monebod_mcp.py`, legacy `openmontage_mcp.py` / `openmontage-mcp` shim): stdio MCP server registered in `.mcp.json` exposing pipeline control, Print/Maison gates, Runway election, and `run_workbench_tool` for 20 studio workbench tools (`SpriteHop`, `LiveSurfaceText`, `ImageTo2DRpg`, `Parallax`, `Relight`, `Thumbgen`, `BlenderFilm`, `ThreeJS`, `Babylon`, `GlbOptimizer`, `MotionCanvas`, `FfmpegMastering`, `DspSynth`, `PodcastMaster`, `BiomechanicsGrader`, `H3StrategyMap`, `WebScaffold`, `MobileScaffold`, `CarouselSlicer`, `ExportBundle`).
- **Monebod Studio (`:4750`)** (`studio-ui/` React/Tailwind frontend + `backlot/` FastAPI/SSE server via `python -m backlot open` or `serve --port 4750`; `MONEBOD_PORT=4750`, legacy `BACKLOT_PORT` fallback): provides Command Hub, Co-Production Board, NanoBanana Lab, 3D & Relight, Print QA, and App Simulator with dark/light theme and EN/AR (`ar-KW-u-nu-latn`) locale toggle.

## The 7 Master Guide Technical Stacks

1. **Part 1 — Nano Banana 3 Core, RGBA Sprites, Live Text & 2D Games** (`skills/core/nanobanana-3.md`): `gemini-nano-banana-3` Interactions & `generateContent` APIs, 8K `output_gcs_uri` guard, `nanobanana_core`, `rgba_asset_auditor` (`caBX` C2PA + alpha QA), `live_surface_text` (`{0,255}` binary masks), `sprite_sheet_builder` (`1024x256` RGBA + TexturePacker `atlas.json`), `image_to_2d_rpg` (Phaser 3), WebGL2 halftone reveal shaders.
2. **Part 2 — Parallax Web, Scrollytelling, Dynamic Relighting & Thumbnails** (`skills/creative/parallax-and-scrollytelling.md`, `skills/creative/dynamic-relighting.md`): 5-plane RGBA optical occlusion (`L0..L4`) with 4:4:4 AVIF/WebP + Vite/GSAP/Lenis, Maison Crumb scroll-scrubbed sequences, Three.js deferred Cook-Torrance G-buffer relighting (`albedo`, `normal`, `depth`, `roughness`), dual-conditioned `@img1`+`@img2` thumbnails.
3. **Part 3 — 3D Engines & Blender MCP** (`skills/core/blender-mcp-and-3d-engines.md`): Three.js WebGL2/WebGPU + TSL (`three/addons/`), React Three Fiber v8/v9 strict React pairing, Blender 4.5 LTS + `uvx mcp-for-blender` (`127.0.0.1:9876`) with detached `--background --render-anim` deadlock guard, pure-`bpy`/`bmesh` procedural films (`blender_procedural_film`), Babylon.js + Havok, `glb_optimizer` + `gltfjsx`.
4. **Part 4 — Programmatic Renderers, Motion Engines & FFmpeg Mastering** (`skills/core/motion-canvas-and-ffmpeg-mastering.md`): 4-engine `video_compose` (`remotion`, `hyperframes` with `--workers 1` WebGL/`<video>` guard, `motion_canvas` with mandatory 48 kHz 16-bit PCM `.wav` pre-sync, `ffmpeg`), companion timelines (GSAP, Motion, Anime.js v4, Lottie, Theatre.js), 2-pass linear EBU R128 (`-14 LUFS`, `sidechaincompress`), `5x4` visual QA contact sheets.
5. **Part 5 — Local Open-Source Media & GPU Preflight** (`skills/creative/beat-synced-anime-mv.md`, `docs/apple-silicon-mps.md`): `gpu_preflight` (CUDA / SM 12.0 / Apple Silicon MPS), ComfyUI headless API for **still images, LoRA, relight, and upscaling only** (local AI video diffusion models remain policy-blocked; AI video uses Google Flow + Runway MCP).
6. **Part 6 — Autonomous Long-Horizon Video & Beat-Synced 2D Anime MV** (`skills/creative/beat-synced-anime-mv.md`): subscription-first `claude -p` autonomous loop, `beat_shotlist_planner` (Whisper word timestamps + `librosa` HPSS/beat tracking, 8-beat bar quantization), pure-`bpy` procedural films.
7. **Part 7 — Procedural 3D Worlds, Zero-Asset DSP Audio, CV Biomechanics & H3 Maps** (`skills/creative/procedural-worlds-and-dsp-audio.md`, `skills/creative/cv-biomechanics-and-h3-maps.md`): zero-asset Three.js worlds (`turtle_black_hole`, `twisted_skyline`, `stone_murmuration`), `procedural_dsp_synth` & `podcast_master`, MediaPipe 33-keypoint + Lucas-Kanade/Savitzky-Golay `biomechanics_grader`, USGS/MRLC/Census -> H3 `h3_strategy_map`.

## Website & Mobile App Builders

Configured in `skills/core/website-and-mobile-engineering.md`, `pipeline_defs/website-builder.yaml`, and `pipeline_defs/mobile-app-builder.yaml`:

- **Website & PWA Builder (`website-builder`)**: Vite + React + TS, Next.js (`output: 'export'` or standalone — never Vercel), Astro, and PWA via `web_scaffold` → `web_design_bridge` (maps `styles/*.yaml` and `maison/houses/*.yaml` tokens + `ar-KW-u-nu-latn` `formatters.ts`) → `web_qa_gate` (typecheck, build, zero-Vercel scan, `arabic_indic_count == 0`, RTL + Playwright check) → `web_package_deploy` (static `dist/` tarball + `nginx.conf` / Docker / `systemd`).
- **Mobile App Builder (`mobile-app-builder`)**: Flutter (`/home/abood/flutter/bin/flutter`, `DEVELOPMENT_TEAM` injection, `lib/utils/formatters.dart` with `ar-KW-u-nu-latn`) or Expo/React Native via `mobile_scaffold` → `mobile_asset_kit` (iOS `AppIcon.appiconset` + Android adaptive `mipmap-*` + framed store screenshots) → `mobile_qa_gate` → `mobile_package_export` → `export_bundle` (SHA-256 checksummed omnimedia bundle).

## Key Patterns

- **Pipeline state machine:** `idea/research -> proposal -> script -> scene_plan -> assets -> edit -> compose -> publish` (or `brief -> design/concept -> assets -> build -> qa -> publish` for interactive, web, and mobile pipelines).
- **Instruction-driven stages:** Each stage has a director skill (MD) that teaches the agent HOW.
- **Capability-first tool design:** Selector tools (`tts_selector`, `image_selector`, `video_selector`, `screen_capture_selector`) plus explicit provider tools; AI video/image generation routes through dual-provider election (`prepare_flow_call` / `prepare_runway_call` / `prepare_dual_generation_plan` → `record_election`) across Google Flow (Nano Banana 3 images; Omni 1.2 Flash / Veo Lite video) and Runway MCP.
- **Style playbooks:** YAML defining visual language, typography, motion, audio, asset generation constraints.
- **Canonical artifacts:** 40 JSON schemas in `schemas/artifacts/` (`brief`, `script`, `scene_plan`, `asset_manifest`, `edit_decisions`, `render_report`, `publish_log`, `web_app_spec`, `mobile_app_spec`, `game_manifest`, `scrollytelling_spec`, `relight_gbuffers`, `cv_telemetry`, `geospatial_map`, `world_3d_spec`, `carousel_deck`, `podcast_episode`, etc.).
- **Every tool inherits from `tools/base_tool.py`** (`ToolContract`) and auto-registers in `tools/tool_registry.py`.
- **Checkpoint policy** lives in pipeline manifest (`human_approval_default` per stage) + `skills/meta/checkpoint-protocol.md`.
- **Reviewer** is a meta skill (`skills/meta/reviewer.md`), advisory, max 2 rounds.
- **Cost tracker** (`tools/cost_tracker.py`) manages budget: `estimate -> reserve -> reconcile`.

## Key Files

| File | Purpose |
|------|---------|
| `config.yaml` | Global configuration |
| `lib/config_model.py` | Runtime config loader (Pydantic) |
| `lib/checkpoint.py` | Checkpoint writer/reader |
| `lib/pipeline_loader.py` | Pipeline manifest loader + helpers |
| `lib/media_profiles.py` | Platform-specific render profiles |
| `lib/studio_api.py` | Shared backend API for `monebod` CLI and `monebod` MCP server |
| `mcp_server/monebod_mcp.py` | Primary `monebod` MCP server (`openmontage_mcp.py` shim) |
| `studio-ui/` & `backlot/` | Monebod Studio frontend & FastAPI/SSE server (`:4750`) |
| `styles/playbook_loader.py` | Style playbook loader + validator + design intelligence |
| `tools/base_tool.py` | `ToolContract` base class |
| `tools/tool_registry.py` | Tool discovery and reporting |
| `tools/cost_tracker.py` | Budget governance |
| `tools/video/video_stitch.py` | Multi-clip assembly (stitch, spatial, validate, preview) |
| `tools/video/video_compose.py` | Runtime-aware composition orchestrator (`remotion` / `hyperframes` / `motion_canvas` / `ffmpeg`) |
| `tools/video/hyperframes_compose.py` | HyperFrames runtime (`--workers 1` WebGL/`<video>` guard) |
| `tools/graphics/threejs_world.py` | Local semantic 3D-world authoring & HyperFrames atelier workspaces |
| `tools/graphics/threejs_asset_catalog.py` | CC0 GLTF/GLB catalog acquisition and provenance |
| `tools/graphics/atlas_3d.py` / `fal_3d.py` | Textured/PBR GLB mesh generation & image-to-3D |
| `tools/graphics/blender_world.py` / `blender_mcp_bridge.py` / `blender_procedural_film.py` | Blender 4.5 LTS assembly, `mcp-for-blender` (`:9876`), and pure-`bpy` procedural films |
| `tools/character/character_animation.py` | Local character specs, SVG rig plans, pose libraries, action timelines, QA |
| `tools/publishers/export_bundle.py` | SHA-256 omnimedia bundle packager |
| `lib/film_company/` | Film company engine: shot inheritance (`shots.py`), shot compiler (`compiler.py`), script supervisor (`continuity.py`), production office (`office.py`), roster loader, API (`api.py`) |
| `tools/film/` | `film_shot_compiler`, `continuity_check`, `production_office`, `animatic` (plus `tools/publishers/deliverables_planner.py`, `tools/analysis/film_qc.py`) |
| `lib/cartoon/`, `tools/cartoon/`, `style_packs/` | Cartoon shows: strict style packs, `style_pack_loader` (list, import, resolve with overrides) and `style_gate` (measured rules, then the local vision model). A show on disk: `series.py` (bible, voices, season, episode pins), `library.py` and `series_library`, `ledger.py` |
| `skills/studio/` | The company: `roster.yaml` (31 departments, 6 divisions) and one role card per department |
| `skills/core/` | Core Layer-2 Master Guide skills (`nanobanana-3.md`, `blender-mcp-and-3d-engines.md`, `motion-canvas-and-ffmpeg-mastering.md`, `website-and-mobile-engineering.md`, `hyperframes.md`, `remotion.md`, `ffmpeg.md`, etc.) |
| `remotion-composer/src/components/` | Remotion components & charts |
| `tests/qa/` | Quality validation test scripts |

## Available Pipelines

| # | Pipeline | Manifest | Category / Focus |
|---|---|---|---|
| 1 | `animated-explainer` | `pipeline_defs/animated-explainer.yaml` | Generated explainer video |
| 2 | `animation` | `pipeline_defs/animation.yaml` | Motion-graphics & kinetic typography |
| 3 | `avatar-spokesperson` | `pipeline_defs/avatar-spokesperson.yaml` | Presenter-led avatar & lip-sync |
| 4 | `beat-synced-mv` | `pipeline_defs/beat-synced-mv.yaml` | Beat-synced 2D anime music video |
| 5 | `character-animation` | `pipeline_defs/character-animation.yaml` | Local rigged SVG/GSAP character animation |
| 6 | `cinematic` | `pipeline_defs/cinematic.yaml` | Trailers, brand films, mood-led edits |
| 7 | `clip-factory` | `pipeline_defs/clip-factory.yaml` | Short-form batch clip extraction |
| 8 | `cv-biomechanics-hud` | `pipeline_defs/cv-biomechanics-hud.yaml` | 33-keypoint pose & barbell velocity HUD |
| 9 | `documentary-montage` | `pipeline_defs/documentary-montage.yaml` | Retrieval-first archival/stock montage |
| 10 | `dynamic-relighting` | `pipeline_defs/dynamic-relighting.yaml` | Single-photo G-buffer deferred PBR relight |
| 11 | `editorial-magazine` | `pipeline_defs/editorial-magazine.yaml` | Art-led editorial magazine (12 stages) |
| 12 | `framework-smoke` | `pipeline_defs/framework-smoke.yaml` | Minimal Phase 0 contract smoke test |
| 13 | `geospatial-strategy-map` | `pipeline_defs/geospatial-strategy-map.yaml` | Public-data H3 hex strategy map |
| 14 | `hybrid` | `pipeline_defs/hybrid.yaml` | Source footage + generated support |
| 15 | `image-studio` | `pipeline_defs/image-studio.yaml` | Print studio: stills, carousels, posters |
| 16 | `kli-daily-reel` | `pipeline_defs/kli-daily-reel.yaml` | Unattended Arabic 9:16 daily reel |
| 17 | `localization-dub` | `pipeline_defs/localization-dub.yaml` | Transcript-first subtitles & dubbing |
| 18 | `magazine` | `pipeline_defs/magazine.yaml` | Multi-page magazines, catalogs & reports |
| 19 | `maison-campaign` | `pipeline_defs/maison-campaign.yaml` | High-art luxury house campaign |
| 20 | `maison-drawing-series` | `pipeline_defs/maison-drawing-series.yaml` | Numbered drawing plates with style lock |
| 21 | `maison-issue` | `pipeline_defs/maison-issue.yaml` | Collectible Maison art magazine |
| 22 | `mobile-app-builder` | `pipeline_defs/mobile-app-builder.yaml` | Flutter / Expo iOS & Android builder |
| 23 | `motion-canvas-explainer` | `pipeline_defs/motion-canvas-explainer.yaml` | Motion Canvas + HyperFrames + Remotion |
| 24 | `parallax-scrollytelling` | `pipeline_defs/parallax-scrollytelling.yaml` | 5-plane RGBA parallax & scrollytelling |
| 25 | `podcast-repurpose` | `pipeline_defs/podcast-repurpose.yaml` | Podcast-to-video & audio mastering |
| 26 | `screen-demo` | `pipeline_defs/screen-demo.yaml` | Real capture & synthetic TerminalScene |
| 27 | `sprite-and-2d-game` | `pipeline_defs/sprite-and-2d-game.yaml` | Sprite Hop, live text, image-to-2D-RPG |
| 28 | `talking-head` | `pipeline_defs/talking-head.yaml` | Speaker footage edit & captions |
| 29 | `3d-world-and-film` | `pipeline_defs/3d-world-and-film.yaml` | Blender MCP / `bpy` / Three.js / Babylon |
| 30 | `website-builder` | `pipeline_defs/website-builder.yaml` | Vite / Next.js / Astro / PWA builder |
| 31 | `campaign-film` | `pipeline_defs/campaign-film.yaml` | Full film company: bible -> atomic shots -> office -> shoot -> post -> deliverables -> QC |
| 32 | `family-tree` | `pipeline_defs/family-tree.yaml` | Painted family tree wall prints from a family's own list |
| 33 | `cartoon-series` | `pipeline_defs/cartoon-series.yaml` | One cartoon show: style, bible, cast, library, voices, season |

## When Building New Pipelines

1. Create a YAML manifest in `pipeline_defs/` (validated by `pipeline_manifest.schema.json`).
2. Create stage director skills in `skills/pipelines/<pipeline-name>/`.
3. Reference meta skills (`reviewer`, `checkpoint-protocol`) in the manifest.
4. Add compatible playbooks to the manifest.
5. Add contract tests in `tests/contracts/`.

## When Building New Tools

1. Inherit from `tools/base_tool.py` `BaseTool`.
2. Put the tool in the correct capability package (`tools/audio/`, `tools/video/`, `tools/enhancement/`, `tools/analysis/`, `tools/graphics/`, `tools/avatar/`, `tools/subtitle/`, `tools/publishers/`).
3. Prefer the selector-plus-provider pattern (`*_selector` + concrete provider tool).
4. Set all contract fields (`name`, `version`, `tier`, `capability`, `provider`, `supports`, `fallback_tools`, `agent_skills`, etc.).
5. Implement `execute()` returning a `ToolResult`.
6. Let discovery happen through `tools/tool_registry.py`; do not depend on ad hoc imports.
7. Add a JSON schema in `schemas/tools/` if the tool has complex I/O.
8. Add targeted tests covering the new tool and run only related tests.
