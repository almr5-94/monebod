# Asset Director — 3D World & Film Pipeline

## Goal

Build, acquire, optimize, and verify all 3D meshes, HDRIs, shaders, and procedural DSP audio stems into `asset_manifest`.

## Process

1. Archive prior `.blend`, `.glb`, or `.wav` outputs in `components/` (never delete media).
2. **GLB Optimization**: Run `glb_optimizer` to validate `0x46546C67` magic bytes, strip redundant `extras`, compact chunks, and optionally generate typed R3F components via `gltfjsx --transform --types`.
3. **Blender MCP / `bpy`**: Fetch PolyHaven CC0 HDRIs/textures via `blender_mcp_bridge` (forcing `BLENDER_HOST=127.0.0.1`), or construct pure `bmesh` + `bpy.data` scenes (zero fragile `bpy.ops` viewport assumptions).
4. **Zero-Asset Worlds & DSP Audio**: Generate Three.js workspace (`procedural_zero_asset_worlds`) and export `flock_telemetry.json`, then synthesize 48 kHz PCM16 stereo `.wav` via `procedural_dsp_synth` (`rms > -40 dBFS`).
