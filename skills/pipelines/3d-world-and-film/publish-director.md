# Publish Director — 3D World & Film Pipeline

## Goal

Package the master MP4, `.blend` / Three.js / R3F / Babylon source workspace, optimized `.glb` assets, and `flock_telemetry.json` / `.wav` stems with SHA-256 checksums (`publish_log`).

## Process

1. Run `export_bundle` across master video, 3D scene files, GLB assets, and audio stems.
2. Confirm `components/` retains all archived media.
3. Checkpoint `publish` as `completed`.
