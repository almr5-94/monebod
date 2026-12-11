# Concept Director — Parallax & Scrollytelling Pipeline

## Goal

Translate the confirmed brief into `studio_proposal` + `decision_log`, locking typography, color inversion transitions, and compression strategy.

## Process

1. Map each scroll scene (`01..N`) to its optical-occlusion focal moment and sticky-nav color transitions.
2. Lock `sharp` `4:4:4` AVIF + `cwebp -q 82 -alpha_q 95 -m 6 -mt -sharp_yuv` compression to prevent alpha edge haloing.
3. For thumbnails, define `@img1` style reference grammar vs `@img2` wireframe sketch positions.
