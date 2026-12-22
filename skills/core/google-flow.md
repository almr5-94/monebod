# Google Flow (`gflow-cli` + `google-flow` MCP) — Dual-Provider Master Guide

Monebod uses **BOTH Google Flow AND Runway MCP** for AI image generation and AI video generation. Never rely on only one of the two providers across a production when both can serve.

---

## 1. Non-Negotiable Rules

1. **Dual-Provider Mandate (Flow + Runway):** Every multi-asset image or video production must actively use **both** Google Flow (`google-flow` MCP / `google_flow_image` / `google_flow_video`) **and** Runway MCP alongside each other (`prepare_dual_generation_plan`, audited via `check_dual_provider_coverage`).
2. **Image Model Pin — Nano Banana 3 Only:** All Google Flow image generation (`t2i`, `i2i`, `image_generate`, `google_flow_image`) **MUST** use **Nano Banana 3** (`model: "nano3"`, wire ID `BELUGA_THINKING_MED`). Do not use `nano2`, `nano-2.1`, `nano-pro` (retires 2026-12-22), `nano2-lite`, or `image4`.
3. **Active Flow Video Models Only:** Use `omni-1.2-flash` (3–15s, up to 7 refs, `360p`/`720p`), `veo-lite` (4/6/8s, up to 3 refs, cheapest), or `veo-lite-lp`. Never use retired video models (`omni-flash`, `veo-fast`, `veo-quality`, retired 2026-12-07).
4. **Election Before Spend:** Quote every Flow generation with `prepare_flow_call` (or `prepare_dual_generation_plan`), ask the human, and record approval with `record_election` (`provider="google_flow"`) before executing.
5. **Preflight First (0 Credits):** Run `gflow_auth_status`, `gflow_get_credits`, and `gflow_list_models` (or `google_flow_studio` `auth_status` / `credits` / `models`) before spending Flow credits.
6. **Keep-Media & Face Gate:** Archive superseded assets into `components/`, record every generated asset in `PROVENANCE.json`, and run `run_face_gate` on every image that may show a person.

---

## 2. Complete Google Flow Surface (Use Inside-Out)

### A. Images (Nano Banana 3) & Graphic Decomposition
- **Text-to-Image (`gflow_generate_image` / `gflow image t2i --model nano3`):** Up to 4 images (`count: 1..4`), all 14 Flow aspect ratios (`16:9`, `9:16`, `1:1`, `4:3`, `3:4`, `8:1`, `4:1`, `21:9`, `3:2`, `5:4`, `1:8`, `1:4`, `2:3`, `4:5`), `thinking_level` (`low`/`medium`/`high`), and `@Character` inline tags.
- **Image-to-Image (`gflow_generate_image` with `refs` / `gflow image i2i --model nano3`):** Up to **14 reference images** (local paths auto-uploaded or Flow media UUIDs) + `@Character` entity IDs for unmatched multi-subject composition and style transfer.
- **RGBA Layer Extraction (`gflow_decompose_image_layers` / `gflow image layers`):** Split any flat image or Flow media UUID into aligned full-canvas background + transparent RGBA PNG layers (`0 Veo credits`, paid Google AI plan). Ideal feed into `parallax-scrollytelling`, Remotion, or HyperFrames.
- **Layered Vector SVG (`gflow_generate_svg_layers` / `gflow image svg`):** Generate structured layered SVGs (`1:1`, `9:16`, `16:9`, `3:4`, `4:3`, up to 14 refs, `--embed`/`--no-embed`) ready for Motion Canvas, Remotion, or print layouts.
- **2K / 4K Image Upscale (`gflow_upscale_image` / `gflow image upscale`):** Upscale Flow-generated images (`2k` on standard/Pro, `4k` on Ultra).

### B. Video (Omni 1.2 Flash & Veo 3.1 Lite) & Motion Pipeline
- **Text-to-Video (`gflow_generate_video` / `gflow video t2v`):** `omni-1.2-flash` (`3..15s`, `360p`/`720p`) or `veo-lite` (`4/6/8s`) in `16:9` or `9:16`.
- **Image-to-Video (`gflow_generate_video` with `initial_frame` + optional `end_frame` / `gflow video i2v`):** Animate a Nano Banana 3 or Runway still, or interpolate cleanly between a start frame and end frame (`omni-1.2-flash` up to 10s with end frame).
- **Reference-to-Video (`gflow_generate_video` with `refs` / `gflow video r2v`):** Ingredients-driven video (`omni-1.2-flash` up to **7** refs/characters; `veo-lite` up to **3**).
- **Video Edit (`gflow_edit_video` / `gflow video edit`):** Omni 1.2 / 1.2 Flash video editing on local files or Flow UUIDs with up to 5 reference images.
- **Continuous Video Extend (`gflow_extend_video` / `gflow video extend`):** Server-side continuous clip extension seeded from the source clip's motion & audio (`3..10s`).
- **Video Upscale (`gflow_upscale_video` / `gflow video upscale`):** `1080p` Full HD (0 extra credits), `4k` (Ultra), `720p`, or `270p` animated GIF export.
- **Sequential Chain (`gflow video chain`):** Last-frame-seeded Veo 3.1 multi-link continuations from JSONL manifests.
- **Credit-Free Post & Recovery:** `gflow video assemble` (mux clips + music + ducked voiceover), `gflow video transcribe` (`.srt`), `gflow video captions` (burn `.srt`), `gflow_download_media` (`gflow download`).

### C. Characters, Agent-Mode Briefs, Movies, Scenes & Audio
- **Consistent `@Character` Entities (`gflow_character_create` / `list` / `show` / `voices` / `rm`):** Build project-scoped Character entities from local images (`0 credits`) or prompts + preset voices, then tag `@Name` across `t2i`, `i2i`, `t2v`, and `r2v`.
- **Persistent Agent-Mode Instructions (`gflow_instructions_add` / `apply` / `list` / `enable` / `disable` / `toggle_mode`):** Attach credit-free style/brand/character instruction cards directly to a Flow project (`brief.toml`) so every Flow generation inherits house rules automatically.
- **Multi-Scene Projects (`gflow_movie_run` / `gflow scene create` / `show`):** Run declarative `movie.toml` productions with resume-safe state or compose ordered trimmable Flow Scenes.
- **Prompt Rewriting (`gflow_list_tools` + `-t creative-director:style=cinema` / `reverse-engineer` / `storyboard`):** Expand terse briefs into 5-component cinematic prompts when `GFLOW_CLI_LLM_API_KEY` / `GFLOW_CLI_LLM_BASE_URL` is configured.
- **Voice & SFX (`gflow_voice_tts` / `gflow_generate_audio`):** Edge/Gemini TTS (`0 Flow credits`) and ElevenLabs-backed sound-effect plans.

---

## 3. Dual-Provider Division of Labor (Google Flow + Runway MCP)

| Asset / Stage Need | Use Google Flow (`google-flow` MCP / `google_flow_*`) | Use Runway MCP (`runway` MCP) |
|---|---|---|
| **Hero / Editorial Stills** | **Nano Banana 3 (`nano3`)** — 14-ref I2I, `@Character` consistency, 14 aspect ratios | **`gen4_image` / `gen4_image_turbo`** — complementary hero plates & stylistic alternates |
| **Layered Graphics / Parallax** | **`image layers`** (RGBA extract) & **`image svg`** (vector + raster layers) | **`remove_image_background` / `upscale_image`** |
| **Ad Localization** | Text-free base plates (`nano3`) | **`localize_ad`** (flat 21 credits per language) |
| **Text / Image-to-Video Clips** | **`omni-1.2-flash`** (3–15s, 7 refs, start+end frame I2V) & **`veo-lite`** (native audio) | **`generate_video`** (`gen4.5`, `seedance-2`, `kling`, `wan3`, etc.) |
| **Multi-Shot / Long Continuity** | **`video extend`**, **`video chain`**, **`movie.toml`**, **`scene create`** | **`generate_multishot_video`** (3–5 connected scenes) |
| **Video Editing & Finishing** | **`video edit`** (Omni 1.2 + up to 5 refs) & **`video upscale`** (`1080p`/`4k`) | **`edit_video`** (Aleph surgical edit), **`expand_video`**, **`convert_video_to_hdr`**, **`enhance_frame_rate`**, **`remove_video_background`** |
| **Brand Consistency** | Persistent **`instructions`** cards + **`@Character`** entities | **`list_brand_kits` / `get_brand_kit`** |
