"""Tree-shakable Babylon.js WebGPU-first + Havok orbital diorama authoring."""

from __future__ import annotations

import html
import json
import math
import re
import time
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)


_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_OPERATIONS = {"build", "validate", "export_harness"}
_PRESETS = {"orbital_diorama"}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _number(value: Any, default: float) -> float:
    try:
        num = float(value)
        return num if math.isfinite(num) else default
    except (TypeError, ValueError):
        return default


def _integer(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _slug(value: Any, fallback: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")
    return text or fallback


def _color(value: Any, default: str) -> str:
    text = str(value or "")
    return text if _HEX.fullmatch(text) else default


class BabylonScene(BaseTool):
    """Generate a modular @babylonjs/core + @babylonjs/havok WebGPU-first orbital diorama."""

    name = "babylon_scene"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "3d_world_generation"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.LOCAL
    dependencies: list[str] = []
    install_instructions = (
        "Workspace generation is dependency-free Python. "
        "Building/capturing requires Node.js >= 22, npm install, Playwright, and FFmpeg."
    )
    agent_skills = ["3d-asset-generation", "threejs-world-generation"]
    capabilities = [
        "webgpu_first_engine",
        "webgl2_fallback",
        "havok_wasm_physics",
        "orbital_diorama",
        "deterministic_frame_capture",
        "render_target_screenshot",
        "glow_layer_and_particles",
    ]
    supports = {
        "webgpu": True,
        "webgl2": True,
        "havok_physics": True,
        "deterministic_capture": True,
        "tree_shakable": True,
    }
    best_for = [
        "WebGPU-first Babylon.js orbital dioramas with deterministic render-target capture",
        "Modular @babylonjs/core + @babylonjs/havok physics and particle simulations",
        "Headless Playwright PNG-to-FFmpeg MP4 pipelines using window.__captureFrame",
    ]
    not_good_for = [
        "Path-traced offline Cycles rendering (use blender_world or blender_procedural_film)",
        "React Three Fiber JSX component trees",
    ]
    input_schema = {
        "type": "object",
        "required": [],
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["build", "validate", "export_harness"],
                "default": "build",
            },
            "output_path": {"type": "string"},
            "preset": {
                "type": "string",
                "enum": ["orbital_diorama"],
                "default": "orbital_diorama",
            },
            "title": {"type": "string", "default": "Monebod Babylon.js Orbital Diorama"},
            "seed": {"type": "integer", "default": 1337},
            "width": {"type": "integer", "minimum": 320, "maximum": 7680, "default": 1920},
            "height": {"type": "integer", "minimum": 240, "maximum": 4320, "default": 1080},
            "fps": {"type": "integer", "minimum": 1, "maximum": 120, "default": 30},
            "duration_seconds": {"type": "number", "minimum": 0.5, "maximum": 600, "default": 6.0},
            "prefer_webgpu": {"type": "boolean", "default": True},
            "enable_physics": {"type": "boolean", "default": False},
            "interactive": {"type": "boolean", "default": False},
            "scene_spec": {"type": "object"},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "workspace": {"type": "string"},
            "entry": {"type": "string"},
            "manifest": {"type": "object"},
            "scene_spec": {"type": "object"},
        },
    }
    artifact_schema = {"artifact": "3d_world"}
    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=1024, vram_mb=1024, disk_mb=2000, network_required=False
    )
    idempotency_key_fields = [
        "operation",
        "preset",
        "title",
        "seed",
        "width",
        "height",
        "fps",
        "duration_seconds",
        "prefer_webgpu",
        "enable_physics",
        "interactive",
        "scene_spec",
    ]
    side_effects = [
        "writes a tree-shakable @babylonjs/core + @babylonjs/havok Vite TypeScript workspace to output_path",
    ]
    fallback_tools = ["threejs_world"]
    user_visible_verification = [
        "Verify window.__captureFrame(frameIndex, fps) returns base64 PNG via CreateScreenshotUsingRenderTarget",
        "Confirm engine.stopRenderLoop() and particles.animate(false) are active during headless capture",
    ]

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    @classmethod
    def _normalize_scene_spec(cls, inputs: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
        raw = inputs.get("scene_spec") if isinstance(inputs.get("scene_spec"), dict) else {}
        errors: list[str] = []

        preset = str(inputs.get("preset") or raw.get("preset") or "orbital_diorama").lower()
        if preset not in _PRESETS:
            errors.append(f"Unknown preset {preset!r}; choose one of {sorted(_PRESETS)}")
            preset = "orbital_diorama"

        width = int(_clamp(_integer(inputs.get("width", raw.get("width")), 1920), 320, 7680))
        height = int(_clamp(_integer(inputs.get("height", raw.get("height")), 1080), 240, 4320))
        fps = int(_clamp(_integer(inputs.get("fps", raw.get("fps")), 30), 1, 120))
        duration = _clamp(_number(inputs.get("duration_seconds", raw.get("duration_seconds")), 6.0), 0.5, 600.0)
        seed = _integer(inputs.get("seed", raw.get("seed")), 1337)
        title = str(inputs.get("title") or raw.get("title") or "Monebod Babylon.js Orbital Diorama")
        prefer_webgpu = bool(inputs.get("prefer_webgpu", raw.get("prefer_webgpu", True)))
        enable_physics = bool(inputs.get("enable_physics", raw.get("enable_physics", False)))
        interactive = bool(inputs.get("interactive", raw.get("interactive", False)))

        palette_raw = raw.get("palette") if isinstance(raw.get("palette"), dict) else {}
        orbit_raw = raw.get("orbit") if isinstance(raw.get("orbit"), dict) else {}

        spec = {
            "version": "1.0",
            "preset": preset,
            "title": title,
            "seed": seed,
            "width": width,
            "height": height,
            "fps": fps,
            "duration_seconds": duration,
            "total_frames": max(1, int(round(duration * fps))),
            "prefer_webgpu": prefer_webgpu,
            "enable_physics": enable_physics,
            "interactive": interactive,
            "particle_count": int(_clamp(_integer(raw.get("particle_count"), 240), 0, 5000)),
            "orbit": {
                "rx": _clamp(_number(orbit_raw.get("rx"), 0.88), 0.2, 4.0),
                "ry": _clamp(_number(orbit_raw.get("ry"), 0.32), 0.05, 2.0),
                "segments": int(_clamp(_integer(orbit_raw.get("segments"), 48), 12, 256)),
            },
            "palette": {
                "floor": _color(palette_raw.get("floor"), "#164538"),
                "base": _color(palette_raw.get("base"), "#5d8fd8"),
                "frame": _color(palette_raw.get("frame"), "#205bb5"),
                "indigo": _color(palette_raw.get("indigo"), "#23204a"),
                "lavender": _color(palette_raw.get("lavender"), "#7d7ab8"),
                "gold": _color(palette_raw.get("gold"), "#eab32e"),
                "polka_bg": _color(palette_raw.get("polka_bg"), "#c8921a"),
                "polka_dot": _color(palette_raw.get("polka_dot"), "#f5f1e6"),
            },
        }
        return spec, errors

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        operation = str(inputs.get("operation") or "build").lower()
        if operation not in _OPERATIONS:
            return ToolResult(
                success=False,
                error=f"Unknown operation {operation!r}; choose one of {sorted(_OPERATIONS)}",
            )

        spec, errors = self._normalize_scene_spec(inputs)
        if operation == "validate":
            return ToolResult(
                success=not errors,
                data={"valid": not errors, "errors": errors, "scene_spec": spec},
                error="; ".join(errors) if errors else None,
                duration_seconds=round(time.time() - started, 2),
                seed=spec["seed"],
                model=f"babylon-{spec['preset']}-v1",
            )

        if errors:
            return ToolResult(
                success=False,
                data={"scene_spec": spec, "errors": errors},
                error="Babylon scene specification failed validation: " + "; ".join(errors),
            )

        output_raw = inputs.get("output_path") or inputs.get("output_dir")
        if not output_raw:
            return ToolResult(success=False, error=f"output_path is required for operation={operation!r}")

        workspace = Path(str(output_raw)).expanduser().resolve()
        try:
            artifacts, manifest = self._write_workspace(workspace=workspace, spec=spec)
        except Exception as exc:
            return ToolResult(success=False, error=f"Babylon scene build failed: {exc}")

        return ToolResult(
            success=True,
            data={
                "workspace": str(workspace),
                "entry": str(workspace / "index.html"),
                "entry_js": str(workspace / "src" / "main.ts"),
                "scene_spec": spec,
                "manifest": manifest,
                "preset": spec["preset"],
                "width": spec["width"],
                "height": spec["height"],
                "fps": spec["fps"],
                "duration_seconds": spec["duration_seconds"],
                "prefer_webgpu": spec["prefer_webgpu"],
                "enable_physics": spec["enable_physics"],
            },
            artifacts=artifacts,
            duration_seconds=round(time.time() - started, 2),
            seed=spec["seed"],
            model=f"babylon-{spec['preset']}-v1",
        )

    @classmethod
    def _write_workspace(
        cls, *, workspace: Path, spec: dict[str, Any]
    ) -> tuple[list[str], dict[str, Any]]:
        workspace.mkdir(parents=True, exist_ok=True)
        (workspace / "src").mkdir(exist_ok=True)
        (workspace / "scripts").mkdir(exist_ok=True)
        (workspace / "out").mkdir(exist_ok=True)

        pkg_name = _slug(spec["title"], "babylon-diorama-pipeline")
        width = spec["width"]
        height = spec["height"]
        fps = spec["fps"]
        total_frames = spec["total_frames"]
        escaped_title = html.escape(spec["title"], quote=True)

        package_json = {
            "name": pkg_name,
            "version": "0.1.0",
            "private": True,
            "type": "module",
            "scripts": {
                "dev": "vite --port 5174",
                "build": "vite build",
                "render": "tsx scripts/render-babylon-mp4.ts",
            },
            "dependencies": {
                "@babylonjs/core": "^7.48.0",
                "@babylonjs/havok": "^1.3.10",
                "@babylonjs/loaders": "^7.48.0",
                "@babylonjs/materials": "^7.48.0",
            },
            "devDependencies": {
                "playwright": "^1.50.0",
                "tsx": "^4.19.0",
                "typescript": "^5.7.0",
                "vite": "^6.0.0",
            },
        }

        tsconfig_json = {
            "compilerOptions": {
                "target": "ES2022",
                "module": "ESNext",
                "moduleResolution": "bundler",
                "strict": True,
                "esModuleInterop": True,
                "skipLibCheck": True,
                "noEmit": True,
                "lib": ["ES2022", "DOM"],
            },
            "include": ["src", "scripts"],
        }

        vite_config_ts = (
            "import { defineConfig } from 'vite';\n\n"
            "export default defineConfig({\n"
            "  server: { host: '127.0.0.1', port: 5174, strictPort: true },\n"
            "  optimizeDeps: {\n"
            "    exclude: ['@babylonjs/havok'],\n"
            "  },\n"
            "  build: { target: 'esnext' },\n"
            "});\n"
        )

        index_html = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{escaped_title}</title>
    <style>
      html, body {{
        margin: 0;
        padding: 0;
        width: 100%;
        height: 100%;
        overflow: hidden;
        background: #0f2e26;
      }}
      #stage {{
        display: block;
        width: 100vw;
        height: 100vh;
        object-fit: contain;
      }}
    </style>
  </head>
  <body>
    <canvas id="stage" width="{width}" height="{height}"></canvas>
    <script type="module" src="/src/main.ts"></script>
  </body>
</html>
"""

        scene_config_ts = (
            "export interface BabylonDioramaConfig {\n"
            "  preset: string;\n"
            "  title: string;\n"
            "  seed: number;\n"
            "  width: number;\n"
            "  height: number;\n"
            "  fps: number;\n"
            "  duration_seconds: number;\n"
            "  total_frames: number;\n"
            "  prefer_webgpu: boolean;\n"
            "  enable_physics: boolean;\n"
            "  interactive: boolean;\n"
            "  particle_count: number;\n"
            "  orbit: { rx: number; ry: number; segments: number };\n"
            "  palette: {\n"
            "    floor: string;\n"
            "    base: string;\n"
            "    frame: string;\n"
            "    indigo: string;\n"
            "    lavender: string;\n"
            "    gold: string;\n"
            "    polka_bg: string;\n"
            "    polka_dot: string;\n"
            "  };\n"
            "}\n\n"
            "export const SCENE_CONFIG: BabylonDioramaConfig = "
            + json.dumps(spec, indent=2)
            + ";\n"
        )

        orbital_diorama_ts = """import { AbstractEngine } from '@babylonjs/core/Engines/abstractEngine';
import { Engine } from '@babylonjs/core/Engines/engine';
import { WebGPUEngine } from '@babylonjs/core/Engines/webgpuEngine';
import { Scene } from '@babylonjs/core/scene';
import { ArcRotateCamera } from '@babylonjs/core/Cameras/arcRotateCamera';
import { HemisphericLight } from '@babylonjs/core/Lights/hemisphericLight';
import { DirectionalLight } from '@babylonjs/core/Lights/directionalLight';
import { ShadowGenerator } from '@babylonjs/core/Lights/Shadows/shadowGenerator';
import { GlowLayer } from '@babylonjs/core/Layers/glowLayer';
import { MeshBuilder } from '@babylonjs/core/Meshes/meshBuilder';
import { TransformNode } from '@babylonjs/core/Meshes/transformNode';
import { PBRMetallicRoughnessMaterial } from '@babylonjs/core/Materials/PBR/pbrMetallicRoughnessMaterial';
import { DynamicTexture } from '@babylonjs/core/Materials/Textures/dynamicTexture';
import { Texture } from '@babylonjs/core/Materials/Textures/texture';
import { ParticleSystem } from '@babylonjs/core/Particles/particleSystem';
import { Color3, Color4 } from '@babylonjs/core/Maths/math.color';
import { Vector3 } from '@babylonjs/core/Maths/math.vector';
import { Tools } from '@babylonjs/core/Misc/tools';
import { HavokPlugin } from '@babylonjs/core/Physics/v2/Plugins/havokPlugin';
import { PhysicsAggregate } from '@babylonjs/core/Physics/v2/physicsAggregate';
import { PhysicsShapeType } from '@babylonjs/core/Physics/v2/IPhysicsEnginePlugin';
import HavokPhysics from '@babylonjs/havok';
import '@babylonjs/core/Helpers/sceneHelpers';
import '@babylonjs/core/Engines/Extensions/engine.renderTarget';
import '@babylonjs/core/Lights/Shadows/shadowGeneratorSceneComponent';
import '@babylonjs/core/Physics/v2/physicsEngineComponent';
import type { BabylonDioramaConfig } from './sceneConfig';

export interface BabylonCaptureController {
  backend: 'webgpu' | 'webgl2';
  havokEnabled: boolean;
  stepAndCapture: (frameIndex: number, fps: number) => Promise<string>;
  dispose: () => void;
}

function createPolkaDotTexture(scene: Scene, bgHex: string, dotHex: string): DynamicTexture {
  const tex = new DynamicTexture('polkaTex', 512, scene, true);
  const ctx = tex.getContext();
  ctx.fillStyle = bgHex;
  ctx.fillRect(0, 0, 512, 512);
  ctx.fillStyle = dotHex;
  for (let y = 24; y < 512; y += 48) {
    const off = ((y / 48) % 2) * 24;
    for (let x = 24; x < 512; x += 48) {
      ctx.beginPath();
      ctx.arc((x + off) % 512, y, 9, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  tex.update();
  return tex;
}

function createSoftParticleTexture(scene: Scene): DynamicTexture {
  const tex = new DynamicTexture('sparkTex', 64, scene, true);
  const ctx = tex.getContext();
  const g = ctx.createRadialGradient(32, 32, 2, 32, 32, 30);
  g.addColorStop(0, 'rgba(255,245,200,1)');
  g.addColorStop(1, 'rgba(255,210,90,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 64, 64);
  tex.update();
  return tex;
}

export async function createBabylonDiorama(
  canvas: HTMLCanvasElement,
  config: BabylonDioramaConfig
): Promise<BabylonCaptureController> {
  const { width, height, prefer_webgpu: preferWebGPU, enable_physics: enablePhysics } = config;
  canvas.width = width;
  canvas.height = height;

  canvas.addEventListener(
    'webglcontextlost',
    (e) => {
      e.preventDefault();
      console.error('FATAL: WebGL context lost; aborting deterministic Babylon capture.');
      (window as unknown as { __contextLost?: boolean }).__contextLost = true;
    },
    false
  );

  let engine: AbstractEngine;
  let backend: 'webgpu' | 'webgl2' = 'webgl2';
  if (preferWebGPU && (await WebGPUEngine.IsSupportedAsync)) {
    const webgpu = new WebGPUEngine(canvas, { antialias: true, adaptToDeviceRatio: false });
    await webgpu.initAsync();
    engine = webgpu;
    backend = 'webgpu';
  } else {
    engine = new Engine(canvas, true, {
      preserveDrawingBuffer: true,
      stencil: true,
      antialias: true,
    });
  }

  const scene = new Scene(engine);
  scene.clearColor = new Color4(0.06, 0.18, 0.15, 1.0);
  scene.createDefaultEnvironment({ createGround: false, createSkybox: false });

  let havokEnabled = false;
  if (enablePhysics) {
    const havokInstance = await HavokPhysics();
    const havokPlugin = new HavokPlugin(true, havokInstance);
    scene.enablePhysics(new Vector3(0, -9.81, 0), havokPlugin);
    havokEnabled = true;
  }

  const camera = new ArcRotateCamera(
    'cam',
    -Math.PI / 2,
    Math.PI / 2.35,
    8.4,
    new Vector3(0, 1.65, 0),
    scene
  );
  camera.fov = 0.62;
  camera.minZ = 0.1;
  if (config.interactive) {
    camera.attachControl(canvas, true);
  }

  const hemi = new HemisphericLight('hemi', new Vector3(0, 1, 0), scene);
  hemi.intensity = 0.55;

  const keyLight = new DirectionalLight('key', new Vector3(-0.45, -1.0, 0.55), scene);
  keyLight.position = new Vector3(4.5, 9.0, -5.0);
  keyLight.intensity = 2.4;

  const shadowGen = new ShadowGenerator(2048, keyLight);
  shadowGen.usePercentageCloserFiltering = true;
  shadowGen.bias = 0.0005;

  const glow = new GlowLayer('glow', scene, { mainTextureFixedSize: 512, blurKernelSize: 32 });
  glow.intensity = 0.65;

  const pbrMat = (name: string, hex: string, rough = 0.84, metal = 0.05) => {
    const m = new PBRMetallicRoughnessMaterial(name, scene);
    m.baseColor = Color3.FromHexString(hex);
    m.roughness = rough;
    m.metallic = metal;
    return m;
  };

  const matFloor = pbrMat('floorMat', config.palette.floor, 0.92, 0.02);
  const matBase = pbrMat('baseMat', config.palette.base, 0.86, 0.04);
  const matFrame = pbrMat('frameMat', config.palette.frame, 0.80, 0.06);
  const matIndigo = pbrMat('indigoMat', config.palette.indigo, 0.92, 0.05);
  const matLavender = pbrMat('lavenderMat', config.palette.lavender, 0.72, 0.12);
  const matGold = pbrMat('goldMat', config.palette.gold, 0.35, 0.45);
  matGold.emissiveColor = Color3.FromHexString('#5c3e08');

  const floor = MeshBuilder.CreateGround('floor', { width: 22, height: 22 }, scene);
  floor.material = matFloor;
  floor.receiveShadows = true;
  if (havokEnabled) {
    new PhysicsAggregate(floor, PhysicsShapeType.BOX, { mass: 0, restitution: 0.4 }, scene);
  }

  const pedestal = MeshBuilder.CreateBox('pedestal', { width: 4.2, height: 0.08, depth: 3.0 }, scene);
  pedestal.position.set(0, 0.04, 0);
  pedestal.material = matBase;
  pedestal.receiveShadows = true;
  shadowGen.addShadowCaster(pedestal);

  const frameBars: Array<[string, number, number, number, number]> = [
    ['top', 2.8, 0.22, 0, 2.58],
    ['bot', 2.8, 0.22, 0, 0.19],
    ['left', 0.22, 2.6, -1.29, 1.38],
    ['right', 0.22, 2.6, 1.29, 1.38],
  ];
  frameBars.forEach(([n, w, h, x, y]) => {
    const m = MeshBuilder.CreateBox(`frame_${n}`, { width: w, height: h, depth: 0.14 }, scene);
    m.position.set(x, y, -0.32);
    m.material = matFrame;
    m.receiveShadows = true;
    shadowGen.addShadowCaster(m);
  });

  const backdrop = MeshBuilder.CreateBox('backdrop', { width: 2.3, height: 2.1, depth: 0.08 }, scene);
  backdrop.position.set(0, 1.38, 0.22);
  backdrop.material = matIndigo;
  backdrop.receiveShadows = true;

  const orbitPoints: Vector3[] = [];
  const { rx, ry, segments: segs } = config.orbit;
  for (let i = 0; i <= segs; i++) {
    const a = (i / segs) * Math.PI * 2;
    orbitPoints.push(new Vector3(Math.cos(a) * rx, 1.24 + Math.sin(a) * ry, 0.12));
  }
  const dashedOrbit = MeshBuilder.CreateDashedLines(
    'dashedOrbit',
    { points: orbitPoints, dashSize: 0.08, gapSize: 0.06, dashNb: 40 },
    scene
  );
  dashedOrbit.color = Color3.FromHexString('#e2e8f0');

  const geoPlanet = MeshBuilder.CreatePolyhedron('geoPlanet', { type: 2, size: 0.26 }, scene);
  geoPlanet.position.set(-0.62, 1.86, 0.10);
  geoPlanet.material = matLavender;
  shadowGen.addShadowCaster(geoPlanet);

  const goldPlanet = MeshBuilder.CreatePolyhedron('goldPlanet', { type: 1, size: 0.13 }, scene);
  goldPlanet.material = matGold;
  glow.addIncludedOnlyMesh(goldPlanet);

  const heroPivot = new TransformNode('heroPivot', scene);
  heroPivot.position.set(0.08, 3.02, -0.18);

  const heroCube = MeshBuilder.CreateBox('heroCube', { size: 0.96 }, scene);
  heroCube.parent = heroPivot;
  const heroMat = new PBRMetallicRoughnessMaterial('heroPolkaMat', scene);
  heroMat.baseTexture = createPolkaDotTexture(scene, config.palette.polka_bg, config.palette.polka_dot);
  heroMat.roughness = 0.78;
  heroMat.metallic = 0.05;
  heroCube.material = heroMat;
  shadowGen.addShadowCaster(heroCube);

  const particles = new ParticleSystem('orbitalDust', Math.max(1, config.particle_count), scene);
  Object.assign(particles, {
    particleTexture: createSoftParticleTexture(scene) as unknown as Texture,
    emitter: new Vector3(0, 2.85, -0.1),
    minEmitBox: new Vector3(-1.1, -0.4, -0.4),
    maxEmitBox: new Vector3(1.1, 0.5, 0.4),
    color1: new Color4(1.0, 0.85, 0.4, 0.9),
    color2: new Color4(0.65, 0.75, 1.0, 0.7),
    minSize: 0.03,
    maxSize: 0.09,
    minLifeTime: 1.2,
    maxLifeTime: 2.8,
    emitRate: 60,
    direction1: new Vector3(-0.15, 0.25, -0.1),
    direction2: new Vector3(0.15, 0.55, 0.1),
  });
  particles.start();

  engine.stopRenderLoop();
  await scene.whenReadyAsync();

  const applyFrameState = (frameIndex: number, frameFps: number): void => {
    const effectiveFps = frameFps > 0 ? frameFps : config.fps;
    const t = frameIndex / effectiveFps;
    const cycle = (t / Math.max(0.5, config.duration_seconds)) * Math.PI * 2;

    heroPivot.position.y = 3.02 + Math.sin(cycle) * 0.14;
    heroCube.rotation.set(0.45 + Math.sin(cycle) * 0.18, cycle * 0.5 + 0.65, 0.28);

    geoPlanet.rotation.y = cycle;
    geoPlanet.rotation.x = cycle * 0.5;

    const orbitAngle = -Math.PI * 0.68 + cycle;
    goldPlanet.position.set(
      Math.cos(orbitAngle) * rx,
      1.24 + Math.sin(orbitAngle) * ry,
      0.10
    );

    camera.alpha = -Math.PI / 2 + Math.sin(cycle * 0.5) * 0.16;
    particles.animate(false);
    scene.render();
  };

  if (config.interactive) {
    let previewFrame = 0;
    engine.runRenderLoop(() => {
      applyFrameState(previewFrame, config.fps);
      previewFrame += 1;
    });
  } else {
    applyFrameState(0, config.fps);
  }

  const stepAndCapture = async (frameIndex: number, frameFps: number): Promise<string> => {
    engine.stopRenderLoop();
    applyFrameState(frameIndex, frameFps);

    return new Promise<string>((resolve) => {
      Tools.CreateScreenshotUsingRenderTarget(
        engine,
        camera,
        { width, height, precision: 1 },
        (dataUrl: string) => resolve(dataUrl),
        'image/png',
        4,
        true
      );
    });
  };

  return {
    backend,
    havokEnabled,
    stepAndCapture,
    dispose: () => {
      engine.stopRenderLoop();
      scene.dispose();
      engine.dispose();
    },
  };
}
"""

        main_ts = """import { createBabylonDiorama } from './orbitalDiorama';
import { SCENE_CONFIG } from './sceneConfig';

declare global {
  interface Window {
    __captureFrame: (frameIndex: number, fps: number) => Promise<string>;
    __babylonReady: boolean;
    __ready: boolean;
    __backend: string;
    __havokEnabled: boolean;
    __contextLost?: boolean;
  }
}

async function boot(): Promise<void> {
  const canvas = document.querySelector<HTMLCanvasElement>('#stage');
  if (!canvas) {
    throw new Error('Missing #stage canvas element');
  }
  const params = new URLSearchParams(window.location.search);
  const interactive = params.has('headless')
    ? false
    : params.has('interactive')
      ? params.get('interactive') !== '0'
      : SCENE_CONFIG.interactive;

  const controller = await createBabylonDiorama(canvas, { ...SCENE_CONFIG, interactive });
  window.__captureFrame = (frameIndex: number, fps: number) => controller.stepAndCapture(frameIndex, fps);
  window.__backend = controller.backend;
  window.__havokEnabled = controller.havokEnabled;
  window.__babylonReady = true;
  window.__ready = true;
}

boot().catch((err) => {
  window.__babylonReady = false;
  window.__ready = false;
  console.error('Babylon diorama boot failed:', err);
});
"""

        render_babylon_ts = f"""import {{ chromium }} from 'playwright';
import {{ spawn }} from 'node:child_process';
import {{ mkdirSync }} from 'node:fs';

const WIDTH = {width};
const HEIGHT = {height};
const FPS = {fps};
const TOTAL_FRAMES = {total_frames};
const OUT_FILE = 'out/{pkg_name}.mp4';

async function main(): Promise<void> {{
  mkdirSync('out', {{ recursive: true }});
  const launchArgs = process.platform === 'darwin'
    ? ['--ignore-gpu-blocklist', `--window-size=${{WIDTH}},${{HEIGHT}}`]
    : [
        '--use-gl=angle',
        '--use-angle=swiftshader-webgl',
        '--enable-unsafe-swiftshader',
        '--ignore-gpu-blocklist',
        '--disable-gpu-sandbox',
        `--window-size=${{WIDTH}},${{HEIGHT}}`,
      ];
  const browser = await chromium.launch({{
    headless: true,
    args: launchArgs,
  }});

  const page = await browser.newPage({{ viewport: {{ width: WIDTH, height: HEIGHT }} }});
  await page.goto('http://127.0.0.1:5174/?headless=1', {{ waitUntil: 'networkidle' }});
  await page.waitForFunction(() => Boolean((window as unknown as {{ __babylonReady?: boolean }}).__babylonReady));

  const ffmpeg = spawn(
    'ffmpeg',
    [
      '-y', '-f', 'image2pipe', '-vcodec', 'png', '-r', String(FPS), '-i', '-',
      '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '16', '-preset', 'slow', '-movflags', '+faststart', OUT_FILE,
    ],
    {{ stdio: ['pipe', 'inherit', 'inherit'] }}
  );

  for (let f = 0; f < TOTAL_FRAMES; f++) {{
    const lost = await page.evaluate(() => Boolean((window as unknown as {{ __contextLost?: boolean }}).__contextLost));
    if (lost) {{
      throw new Error(`WebGL context lost before frame ${{f}}`);
    }}
    const dataUrl = await page.evaluate(
      ([frame, fpsVal]) =>
        (window as unknown as {{ __captureFrame: (a: number, b: number) => Promise<string> }}).__captureFrame(frame, fpsVal),
      [f, FPS]
    );
    const base64 = dataUrl.replace(/^data:image\\/png;base64,/, '');
    const pngBuf = Buffer.from(base64, 'base64');
    if (!ffmpeg.stdin.write(pngBuf)) {{
      await new Promise<void>((r) => ffmpeg.stdin.once('drain', r));
    }}
  }}

  ffmpeg.stdin.end();
  await new Promise<void>((resolve, reject) =>
    ffmpeg.on('close', (c) => (c === 0 ? resolve() : reject(new Error(`ffmpeg exit ${{c}}`))))
  );
  await browser.close();
}}

main().catch((err) => {{
  console.error(err);
  process.exit(1);
}});
"""

        files_to_write: list[tuple[Path, str]] = [
            (workspace / "package.json", json.dumps(package_json, indent=2) + "\n"),
            (workspace / "tsconfig.json", json.dumps(tsconfig_json, indent=2) + "\n"),
            (workspace / "vite.config.ts", vite_config_ts),
            (workspace / "index.html", index_html),
            (workspace / "src" / "sceneConfig.ts", scene_config_ts),
            (workspace / "src" / "orbitalDiorama.ts", orbital_diorama_ts),
            (workspace / "src" / "main.ts", main_ts),
            (workspace / "scripts" / "render-babylon-mp4.ts", render_babylon_ts),
        ]

        written_paths: list[str] = []
        for path, content in files_to_write:
            path.write_text(content, encoding="utf-8")
            written_paths.append(str(path))

        manifest = {
            "version": "1.0",
            "provider": "monebod",
            "tool": cls.name,
            "preset": spec["preset"],
            "title": spec["title"],
            "seed": spec["seed"],
            "width": width,
            "height": height,
            "fps": fps,
            "duration_seconds": spec["duration_seconds"],
            "total_frames": total_frames,
            "prefer_webgpu": spec["prefer_webgpu"],
            "enable_physics": spec["enable_physics"],
            "interactive": spec["interactive"],
            "entry": "index.html",
            "packages": ["@babylonjs/core", "@babylonjs/havok", "@babylonjs/loaders", "@babylonjs/materials"],
            "globals": ["window.__captureFrame", "window.__babylonReady", "window.__ready"],
            "files": [Path(p).relative_to(workspace).as_posix() for p in written_paths],
        }
        manifest_path = workspace / "scene-manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        written_paths.append(str(manifest_path))
        return written_paths, manifest
