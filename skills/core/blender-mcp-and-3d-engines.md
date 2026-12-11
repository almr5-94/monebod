# Blender MCP & 3D Engines (Layer 2 Master Guide)

This is the **Monebod** Layer 2 master guide for 3D scene authoring, deterministic rendering, and pure-Python procedural films across **Three.js (WebGL2/WebGPU + TSL)**, **React Three Fiber (R3F)**, **Blender MCP (`mcp-for-blender`, port 9876)**, **pure `bpy` procedural films**, and **Babylon.js**.

## 1. Engine Selection Matrix

| Dimension | Three.js | React Three Fiber | Blender MCP / `bpy` | Babylon.js |
|---|---|---|---|---|
| Primary Backend | WebGL2 / WebGPU + TSL | WebGL2 / WebGPU via Three.js | Cycles (CPU/OptiX/CUDA/Metal) & EEVEE Next | WebGPU-first / WebGL2 |
| Deterministic Video Path | Playwright `window.__renderFrame(frameIdx, fps)` -> FFmpeg | `@remotion/three` `<ThreeCanvas>` (`useCurrentFrame()`) | `blender --background --render-anim` -> FFmpeg | `stopRenderLoop()` + `CreateScreenshotUsingRenderTarget` -> FFmpeg |
| GI & Shading | `PMREMGenerator` + `RoomEnvironment`, TSL nodes | `@react-three/postprocessing` (`N8AO`, `Bloom`) | Path-traced GI, caustics, `AgX`, volumetrics | Native `GlowLayer`, IBL, Havok WASM physics |
| Headless Linux CI | SwiftShader / Vulkan ANGLE | Remotion `--gl=swiftshader` or `angle` | Native `--background` (CPU Cycles; EGL for EEVEE Next) | SwiftShader / Vulkan ANGLE |
| Best For | Procedural dioramas, custom shaders, zero-asset worlds | Remotion video compositions & interactive React UI | Photorealistic hero shots, fur/volumetric films, HDRI | Enterprise WebGPU scenes & particle/physics sims |

## 2. Three.js WebGPU/TSL & Zero-Hallucination Constraints

- **Use `three/addons/...`** — never obsolete `three/examples/jsm/...`.
- **Color management**: `renderer.outputColorSpace = THREE.SRGBColorSpace` (never `outputEncoding`/`sRGBEncoding`) and `THREE.ACESFilmicToneMapping`.
- **WebGPU + TSL (`three/webgpu`, `three/tsl`)**: Write one TSL node graph that compiles to WGSL (WebGPU) or GLSL (WebGL2); call `await renderer.init()` before first frame.
- **CPU CI vs GPU Renderers**: Prefer `WebGLRenderer` with `preserveDrawingBuffer: true` on CPU-only SwiftShader CI; use `WebGPURenderer` on GPU nodes.
- **Always feed `llms.txt` / `node_modules/three/package.json` exports** when generating Three.js scenes so imports match the exact installed revision.
- **Deterministic Export**: Never rely on `requestAnimationFrame` wall-clock time; expose `window.__renderFrame(frameIndex, fps)` and `window.__ready = true`.

## 3. React Three Fiber (R3F) & GLB Optimization

Enforce strict React-to-R3F version pairing (mismatching causes `ReactCurrentOwner` crashes):
- **React 18** (including Remotion v4): `@react-three/fiber@8`, `@react-three/drei@^9.114.0`, `@react-three/postprocessing@^2.16.0`, `@react-three/rapier@^1.5.0`.
- **React 19**: `@react-three/fiber@9`, `@react-three/drei@^10.0.0`, `@react-three/postprocessing@^3.0.0`.

Use `glb_optimizer` (`tools/graphics/glb_optimizer.py`) and `npx gltfjsx model.glb --transform --types` to validate `0x46546C67` GLB headers, strip redundant `extras`/padding, apply Meshopt/Draco compression, and keep mutable animation state in Zustand (`useSceneStore.getState()` inside `useFrame`) to prevent 60fps React re-renders.

## 4. Blender 4.5 LTS & `mcp-for-blender` (Port 9876)

- **Package rename**: Always use `uvx mcp-for-blender` (never legacy `uvx blender-mcp`).
- **Two-process TCP architecture**: `mcp-for-blender` communicates over `127.0.0.1:9876` (force IPv4 `BLENDER_HOST=127.0.0.1`, never `localhost` which can resolve `::1`) to `addon.py`, which queues commands onto Blender's main thread via `bpy.app.timers.register()`.
- **HARD DEADLOCK GUARD**: **NEVER** invoke `bpy.ops.render.render(animation=True)` (or `INVOKE_DEFAULT` blocking renders) through `execute_blender_code` over port 9876 — long blocking calls freeze `bpy.app.timers` and break the TCP heartbeat. Always save the `.blend` file via MCP and run detached CLI batch rendering:
  ```bash
  blender --background scene.blend --render-engine CYCLES --render-anim
  ```
- **Pure-Python Procedural Films (`blender_procedural_film`)**: Build all geometry via `bmesh` and link via `bpy.data` (zero fragile `bpy.ops` viewport selection assumptions). Use `HAIR` fur particle systems, `ShaderNodeVolumePrincipled` atmospheric worlds, `AgX - Medium High Contrast` view transform, and `BEZIER` `AUTO_CLAMPED` FCurves for camera dollies and practical lights.
- **PolyHaven CC0**: Fetch HDRIs and PBR texture sets through `blender_mcp_bridge` / `threejs_asset_catalog` with full license provenance.

## 5. Babylon.js Deterministic Capture

- Use tree-shakable `@babylonjs/core` + `@babylonjs/havok` WASM physics.
- For deterministic frame-by-frame capture: call `engine.stopRenderLoop()`, `particles.animate(false)`, step scene state via `window.__captureFrame(frameIndex, fps)`, and extract pixels with `Tools.CreateScreenshotUsingRenderTarget`.

## 6. WebGL Context Loss & Watchdogs

- Always attach `webglcontextlost` (`e.preventDefault(); window.__contextLost = true;`) and abort headless capture immediately if context loss occurs so blank black frames never reach FFmpeg.
- Dispose geometries, materials, textures, and render targets on teardown; cap Remotion GPU `--concurrency=2..4` to stay below Chromium's `MAX_ACTIVE_WEBGL_CONTEXTS` limit.

## 7. Monebod Tools

- `blender_world` — Semantic world assembly and Blender 4.5 LTS rendering (`BLENDER_PATH` / `/opt/blender-4.5/blender`).
- `blender_mcp_bridge` — Port `9876` IPv4 socket bridge, PolyHaven asset wrapper, animation deadlock guard, detached CLI batch render.
- `blender_procedural_film` — Pure-Python `bmesh`/`bpy.data` procedural animated films (`badger_stationmaster`, `lighthouse`) -> PNG sequence + H.264 MP4.
- `threejs_world` — Semantic terrain, `export_harness` WebGPU/TSL + WebGL2 diorama with `window.__renderFrame`.
- `threejs_asset_catalog` — Rights-safe GLTF/GLB & PBR material acquisition.
- `babylon_scene` — Tree-shakable Babylon.js WebGPU/Havok orbital diorama with `window.__captureFrame`.
- `glb_optimizer` — Binary GLB validation, chunk compaction, and `gltfjsx` bridge.
