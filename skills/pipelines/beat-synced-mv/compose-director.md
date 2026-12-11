# Compose Director — Beat-Synced Music Video Pipeline

## Goal

Render the 24 fps MV master via deterministic runtime (`video_compose`) and run automated `visual_qa_gate` + FFmpeg audio mux (`render_report`).

## Process

1. Render scenes via `video_compose` (`--workers 1` if using HyperFrames + WebGL/video).
2. Run `visual_qa_gate` across sampled frames: reject any blank/clipped frame (`min(std(Y)) < 3.5` or `> 96%` saturated) or frozen span (`mean_diff < 1.2`).
3. Mux master H.264 MP4 (`yuv420p`, `crf 16`, `-ar 48000`, AAC `256k/320k`, `-movflags +faststart`) via `ffmpeg_mastering` and emit `qa_contact_sheet_5x4.png`.
