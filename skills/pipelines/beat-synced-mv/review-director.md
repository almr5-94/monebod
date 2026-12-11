# Review Director — Beat-Synced Music Video Pipeline

## Goal

Verify visual QA gate results, audio-beat lock, character identity consistency, and policy compliance (`final_review`).

## Verification Rubric

1. `visual_qa_gate` passes with zero blank, clipped, or frozen spans; `contact_sheet.png` inspected cleanly.
2. Major chorus hits and kinetic type transitions land cleanly on `shots.json` 8-beat bar boundaries.
3. Zero local video diffusion calls (`Runway-MCP-only` verified).
4. Latin digits `0-9` on all camcorder timestamps and credits; prior cuts archived in `components/`.
