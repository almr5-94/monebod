# Research Director — CV Biomechanics HUD Pipeline

## Goal

Audit the source lifting/athletic footage, camera angle, plate calibration visibility, and MediaPipe/OpenCV dependencies (`research_brief`).

## Process

1. Inspect footage (`source_media_review`): verify sagittal side view, facing direction (`+1` or `-1`), lighting contrast on `0.45 m` Olympic plates, and frame rate.
2. Verify `/home/abood/.monebod/models/pose_landmarker_heavy.task` (or MediaPipe + OpenCV + SciPy + Matplotlib availability).
3. Check whether `grade_video` (full CV pipeline) or `grade_telemetry` (JSON telemetry grading) is requested.
