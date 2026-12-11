# Research Director — Beat-Synced Music Video Pipeline

## Goal

Audit the audio track, voice brief, GPU workstation (`gpu_preflight`), and rendering runtime before planning (`research_brief`).

## Process

1. Run `gpu_preflight` to verify CUDA/SM, FFmpeg, and local memory; confirm ComfyUI policy (`validate_workflow_policy` blocks video diffusion — image/LoRA workflows only).
2. Inspect the music track and/or voice brief (`source_media_review`) for tempo stability, vocal sections, drops, and dynamic peaks.
3. Confirm whether any optional AI video B-roll requires Runway MCP (`prepare_runway_call`).
