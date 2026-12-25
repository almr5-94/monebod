# Pilot Test Director - Cartoon Series Pipeline

## Goal

One finished scene of 30 to 60 seconds that proves faces, voices, movement and timing work together before a whole
episode is made.

## Not built yet

This stage waits for these tools. Until they are registered, tell the owner the show is set up as far as the season plan
and stop here. Do not stand in a rough render for the test.

- `exposure_sheet_compiler`, `lipsync_mapper`, `cutout_stage_renderer`: timing, mouths and the stage
- `episode_assembler`, `cartoon_qc`: the finished file and its checks

## Process

1. Choose a scene with two leads, dialogue, one prop and one camera move. Use only parts in the library.
2. Render with the show's `render_runtime`. If it fails, report it; never switch to the other one quietly.
3. Mix with `audio_mixer` to the pack's `loudness`. Check frames with `style_gate` and the finished file with `cartoon_qc`.
4. Record machine minutes per finished minute in `render_report.metadata`. The season's schedule is built on that number.

## Checkpoint

Gated. Write `awaiting_human` with the clip, the `qc_report` and the measured time. END YOUR TURN.
