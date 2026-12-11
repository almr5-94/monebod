"""Deterministic semantic Three.js world authoring for HyperFrames.

The agent owns creative planning. This tool validates and normalizes a structured
world specification, materializes an editable Three.js workspace, and emits a
diagnostic report. Rendering remains the responsibility of video_compose /
hyperframes_compose so pipeline governance and review stay intact.
"""

from __future__ import annotations

import copy
import html
import json
import math
import re
import shutil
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
    ToolTier,
)


_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_LANDFORMS = {"plain", "peak", "ridge", "dune", "terrace", "basin", "canyon"}
_LANDMARKS = {"monolith", "arch", "tower", "ruin", "crystal", "settlement", "ring"}
_RENDER_MODES = {"cinematic", "semantic", "wireframe"}
_QUALITY_TIERS = {"blockout", "production"}
_HARNESS_PRESETS = {"paper_diorama", "r3f_cubes"}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _number(value: Any, default: float) -> float:
    try:
        number = float(value)
        return number if math.isfinite(number) else default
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


def _vec(value: Any, length: int, default: list[float]) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != length:
        return list(default)
    return [_number(component, default[index]) for index, component in enumerate(value)]


class ThreeJSWorld(BaseTool):
    """Build and validate an editable semantic world workspace."""

    name = "threejs_world"
    version = "0.3.0"
    tier = ToolTier.GENERATE
    capability = "3d_world_generation"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.LOCAL
    dependencies: list[str] = []
    install_instructions = (
        "World authoring is dependency-free. Final rendering requires the configured "
        "HyperFrames runtime (Node.js >= 22, npx, and FFmpeg)."
    )
    agent_skills = ["threejs-world-generation"]
    capabilities = [
        "semantic_region_planning",
        "procedural_height_field",
        "region_aware_asset_scattering",
        "explicit_landmark_placement",
        "deterministic_camera_flythrough",
        "semantic_and_wireframe_diagnostics",
        "hyperframes_atelier_workspace",
        "licensed_gltf_asset_palette",
        "production_fidelity_gate",
        "pbr_terrain_material_contract",
        "webgpu_tsl_export_harness",
        "orbit_controls_interactive_mode",
    ]
    best_for = [
        "Editable cinematic 3D worlds and terrain fly-throughs",
        "Free-viewpoint environments built without paid generation APIs",
        "Region-aware terrain, biomes, landmarks, and diagnostic passes",
        "Production worlds assembled from local licensed GLTF/PBR catalogs",
    ]
    not_good_for = [
        "Single-view mesh reconstruction without a separately configured provider",
        "Articulated characters, physics, navmeshes, or interactive game logic",
        "Single isolated product models where a normal Three.js scene is simpler",
    ]
    input_schema = {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {"type": "string", "enum": ["build", "validate", "export_harness"]},
            "world_spec": {"type": "object"},
            "output_path": {"type": "string"},
            "preset": {
                "type": "string",
                "enum": ["paper_diorama", "r3f_cubes"],
                "default": "paper_diorama",
            },
            "title": {"type": "string"},
            "seed": {"type": "integer", "default": 1337},
            "duration_seconds": {"type": "number", "minimum": 1, "maximum": 600},
            "fps": {"type": "integer", "minimum": 1, "maximum": 120, "default": 30},
            "width": {"type": "integer", "minimum": 320, "maximum": 7680},
            "height": {"type": "integer", "minimum": 240, "maximum": 4320},
            "render_mode": {
                "type": "string",
                "enum": ["cinematic", "semantic", "wireframe"],
            },
            "quality_tier": {"type": "string", "enum": ["blockout", "production"]},
            "asset_catalog_paths": {"type": "array", "items": {"type": "string"}},
            "interactive": {"type": "boolean", "default": True},
            "prefer_webgpu": {"type": "boolean", "default": True},
            "alpha": {"type": "boolean", "default": False},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "workspace": {"type": "string"},
            "entry": {"type": "string"},
            "world_spec": {"type": "object"},
            "report": {"type": "object"},
            "manifest": {"type": "object"},
        },
    }
    artifact_schema = {"artifact": "3d_world"}
    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=1024, vram_mb=1024, disk_mb=2000, network_required=True
    )
    idempotency_key_fields = [
        "operation",
        "world_spec",
        "preset",
        "title",
        "seed",
        "duration_seconds",
        "fps",
        "render_mode",
        "quality_tier",
        "asset_catalog_paths",
        "interactive",
        "prefer_webgpu",
        "alpha",
    ]
    side_effects = [
        "writes an editable HyperFrames/Three.js workspace to output_path",
        "writes normalized world and diagnostic JSON files",
    ]
    fallback_tools: list[str] = []
    user_visible_verification = [
        "Inspect semantic, regional, and walk-level snapshots before final render",
        "Verify landmark contact, camera clearance, and stable region identities",
        "Open index.html with HyperFrames preview to explore the authored camera path",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        operation = str(inputs.get("operation", ""))
        if operation == "export_harness":
            return self._execute_export_harness(inputs, started=started)
        duration = _clamp(_number(inputs.get("duration_seconds"), 60.0), 1.0, 600.0)
        width = int(_clamp(_integer(inputs.get("width"), 1920), 320, 7680))
        height = int(_clamp(_integer(inputs.get("height"), 1080), 240, 4320))
        render_mode = str(inputs.get("render_mode") or "cinematic").lower()
        if render_mode not in _RENDER_MODES:
            return ToolResult(success=False, error=f"Unknown render_mode: {render_mode}")
        quality_tier = str(inputs.get("quality_tier") or "blockout").lower()
        if quality_tier not in _QUALITY_TIERS:
            return ToolResult(success=False, error=f"Unknown quality_tier: {quality_tier}")
        catalog_paths = [Path(str(path)).expanduser().resolve() for path in inputs.get("asset_catalog_paths") or []]

        spec, normalize_warnings = self._normalize_spec(
            inputs.get("world_spec") or {}, duration=duration
        )
        report = self._report(spec, duration=duration, warnings=normalize_warnings)
        report["quality_tier"] = quality_tier
        report["asset_catalog_paths"] = [str(path) for path in catalog_paths]
        fidelity_errors, fidelity_warnings = self._fidelity_gate(spec, quality_tier, catalog_paths)
        report["errors"].extend(fidelity_errors)
        report["warnings"].extend(fidelity_warnings)

        if operation == "validate":
            return ToolResult(
                success=not report["errors"],
                data={"world_spec": spec, "report": report},
                error="; ".join(report["errors"]) if report["errors"] else None,
                duration_seconds=round(time.time() - started, 2),
                seed=spec["seed"],
                model=f"threejs-world-{quality_tier}-v2",
            )

        if operation != "build":
            return ToolResult(success=False, error=f"Unknown operation: {operation}")
        if report["errors"]:
            return ToolResult(
                success=False,
                data={"world_spec": spec, "report": report},
                error="World specification failed validation: " + "; ".join(report["errors"]),
            )

        output_raw = inputs.get("output_path") or inputs.get("output_dir")
        if not output_raw:
            return ToolResult(success=False, error="output_path or output_dir is required for operation='build'")
        workspace = Path(str(output_raw)).expanduser().resolve()

        try:
            artifacts = self._write_workspace(
                workspace=workspace,
                spec=spec,
                report=report,
                duration=duration,
                width=width,
                height=height,
                render_mode=render_mode,
                quality_tier=quality_tier,
                catalog_paths=catalog_paths,
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"3D world build failed: {exc}")

        return ToolResult(
            success=True,
            data={
                "workspace": str(workspace),
                "entry": str(workspace / "index.html"),
                "entry_js": str(workspace / "src" / "main.ts"),
                "world_spec": spec,
                "report": report,
                "render_mode": render_mode,
                "duration_seconds": duration,
                "width": width,
                "height": height,
            },
            artifacts=artifacts,
            duration_seconds=round(time.time() - started, 2),
            seed=spec["seed"],
            model=f"threejs-world-{quality_tier}-v2",
        )

    @staticmethod
    def _fidelity_gate(
        spec: dict[str, Any], quality_tier: str, catalog_paths: list[Path]
    ) -> tuple[list[str], list[str]]:
        if quality_tier == "blockout":
            return [], [
                "Blockout tier may use procedural primitives and flat materials; "
                "do not present it as reference-grade or production-fidelity output."
            ]

        errors: list[str] = []
        warnings: list[str] = []
        manifests: list[dict[str, Any]] = []
        for catalog_path in catalog_paths:
            manifest_path = catalog_path / "catalog-manifest.json"
            if not manifest_path.is_file():
                errors.append(f"Production catalog manifest missing: {manifest_path}")
                continue
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                errors.append(f"Production catalog manifest unreadable: {manifest_path}: {exc}")
                continue
            if manifest.get("license") not in {"CC0", "CC0-1.0"}:
                errors.append(f"Catalog {manifest_path} lacks an approved CC0 license declaration.")
            if int(manifest.get("model_count") or 0) <= 0:
                errors.append(f"Catalog {manifest_path} contains no GLTF/GLB models.")
            manifests.append(manifest)

        asset_palette = spec.get("asset_palette") or []
        terrain_materials = spec.get("terrain_materials") or []
        if not catalog_paths:
            errors.append("Production tier requires at least one installed asset catalog path.")
        if len(asset_palette) < 8:
            errors.append("Production tier requires at least 8 distinct asset-palette entries.")
        if len(terrain_materials) < 3:
            errors.append("Production tier requires at least 3 terrain material layers.")
        if any(not item.get("catalog_id") or not item.get("model_id") for item in asset_palette):
            errors.append("Every production asset-palette entry requires catalog_id and model_id.")
        if any(not item.get("base_color") or not item.get("normal") or not item.get("roughness") for item in terrain_materials):
            errors.append("Every production terrain material requires base_color, normal, and roughness maps.")

        unique_categories = {str(item.get("category") or "") for item in asset_palette}
        if len(unique_categories - {""}) < 4:
            errors.append("Production asset palette requires at least 4 semantic categories.")
        if len(manifests) == 1:
            warnings.append("Only one asset catalog is installed; repetition must be checked at walk level.")
        return errors, warnings

    @classmethod
    def _normalize_spec(
        cls, raw: dict[str, Any], *, duration: float
    ) -> tuple[dict[str, Any], list[str]]:
        source = copy.deepcopy(raw) if isinstance(raw, dict) else {}
        warnings: list[str] = []
        world_raw = source.get("world") if isinstance(source.get("world"), dict) else {}
        atmosphere_raw = (
            source.get("atmosphere") if isinstance(source.get("atmosphere"), dict) else {}
        )
        terrain_materials_raw = source.get("terrain_materials") if isinstance(source.get("terrain_materials"), list) else []
        asset_palette_raw = source.get("asset_palette") if isinstance(source.get("asset_palette"), list) else []

        world = {
            "size": _clamp(_number(world_raw.get("size"), 120.0), 24.0, 500.0),
            "resolution": int(
                _clamp(_integer(world_raw.get("resolution"), 144), 24, 256)
            ),
            "elevation_scale": _clamp(
                _number(world_raw.get("elevation_scale"), 16.0), 1.0, 80.0
            ),
            "water_level": _clamp(
                _number(world_raw.get("water_level"), -2.0), -60.0, 60.0
            ),
        }
        atmosphere = {
            "sky_color": _color(atmosphere_raw.get("sky_color"), "#07111f"),
            "fog_color": _color(atmosphere_raw.get("fog_color"), "#13263a"),
            "fog_density": _clamp(
                _number(atmosphere_raw.get("fog_density"), 0.008), 0.0, 0.08
            ),
            "sun_color": _color(atmosphere_raw.get("sun_color"), "#ffd7a3"),
            "sun_intensity": _clamp(
                _number(atmosphere_raw.get("sun_intensity"), 3.0), 0.0, 12.0
            ),
            "sun_position": _vec(
                atmosphere_raw.get("sun_position"), 3, [45.0, 70.0, 20.0]
            ),
            "ground_color": _color(atmosphere_raw.get("ground_color"), "#151c23"),
        }

        palette = ["#315b48", "#73523d", "#2d5968", "#6f4b78", "#8b753f"]
        accent_palette = ["#8ee6b1", "#ff9a62", "#64d8ff", "#d4a8ff", "#ffe27a"]
        regions: list[dict[str, Any]] = []
        raw_regions = source.get("regions") if isinstance(source.get("regions"), list) else []
        for index, item in enumerate(raw_regions[:12]):
            item = item if isinstance(item, dict) else {}
            region_id = _slug(item.get("id") or item.get("label"), f"region-{index + 1}")
            landform = str(item.get("landform") or "plain").lower()
            if landform not in _LANDFORMS:
                warnings.append(
                    f"Region {region_id}: unknown landform {landform!r}; using 'plain'."
                )
                landform = "plain"
            scatter_raw = item.get("scatter") if isinstance(item.get("scatter"), dict) else {}
            center = _vec(item.get("center"), 2, [0.0, 0.0])
            center = [_clamp(center[0], -1.0, 1.0), _clamp(center[1], -1.0, 1.0)]
            regions.append(
                {
                    "id": region_id,
                    "label": str(item.get("label") or region_id.replace("-", " ").title()),
                    "center": center,
                    "radius": _clamp(_number(item.get("radius"), 0.75), 0.12, 2.5),
                    "base_elevation": _clamp(
                        _number(item.get("base_elevation"), 0.0), -2.0, 2.0
                    ),
                    "amplitude": _clamp(_number(item.get("amplitude"), 0.65), 0.0, 2.5),
                    "frequency": _clamp(_number(item.get("frequency"), 1.0), 0.15, 8.0),
                    "landform": landform,
                    "blend_width": _clamp(
                        _number(item.get("blend_width"), 0.22), 0.02, 1.0
                    ),
                    "color": _color(item.get("color"), palette[index % len(palette)]),
                    "accent_color": _color(
                        item.get("accent_color"), accent_palette[index % len(accent_palette)]
                    ),
                    "scatter": {
                        "tree": int(
                            _clamp(_integer(scatter_raw.get("tree"), 0), 0, 1200)
                        ),
                        "rock": int(
                            _clamp(_integer(scatter_raw.get("rock"), 35), 0, 1200)
                        ),
                        "crystal": int(
                            _clamp(_integer(scatter_raw.get("crystal"), 0), 0, 1200)
                        ),
                    },
                    "slope_limit": _clamp(
                        _number(item.get("slope_limit"), 1.8), 0.1, 12.0
                    ),
                }
            )

        landmarks: list[dict[str, Any]] = []
        raw_landmarks = (
            source.get("landmarks") if isinstance(source.get("landmarks"), list) else []
        )
        fallback_region = regions[0]["id"] if regions else ""
        for index, item in enumerate(raw_landmarks[:80]):
            item = item if isinstance(item, dict) else {}
            landmark_id = _slug(item.get("id"), f"landmark-{index + 1}")
            kind = str(item.get("type") or "monolith").lower()
            if kind not in _LANDMARKS:
                warnings.append(
                    f"Landmark {landmark_id}: unknown type {kind!r}; using 'monolith'."
                )
                kind = "monolith"
            landmarks.append(
                {
                    "id": landmark_id,
                    "type": kind,
                    "region_id": _slug(item.get("region_id"), fallback_region),
                    "position": _vec(item.get("position"), 3, [0.0, 0.0, 0.0]),
                    "rotation": _vec(item.get("rotation"), 3, [0.0, 0.0, 0.0]),
                    "scale": _clamp(_number(item.get("scale"), 4.0), 0.2, 30.0),
                    "color": _color(item.get("color"), "#30343b"),
                    "accent_color": _color(item.get("accent_color"), "#74e5ff"),
                }
            )

        camera_path: list[dict[str, Any]] = []
        raw_camera = (
            source.get("camera_path") if isinstance(source.get("camera_path"), list) else []
        )
        for index, item in enumerate(raw_camera[:40]):
            item = item if isinstance(item, dict) else {}
            default_time = (duration * index / max(1, len(raw_camera) - 1)) if raw_camera else 0
            camera_path.append(
                {
                    "time": _clamp(_number(item.get("time"), default_time), 0.0, duration),
                    "position": _vec(item.get("position"), 3, [60.0, 35.0, 60.0]),
                    "target": _vec(item.get("target"), 3, [0.0, 0.0, 0.0]),
                    "fov": _clamp(_number(item.get("fov"), 45.0), 18.0, 90.0),
                    "label": str(item.get("label") or ""),
                }
            )
        camera_path.sort(key=lambda key: key["time"])

        spec = {
            "version": str(source.get("version") or "1.0"),
            "title": str(source.get("title") or "Untitled Three.js World"),
            "seed": _integer(source.get("seed"), 1337),
            "explicit_constraints": [
                str(value)
                for value in source.get("explicit_constraints", [])
                if str(value).strip()
            ]
            if isinstance(source.get("explicit_constraints"), list)
            else [],
            "inferred_details": [
                str(value)
                for value in source.get("inferred_details", [])
                if str(value).strip()
            ]
            if isinstance(source.get("inferred_details"), list)
            else [],
            "world": world,
            "atmosphere": atmosphere,
            "terrain_materials": [copy.deepcopy(item) for item in terrain_materials_raw if isinstance(item, dict)],
            "asset_palette": [copy.deepcopy(item) for item in asset_palette_raw if isinstance(item, dict)],
            "regions": regions,
            "landmarks": landmarks,
            "camera_path": camera_path,
        }
        return spec, warnings

    @classmethod
    def _report(
        cls, spec: dict[str, Any], *, duration: float, warnings: list[str]
    ) -> dict[str, Any]:
        errors: list[str] = []
        warnings = list(warnings)
        regions = spec["regions"]
        landmarks = spec["landmarks"]
        camera_path = spec["camera_path"]

        if not regions:
            errors.append("At least one semantic region is required.")
        region_ids = [region["id"] for region in regions]
        if len(region_ids) != len(set(region_ids)):
            errors.append("Region IDs must be unique.")
        landmark_ids = [landmark["id"] for landmark in landmarks]
        if len(landmark_ids) != len(set(landmark_ids)):
            errors.append("Landmark IDs must be unique.")
        for landmark in landmarks:
            if landmark["region_id"] not in set(region_ids):
                errors.append(
                    f"Landmark {landmark['id']} references unknown region "
                    f"{landmark['region_id']!r}."
                )

        if len(camera_path) < 2:
            errors.append("Camera path requires at least two time keys.")
        else:
            if abs(camera_path[0]["time"]) > 1e-6:
                errors.append("First camera key must start at time 0.")
            if abs(camera_path[-1]["time"] - duration) > 1e-3:
                errors.append(
                    f"Last camera key must end at duration {duration:g} seconds."
                )
            times = [key["time"] for key in camera_path]
            if any(right <= left for left, right in zip(times, times[1:])):
                errors.append("Camera key times must be strictly increasing.")

        size = spec["world"]["size"]
        half = size / 2.0
        for landmark in landmarks:
            x, _, z = landmark["position"]
            if abs(x) > half or abs(z) > half:
                warnings.append(f"Landmark {landmark['id']} is outside world bounds.")

        coverage: dict[str, int] = {region_id: 0 for region_id in region_ids}
        if regions:
            for iz in range(15):
                for ix in range(15):
                    x = (ix / 14.0) * 2.0 - 1.0
                    z = (iz / 14.0) * 2.0 - 1.0
                    weights = cls._region_weights(spec, x, z)
                    winner = max(range(len(weights)), key=weights.__getitem__)
                    coverage[regions[winner]["id"]] += 1
            for region_id, samples in coverage.items():
                if samples == 0:
                    warnings.append(
                        f"Region {region_id} never dominates the sampled semantic layout."
                    )

        min_clearance: float | None = None
        if len(camera_path) >= 2 and regions:
            for sample_index in range(121):
                sample_time = duration * sample_index / 120.0
                position = cls._interpolate_camera(camera_path, sample_time)
                terrain_y = cls._height_at(spec, position[0], position[2])
                clearance = position[1] - terrain_y
                min_clearance = clearance if min_clearance is None else min(min_clearance, clearance)
            if min_clearance is not None and min_clearance < 2.0:
                warnings.append(
                    f"Camera path minimum terrain clearance is {min_clearance:.2f}; "
                    "review for clipping."
                )

        resolution = spec["world"]["resolution"]
        instance_count = sum(sum(region["scatter"].values()) for region in regions)
        return {
            "valid": not errors,
            "errors": errors,
            "warnings": warnings,
            "stats": {
                "region_count": len(regions),
                "landmark_count": len(landmarks),
                "camera_key_count": len(camera_path),
                "terrain_triangles": resolution * resolution * 2,
                "environment_instances": instance_count,
                "semantic_coverage_samples": coverage,
                "minimum_camera_clearance": (
                    round(min_clearance, 3) if min_clearance is not None else None
                ),
            },
            "review_views": ["global", "regional", "walk", "semantic", "wireframe"],
            "diagnostic_passes": {
                "cinematic": "lit beauty render for final review",
                "semantic": "stable region-color pass for layout review",
                "wireframe": "explicit terrain and asset geometry pass",
            },
        }

    @classmethod
    def _region_weights(cls, spec: dict[str, Any], nx: float, nz: float) -> list[float]:
        raw: list[float] = []
        for region in spec["regions"]:
            dx = nx - region["center"][0]
            dz = nz - region["center"][1]
            radius = max(0.05, region["radius"])
            distance = math.sqrt(dx * dx + dz * dz) / radius
            softness = max(0.02, region["blend_width"])
            value = math.exp(-max(0.0, distance - 0.05) ** 2 / (softness * 2.8))
            raw.append(max(1e-5, value))
        total = sum(raw) or 1.0
        return [value / total for value in raw]

    @classmethod
    def _height_at(cls, spec: dict[str, Any], x: float, z: float) -> float:
        size = spec["world"]["size"]
        nx = x / (size / 2.0)
        nz = z / (size / 2.0)
        weights = cls._region_weights(spec, nx, nz)
        seed = spec["seed"] * 0.01337
        elevation = 0.0
        for index, (region, weight) in enumerate(zip(spec["regions"], weights)):
            frequency = region["frequency"]
            noise = (
                math.sin((nx * 3.1 + seed + index) * frequency * math.pi)
                + math.cos((nz * 2.7 - seed * 0.7 + index) * frequency * math.pi)
                + 0.5
                * math.sin((nx + nz) * frequency * 7.3 + seed * 3.0 + index)
            ) / 2.5
            dx = nx - region["center"][0]
            dz = nz - region["center"][1]
            distance = math.sqrt(dx * dx + dz * dz) / max(0.05, region["radius"])
            landform = cls._landform(region["landform"], dx, dz, distance)
            elevation += weight * (
                region["base_elevation"]
                + region["amplitude"] * (noise * 0.48 + landform * 0.8)
            )
        return elevation * spec["world"]["elevation_scale"]

    @staticmethod
    def _landform(kind: str, dx: float, dz: float, distance: float) -> float:
        if kind == "peak":
            return max(0.0, 1.0 - distance) ** 2.2
        if kind == "ridge":
            return max(0.0, 1.0 - abs(dx * 1.8 + math.sin(dz * 5.0) * 0.16))
        if kind == "dune":
            return (math.sin((dx + dz * 0.25) * 18.0) + 1.0) * 0.24
        if kind == "terrace":
            return math.floor(max(0.0, 1.0 - distance) * 5.0) / 5.0
        if kind == "basin":
            return -max(0.0, 1.0 - distance) ** 1.7
        if kind == "canyon":
            return -max(0.0, 1.0 - abs(dx + math.sin(dz * 7.0) * 0.1)) ** 2.0
        return 0.0

    @staticmethod
    def _interpolate_camera(camera_path: list[dict[str, Any]], time_value: float) -> list[float]:
        if time_value <= camera_path[0]["time"]:
            return list(camera_path[0]["position"])
        if time_value >= camera_path[-1]["time"]:
            return list(camera_path[-1]["position"])
        for left, right in zip(camera_path, camera_path[1:]):
            if left["time"] <= time_value <= right["time"]:
                span = max(1e-6, right["time"] - left["time"])
                t = _clamp((time_value - left["time"]) / span, 0.0, 1.0)
                smooth = t * t * (3.0 - 2.0 * t)
                return [
                    left["position"][axis]
                    + (right["position"][axis] - left["position"][axis]) * smooth
                    for axis in range(3)
                ]
        return list(camera_path[-1]["position"])

    @staticmethod
    def _write_workspace(
        *,
        workspace: Path,
        spec: dict[str, Any],
        report: dict[str, Any],
        duration: float,
        width: int,
        height: int,
        render_mode: str,
        quality_tier: str,
        catalog_paths: list[Path],
    ) -> list[str]:
        template_dir = Path(__file__).resolve().parent / "templates" / "threejs_world"
        required = ["index.html", "world.css", "world-runtime.js"]
        missing = [name for name in required if not (template_dir / name).is_file()]
        if missing:
            raise FileNotFoundError(f"Missing Three.js world templates: {', '.join(missing)}")

        workspace.mkdir(parents=True, exist_ok=True)
        (workspace / "assets").mkdir(exist_ok=True)
        (workspace / "renders").mkdir(exist_ok=True)

        catalog_index: dict[str, Any] = {"version": "1.0", "catalogs": []}
        model_root = workspace / "assets" / "models"
        model_root.mkdir(parents=True, exist_ok=True)
        for catalog_path in catalog_paths:
            manifest_path = catalog_path / "catalog-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            catalog_id = str(manifest["catalog_id"])
            target = model_root / catalog_id
            source = catalog_path / "source"
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(source, target)
            copied = copy.deepcopy(manifest)
            for model in copied.get("models", []):
                original = Path(model["path"])
                relative_inside_source = Path(*original.parts[1:]) if original.parts and original.parts[0] == "source" else original
                model["runtime_path"] = (Path("assets") / "models" / catalog_id / relative_inside_source).as_posix()
            copied.pop("download_url", None)
            catalog_index["catalogs"].append(copied)

        index_template = (template_dir / "index.html").read_text(encoding="utf-8")
        index_html = (
            index_template.replace("__TITLE__", html.escape(spec["title"], quote=True))
            .replace("__DURATION__", f"{duration:g}")
            .replace("__WIDTH__", str(width))
            .replace("__HEIGHT__", str(height))
            .replace("__RENDER_MODE__", render_mode)
            .replace("__QUALITY_TIER__", quality_tier)
        )

        index_path = workspace / "index.html"
        css_path = workspace / "world.css"
        runtime_path = workspace / "world-runtime.js"
        world_json_path = workspace / "world.json"
        world_js_path = workspace / "world-spec.js"
        report_path = workspace / "world-report.json"
        catalog_index_path = workspace / "asset-catalog-index.json"
        catalog_js_path = workspace / "asset-catalog.js"
        config_path = workspace / "hyperframes.json"

        index_path.write_text(index_html, encoding="utf-8")
        shutil.copyfile(template_dir / "world.css", css_path)
        shutil.copyfile(template_dir / "world-runtime.js", runtime_path)
        world_json_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
        world_js_path.write_text(
            "export const WORLD_SPEC = " + json.dumps(spec, indent=2) + ";\n",
            encoding="utf-8",
        )
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        catalog_index_path.write_text(json.dumps(catalog_index, indent=2), encoding="utf-8")
        catalog_js_path.write_text(
            "export const ASSET_CATALOG = " + json.dumps(catalog_index, indent=2) + ";\n",
            encoding="utf-8",
        )
        config_path.write_text(
            json.dumps(
                {
                    "registry": (
                        "https://raw.githubusercontent.com/heygen-com/hyperframes/main/registry"
                    ),
                    "paths": {
                        "blocks": "compositions",
                        "components": "compositions/components",
                        "assets": "assets",
                    },
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        return [
            str(index_path),
            str(css_path),
            str(runtime_path),
            str(world_json_path),
            str(world_js_path),
            str(report_path),
            str(catalog_index_path),
            str(catalog_js_path),
            str(config_path),
        ]

    def _execute_export_harness(self, inputs: dict[str, Any], *, started: float) -> ToolResult:
        output_raw = inputs.get("output_path") or inputs.get("output_dir")
        if not output_raw:
            return ToolResult(success=False, error="output_path or output_dir is required for operation='export_harness'")

        raw_spec = inputs.get("world_spec") if isinstance(inputs.get("world_spec"), dict) else {}
        preset = str(inputs.get("preset") or inputs.get("theme") or raw_spec.get("preset") or "paper_diorama").lower()
        if preset not in _HARNESS_PRESETS:
            return ToolResult(
                success=False,
                error=f"Unknown preset {preset!r}; choose one of {sorted(_HARNESS_PRESETS)}",
            )

        duration = _clamp(_number(inputs.get("duration_seconds"), 6.0), 1.0, 600.0)
        fps = int(_clamp(_integer(inputs.get("fps"), 30), 1, 120))
        width = int(_clamp(_integer(inputs.get("width"), 1920), 320, 7680))
        height = int(_clamp(_integer(inputs.get("height"), 1080), 240, 4320))
        seed = _integer(inputs.get("seed", raw_spec.get("seed")), 1337)
        title = str(inputs.get("title") or raw_spec.get("title") or f"Monebod Three.js {preset.replace('_', ' ').title()}")
        interactive = bool(inputs.get("interactive", True))
        prefer_webgpu = bool(inputs.get("prefer_webgpu", True))
        alpha = bool(inputs.get("alpha", False))
        workspace = Path(str(output_raw)).expanduser().resolve()

        try:
            artifacts, manifest = self._write_export_harness(
                workspace=workspace,
                preset=preset,
                title=title,
                seed=seed,
                duration=duration,
                fps=fps,
                width=width,
                height=height,
                interactive=interactive,
                prefer_webgpu=prefer_webgpu,
                alpha=alpha,
                raw_spec=raw_spec,
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"Three.js export_harness failed: {exc}")

        return ToolResult(
            success=True,
            data={
                "workspace": str(workspace),
                "entry": str(workspace / "index.html"),
                "entry_js": str(workspace / "src" / "main.ts"),
                "manifest": manifest,
                "preset": preset,
                "duration_seconds": duration,
                "fps": fps,
                "width": width,
                "height": height,
                "interactive": interactive,
                "prefer_webgpu": prefer_webgpu,
                "alpha": alpha,
            },
            artifacts=artifacts,
            duration_seconds=round(time.time() - started, 2),
            seed=seed,
            model=f"threejs-harness-{preset}-v1",
        )

    @classmethod
    def _write_export_harness(
        cls,
        *,
        workspace: Path,
        preset: str,
        title: str,
        seed: int,
        duration: float,
        fps: int,
        width: int,
        height: int,
        interactive: bool,
        prefer_webgpu: bool,
        alpha: bool,
        raw_spec: dict[str, Any],
    ) -> tuple[list[str], dict[str, Any]]:
        workspace.mkdir(parents=True, exist_ok=True)
        (workspace / "src").mkdir(exist_ok=True)
        (workspace / "scripts").mkdir(exist_ok=True)
        (workspace / "out").mkdir(exist_ok=True)

        pkg_name = _slug(title, "threejs-diorama-pipeline")
        total_frames = max(1, int(round(duration * fps)))
        config_payload = {
            "preset": preset,
            "title": title,
            "seed": seed,
            "durationSeconds": duration,
            "fps": fps,
            "totalFrames": total_frames,
            "width": width,
            "height": height,
            "interactive": interactive,
            "preferWebGPU": prefer_webgpu,
            "alpha": alpha,
            "atmosphere": raw_spec.get("atmosphere") if isinstance(raw_spec.get("atmosphere"), dict) else {},
        }

        package_json = {
            "name": pkg_name,
            "version": "0.1.0",
            "private": True,
            "type": "module",
            "scripts": {
                "dev": "vite --port 5173",
                "build": "vite build",
                "render": "tsx scripts/render-mp4.ts",
            },
            "dependencies": {
                "three": "^0.175.0",
            },
            "devDependencies": {
                "@types/three": "^0.175.0",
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
                "isolatedModules": True,
                "noEmit": True,
                "lib": ["ES2022", "DOM", "DOM.Iterable"],
            },
            "include": ["src", "scripts"],
        }
        vite_config_ts = (
            "import { defineConfig } from 'vite';\n"
            "export default defineConfig({\n"
            "  server: { host: '127.0.0.1', port: 5173, strictPort: true },\n"
            "  build: { target: 'esnext' },\n"
            "  optimizeDeps: { esbuildOptions: { target: 'esnext' } },\n"
            "});\n"
        )
        claude_md = (
            "# Three.js Coding Constraints\n"
            "- Installed Three.js package lives in `node_modules/three`. Always inspect `node_modules/three/package.json` `exports` before writing imports.\n"
            "- Use `three/addons/...` (never `three/examples/jsm/...`).\n"
            "- Use `renderer.outputColorSpace = THREE.SRGBColorSpace` (never `outputEncoding` or `sRGBEncoding`).\n"
            "- Use `THREE.ACESFilmicToneMapping` and `PMREMGenerator` with `RoomEnvironment` for studio PBR lighting.\n"
            "- Never use `requestAnimationFrame` for headless video export; expose `window.__renderFrame(frameIndex: number, fps: number)` and `window.__ready = true` for deterministic stepping.\n"
        )
        escaped_title = html.escape(title, quote=True)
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
        background: #0f2b24;
        font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      }}
      #stage {{
        display: block;
        width: 100vw;
        height: 100vh;
        object-fit: contain;
      }}
      #hud-badge {{
        position: fixed;
        left: 16px;
        bottom: 16px;
        padding: 6px 12px;
        border-radius: 999px;
        background: rgba(15, 43, 36, 0.78);
        color: #e2e8f0;
        font-size: 12px;
        letter-spacing: 0.04em;
        pointer-events: none;
        border: 1px solid rgba(255, 255, 255, 0.16);
      }}
    </style>
  </head>
  <body>
    <canvas id="stage" width="{width}" height="{height}"></canvas>
    <div id="hud-badge">{escaped_title} · {preset}</div>
    <script type="module" src="/src/main.ts"></script>
  </body>
</html>
"""

        tsl_paper_ts = """import * as THREE from 'three';
import * as THREE_WEBGPU from 'three/webgpu';
import {
  add,
  clamp,
  color,
  dot,
  float,
  mix,
  mul,
  normalLocal,
  positionLocal,
  sin,
  uv,
  vec3,
} from 'three/tsl';

export type RendererBackend = 'webgpu' | 'webgl2';

export interface AdaptiveRendererHandle {
  backend: RendererBackend;
  isWebGPU: boolean;
  renderer: THREE.WebGLRenderer | THREE_WEBGPU.WebGPURenderer;
  render: (scene: THREE.Scene, camera: THREE.Camera) => void;
  dispose: () => void;
}

export function createPaperCraftNodeMaterial(
  baseHex: string,
  stripeHex: string,
  ridgeFrequency = 48.0
): THREE_WEBGPU.MeshStandardNodeMaterial {
  const mat = new THREE_WEBGPU.MeshStandardNodeMaterial({
    roughness: 0.86,
    metalness: 0.04,
  });

  const coord = uv();
  const diag = add(mul(coord.x, float(ridgeFrequency)), mul(coord.y, float(ridgeFrequency)));
  const wave = add(mul(sin(diag), float(0.5)), float(0.5));

  const baseCol = color(baseHex);
  const ridgeCol = color(stripeHex);
  const blended = mix(baseCol, ridgeCol, mul(wave, float(0.32)));

  const upDot = clamp(dot(normalLocal, vec3(0.0, 1.0, 0.0)), float(0.0), float(1.0));
  mat.colorNode = mix(mul(blended, float(0.88)), blended, upDot);
  mat.positionNode = add(positionLocal, mul(normalLocal, mul(wave, float(0.004))));
  return mat;
}

export function attachContextLossWatchdog(canvas: HTMLCanvasElement): void {
  canvas.addEventListener(
    'webglcontextlost',
    (event) => {
      event.preventDefault();
      console.error('FATAL: WebGL context lost; aborting deterministic render.');
      (window as unknown as { __contextLost?: boolean }).__contextLost = true;
    },
    false
  );
  canvas.addEventListener('webglcontextrestored', () => {
    console.warn('WebGL context restored; re-initializing scene resources.');
    (window as unknown as { __contextLost?: boolean }).__contextLost = false;
  });
}

export async function initAdaptiveRenderer(
  canvas: HTMLCanvasElement,
  width: number,
  height: number,
  options: { preferWebGPU?: boolean; alpha?: boolean } = {}
): Promise<AdaptiveRendererHandle> {
  const { preferWebGPU = true, alpha = false } = options;
  attachContextLossWatchdog(canvas);

  const hasWebGPU = preferWebGPU && typeof navigator !== 'undefined' && 'gpu' in navigator;
  if (hasWebGPU) {
    try {
      const gpuRenderer = new THREE_WEBGPU.WebGPURenderer({
        canvas,
        antialias: true,
        alpha,
        powerPreference: 'high-performance',
      });
      gpuRenderer.setPixelRatio(1);
      gpuRenderer.setSize(width, height, false);
      gpuRenderer.toneMapping = THREE.ACESFilmicToneMapping;
      gpuRenderer.toneMappingExposure = 1.08;
      gpuRenderer.shadowMap.enabled = true;
      gpuRenderer.shadowMap.type = THREE.PCFSoftShadowMap;
      await gpuRenderer.init();
      return {
        backend: 'webgpu',
        isWebGPU: true,
        renderer: gpuRenderer,
        render: (scene, camera) => {
          gpuRenderer.render(scene, camera);
        },
        dispose: () => {
          gpuRenderer.dispose();
        },
      };
    } catch (err) {
      console.warn('WebGPURenderer initialization failed; falling back to WebGL2 WebGLRenderer.', err);
    }
  }

  const glRenderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha,
    preserveDrawingBuffer: true,
    powerPreference: 'high-performance',
  });
  glRenderer.setPixelRatio(1);
  glRenderer.setSize(width, height, false);
  glRenderer.outputColorSpace = THREE.SRGBColorSpace;
  glRenderer.toneMapping = THREE.ACESFilmicToneMapping;
  glRenderer.toneMappingExposure = 1.08;
  glRenderer.shadowMap.enabled = true;
  glRenderer.shadowMap.type = THREE.PCFSoftShadowMap;

  return {
    backend: 'webgl2',
    isWebGPU: false,
    renderer: glRenderer,
    render: (scene, camera) => {
      glRenderer.render(scene, camera);
    },
    dispose: () => {
      glRenderer.dispose();
    },
  };
}
"""

        diorama_scene_ts = """import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import {
  createPaperCraftNodeMaterial,
  initAdaptiveRenderer,
  type RendererBackend,
} from './tslPaperMaterial';

export interface HarnessConfig {
  preset: 'paper_diorama' | 'r3f_cubes';
  title: string;
  seed: number;
  durationSeconds: number;
  fps: number;
  totalFrames: number;
  width: number;
  height: number;
  interactive: boolean;
  preferWebGPU: boolean;
  alpha: boolean;
}

export interface DioramaController {
  backend: RendererBackend;
  controls: OrbitControls;
  renderFrame: (frameIndex: number, fps: number) => void;
  setInteractive: (enabled: boolean) => void;
  dispose: () => void;
}

function mulberry32(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state += 0x6d2b79f5;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function createGridMatTexture(): THREE.CanvasTexture {
  const size = 1024;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d')!;

  ctx.fillStyle = '#1b4d3e';
  ctx.fillRect(0, 0, size, size);

  const drawGrid = (divs: number, stroke: string, lw: number) => {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = lw;
    for (let i = 0; i <= divs; i++) {
      const p = i * (size / divs);
      ctx.beginPath();
      ctx.moveTo(p, 0);
      ctx.lineTo(p, size);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(0, p);
      ctx.lineTo(size, p);
      ctx.stroke();
    }
  };
  drawGrid(32, 'rgba(180, 230, 200, 0.14)', 1);
  drawGrid(8, 'rgba(210, 245, 225, 0.30)', 2);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(3, 3);
  tex.anisotropy = 8;
  return tex;
}

function createStripedPaperTexture(c1: string, c2: string): THREE.CanvasTexture {
  const canvas = Object.assign(document.createElement('canvas'), { width: 512, height: 512 });
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = c1;
  ctx.fillRect(0, 0, 512, 512);
  ctx.fillStyle = c2;
  for (let y = 0; y < 512; y += 16) {
    ctx.fillRect(0, y, 512, 7);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(2, 2);
  return tex;
}

function createMountainCard(w: number, peakX: number, peakY: number, colorHex: number): THREE.Group {
  const g = new THREE.Group();
  const tri = (
    x0: number,
    y0: number,
    x1: number,
    y1: number,
    x2: number,
    y2: number,
    depth: number,
    col: number
  ) => {
    const s = new THREE.Shape();
    s.moveTo(x0, y0);
    s.lineTo(x1, y1);
    s.lineTo(x2, y2);
    s.closePath();
    const m = new THREE.Mesh(
      new THREE.ExtrudeGeometry(s, { depth, bevelEnabled: false }),
      new THREE.MeshStandardMaterial({ color: col, roughness: 0.9 })
    );
    m.castShadow = m.receiveShadow = true;
    return m;
  };
  g.add(tri(-w / 2, 0, peakX, peakY, w / 2, 0, 0.06, colorHex));
  const cap = tri(
    peakX - w * 0.17,
    peakY * 0.66,
    peakX,
    peakY + 0.005,
    peakX + w * 0.17,
    peakY * 0.66,
    0.075,
    0xf1f5f9
  );
  cap.position.z = -0.005;
  g.add(cap);
  return g;
}

export async function mountDiorama(
  canvas: HTMLCanvasElement,
  config: HarnessConfig
): Promise<DioramaController> {
  const { width, height, durationSeconds, fps, preset, seed, preferWebGPU, alpha } = config;
  const rng = mulberry32(seed);
  const handle = await initAdaptiveRenderer(canvas, width, height, { preferWebGPU, alpha });

  const scene = new THREE.Scene();
  if (!alpha) {
    scene.background = new THREE.Color(0x0f2b24);
    scene.fog = new THREE.Fog(0x0f2b24, 10, 26);
  } else {
    scene.background = null;
  }

  let pmrem: THREE.PMREMGenerator | null = null;
  let envTex: THREE.Texture | null = null;
  if (!handle.isWebGPU && handle.renderer instanceof THREE.WebGLRenderer) {
    pmrem = new THREE.PMREMGenerator(handle.renderer);
    envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environment = envTex;
    scene.environmentIntensity = 0.55;
  } else {
    scene.add(new THREE.HemisphereLight(0xdbeafe, 0x0f2b24, 0.75));
  }

  const camera = new THREE.PerspectiveCamera(34, width / height, 0.1, 100);
  camera.position.set(0.35, 3.15, 7.8);
  camera.lookAt(0, 1.55, 0);

  const controls = new OrbitControls(camera, canvas);
  controls.target.set(0, 1.65, 0);
  controls.enableDamping = true;
  controls.dampingFactor = 0.06;
  controls.minDistance = 3.5;
  controls.maxDistance = 16.0;
  controls.maxPolarAngle = Math.PI * 0.49;
  controls.update();

  const keyLight = new THREE.DirectionalLight(0xfff4e0, 2.6);
  keyLight.position.set(4.5, 8.5, 5.2);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(2048, 2048);
  Object.assign(keyLight.shadow.camera, { near: 1, far: 22, left: -5, right: 5, top: 6, bottom: -4 });
  keyLight.shadow.bias = -0.0004;
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight(0x6da8ff, 0.9);
  rimLight.position.set(-5.0, 4.0, -4.5);
  scene.add(rimLight);

  const matFloor = new THREE.Mesh(
    new THREE.PlaneGeometry(24, 24),
    new THREE.MeshStandardMaterial({
      map: createGridMatTexture(),
      roughness: 0.92,
      metalness: 0.02,
    })
  );
  matFloor.rotation.x = -Math.PI / 2;
  matFloor.receiveShadow = true;
  scene.add(matFloor);

  const basePlate = new THREE.Mesh(
    new THREE.BoxGeometry(4.4, 0.08, 3.2),
    new THREE.MeshStandardMaterial({ color: 0x5c8fd6, roughness: 0.88 })
  );
  basePlate.position.set(0, 0.04, 0);
  basePlate.receiveShadow = true;
  basePlate.castShadow = true;
  scene.add(basePlate);

  const frameGroup = new THREE.Group();
  const frameMat = handle.isWebGPU
    ? (createPaperCraftNodeMaterial('#225bb5', '#17386b', 36.0) as unknown as THREE.Material)
    : new THREE.MeshStandardMaterial({ color: 0x225bb5, roughness: 0.82 });
  const barThick = 0.22;
  const barDepth = 0.14;
  const frameW = 2.8;
  const frameH = 2.6;
  const bars: [number, number, number, number][] = [
    [frameW, barThick, 0, frameH],
    [frameW, barThick, 0, barThick / 2],
    [barThick, frameH, -frameW / 2 + barThick / 2, frameH / 2],
    [barThick, frameH, frameW / 2 - barThick / 2, frameH / 2],
  ];
  bars.forEach(([w, h, x, y]) => {
    const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, barDepth), frameMat);
    b.position.set(x, y, 0.35);
    b.castShadow = b.receiveShadow = true;
    frameGroup.add(b);
  });
  frameGroup.position.y = 0.08;
  scene.add(frameGroup);

  const backdropColor = preset === 'r3f_cubes' ? 0xe8edf2 : 0x102447;
  const backdrop = new THREE.Mesh(
    new THREE.BoxGeometry(2.35, 2.2, 0.08),
    new THREE.MeshStandardMaterial({ color: backdropColor, roughness: 0.94 })
  );
  backdrop.position.set(0, 1.38, -0.25);
  backdrop.receiveShadow = true;
  backdrop.castShadow = true;
  scene.add(backdrop);

  const heroGroup = new THREE.Group();
  heroGroup.position.set(0.05, 2.95, 0.2);
  scene.add(heroGroup);

  const animatedMeshes: Array<{
    mesh: THREE.Object3D;
    basePos: THREE.Vector3;
    baseRot: THREE.Euler;
    phase: number;
    kind: 'diamond' | 'cube' | 'shard';
  }> = [];

  let moonPivot: THREE.Group | null = null;

  if (preset === 'r3f_cubes') {
    const miniDefs: Array<{ x: number; y: number; col: number }> = [
      { x: -0.58, y: 1.23, col: 0x2d6bc4 },
      { x: 0.0, y: 1.4, col: 0xe05a3a },
      { x: 0.58, y: 1.26, col: 0xe8a825 },
    ];
    miniDefs.forEach((m) => {
      const mini = new THREE.Mesh(
        new THREE.BoxGeometry(0.28, 0.28, 0.28),
        new THREE.MeshStandardMaterial({ color: m.col, roughness: 0.78 })
      );
      mini.position.set(m.x, m.y, -0.02);
      mini.rotation.set(Math.atan(1 / Math.SQRT2), Math.PI / 4, 0);
      mini.castShadow = mini.receiveShadow = true;
      scene.add(mini);
    });

    const heroDefs: Array<{ pos: [number, number, number]; rot: [number, number, number]; hex: string; phase: number; striped?: boolean }> = [
      { pos: [-0.97, 2.75, 0.25], rot: [0.35, 0.55, 0.2], hex: '#3b73c4', phase: 0.0, striped: true },
      { pos: [-0.05, 3.25, -0.05], rot: [0.22, -0.45, 0.12], hex: '#e67e66', phase: 2.1 },
      { pos: [0.92, 2.78, 0.2], rot: [-0.28, 0.62, -0.22], hex: '#e6a82e', phase: 4.2 },
    ];
    heroDefs.forEach((c) => {
      const mat =
        handle.isWebGPU && c.striped
          ? (createPaperCraftNodeMaterial(c.hex, '#17386b', 48.0) as unknown as THREE.Material)
          : new THREE.MeshStandardMaterial({
              color: c.hex,
              map: c.striped ? createStripedPaperTexture(c.hex, '#17386b') : null,
              roughness: 0.82,
              metalness: 0.04,
            });
      const cube = new THREE.Mesh(new THREE.BoxGeometry(0.82, 0.82, 0.82), mat);
      cube.position.set(...c.pos);
      cube.rotation.set(...c.rot);
      cube.castShadow = cube.receiveShadow = true;
      scene.add(cube);
      animatedMeshes.push({
        mesh: cube,
        basePos: cube.position.clone(),
        baseRot: cube.rotation.clone(),
        phase: c.phase,
        kind: 'cube',
      });
    });
  } else {
    const leftMtn = createMountainCard(1.15, 0.0, 0.72, 0x1b3a6b);
    leftMtn.position.set(-0.55, 0.32, -0.14);
    scene.add(leftMtn);

    const rightMtn = createMountainCard(1.3, 0.05, 0.95, 0x152f59);
    rightMtn.position.set(0.42, 0.32, -0.1);
    scene.add(rightMtn);

    const starGeo = new THREE.OctahedronGeometry(0.032, 0);
    const starMat = new THREE.MeshStandardMaterial({
      color: 0xfff3b0,
      emissive: 0xffe066,
      emissiveIntensity: 0.75,
      roughness: 0.4,
    });
    const starCoords: [number, number][] = [
      [-0.85, 2.1],
      [-0.4, 2.25],
      [0.75, 2.05],
      [-0.72, 1.55],
      [0.85, 1.48],
      [0.15, 2.3],
    ];
    starCoords.forEach(([sx, sy]) => {
      const s = new THREE.Mesh(starGeo, starMat);
      s.position.set(sx, sy, -0.18);
      scene.add(s);
    });

    const diamondMat = handle.isWebGPU
      ? (createPaperCraftNodeMaterial('#5c90d2', '#17386b', 48.0) as unknown as THREE.Material)
      : new THREE.MeshStandardMaterial({
          map: createStripedPaperTexture('#5c90d2', '#17386b'),
          roughness: 0.78,
          metalness: 0.08,
          flatShading: true,
        });
    const diamond = new THREE.Mesh(new THREE.OctahedronGeometry(0.72, 0), diamondMat);
    diamond.scale.set(1.0, 1.25, 1.0);
    diamond.castShadow = diamond.receiveShadow = true;
    heroGroup.add(diamond);
    animatedMeshes.push({
      mesh: diamond,
      basePos: diamond.position.clone(),
      baseRot: diamond.rotation.clone(),
      phase: 0,
      kind: 'diamond',
    });

    const planetRing = new THREE.Mesh(
      new THREE.RingGeometry(0.95, 1.22, 64),
      new THREE.MeshStandardMaterial({
        color: 0x8ea9c4,
        roughness: 0.72,
        metalness: 0.12,
        side: THREE.DoubleSide,
      })
    );
    planetRing.rotation.set(Math.PI * 0.42, 0.35, -0.45);
    planetRing.castShadow = true;
    heroGroup.add(planetRing);

    moonPivot = new THREE.Group();
    moonPivot.rotation.copy(planetRing.rotation);
    const moon = new THREE.Mesh(
      new THREE.IcosahedronGeometry(0.14, 0),
      new THREE.MeshStandardMaterial({
        color: 0xe8b948,
        roughness: 0.45,
        metalness: 0.35,
        flatShading: true,
      })
    );
    moon.position.set(1.08, 0, 0.04);
    moon.castShadow = true;
    moonPivot.add(moon);
    heroGroup.add(moonPivot);

    const shardGeo = new THREE.ConeGeometry(0.08, 0.16, 3);
    const shardColors = [0xf4a261, 0xe9c46a, 0x5c90d2, 0xe76f51];
    const shardPositions: [number, number, number][] = [
      [-1.15, 2.75, 0.35],
      [-0.95, 3.35, 0.15],
      [-1.25, 3.05, -0.05],
      [1.05, 3.25, 0.25],
      [1.18, 2.65, 0.4],
    ];
    shardPositions.forEach((pos, idx) => {
      const jitter = (rng() - 0.5) * 0.04;
      const mesh = new THREE.Mesh(
        shardGeo,
        new THREE.MeshStandardMaterial({
          color: shardColors[idx % shardColors.length],
          roughness: 0.8,
          flatShading: true,
        })
      );
      mesh.position.set(pos[0] + jitter, pos[1], pos[2]);
      mesh.castShadow = true;
      scene.add(mesh);
      animatedMeshes.push({
        mesh,
        basePos: mesh.position.clone(),
        baseRot: mesh.rotation.clone(),
        phase: idx * 1.3,
        kind: 'shard',
      });
    });
  }

  let interactiveActive = config.interactive;
  let rafId: number | null = null;
  let interactiveStart = performance.now();

  const applyTime = (t: number, updateCamera: boolean): void => {
    const cycle = (t / Math.max(0.5, durationSeconds)) * Math.PI * 2;
    heroGroup.position.y = 2.95 + Math.sin(cycle) * 0.14;
    if (moonPivot) {
      moonPivot.rotation.z = -0.45 + cycle;
    }
    animatedMeshes.forEach((entry) => {
      if (entry.kind === 'diamond') {
        entry.mesh.rotation.y = cycle * 0.5;
        entry.mesh.rotation.z = Math.sin(cycle) * 0.12;
      } else if (entry.kind === 'cube') {
        entry.mesh.position.y = entry.basePos.y + Math.sin(t * 1.4 + entry.phase) * 0.18;
        entry.mesh.rotation.set(
          entry.baseRot.x + Math.sin(t * 0.9 + entry.phase) * 0.14,
          entry.baseRot.y + t * 0.35,
          entry.baseRot.z + Math.cos(t * 0.8 + entry.phase) * 0.1
        );
      } else {
        entry.mesh.position.y = entry.basePos.y + Math.sin(cycle * 2 + entry.phase) * 0.08;
        entry.mesh.rotation.x = cycle + entry.phase;
        entry.mesh.rotation.y = cycle * 1.5 + entry.phase;
      }
    });

    if (updateCamera) {
      camera.position.x = 0.35 + Math.sin(cycle * 0.5) * 0.45;
      camera.position.y = 3.15 + Math.cos(cycle * 0.5) * 0.12;
      camera.lookAt(0, 1.65, 0);
    }
  };

  const stopInteractiveLoop = (): void => {
    if (rafId !== null) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
  };

  const startInteractiveLoop = (): void => {
    stopInteractiveLoop();
    interactiveStart = performance.now();
    const tick = (now: number) => {
      if (!interactiveActive) return;
      const elapsed = (now - interactiveStart) / 1000;
      applyTime(elapsed, false);
      controls.update();
      handle.render(scene, camera);
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
  };

  const setInteractive = (enabled: boolean): void => {
    interactiveActive = enabled;
    controls.enabled = enabled;
    if (enabled) {
      startInteractiveLoop();
    } else {
      stopInteractiveLoop();
    }
  };

  const renderFrame = (frameIndex: number, frameFps: number): void => {
    if (interactiveActive) {
      setInteractive(false);
    }
    const effectiveFps = frameFps > 0 ? frameFps : fps;
    applyTime(frameIndex / effectiveFps, true);
    handle.render(scene, camera);
  };

  applyTime(0, true);
  handle.render(scene, camera);
  if (interactiveActive) {
    startInteractiveLoop();
  } else {
    controls.enabled = false;
  }

  return {
    backend: handle.backend,
    controls,
    renderFrame,
    setInteractive,
    dispose: () => {
      stopInteractiveLoop();
      controls.dispose();
      pmrem?.dispose();
      envTex?.dispose();
      handle.dispose();
    },
  };
}
"""

        main_ts = """import { mountDiorama, type HarnessConfig } from './dioramaScene';
import { HARNESS_CONFIG } from './harnessConfig';

declare global {
  interface Window {
    __renderFrame: (frameIndex: number, fps: number) => void;
    __setInteractive: (enabled: boolean) => void;
    __ready: boolean;
    __backend: string;
    __contextLost?: boolean;
  }
}

async function boot(): Promise<void> {
  const canvas = document.querySelector<HTMLCanvasElement>('#stage');
  if (!canvas) {
    throw new Error('Missing #stage canvas element');
  }
  const params = new URLSearchParams(window.location.search);
  const config: HarnessConfig = {
    ...HARNESS_CONFIG,
    interactive:
      params.has('headless')
        ? false
        : params.has('interactive')
          ? params.get('interactive') !== '0'
          : HARNESS_CONFIG.interactive,
  };

  const controller = await mountDiorama(canvas, config);
  window.__renderFrame = (frameIndex: number, fps: number) => {
    controller.renderFrame(frameIndex, fps);
  };
  window.__setInteractive = (enabled: boolean) => {
    controller.setInteractive(enabled);
  };
  window.__backend = controller.backend;
  window.__ready = true;
}

boot().catch((err) => {
  window.__ready = false;
  console.error('Three.js harness boot failed:', err);
});
"""

        render_mp4_ts = f"""import {{ chromium }} from 'playwright';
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
  await page.goto('http://127.0.0.1:5173/?headless=1', {{ waitUntil: 'networkidle' }});
  await page.waitForFunction(() => Boolean((window as unknown as {{ __ready?: boolean }}).__ready));

  const ffmpeg = spawn(
    'ffmpeg',
    [
      '-y', '-f', 'image2pipe', '-vcodec', 'png', '-r', String(FPS), '-i', '-',
      '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '16', '-preset', 'slow', '-movflags', '+faststart', OUT_FILE,
    ],
    {{ stdio: ['pipe', 'inherit', 'inherit'] }}
  );

  const canvasLocator = page.locator('#stage');

  for (let frame = 0; frame < TOTAL_FRAMES; frame++) {{
    const lost = await page.evaluate(() => Boolean((window as unknown as {{ __contextLost?: boolean }}).__contextLost));
    if (lost) {{
      throw new Error(`WebGL context lost before frame ${{frame}}`);
    }}
    await page.evaluate(
      ([f, fpsVal]) => (window as unknown as {{ __renderFrame: (a: number, b: number) => void }}).__renderFrame(f, fpsVal),
      [frame, FPS]
    );
    const pngBuffer = await canvasLocator.screenshot({{ type: 'png' }});
    if (!ffmpeg.stdin.write(pngBuffer)) {{
      await new Promise<void>((resolve) => ffmpeg.stdin.once('drain', resolve));
    }}
  }}

  ffmpeg.stdin.end();
  await new Promise<void>((resolve, reject) => {{
    ffmpeg.on('close', (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg exited ${{code}}`))));
  }});
  await browser.close();
}}

main().catch((err) => {{
  console.error(err);
  process.exit(1);
}});
"""

        harness_config_ts = (
            "import type { HarnessConfig } from './dioramaScene';\n\n"
            "export const HARNESS_CONFIG: HarnessConfig = "
            + json.dumps(config_payload, indent=2)
            + ";\n"
        )

        files_to_write: list[tuple[Path, str]] = [
            (workspace / "package.json", json.dumps(package_json, indent=2) + "\n"),
            (workspace / "tsconfig.json", json.dumps(tsconfig_json, indent=2) + "\n"),
            (workspace / "vite.config.ts", vite_config_ts),
            (workspace / "CLAUDE.md", claude_md),
            (workspace / "index.html", index_html),
            (workspace / "src" / "harnessConfig.ts", harness_config_ts),
            (workspace / "src" / "tslPaperMaterial.ts", tsl_paper_ts),
            (workspace / "src" / "dioramaScene.ts", diorama_scene_ts),
            (workspace / "src" / "main.ts", main_ts),
            (workspace / "scripts" / "render-mp4.ts", render_mp4_ts),
        ]

        written_paths: list[str] = []
        for path, content in files_to_write:
            path.write_text(content, encoding="utf-8")
            written_paths.append(str(path))

        manifest = {
            "version": "1.0",
            "provider": "monebod",
            "tool": cls.name,
            "operation": "export_harness",
            "preset": preset,
            "title": title,
            "seed": seed,
            "width": width,
            "height": height,
            "fps": fps,
            "duration_seconds": duration,
            "total_frames": total_frames,
            "interactive": interactive,
            "prefer_webgpu": prefer_webgpu,
            "alpha": alpha,
            "entry": "index.html",
            "globals": ["window.__renderFrame", "window.__ready", "window.__setInteractive"],
            "controls": ["OrbitControls"],
            "files": [Path(p).relative_to(workspace).as_posix() for p in written_paths],
        }
        manifest_path = workspace / "harness-manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        written_paths.append(str(manifest_path))
        return written_paths, manifest
