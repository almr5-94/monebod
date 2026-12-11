# Concept Director — Dynamic Relighting Pipeline

## Goal

Define the lighting art direction (beam azimuths, color warmth, penumbra hardness, ambient floor) and record tool election in `studio_proposal` + `decision_log`.

## Process

1. Design 2–3 signature lighting presets (e.g., upper-right spotlight on hero lacquer, left sweep across background frames, warm tungsten vs cool moonlight).
2. Lock `dynamic_relight_engine` mode (Nano Banana 3 G-buffers vs `offline_fallback` Sobel normals).
3. Record Latin-digit (`0-9`) readout specs for azimuth/elevation/intensity UI controls.
