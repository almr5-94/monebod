# Review Director — CV Biomechanics HUD Pipeline

## Goal

Audit tracking stability, rubric math accuracy, HUD legibility, and video encoding before delivery (`final_review`).

## Verification Rubric

1. Barbell endcap tracker stays locked on the plate center without drift across all reps.
2. Savitzky-Golay velocity curve (`m/s`) shows zero NaNs or uncalibrated spikes.
3. 100-point score deductions match exact phase measurements (`clean > flawed`).
4. All numbers on HUD, chart axes, and banners use Latin digits `0-9`.
5. `visual_qa_gate` passes and `components/` preserves all prior media.
