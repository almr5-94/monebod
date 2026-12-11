# Publish Director — Motion Canvas Explainer Pipeline

## Goal

Package the master H.264 MP4 (plus optional ProRes 4444 overlay), `.wav` stems, Motion Canvas/Remotion project source, and `qa_contact_sheet_5x4.png` with SHA-256 checksums (`publish_log`).

## Process

1. Invoke `export_bundle` across rendered video, mastered audio, and project manifest.
2. Verify `components/` preserves all superseded builds.
3. Checkpoint `publish` as `completed`.
