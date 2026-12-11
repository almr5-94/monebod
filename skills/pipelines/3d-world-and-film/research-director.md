# Research Director — 3D World & Film Pipeline

## Goal

Audit workstation GPU/Blender capabilities, PolyHaven/GLTF asset sources, and engine trade-offs before selecting the 3D execution path (`research_brief`).

## Process

1. Run `gpu_preflight` and `find_blender()` to verify Blender 4.5 LTS path, Cycles/EEVEE Next device, CUDA/Vulkan/SwiftShader availability, and FFmpeg.
2. Select the optimal 3D engine using the comparative matrix (`Three.js WebGPU/TSL`, `R3F + @remotion/three`, `Blender 4.5 / mcp-for-blender`, `Babylon.js WebGPU/Havok`, or `procedural_zero_asset_worlds`).
3. Verify local `three/package.json` `exports` / `llms.txt` if authoring Three.js code so imports never hallucinate legacy paths.
