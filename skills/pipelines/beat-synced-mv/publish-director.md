# Publish Director — Beat-Synced Music Video Pipeline

## Goal

Package the master 24 fps MV MP4, `audio_features.json`, `shots.json`, SVG rigs, and QA contact sheet with SHA-256 checksums (`publish_log`).

## Process

1. Invoke `export_bundle` across master MP4, source assets, and QA contact sheet.
2. Confirm `components/` retains all archived iterations.
3. Checkpoint `publish` as `completed`.
