# Monebod — Skill Index

> For the full agent onboarding guide, see [`AGENT_GUIDE.md`](../AGENT_GUIDE.md) in the project root.

This file lists all available Layer 2 skills and documents the 3-layer knowledge architecture.

## Knowledge Architecture

```
Layer 1: tools/tool_registry.py          "What tools exist and what they can do"
         tools/base_tool.py               Each tool declares: capabilities, tier, status,
                                          dependencies, cost, and agent_skills[]

         ↕ agent_skills[] points to ↕

Layer 2: skills/                          "How Monebod uses these tools"
         Project-specific conventions:     Pipeline integration, artifact mappings,
         {core,creative,meta,pipelines}/   enhancement chain order, quality checklists

         ↕ references underlying tech in ↕

Layer 3: .agents/skills/                  "How the technology itself works"
         Generic API knowledge from        Correct import paths, code patterns,
         skills.sh (47+ installed skills)  constraints, parameters — tech-agnostic
```

**How the agent uses this:**
1. The orchestrator queries Layer 1 (`tool_registry.support_envelope()`) to see what's available
2. Each tool's `agent_skills[]` field names the Layer 3 skills it relies on
3. Layer 2 skills (this directory) teach the agent Monebod-specific conventions
4. Layer 3 skills (`.agents/skills/`) provide generic API knowledge, loaded on-demand

### Platform Policies (Mandatory Across All Skills)

- **AI Image & Video Generation (Dual-Provider):** Must use **BOTH Google Flow** (`prepare_flow_call` -> `record_election` -> `google-flow` MCP / `google_flow_image` with Nano Banana 3 `nano3` only / `google_flow_video` with Omni 1.2 Flash or Veo 3.1 Lite) **AND Runway MCP** (`prepare_runway_call` -> `record_election` -> Runway MCP). See `skills/core/google-flow.md`. Local diffusion video tools (`wan_video`, `hunyuan_video`, `ltx_video_local`, `comfyui_video`) and ComfyUI video-diffusion graphs remain blocked by policy.
- **Orchestration:** Subscription-first `claude -p` (never `ANTHROPIC_API_KEY`).
- **Keep-Media Rule:** Never delete superseded media; archive previous assets under `components/`.
- **Localization & Numerals:** Latin digits `0-9` only (pin `ar-KW-u-nu-latn` in Arabic/RTL UIs, HUDs, and print).
- **Zero Vercel:** Never emit `vercel.json`, `@vercel/*` dependencies, or Vercel deployment configs.

## Capability Families & Tool Discovery

Every tool declares a `capability` (what it does) and a `provider` (who/what powers it). The registry groups tools by capability so agents can discover all options for a given task.

### Selector / Provider Pattern

For capability families with multiple providers (TTS, video generation), the architecture uses:
- **Selector tool** (`tts_selector`, `video_selector`, `image_selector`) — routes to the best available provider based on requirements, API key availability, and cost. Selectors auto-discover providers from the registry. Agents should default to selectors when the user hasn't specified a provider.
- **Provider tools** — call a specific provider directly. Agents use these when the user explicitly requests a provider or when the selector's routing isn't appropriate.

### Capability Family Reference

**Do not maintain a hardcoded tool list.** The registry is the single source of truth. Query it at runtime:

```bash
python -c "from tools.tool_registry import registry; import json; registry.discover(); print(json.dumps(registry.capability_catalog(), indent=2))"
```

Key capability families to look for in the output:

| Capability | Selector | Discovery |
|---|---|---|
| `tts` | `tts_selector` | Auto-discovers all `capability="tts"` tools |
| `video_generation` | `video_selector` | Runway MCP policy-governed AI video generation |
| `image_generation` | `image_selector` | Auto-discovers all `capability="image_generation"` tools (incl. `nanobanana_core`, `live_surface_text`, `multimodal_thumbgen`) |
| `game_assets` | — | `sprite_sheet_builder`, `image_to_2d_rpg` |
| `scrollytelling` | — | `parallax_site_builder`, `crumb_scrollytelling` |
| `audio_processing` | — | FFmpeg-based local tools, `procedural_dsp_synth`, `podcast_master` |
| `enhancement` | — | Mixed providers (`rgba_asset_auditor`, `dynamic_relight_engine`, `upscale`, `face_restore`, `bg_remove`) |
| `analysis` | — | Mixed providers (`gpu_preflight`, `visual_qa_gate`, `beat_shotlist_planner`, `video_understand`) |
| `cv_analytics` | — | `biomechanics_grader`, `cv_tracked_overlay` |
| `geospatial_maps` | — | `h3_strategy_map` |
| `web_builder` | — | `web_scaffold`, `web_design_bridge`, `web_qa_gate`, `web_package_deploy` |
| `mobile_builder` | — | `mobile_scaffold`, `mobile_asset_kit`, `mobile_qa_gate`, `mobile_package_export` |
| `character_animation` | — | Local character specs, SVG rigs, pose libraries, action timelines, previews, and QA |
| `3d_world_generation` | — | `threejs_world`, `babylon_scene`, `procedural_zero_asset_worlds` |
| `3d_asset_acquisition` | — | `threejs_asset_catalog`, `glb_optimizer` |
| `3d_asset_generation` | — | Atlas/fal textured mesh generation and reconstruction for unique scene assets |
| `3d_world_rendering` | — | `blender_world`, `blender_mcp_bridge`, `blender_procedural_film` |
| `graphics` | — | Local rendering tools |
| `music_library` | — | Discovers user-provided local tracks |
| `music_search` | — | Discovers royalty-free search/download providers |
| `music_generation` | — | Discovers paid/local generation providers |
| `subtitle` | — | Pure Python |
| `avatar` | — | Local GPU models |
| `video_post` | — | FFmpeg-based local tools (`ffmpeg_mastering`) |
| `publishing` | — | `carousel_slicer`, `export_bundle` |

### Adding New Tools

1. Place the tool in the correct capability folder (or create a new one under `tools/`)
2. Set `capability` and `provider` in the class definition (default `"monebod"`)
3. If joining a multi-provider family, the existing selector discovers it automatically
4. Attach relevant Layer 2 and Layer 3 skills via `agent_skills[]`
5. The registry discovers tools automatically — no manual registration needed
6. **No other files need updating** — selectors, manifests, and instructions all derive from the registry

## Core Skills

| Skill | File | Trigger | Agent Skills (Layer 3) |
|-------|------|---------|----------------------|
| FFmpeg | `core/ffmpeg.md` | Video encoding, filtering, composition | `ffmpeg`, `video-toolkit` |
| Remotion | `core/remotion.md` | React-based composition, Phase 3+ | `remotion-best-practices`, `remotion` |
| HyperFrames | `core/hyperframes.md` | HTML/CSS/GSAP composition runtime — kinetic typography, music-to-video, product promos, website capture. Vendored at v0.7.17 (2026-06-27). | `hyperframes` (router) -> `hyperframes-core`, `hyperframes-creative`, `hyperframes-media`, `hyperframes-animation`, `hyperframes-cli`, `hyperframes-registry`, `media-use`, `motion-graphics`, `music-to-video`, `website-to-video`, `remotion-to-hyperframes`, `gsap-core`, `gsap-timeline` |
| **Nano Banana 3 Core** | `core/nanobanana-3.md` | **Interactions + `generateContent` (`BASE_IMAGE`+`MASK`), RGBA sprites (`1024x256`), 8K GCS guard, C2PA `caBX`, `image_to_2d_rpg`, WebGL2 halftone** | — |
| **Blender MCP & 3D Engines** | `core/blender-mcp-and-3d-engines.md` | **Three.js WebGPU/TSL, R3F + `@remotion/three`, `mcp-for-blender` (port `9876` + deadlock guard), pure `bpy` films, Babylon.js, `glb_optimizer`** | `threejs-world-generation`, `3d-asset-generation` |
| **Motion Canvas & FFmpeg Mastering** | `core/motion-canvas-and-ffmpeg-mastering.md` | **Motion Canvas `yield*` + mandatory `48 kHz .wav` pre-sync, HyperFrames `--workers 1` WebGL rule, 2-pass `-14 LUFS`, `5x4` QA sheet, `__STUDIO_SEEK__`** | `ffmpeg`, `remotion-best-practices`, `hyperframes` |
| **Website & Mobile Engineering** | `core/website-and-mobile-engineering.md` | **Vite/Next.js/Astro/PWA (`web_scaffold`, zero Vercel), Flutter `CHZPP8J8LH` & Expo (`mobile_scaffold`), `ar-KW-u-nu-latn` Latin digits `0-9`** | `tailwind-design-system`, `web-design-guidelines` |
| WhisperX | `core/whisperx.md` | Transcription with word-level timestamps — default STT (offline, free) | `speech-to-text` |
| Azure STT | (tool: `azure_stt`) | Optional cloud speech-to-text, word-level timestamps — preferred when `AZURE_SPEECH_KEY` is set | `azure-speech-to-text` |
| Azure TTS | (tool: `azure_tts`) | Optional cloud neural narration (SSML prosody, express-as styles) — same Speech key as `azure_stt` | `azure-text-to-speech` |
| Subtitle Sync | `core/subtitle-sync.md` | Subtitle timing and alignment | `remotion-best-practices` |
| Color Grading | `core/color-grading.md` | FFmpeg color profiles, LUT workflow, accessibility | `ffmpeg` |

## Creative Skills

| Skill | File | Trigger | Agent Skills (Layer 3) |
|-------|------|---------|----------------------|
| Video Editing | `creative/video-editing.md` | Cut decisions, pacing, rhythm | `ffmpeg`, `video-toolkit` |
| Enhancement Strategy | `creative/enhancement-strategy.md` | Overlay placement and density | `ffmpeg` |
| Data Visualization | `creative/data-visualization.md` | Chart type selection, animation, label placement | `d3-viz`, `remotion-best-practices` |
| Video Stitching | `creative/video-stitching.md` | Multi-clip assembly, AI clip chaining, spatial composition | `ffmpeg`, `video-toolkit` |
| Video Gen Prompting | `creative/video-gen-prompting.md` | Universal video generation prompt vocabulary; **canonical 5-aspect spec** (Subject / Motion / Scene / Spatial / Camera); ~200 cinematography primitives | `ai-video-gen`, `ltx2`, `create-video` |
| ↳ Seedance Prompting | `creative/prompting/seedance-prompting.md` | Reference prompting guide (note: live AI video generation routes through Runway MCP only) | `seedance-2-0`, `ai-video-gen` |
| ↳ Grok Prompting | `creative/prompting/grok-prompting.md` | Grok image/video prompting, edit flows, reference-image video | `grok-media` |
| ↳ Sora Prompting | `creative/prompting/sora-prompting.md` | Sora 2 structured template, advanced fields | `ai-video-gen` |
| ↳ VEO Prompting | `creative/prompting/veo-prompting.md` | VEO 3.1 14-component structure, art movements | `ai-video-gen` |
| ↳ LTX Prompting | `creative/prompting/ltx-prompting.md` | LTX-2 6-element structure, audio prompting | `ltx2` |
| ↳ HunyuanVideo Prompting | `creative/prompting/hunyuan-prompting.md` | HunyuanVideo formula, I2V best practices | — |
| Storytelling | `creative/storytelling.md` | Narrative structure, hooks, pacing, Mayer's principles | — |
| Sound Design | `creative/sound-design.md` | Audio ducking, LUFS targets, SFX timing, AI TTS mixing | `elevenlabs` |
| Hand-drawn Explainer Styles | `creative/handdrawn-styles.md` | Three separate hand-drawn systems (paper folk / incised silhouette / bio texture): playbooks, construction specs, lexicon, per-family LoRAs, and the handdrawn-alive motion layer | `hyperframes`, `image-gen-usage` |
| Typography | `creative/typography.md` | Font selection, text sizing, safe zones, caption styling | — |
| ManimCE Usage | `creative/manim-usage.md` | Scene composition, animation timing, color usage | `manimce-best-practices` |
| Image Gen Usage | `creative/image-gen-usage.md` | Prompt consistency, hero reference, batch strategy | `flux-best-practices`, `bfl-api` |
| Image Provider Usage | `creative/image-provider-usage.md` | Provider selection (Nano Banana 3/FLUX/Grok/OpenAI/Recraft/stock), cost-quality tradeoffs | `flux-best-practices`, `bfl-api`, `grok-media` |
| 3D World Generation | `creative/3d-world-generation.md` | Semantic world planning, asset sourcing/generation, Blender assembly, and fidelity review | `3d-asset-generation`, `threejs-world-generation` |
| **Parallax & Scrollytelling** | `creative/parallax-and-scrollytelling.md` | **5-plane `L0..L4` RGBA optical occlusion, Vite+GSAP+Lenis, `ImageBitmap` ring buffer + `bmp.close()`, `svg_layering`, `@img1`+`@img2` `<= 2MB` thumbgen** | — |
| **Dynamic Relighting** | `creative/dynamic-relighting.md` | **4 pixel-registered G-buffers, Cook-Torrance PBR (`D_GGX`/`G_Smith`/`F_Schlick`), 32-step IGN raymarched `computeShadow()`, ACES** | — |
| **Beat-Synced Anime MV** | `creative/beat-synced-anime-mv.md` | **Whisper + Librosa HPSS 8-beat `shots.json`, SVG rigs + RGBA plates, `visual_qa_gate` BT.709 check, `gpu_preflight`, dual Google Flow + Runway MCP AI video** | `music-to-video` |
| **Google Flow Inside-Out** | `core/google-flow.md` | **Nano Banana 3 (`nano3`), 14-ref I2I, `image layers`/`svg`, `@Character`, Agent `instructions`, Omni 1.2 Flash / Veo Lite, `extend`, `edit`, `scene`, `movie` paired with Runway MCP** | `google-flow` |
| **Procedural Worlds & DSP Audio** | `creative/procedural-worlds-and-dsp-audio.md` | **`turtle_black_hole` 96-step GLSL, `twisted_skyline` PMREM+GTAO, `stone_murmuration` 2,400 boids, `procedural_dsp_synth`, `podcast_master`** | `threejs-shaders`, `threejs-postprocessing` |
| **CV Biomechanics & H3 Maps** | `creative/cv-biomechanics-and-h3-maps.md` | **MediaPipe PoseLandmarker + `HoughCircles` + `calcOpticalFlowPyrLK` 100-pt Push Press HUD; GDAL + `h3` v4 `[lon,lat]` 9-biome MapLibre 3D flyover** | — |
| B-Roll Planning | `creative/broll-planning.md` | Stock vs. generated decision, query construction, footage evaluation | — |
| Stock Sourcing Usage | `creative/stock-sourcing-usage.md` | Pexels/Pixabay usage, parameters, licensing, integration | — |
| Scene Detect Usage | `creative/scene-detect-usage.md` | Threshold tuning, algorithm selection, content presets | — |
| Diagram Gen Usage | `creative/diagram-gen-usage.md` | Complexity limits, progressive building, themes | `beautiful-mermaid` |
| Music Gen Usage | `creative/music-gen-usage.md` | BPM selection, prompt engineering, duration matching | `music`, `elevenlabs` |
| Background Removal | `creative/bg-remove-usage.md` | Model selection, alpha matting, compositing workflows | — |
| Upscaling | `creative/upscale-usage.md` | Scale factor, model selection, face-aware upscaling | — |
| Face Restoration | `creative/face-restore-usage.md` | CodeFormer/GFPGAN selection, fidelity tuning, vs face_enhance | — |
| Lip Sync | `creative/lip-sync-usage.md` | Wav2Lip model selection, dubbing workflows, input requirements | `faceswap` |
| Talking Head Gen | `creative/talking-head-gen-usage.md` | SadTalker/MuseTalk, photo-to-video, expression tuning | `avatar-video` |
| Video Understanding | `creative/video-understand-usage.md` | Visual QA, quality gating, scene classification | `video-understand` |

## Pipeline Type Skills

| Skill | File | When to Use |
|-------|------|-------------|
| Short-Form | `creative/short-form.md` | TikTok, Reels, Shorts — vertical 9:16, under 60s |
| Long-Form | `creative/long-form.md` | YouTube 10+ min — chapters, retention, end screens |
| Screen Recording | `creative/screen-recording.md` | Code walkthroughs, tutorials, software demos |
| Animation Pipeline | `creative/animation-pipeline.md` | Motion graphics, easing, transitions, composition |
| 3D World Generation | `creative/3d-world-generation.md` | Continuous Three.js terrain worlds with semantic regions, explicit blockout/production tiers, licensed GLTF/PBR assets, diagnostics, and deterministic camera paths |
| Character Animation Pipeline | `pipelines/character-animation/` | Rigged local cartoon characters, pose libraries, action timelines, SVG/Canvas/Remotion/HyperFrames rendering |
| Cinematic | `creative/cinematic.md` | Letterbox, film pacing, layered audio, color grading |
| Print Production (shared) | `meta/print-production.md` | Rules for both print pipelines: `page_render`, project layout, proof checks, Arabic/RTL, Latin digits |
| Image Studio Pipeline | `pipelines/image-studio/` | Still images at exact sizes: brief, concept, layout, assets, render, review, publish |
| Family Tree Pipeline | `pipelines/family-tree/` | Painted family tree wall prints from the family's own list: brief, records (names confirmed), concept (drafts), assets, render, review, publish |
| Cartoon Series Pipeline | `pipelines/cartoon-series/` | Set up a cartoon show once: brief, style pack, series bible, cast design, rig library, voice casting, season plan, pilot test, publish |
| Magazine Pipeline | `pipelines/magazine/` | Multi-page publications: brief, concept, editorial, layout (flatplan), assets, render (PDF), review, publish |
| **Sprite & 2D Game Pipeline** | `pipelines/sprite-and-2d-game/` | Nano Banana 3 `1024x256` RGBA sprite sheets, `{0,255}` live surface text, WebGL2 halftone shader, Phaser 3 2D RPG |
| **Parallax & Scrollytelling Pipeline** | `pipelines/parallax-scrollytelling/` | 5-plane `L0..L4` RGBA parallax sites, 6-stage `ImageBitmap` ring-buffer scrollytelling, `@img1`+`@img2` thumbnails |
| **Dynamic Relighting Pipeline** | `pipelines/dynamic-relighting/` | Interactive WebGL2 Cook-Torrance deferred PBR relighting & azimuth sweep MP4 from a single 2D photo |
| **3D World & Film Pipeline** | `pipelines/3d-world-and-film/` | Three.js WebGPU/TSL, R3F `<ThreeCanvas>`, Blender 4.5/`bpy` procedural films, Babylon.js, zero-asset worlds + DSP audio |
| **Motion Canvas Explainer Pipeline** | `pipelines/motion-canvas-explainer/` | Motion Canvas `yield*` coroutines (`48 kHz .wav` pre-sync), modular Remotion/R3F explainers, EBU R128 mastering |
| **Beat-Synced MV Pipeline** | `pipelines/beat-synced-mv/` | Whisper + Librosa 8-beat `shots.json`, 24 fps SVG/RGBA anime MV, `visual_qa_gate`, dual Google Flow + Runway MCP AI video |
| **CV Biomechanics HUD Pipeline** | `pipelines/cv-biomechanics-hud/` | MediaPipe PoseLandmarker + OpenCV barbell tracking, 8 telemetry channels, 100-pt Push Press rubric, 410px HUD MP4 |
| **Geospatial Strategy Map Pipeline** | `pipelines/geospatial-strategy-map/` | USGS/NLCD/TIGER + GDAL + `h3` v4 `[lon,lat]` 9-biome MapLibre GL JS 4.7 3D map & 60fps flyover MP4 |
| **Website Builder Pipeline** | `pipelines/website-builder/` | Vite/Next.js/Astro/PWA websites, design-token bridge, `ar-KW-u-nu-latn` Latin digits, zero Vercel, self-hosted `dist/` |
| **Mobile App Builder Pipeline** | `pipelines/mobile-app-builder/` | Flutter (`CHZPP8J8LH` iOS/Android/Web) & Expo apps, iOS/Android icon kits, `ar-KW-u-nu-latn` Latin digits, APK/AAB + Xcode tarball |

## Pipeline Stage Director Skills

Stage director skills teach the agent HOW to execute each pipeline stage. Each skill is a detailed markdown file with process steps, quality rubrics, and self-evaluation criteria.

### Animated Explainer Pipeline (`pipelines/explainer/`) — v2.0

| Skill | File | Stage | Key Capabilities |
|-------|------|-------|-----------------|
| **Executive Producer** | `pipelines/explainer/executive-producer.md` | `all` | **8-stage serial orchestration, quality gates, cross-stage checks, send-back** |
| **Research Director** | `pipelines/explainer/research-director.md` | `research` | **Web research methodology, 5 search batches, landscape/trending/data/audience/expert analysis** |
| **Proposal Director** | `pipelines/explainer/proposal-director.md` | `proposal` | **Concept options from research, production plan, cost estimate, approval gate** |
| Script Director | `pipelines/explainer/script-director.md` | `script` | Narrative architecture, timing, enhancement cues, research integration |
| Scene Director | `pipelines/explainer/scene-director.md` | `scene_plan` | Visual planning, technique library, feasibility |
| Asset Director | `pipelines/explainer/asset-director.md` | `assets` | TTS, image gen, diagram gen, music, budget |
| Edit Director | `pipelines/explainer/edit-director.md` | `edit` | Timeline assembly, subtitles, audio ducking |
| Compose Director | `pipelines/explainer/compose-director.md` | `compose` | FFmpeg/Remotion render, audio mixing |
| Publish Director | `pipelines/explainer/publish-director.md` | `publish` | SEO metadata, chapters, export packaging |

> **Note:** The old `idea-director.md` still exists for reference but is superseded by the research + proposal two-stage flow in v2.0. The talking-head pipeline continues to use its own `idea-director`.

### Talking Head Pipeline (`pipelines/talking-head/`)

| Skill | File | Stage | Key Capabilities |
|-------|------|-------|-----------------|
| Idea Director | `pipelines/talking-head/idea-director.md` | `idea` | Footage inspection, content assessment |
| Script Director | `pipelines/talking-head/script-director.md` | `script` | Transcription, section segmentation |
| Scene Director | `pipelines/talking-head/scene-director.md` | `scene_plan` | Enhancement planning, overlay placement |
| Asset Director | `pipelines/talking-head/asset-director.md` | `assets` | Subtitle gen, audio extraction |
| Edit Director | `pipelines/talking-head/edit-director.md` | `edit` | Cut assembly, subtitle config |
| Compose Director | `pipelines/talking-head/compose-director.md` | `compose` | Enhancement chain, render |
| Publish Director | `pipelines/talking-head/publish-director.md` | `publish` | Metadata, export packaging |

### Screen Demo Pipeline (`pipelines/screen-demo/`) — v2.0

| Skill | File | Stage | Key Capabilities |
|-------|------|-------|-----------------|
| **Executive Producer** | `pipelines/screen-demo/executive-producer.md` | `all` | **7-stage serial orchestration, legibility gates, audio clarity, pacing checks** |
| Idea Director | `pipelines/screen-demo/idea-director.md` | `idea` | Workflow scoping, UI density assessment, output-shape choice |
| Script Director | `pipelines/screen-demo/script-director.md` | `script` | Action mapping, procedural narration, speed planning |
| Scene Director | `pipelines/screen-demo/scene-director.md` | `scene_plan` | Crop planning, callout restraint, aspect-ratio viability |
| Asset Director | `pipelines/screen-demo/asset-director.md` | `assets` | Subtitle-first asset kit, audio cleanup, reusable overlays |
| Edit Director | `pipelines/screen-demo/edit-director.md` | `edit` | Tight timeline planning, speed notes, subtitle zone control |
| Compose Director | `pipelines/screen-demo/compose-director.md` | `compose` | Legibility-first render, crisp screen output, verification |
| Publish Director | `pipelines/screen-demo/publish-director.md` | `publish` | Searchable metadata, chapter packaging, thumbnail concepts |

### Clip Factory Pipeline (`pipelines/clip-factory/`) — v2.0

| Skill | File | Stage | Key Capabilities |
|-------|------|-------|-----------------|
| **Executive Producer** | `pipelines/clip-factory/executive-producer.md` | `all` | **7-stage serial orchestration, clip selection gates, batch consistency, hook placement** |
| Idea Director | `pipelines/clip-factory/idea-director.md` | `idea` | Batch strategy, clip families, yield planning |
| Script Director | `pipelines/clip-factory/script-director.md` | `script` | Transcript mining, ranking, standalone validation |
| Scene Director | `pipelines/clip-factory/scene-director.md` | `scene_plan` | Platform framing, safe zones, crop-viability planning |
| Asset Director | `pipelines/clip-factory/asset-director.md` | `assets` | Shared brand kit, rebased subtitles, batch audio consistency |
| Edit Director | `pipelines/clip-factory/edit-director.md` | `edit` | Hook-first mini-edits, series consistency |
| Compose Director | `pipelines/clip-factory/compose-director.md` | `compose` | Multi-job rendering, batch resilience, per-output verification |
| Publish Director | `pipelines/clip-factory/publish-director.md` | `publish` | Posting order, platform copy, batch cataloging |

### Podcast Repurpose Pipeline (`pipelines/podcast-repurpose/`) — v2.0

| Skill | File | Stage | Key Capabilities |
|-------|------|-------|-----------------|
| **Executive Producer** | `pipelines/podcast-repurpose/executive-producer.md` | `all` | **7-stage serial orchestration, audio preservation gates, clip quality, multi-deliverable** |
| Idea Director | `pipelines/podcast-repurpose/idea-director.md` | `idea` | Deliverable mix by source mode, realistic long-form planning |
| Script Director | `pipelines/podcast-repurpose/script-director.md` | `script` | Diarized transcript truth, highlight ranking, chapter mapping |
| Scene Director | `pipelines/podcast-repurpose/scene-director.md` | `scene_plan` | Source-faithful treatments, audiogram vs quote vs companion planning |
| Asset Director | `pipelines/podcast-repurpose/asset-director.md` | `assets` | Subtitle-first packaging, speaker assets, optional topic art |
| Edit Director | `pipelines/podcast-repurpose/edit-director.md` | `edit` | Hook-led podcast clips, quote hold time, companion simplicity |
| Compose Director | `pipelines/podcast-repurpose/compose-director.md` | `compose` | Audio-first rendering, deliverable prioritization |
| Publish Director | `pipelines/podcast-repurpose/publish-director.md` | `publish` | Episode cross-linking, guest attribution, staggered release logic |

### Cinematic Pipeline (`pipelines/cinematic/`) — v2.0

| Skill | File | Stage | Key Capabilities |
|-------|------|-------|-----------------|
| **Executive Producer** | `pipelines/cinematic/executive-producer.md` | `all` | **7-stage serial orchestration, emotional pacing gates, color consistency, audio dynamics** |
| Idea Director | `pipelines/cinematic/idea-director.md` | `idea` | Emotional arc selection, source truth, delivery-shape planning |
| Script Director | `pipelines/cinematic/script-director.md` | `script` | Beat mapping, dialogue selects, title-card restraint |
| Scene Director | `pipelines/cinematic/scene-director.md` | `scene_plan` | Hero-frame planning, reveal structure, transition limits |
| Asset Director | `pipelines/cinematic/asset-director.md` | `assets` | Source selects, support-insert discipline, music/ambience planning |
| Edit Director | `pipelines/cinematic/edit-director.md` | `edit` | Emotion-first pacing, reveal timing, audio-driven rhythm |
| Compose Director | `pipelines/cinematic/compose-director.md` | `compose` | Grade and mix finishing, frame-treatment judgment |
| Publish Director | `pipelines/cinematic/publish-director.md` | `publish` | Hero vs teaser packaging, poster-frame concepts |

### Animation Pipeline (`pipelines/animation/`) — v2.0

| Skill | File | Stage | Key Capabilities |
|-------|------|-------|-----------------|
| **Executive Producer** | `pipelines/animation/executive-producer.md` | `all` | **8-stage serial orchestration, quality gates, motion consistency, math accuracy checks** |
| **Research Director** | `pipelines/animation/research-director.md` | `research` | **Topic + animation technique research, visual reference scan, mode-informed angles** |
| **Proposal Director** | `pipelines/animation/proposal-director.md` | `proposal` | **Animation mode selection (Manim/Remotion/AI/diagram), reuse strategy, cost estimate, approval gate** |
| Script Director | `pipelines/animation/script-director.md` | `script` | Animation-ready beats, text restraint, research integration, mode-aware writing |
| Scene Director | `pipelines/animation/scene-director.md` | `scene_plan` | Animatic planning, transition systems, tool-path mapping |
| Asset Director | `pipelines/animation/asset-director.md` | `assets` | Deterministic asset choice, reusable motifs, feasibility truth |
| Edit Director | `pipelines/animation/edit-director.md` | `edit` | Hold timing, stagger rules, readable motion planning |
| Compose Director | `pipelines/animation/compose-director.md` | `compose` | Sharp render output, timing integrity, safe-zone checks |
| Publish Director | `pipelines/animation/publish-director.md` | `publish` | Animation-mode packaging, thumbnail-system alignment |

> **Note:** The old `idea-director.md` still exists for reference but is superseded by the research + proposal two-stage flow in v2.0.

### Hybrid Pipeline (`pipelines/hybrid/`) — v2.0

| Skill | File | Stage | Key Capabilities |
|-------|------|-------|-----------------|
| **Executive Producer** | `pipelines/hybrid/executive-producer.md` | `all` | **7-stage serial orchestration, source/support balance gates, overlay density, coherence** |
| Idea Director | `pipelines/hybrid/idea-director.md` | `idea` | Anchor-medium selection, support-layer planning, fallback visibility |
| Script Director | `pipelines/hybrid/script-director.md` | `script` | Source-vs-support beat mapping, dialogue retention, support justification |
| Scene Director | `pipelines/hybrid/scene-director.md` | `scene_plan` | Source-primary layout rules, overlay density control, variant-safe planning |
| Asset Director | `pipelines/hybrid/asset-director.md` | `assets` | Shared support kits, source-vs-generated asset tracking |
| Edit Director | `pipelines/hybrid/edit-director.md` | `edit` | Anchor-cut-first workflow, layered support timing, readable variants |
| Compose Director | `pipelines/hybrid/compose-director.md` | `compose` | Source/support balance checks, variant verification, coherent mix |
| Publish Director | `pipelines/hybrid/publish-director.md` | `publish` | Master-vs-derivative packaging, source-mix metadata |

### Avatar Spokesperson Pipeline (`pipelines/avatar-spokesperson/`) — v2.0

| Skill | File | Stage | Key Capabilities |
|-------|------|-------|-----------------|
| **Executive Producer** | `pipelines/avatar-spokesperson/executive-producer.md` | `all` | **7-stage serial orchestration, lip-sync quality gates, presenter framing, CTA landing** |
| Idea Director | `pipelines/avatar-spokesperson/idea-director.md` | `idea` | Avatar-path classification, CTA scoping, capability truth |
| Script Director | `pipelines/avatar-spokesperson/script-director.md` | `script` | Spoken-copy shaping, scene-safe pacing, text restraint |
| Scene Director | `pipelines/avatar-spokesperson/scene-director.md` | `scene_plan` | Presenter layout, background discipline, variant realism |
| Asset Director | `pipelines/avatar-spokesperson/asset-director.md` | `assets` | Avatar-path locking, narration resolution, minimal support kits |
| Edit Director | `pipelines/avatar-spokesperson/edit-director.md` | `edit` | Presenter-first cut planning, overlay timing, CTA landing |
| Compose Director | `pipelines/avatar-spokesperson/compose-director.md` | `compose` | Lip-sync verification, subtitle-safe framing, clean render checks |
| Publish Director | `pipelines/avatar-spokesperson/publish-director.md` | `publish` | Audience-led packaging, presenter-first thumbnail concepts |

### Localization Dub Pipeline (`pipelines/localization-dub/`) — v2.0

| Skill | File | Stage | Key Capabilities |
|-------|------|-------|-----------------|
| **Executive Producer** | `pipelines/localization-dub/executive-producer.md` | `all` | **7-stage serial orchestration, translation accuracy gates, timing preservation, per-locale QA** |
| Idea Director | `pipelines/localization-dub/idea-director.md` | `idea` | Scope definition, locale planning, glossary and review capture |
| Script Director | `pipelines/localization-dub/script-director.md` | `script` | Transcript truth, translated script packaging, term preservation |
| Scene Director | `pipelines/localization-dub/scene-director.md` | `scene_plan` | Dub-mode selection, timing-risk mapping, on-screen text planning |
| Asset Director | `pipelines/localization-dub/asset-director.md` | `assets` | Subtitle-first localization kit, dubbed audio generation, optional lip sync |
| Edit Director | `pipelines/localization-dub/edit-director.md` | `edit` | Locale-specific timelines, coverage planning, timing adjustments |
| Compose Director | `pipelines/localization-dub/compose-director.md` | `compose` | Per-locale rendering, subtitle-fit checks, output labeling |
| Publish Director | `pipelines/localization-dub/publish-director.md` | `publish` | Locale packaging, metadata precision, QA-note retention |

### New Omnimedia, 3D, CV, Map, Web & Mobile Pipelines (v3.0)

| Pipeline Directory | Core Master Guide | Stage Directors Present |
|---|---|---|
| `pipelines/sprite-and-2d-game/` | `core/nanobanana-3.md` | `executive-producer`, `brief`, `idea`, `research`, `proposal`, `concept`, `scene`, `layout`, `asset`, `edit`, `render`, `compose`, `review`, `publish` |
| `pipelines/parallax-scrollytelling/` | `creative/parallax-and-scrollytelling.md` | `executive-producer`, `brief`, `idea`, `research`, `proposal`, `concept`, `script`, `scene`, `layout`, `asset`, `edit`, `render`, `compose`, `review`, `publish` |
| `pipelines/dynamic-relighting/` | `creative/dynamic-relighting.md` | `executive-producer`, `brief`, `idea`, `research`, `proposal`, `concept`, `scene`, `layout`, `asset`, `edit`, `render`, `compose`, `review`, `publish` |
| `pipelines/3d-world-and-film/` | `core/blender-mcp-and-3d-engines.md` | `executive-producer`, `research`, `proposal`, `idea`, `script`, `scene`, `asset`, `edit`, `compose`, `review`, `publish` |
| `pipelines/motion-canvas-explainer/` | `core/motion-canvas-and-ffmpeg-mastering.md` | `executive-producer`, `research`, `proposal`, `idea`, `script`, `scene`, `asset`, `edit`, `compose`, `review`, `publish` |
| `pipelines/beat-synced-mv/` | `creative/beat-synced-anime-mv.md` | `executive-producer`, `research`, `proposal`, `idea`, `script`, `scene`, `asset`, `edit`, `compose`, `review`, `publish` |
| `pipelines/cv-biomechanics-hud/` | `creative/cv-biomechanics-and-h3-maps.md` | `executive-producer`, `research`, `proposal`, `idea`, `script`, `scene`, `asset`, `edit`, `compose`, `review`, `publish` |
| `pipelines/geospatial-strategy-map/` | `creative/cv-biomechanics-and-h3-maps.md` | `executive-producer`, `brief`, `idea`, `research`, `proposal`, `concept`, `script`, `scene`, `layout`, `asset`, `edit`, `render`, `compose`, `review`, `publish` |
| `pipelines/website-builder/` | `core/website-and-mobile-engineering.md` | `executive-producer`, `brief`, `idea`, `research`, `proposal`, `concept`, `layout`, `scene`, `asset`, `scaffold`, `edit`, `build`, `compose`, `render`, `qa`, `review`, `publish` |
| `pipelines/mobile-app-builder/` | `core/website-and-mobile-engineering.md` | `executive-producer`, `brief`, `idea`, `research`, `proposal`, `concept`, `layout`, `scene`, `asset`, `scaffold`, `edit`, `build`, `compose`, `render`, `qa`, `review`, `publish` |

### Film Company (`studio/` + `pipelines/campaign-film/`)

| Piece | Where | Purpose |
|---|---|---|
| Company overview | `studio/README.md` | Org chart by division, which departments act at each of the 14 stages |
| Roster | `studio/roster.yaml` | 31 departments: division, stages, artifacts owned and reviewed, tools, hand-offs |
| Role cards | `studio/departments/<id>.md` | The craft of each department, with an atomic checklist the agent fills per shot |
| Stage directors | `pipelines/campaign-film/<stage>-director.md` | `brief`, `development`, `bible`, `script`, `storyboard`, `production-office`, `shoot`, `dailies`, `edit`, `sound`, `compose`, `deliverables`, `qc`, `publish` + `executive-producer` |
| Engine tools | `film_shot_compiler`, `continuity_check`, `production_office`, `animatic`, `deliverables_planner`, `film_qc` | Free and deterministic; paid generation still goes through elections |

## Meta Skills

Cross-cutting skills that apply to all pipelines:

| Skill | File | Purpose |
|-------|------|---------|
| Onboarding | `meta/onboarding.md` | First-interaction greeting, capability discovery, starter prompts |
| Reviewer | `meta/reviewer.md` | Self-review protocol after every stage |
| Checkpoint Protocol | `meta/checkpoint-protocol.md` | When/how to checkpoint and request human approval |
| Skill Creator | `meta/skill-creator.md` | Dynamically create new skills during pipeline runs |
| Animation Runtime Selector | `meta/animation-runtime-selector.md` | Choose render runtime + animation library per scene |
| Taste Direction | `meta/taste-direction.md` | Convert a brief into taste dials, anti-patterns, and reference strategy for proposal/playbook/atelier work |
| Bespoke Composition (Atelier) | `meta/bespoke-composition.md` | Hand-author a composition from scratch (hero work) — no stock scene-types; routes art-direction -> motion principles -> engine mechanics -> atelier render |

## Style Playbooks

Style playbooks (`styles/*.yaml`) define visual language, typography, motion, audio, and asset generation constraints. They are validated against `schemas/styles/playbook.schema.json`.

| Playbook | Category | Mood | Best For |
|----------|----------|------|----------|
| `clean-professional` | motion-graphics | polished, trustworthy | Corporate, educational, SaaS |
| `premium-minimalist` | minimalist | calm, editorial | Investor updates, expert explainers, product narratives |
| `flat-motion-graphics` | motion-graphics | energetic, bold | Social media, TikTok, startups |
| `minimalist-diagram` | whiteboard | focused, technical | Technical deep-dives, architecture |

Load via `styles/playbook_loader.py`: `load_playbook("clean-professional")`

## Installed Agent Skills (Layer 3)

All agent skills live in `.agents/skills/` and are managed via `npx skills add`.
Claude Code accesses them via symlinks in `.claude/skills/`.

| Category | Installed Skills | Source |
|----------|-----------------|--------|
| **Video Composition** | `remotion-best-practices`, `remotion`, `hyperframes` (router), `hyperframes-core`, `hyperframes-creative`, `hyperframes-media`, `hyperframes-animation`, `hyperframes-cli`, `hyperframes-registry`, `media-use`, `motion-graphics`, `music-to-video`, `remotion-to-hyperframes`, `website-to-video` | `remotion-dev/skills`, `digitalsamba/claude-code-video-toolkit`, `heygen-com/hyperframes` (vendored v0.7.17, see `.agents/skills/hyperframes/PROVENANCE.md`) |
| **Video Processing** | `ffmpeg`, `video-toolkit` | `digitalsamba/claude-code-video-toolkit` |
| **TTS & Audio** | `text-to-speech`, `speech-to-text` (whisper, default STT), `azure-speech-to-text` (optional cloud STT), `music`, `sound-effects`, `elevenlabs`, `fish-audio-tts`, `agents`, `setup-api-key` | `elevenlabs/skills`, `digitalsamba/claude-code-video-toolkit`, local Monebod skill |
| **Image Generation** | `flux-best-practices`, `bfl-api`, `grok-media` | `black-forest-labs/skills`, local Monebod skill |
| **Math Animation** | `manimce-best-practices`, `manimgl-best-practices`, `manim-composer` | `adithya-s-k/manim_skill` |
| **3D Graphics** | `threejs-world-generation` (Monebod semantic-world workflow), `threejs-animation`, `threejs-fundamentals`, `threejs-geometry`, `threejs-interaction`, `threejs-lighting`, `threejs-loaders`, `threejs-materials`, `threejs-postprocessing`, `threejs-shaders`, `threejs-textures` | Local Monebod skill + `cloudai-x/threejs-skills` |
| **Diagrams** | `beautiful-mermaid`, `d3-viz` | `intellectronica/agent-skills`, `davila7/claude-code-templates` |
| **Animation** | `framer-motion`, `lottie-bodymovin` | `pproenca/dot-skills`, `dylantarre/animation-principles` |
| **Design** | `tailwind-design-system`, `web-design-guidelines`, `vercel-react-best-practices`, `vercel-composition-patterns` | `wshobson/agents`, `vercel-labs/agent-skills` |
| **AI Video (HeyGen)** | `heygen`, `avatar-video`, `create-video`, `faceswap`, `ai-video-gen`, `video-download`, `video-edit`, `video-translate`, `video-understand`, `visual-style` | `heygen-com/skills` |
| **AI Video/Image/TTS/Avatar (Kling Official)** | `kling-official` - official direct API auth, Classic/Turbo/Omni task protocols, multi-reference Omni syntax, internal Elements/Account Usage helpers, callback notes, TTS voice parameters, avatar/lip-sync face selection, error handling, and cost governance for `kling_official_video` / `kling_official_image` / `kling_tts` / `kling_avatar` / `kling_lip_sync` | Local Monebod skill |
| **AI Video (Premium)** | `seedance-2-0`, `seedance-2-5` (reference prompt contracts; note Monebod AI video generation enforces Runway MCP only) | Local Monebod skill |
| **Infrastructure** | `acestep`, `ltx2`, `playwright-recording` | `digitalsamba/claude-code-video-toolkit` |
