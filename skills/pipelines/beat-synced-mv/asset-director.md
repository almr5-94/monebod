# Asset Director — Beat-Synced Music Video Pipeline

## Goal

Produce `audio_features.json`, `shots.json`, reusable SVG character rigs, audited RGBA plates, and governed Runway MCP clips into `asset_manifest`.

## Rules

1. Archive prior takes to `components/` before regenerating (never delete media).
2. Generate RGBA plates via `nanobanana_core` (`background="transparent"`) and validate with `rgba_asset_auditor` (`haze_ratio <= 0.03`).
3. For AI image/video B-roll and hero clips, use **BOTH Google Flow (`prepare_flow_call` -> `record_election` -> `google-flow` MCP / `google_flow_image` with `nano3` only / `google_flow_video` with `omni-1.2-flash` or `veo-lite`, plus `image layers`, `image svg`, `@Character`) AND Runway MCP (`prepare_runway_call` -> `record_election` -> Runway MCP)**. Local `wan_video`/`hunyuan_video`/`ltx_video_local`/`comfyui_video` remain blocked by policy.
4. Ensure ComfyUI image/LoRA graphs pass `validate_workflow_policy()` with zero video-diffusion nodes.
