# Scene Director — Beat-Synced Music Video Pipeline

## Goal

Generate the 8-beat bar-quantized `shots.json` storyboard (`scene_plan`) locking every shot's frame range, motif preset, camera stamp, and onset triggers.

## Process

1. Invoke `beat_shotlist_planner` to quantize `beat_track` and `onset_strength` into 8-beat musical bars at `24 fps`.
2. Assign archetype templates (`eye_title`, `kinetic_loss`, `idol_trio_working`, etc.) and define SVG rig pose targets per bar.
3. Specify paper grain overlay, `1px` cel exposure-sheet gridlines, and sticky-note HUD placement.
