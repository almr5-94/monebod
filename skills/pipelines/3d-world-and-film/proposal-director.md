# Proposal Director — 3D World & Film Pipeline

## Goal

Lock the 3D engine, fidelity tier (`blockout` vs `production`), deterministic capture bridge, and procedural/TTS audio plan in `proposal_packet`.

## Decisions to Lock

- **Engine**: `blender_procedural_film` / `blender_mcp_bridge` (Cycles/EEVEE Next), `threejs_world` (WebGPU/TSL or WebGL2), `R3F` (`<ThreeCanvas>`), `babylon_scene` (`@babylonjs/core` + Havok), or `procedural_zero_asset_worlds` (`turtle_black_hole`, `twisted_skyline`, `stone_murmuration`).
- **Audio**: `procedural_dsp_synth` (48 kHz PCM16 stereo WAV driven by `flock_telemetry.json`) and/or `tts_selector` + `music_library`.
- **Sample Gate**: Render a 10–15 s or multi-frame proof (verifying `frame1 != frame2` and `std > 2.0`) before full multi-minute rendering.
