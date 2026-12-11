# Proposal Director — CV Biomechanics HUD Pipeline

## Goal

Lock the 8 biomechanical telemetry channels, 9-check deterministic Push Press rubric, HUD layout (`410px` side rail + Matplotlib chart), and output format (`proposal_packet`).

## Decisions to Lock

- **Scale Calibration**: `0.45 m` plate detection via `HoughCircles` (with explicit fallback pixel-to-meter override if plates are occluded).
- **Smoothing**: Savitzky-Golay (`window_length=11`, `polyorder=3`, `deriv=1`, `delta=1/fps`) for bar velocity `m/s`.
- **Rubric**: 100-point deterministic deduction across `dip`, `lockout`, and `lower` phases.
- **Audio/Captions**: Optional coaching voiceover or clean original gym audio normalized to `-14 LUFS`.
