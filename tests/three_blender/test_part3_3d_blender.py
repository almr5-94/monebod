"""Integration and contract tests for Part 3: 3D Engines & Blender MCP."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image

from tools.graphics.babylon_scene import BabylonScene
from tools.graphics.blender_mcp_bridge import (
    BLOCKED_ANIMATION_ERROR,
    DEFAULT_HOST,
    DEFAULT_PORT,
    BlenderMcpBridge,
    detect_blocking_render_payload,
)
from tools.graphics.blender_procedural_film import BlenderProceduralFilm
from tools.graphics.blender_world import find_blender
from tools.graphics.glb_optimizer import (
    CHUNK_TYPE_BIN,
    CHUNK_TYPE_JSON,
    GLB_MAGIC,
    GLB_VERSION,
    GlbOptimizer,
    inspect_glb,
)
from tools.graphics.threejs_world import ThreeJSWorld

_REPO_ROOT = Path(__file__).resolve().parents[2]
_STUDIO_DIR = _REPO_ROOT / "runtime_studios" / "engine_3d_studio"


def _build_synthetic_glb(*, include_extras: bool = True, trailing_bin_zeros: int = 64) -> bytes:
    """Build a minimal valid glTF 2.0 binary (.glb) payload for optimizer tests."""
    positions = struct.pack("<9f", 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0)
    bin_raw = positions + (b"\x00" * trailing_bin_zeros)
    bin_pad = (4 - (len(bin_raw) % 4)) % 4
    bin_chunk = bin_raw + (b"\x00" * bin_pad)

    gltf: dict[str, Any] = {
        "asset": {"version": "2.0", "generator": "monebod-test"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "TestTriangle"}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        "buffers": [{"byteLength": len(bin_raw)}],
        "bufferViews": [
            {
                "buffer": 0,
                "byteOffset": 0,
                "byteLength": len(positions),
                "target": 34962,
            }
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": 3,
                "type": "VEC3",
                "min": [0.0, 0.0, 0.0],
                "max": [1.0, 1.0, 0.0],
            }
        ],
    }
    if include_extras:
        gltf["extras"] = {"bloated": "x" * 256}
        gltf["nodes"][0]["extras"] = {"author_note": "redundant_metadata"}
        gltf["meshes"][0]["extras"] = {"export_debug": [1, 2, 3, 4]}

    json_raw = json.dumps(gltf, indent=2).encode("utf-8")
    json_pad = (4 - (len(json_raw) % 4)) % 4
    json_chunk = json_raw + (b" " * json_pad)

    total_length = 12 + (8 + len(json_chunk)) + (8 + len(bin_chunk))
    return (
        struct.pack("<III", GLB_MAGIC, GLB_VERSION, total_length)
        + struct.pack("<II", len(json_chunk), CHUNK_TYPE_JSON)
        + json_chunk
        + struct.pack("<II", len(bin_chunk), CHUNK_TYPE_BIN)
        + bin_chunk
    )


def test_find_blender_detects_installed_binary():
    blender_path = find_blender()
    assert blender_path is not None, "Blender 4.5+ binary must be installed for 3D procedural film tests"
    assert blender_path.is_file()
    assert "blender" in blender_path.name.lower()


def test_blender_procedural_film_headless_multiframe_render(tmp_path: Path):
    if find_blender() is None:
        pytest.skip("Blender executable not available")

    out_dir = tmp_path / "procedural_film"
    frames_dir = out_dir / "frames"
    result = BlenderProceduralFilm().execute(
        {
            "preset": "lighthouse",
            "output_dir": str(out_dir),
            "frames_dir": str(frames_dir),
            "start_frame": 1,
            "end_frame": 2,
            "fps": 30,
            "width": 320,
            "height": 180,
            "resolution_percentage": 50,
            "samples": 4,
            "engine": "CYCLES",
            "cycles_device": "CPU",
            "assemble_mp4": False,
            "timeout": 240,
        }
    )
    assert result.success, result.error
    frames = sorted(Path(p) for p in result.data["frames"])
    assert len(frames) == 2

    arr1 = np.asarray(Image.open(frames[0]).convert("RGB"))
    arr2 = np.asarray(Image.open(frames[1]).convert("RGB"))

    assert arr1.shape == arr2.shape
    assert float(np.std(arr1)) > 2.0, f"Frame 1 appears flat/blank (std={np.std(arr1):.3f})"
    assert float(np.std(arr2)) > 2.0, f"Frame 2 appears flat/blank (std={np.std(arr2):.3f})"
    assert not np.array_equal(arr1, arr2), "Multi-frame Blender render produced identical frames"


def test_blender_mcp_bridge_port_9876_refuses_animation_render():
    assert DEFAULT_HOST == "127.0.0.1"
    assert DEFAULT_PORT == 9876

    bridge = BlenderMcpBridge()
    payloads = [
        "import bpy\nbpy.ops.render.render(animation=True)",
        "import bpy\nbpy.ops.render.render('INVOKE_DEFAULT', animation=True)",
        "import bpy\nbpy.ops.render.render(**{'animation': True})",
        "import bpy\nbpy.ops.render.opengl('INVOKE_DEFAULT')",
    ]
    for code in payloads:
        reason = detect_blocking_render_payload(code)
        assert reason == BLOCKED_ANIMATION_ERROR

        res = bridge.execute(
            {
                "operation": "execute_blender_code",
                "host": DEFAULT_HOST,
                "port": DEFAULT_PORT,
                "code": code,
            }
        )
        assert res.success is False
        assert res.error == BLOCKED_ANIMATION_ERROR
        assert "9876" in res.error
        assert "animation=True" in res.error

    assert detect_blocking_render_payload("import bpy\nprint(len(bpy.data.objects))") is None


def test_threejs_world_export_harness_exposes_render_frame(tmp_path: Path):
    harness_dir = tmp_path / "three_harness"
    result = ThreeJSWorld().execute(
        {
            "operation": "export_harness",
            "output_path": str(harness_dir),
            "preset": "paper_diorama",
            "width": 640,
            "height": 360,
            "fps": 30,
            "duration_seconds": 2.0,
        }
    )
    assert result.success, result.error

    manifest = result.data["manifest"]
    assert "window.__renderFrame" in manifest["globals"]
    assert "window.__ready" in manifest["globals"]

    main_ts = (harness_dir / "src" / "main.ts").read_text(encoding="utf-8")
    tsl_ts = (harness_dir / "src" / "tslPaperMaterial.ts").read_text(encoding="utf-8")
    diorama_ts = (harness_dir / "src" / "dioramaScene.ts").read_text(encoding="utf-8")
    render_ts = (harness_dir / "scripts" / "render-mp4.ts").read_text(encoding="utf-8")

    assert "window.__renderFrame" in main_ts
    assert "renderFrame" in diorama_ts
    assert "webglcontextlost" in tsl_ts
    assert "initAdaptiveRenderer" in diorama_ts
    assert "__renderFrame" in render_ts
    assert "image2pipe" in render_ts
    assert "drain" in render_ts


def test_babylon_scene_exposes_capture_frame(tmp_path: Path):
    babylon_dir = tmp_path / "babylon_diorama"
    result = BabylonScene().execute(
        {
            "operation": "build",
            "output_path": str(babylon_dir),
            "preset": "orbital_diorama",
            "width": 640,
            "height": 360,
            "fps": 30,
            "duration_seconds": 2.0,
        }
    )
    assert result.success, result.error

    manifest = result.data["manifest"]
    assert "window.__captureFrame" in manifest["globals"]
    assert "window.__babylonReady" in manifest["globals"]

    main_ts = (babylon_dir / "src" / "main.ts").read_text(encoding="utf-8")
    orbital_ts = (babylon_dir / "src" / "orbitalDiorama.ts").read_text(encoding="utf-8")
    render_ts = (babylon_dir / "scripts" / "render-babylon-mp4.ts").read_text(encoding="utf-8")

    assert "window.__captureFrame" in main_ts
    assert "engine.stopRenderLoop()" in orbital_ts
    assert "particles.animate(false)" in orbital_ts
    assert "CreateScreenshotUsingRenderTarget" in orbital_ts
    assert "__captureFrame" in render_ts
    assert "image2pipe" in render_ts
    assert "drain" in render_ts


def test_glb_optimizer_validates_and_compacts_glb(tmp_path: Path):
    src_glb = tmp_path / "bloated.glb"
    out_glb = tmp_path / "compact.glb"
    src_glb.write_bytes(_build_synthetic_glb(include_extras=True, trailing_bin_zeros=96))

    optimizer = GlbOptimizer()
    val_res = optimizer.execute({"operation": "validate", "input_path": str(src_glb)})
    assert val_res.success, val_res.error
    assert val_res.data["magic"] == f"0x{GLB_MAGIC:08X}"
    assert val_res.data["extras_count"] == 3

    opt_res = optimizer.execute(
        {
            "operation": "optimize",
            "input_path": str(src_glb),
            "output_path": str(out_glb),
        }
    )
    assert opt_res.success, opt_res.error
    assert opt_res.data["valid"] is True
    assert opt_res.data["extras_stripped"] == 3
    assert opt_res.data["optimized_bytes"] < opt_res.data["original_bytes"]
    assert out_glb.is_file()

    inspected = inspect_glb(out_glb.read_bytes())
    assert inspected["extras_count"] == 0
    assert inspected["magic"] == f"0x{GLB_MAGIC:08X}"

    bad_glb = tmp_path / "invalid.glb"
    bad_glb.write_bytes(b"NOT_A_GLB_FILE_HEADER")
    bad_res = optimizer.execute({"operation": "validate", "input_path": str(bad_glb)})
    assert bad_res.success is False
    assert "GLB" in (bad_res.error or "")


def test_runtime_engine_3d_studio_deliverables_present():
    required = [
        "package.json",
        "tsconfig.json",
        "vite.config.ts",
        "index.html",
        "babylon.html",
        "main.ts",
        "babylonMain.ts",
        "tslPaperMaterial.ts",
        "dioramaScene.ts",
        "orbitalDiorama.ts",
        "render_3d_mp4.ts",
    ]
    for name in required:
        assert (_STUDIO_DIR / name).is_file(), f"Missing studio deliverable: {name}"

    capture_src = (_STUDIO_DIR / "render_3d_mp4.ts").read_text(encoding="utf-8")
    assert "probeHeadlessGpu" in capture_src
    assert "webglcontextlost" in capture_src
    assert "image2pipe" in capture_src
    assert "drain" in capture_src
    assert "prores_ks" in capture_src
    assert "4444" in capture_src
