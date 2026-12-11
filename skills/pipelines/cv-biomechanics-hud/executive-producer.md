# Executive Producer — CV Biomechanics HUD Pipeline

## When to Use

Run the `cv-biomechanics-hud` pipeline when analyzing sagittal gym/sports footage (e.g., Push Press) with MediaPipe PoseLandmarker + OpenCV barbell tracking, computing 8-channel biomechanical telemetry and deterministic 100-point rep grades, or rendering motion-tracked callouts (`cv_tracked_overlay`) with a 410px dark HUD + Matplotlib velocity chart.

Read `skills/creative/cv-biomechanics-and-h3-maps.md` before executing any stage.

## Stage Flow

| Stage | Director | Core Tools | Gate |
|---|---|---|---|
| `research` / `idea` | `research-director` / `idea-director` | `biomechanics_grader` | Inspect footage (`source_media_review`), verify sagittal view & `0.45 m` plate calibration |
| `proposal` | `proposal-director` | `biomechanics_grader` | Lock 8 telemetry channels, 9-check 100-pt rubric, HUD layout, and voiceover/callout option |
| `script` | `script-director` | — | Map rep summaries, phase bar labels (`dip \| press \| lockout \| lower`), coaching cues |
| `scene_plan` | `scene-director` | `cv_tracked_overlay` | Define 410px dark HUD panel, Matplotlib `Bar height vs shoulder` + `m/s` chart, skeleton overlay |
| `assets` | `asset-director` | `biomechanics_grader` | Verify `pose_landmarker_heavy.task`, run `HoughCircles` calibration + `calcOpticalFlowPyrLK` |
| `edit` | `edit-director` | `biomechanics_grader`, `cv_tracked_overlay` | Detect phases (`idle->dip->press->lockout->lower`), compute Savitzky-Golay velocity & rep scores |
| `compose` | `compose-director` | `biomechanics_grader`, `ffmpeg_mastering` | Pipe `bgr24` frames to FFmpeg H.264 (`yuv420p`) + audio normalization + `5x4` QA sheet |
| `review` | `review-director` | `visual_qa_gate` | Verify calibration accuracy, clean > flawed differential score, Latin digits `0-9` |
| `publish` | `publish-director` | `export_bundle` | Archive prior cuts to `components/` and package HUD MP4 + `cv_telemetry.json` |

## Governance Rules

- Never fabricate biomechanical measurements; report exact `pose_landmarker_heavy.task` / `HoughCircles` / `calcOpticalFlowPyrLK` telemetry or declare synthetic test mode explicitly.
- Use Latin digits `0-9` on all HUD scores (`100/100`, `96/100`), angles (`170°`), speeds (`0.88 m/s`), and timecodes.
- Keep superseded footage or renders in `components/` (never delete media).
