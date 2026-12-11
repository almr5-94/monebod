# Publish Director — CV Biomechanics HUD Pipeline

## Goal

Package the rendered HUD MP4, `cv_telemetry.json` per-frame/per-rep report, and QA contact sheet with SHA-256 checksums (`publish_log`).

## Process

1. Invoke `export_bundle` covering the HUD MP4, `cv_telemetry.json`, and `qa_contact_sheet_5x4.png`.
2. Verify `components/` retains any archived prior renders.
3. Checkpoint `publish` as `completed`.
