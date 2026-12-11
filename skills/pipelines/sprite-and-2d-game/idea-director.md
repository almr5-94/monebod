# Idea Director — Sprite & 2D Game Pipeline

## Goal

Scope the sprite, live-text, shader, or 2D RPG concept from the user's prompt and reference image before asset generation.

## Process

1. Inspect any uploaded `reference_image` via `rgba_asset_auditor` or visual inspection (`source_media_review` if user media exists).
2. Choose `mode`: `sprite_sheet`, `live_text`, `2d_rpg`, or `halftone_shader`.
3. Define character silhouette, perspective (`platformer | isometric | top-down`), action pose (`Jump`, `Attack`, `Idle`), or interactive RPG entity roles (`player`, `npc`, `obstacle`, `interactive`, `bridge`, `water`, `walkable`).
4. Confirm whether `GEMINI_API_KEY` is configured or `offline_fallback=True` deterministic mode is needed.

## Output

Produce `brief` (`schemas/artifacts/brief.schema.json`) and checkpoint `idea`.
