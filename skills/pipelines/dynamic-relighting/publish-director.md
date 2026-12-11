# Publish Director — Dynamic Relighting Pipeline

## Goal

Package the G-buffers, GLSL shaders, TypeScript engine, interactive viewer, and sweep MP4 with SHA-256 checksums (`publish_log`).

## Process

1. Invoke `export_bundle` covering `gbuffers/*.png`, `relight.frag.glsl`, `DeferredRelightEngine.ts`, `relight_preview.html`, and any sweep MP4.
2. Confirm `components/` retains all archived iterations.
3. Checkpoint `publish` as `completed`.
