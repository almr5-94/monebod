# Compose Director — CV Biomechanics HUD Pipeline

## Goal

Render the frame-by-frame `410px` HUD, Matplotlib `Agg` dual-axis chart, and skeleton/barbell overlays, piping `bgr24` directly to FFmpeg H.264 MP4 (`render_report`).

## Process

1. Render Matplotlib `Agg` chart per frame (bar height vs shoulder + `m/s`) and composite with OpenCV HUD + pose/barbell overlays.
2. Pipe raw `bgr24` frames into FFmpeg (`-c:v libx264 -pix_fmt yuv420p -crf 16 -movflags +faststart`).
3. Preserve/normalize original audio (`-14 LUFS`) via `ffmpeg_mastering` and generate `qa_contact_sheet_5x4.png`.
