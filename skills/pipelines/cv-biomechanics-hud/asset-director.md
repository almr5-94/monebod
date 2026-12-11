# Asset Director — CV Biomechanics HUD Pipeline

## Goal

Validate source video, load `pose_landmarker_heavy.task`, run `0.45 m` plate calibration + optical-flow barbell tracking, and store `cv_telemetry.json` into `asset_manifest`.

## Process

1. Archive any prior output clips or telemetry reports to `components/` (never delete media).
2. Run MediaPipe `PoseLandmarker` Heavy across all frames to extract sagittal landmarks (`shoulder`, `elbow`, `wrist`, `hip`, `knee`, `ankle`, `heel`, `toe`).
3. Run `HoughCircles` on `0.45 m` plates for pixel-to-meter scale `s` and track barbell endcap `B=(x_B, y_B)` via `cv2.calcOpticalFlowPyrLK`.
4. Persist raw + smoothed 8-channel telemetry into `cv_telemetry.json`.
