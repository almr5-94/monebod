# Review Director — Motion Canvas Explainer Pipeline

## Goal

Audit visual clarity, `waitUntil()` audio sync, loudness targets, and zero-clipping QA before publishing (`final_review`).

## QA Gates

1. Run `visual_qa_gate` (`min(std(Y)) >= 3.5`, `< 96%` saturation, `mean_diff >= 1.2` across animated spans).
2. Inspect `qa_contact_sheet_5x4.png` across all 20 tiles for typography overlap, clipped labels, or frozen frames.
3. Verify `ffmpeg_mastering` output reports `measured_i` near `-14.0 LUFS` and `measured_tp <= -1.5 dBTP`.
4. Confirm Latin digits `0-9` everywhere and prior renders archived in `components/`.
