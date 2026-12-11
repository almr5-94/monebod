# Procedural 3D Worlds & Zero-Asset DSP Audio Synthesis (Layer 2 Master Guide)

This is the **Monebod** Layer 2 master guide for **zero-external-asset procedural 3D worlds** (Three.js + GLSL), **real-time procedural DSP sound design** (`procedural_dsp_synth`), and **podcast mastering** (`podcast_master`).

## 1. Zero-Asset Procedural Three.js Worlds (`procedural_zero_asset_worlds`)

All three world archetypes run deterministically via `window.__stepFrame(frameIdx, fps)` (fixed `dt = 1/60`, never wall-clock `requestAnimationFrame`) so telemetry aligns sample-accurately with FFmpeg audio:

### A. `turtle_black_hole` — Continuous FBM Biomes to Raymarched Black Hole
- Multi-octave FBM terrain biomes traversed along a smooth spline camera/POV path transitioning into an orbital relativistic singularity.
- **96-Step Schwarzschild Black Hole Shader**: Raymarches accretion disk (`dt = 0.22`) with `smoothstep(1.65, 2.05, hr)` wider than `2 * dt` to eliminate inner-edge temporal shimmering; early-Z rejects sky occluded by terrain for 60fps @ 1080p.
- **Instanced Foliage**: Always set `mesh.frustumCulled = false` after populating `InstancedMesh` matrices so scattered flora never pops out.

### B. `twisted_skyline` — Game-Engine Procedural Architecture
- **PMREM Procedural Sky**: Bake physical Rayleigh/Mie `Sky` shader + FBM clouds into a `PMREMGenerator` environment cubemap (`0` external HDRIs).
- **Parametric Geometry & Glazing**: `TubeGeometry` exoskeleton ribs, `InstancedMesh` floor slabs, swept catenary skybridges, and `MeshPhysicalMaterial` (`transmission`, `ior: 1.52`, `clearcoat: 1.0`, `envMapIntensity: 1.9`).
- **Post-Processing**: `GTAOPass` crease shadowing + selective `UnrealBloomPass` + `ACESFilmicToneMapping` via `OutputPass`.

### C. `stone_murmuration` — 2,400-Boid Spatial Hash & Procedural Limestone
- **Spatial Hash Flocking**: 2,400 boids updated with spatial-hash neighbor lookup, exporting per-frame `flock_telemetry.json` (`mean_speed`, `collision_rate`, `stereo_pan`).
- **3D Voronoi Limestone**: Procedural rock shaders using WebGL2 screen-space derivatives `dFdx`/`dFdy` (requires WebGL2; fails in WebGL1).

## 2. Zero-Sample Procedural DSP Audio (`procedural_dsp_synth`)

Synthesizes broadcast-ready **48 kHz stereo 16-bit PCM `.wav`** directly from `flock_telemetry.json` (or deterministic parameters) with zero external audio samples:

| Stem | Algorithm | Band | Target Peak |
|---|---|---|---|
| Sub-Bass Harmonic Drone | Phase-modulated `55 Hz` (A1) + `82.41 Hz` (E2) + `110 Hz` (A2), `0.35 Hz` L/R binaural detune, `0.08 Hz` LFO | `45–160 Hz` | `-9.0 dBFS` (dry) |
| Wind Swells | FFT `1/sqrt(f)` pink noise -> 2nd-order Butterworth band-pass (`sosfilt`, 50% Hann OLA) modulated by `mean_speed` & `stereo_pan` | `140–1,460 Hz` | `-6.5 dBFS` |
| Stone Collision Grains | Poisson modal resonator bank (5 inharmonic ratios `1, 1.58, 2.34, 3.19, 4.41`) + `2.5 ms` impulse, rate driven by `collision_rate` | `290–3,260 Hz` | `-4.0 dBFS` |
| Spatial Reverb Bus | 4 parallel Schroeder comb filters (`29.7, 37.1, 41.1, 43.7 ms`, gains `0.74–0.66`), `wet = 0.26` on wind + impacts | `180–6,000 Hz` | `-12.0 dBFS` |
| Master Limiter | Soft-clipping `np.tanh(mix * 1.15) * 0.89` (`rms > -40 dBFS`) | `20 Hz–20 kHz` | `-1.0 dBFS` |

## 3. Podcast Mastering (`podcast_master`)

- Multi-speaker episode assembly with voice clarity EQ, crossfades, and 2-pass linear EBU R128 mastering (`-14 LUFS`, `-1.5 dBTP`).
- Emits master `.wav`/`.mp3`, ID3 chapter metadata, and valid RSS 2.0 `<itunes:*>` / `<podcast:chapters>` XML feed.

## 4. Monebod Tools

- `procedural_zero_asset_worlds` — Generates `turtle_black_hole`, `twisted_skyline`, `stone_murmuration` Three.js workspaces + `flock_telemetry.json`.
- `procedural_dsp_synth` — Telemetry-driven 48 kHz PCM16 stereo WAV synthesis.
- `podcast_master` — Multi-speaker podcast assembly, `-14 LUFS` master, ID3 chapters, RSS 2.0 feed.
