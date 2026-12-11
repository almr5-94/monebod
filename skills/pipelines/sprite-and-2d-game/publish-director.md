# Publish Director — Sprite & 2D Game Pipeline

## Goal

Package validated sprite sheets, TexturePacker atlases, shader files, or playable 2D RPG builds with SHA-256 checksums (`publish_log`).

## Process

1. Invoke `export_bundle` across `sheet.png`, `atlas.json`, `scene_manifest.json`, `background_clean.png`, shaders, and runtime HTML/TS files.
2. Verify all archived prior revisions remain intact in `components/`.
3. Present clear launch instructions (`sprite_tester.html` or Phaser dev server) and checkpoint `publish` as `completed`.
