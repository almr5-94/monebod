# Proposal Director — Beat-Synced Music Video Pipeline

## Goal

Lock the 24 fps anime/MV production architecture, audio feature extraction plan, character consistency strategy, and visual QA loop (`proposal_packet`).

## Decisions to Lock

- **Frame Rate & Canvas**: `24 fps`, `1920x1080` progressive, warm cel paper / exposure-sheet grid aesthetic.
- **Audio Analysis**: `beat_shotlist_planner` (`openai-whisper` word timestamps + `librosa` HPSS `beat_track` + `onset_strength` + 24 fps RMS).
- **Visual Stack**: SVG rigged characters + Nano Banana 3 RGBA plates (`rgba_asset_auditor`) + optional Runway MCP B-roll (`prepare_runway_call`).
- **Autonomous Loop**: Deterministic seeded PRNG (`mulberry32`), `<= 450 LOC` modular scenes, and `visual_qa_gate` loop.
