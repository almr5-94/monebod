# Review Director — 3D World & Film Pipeline

## Goal

Verify render completeness, frame motion variance, WebGL stability, and audio/video sync before publishing (`final_review`).

## QA Gates

1. Run `visual_qa_gate` (`min(std(Y)) >= 3.5`, zero clipped frames, `mean_diff >= 1.2` across animated spans) and inspect `qa_contact_sheet_5x4.png`.
2. Confirm zero `webglcontextlost` aborts and proper GPU resource disposal.
3. Confirm `procedural_dsp_synth` WAV matches video frame duration (`48000 Hz`, stereo, peak `<= -1.0 dBFS`, `rms > -40 dBFS`).
4. Confirm prior iterations are preserved in `components/`.
