# Scene Director — CV Biomechanics HUD Pipeline

## Goal

Design the composite video frame geometry: source sagittal video viewport, skeleton/bar-path overlays, and `410px` dark telemetry HUD (`scene_plan`).

## Specifications

- **Video Viewport**: Preserves full sagittal athlete + barbell travel from floor/rack through overhead lockout with zero HUD overlap on the barbell endcap.
- **410px Dark HUD Panel**: Top header (`PUSH PRESS 100/100`, `side view, rep X of Y`), active phase bar (`dip | press | lockout | lower`), live bar speed (`m/s`), 8 telemetry rows, Matplotlib `Agg` dual-axis time-series chart (`Bar height vs shoulder` + `m/s`), and bottom coaching cue banner.
- **Tracked Overlays (`cv_tracked_overlay`)**: Joint angle arcs (`Elbow`, `Knee`, `Torso`) and barbell trajectory polyline.
