# Scene Director — 3D World & Film Pipeline

## Goal

Define the continuous 3D world layout, lighting rig, post-processing stack, and deterministic camera path in `scene_plan` (`world_3d_spec`).

## Specifications

- **Coordinate Truth**: Single unified coordinate origin; define region bounds, hero landmarks, and camera dolly/spline waypoints.
- **Blender `bpy` Films**: Specify `bmesh` procedural geometry, `HAIR` fur particle counts, `ShaderNodeVolumePrincipled` atmospheric density, and `AgX - Medium High Contrast` color transform.
- **Three.js / Babylon.js**: Specify `PMREMGenerator` / `IBL`, `GTAOPass`, `UnrealBloomPass`, `ACESFilmicToneMapping`, and `frustumCulled = false` on `InstancedMesh`.
- **R3F**: Enforce strict React 18 (`@react-three/fiber@8`) or React 19 (`@react-three/fiber@9`) pairing.
