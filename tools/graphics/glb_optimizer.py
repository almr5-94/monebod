"""Binary glTF (.glb) validation, chunk compaction, and gltfjsx component bridge."""

from __future__ import annotations

import copy
import json
import shutil
import struct
import subprocess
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


GLB_MAGIC = 0x46546C67  # "glTF" little-endian
GLB_VERSION = 2
CHUNK_TYPE_JSON = 0x4E4F534A  # "JSON"
CHUNK_TYPE_BIN = 0x004E4942  # "BIN\0"
_OPERATIONS = {"validate", "optimize", "gltfjsx"}


def find_gltfjsx() -> list[str] | None:
    """Return the command prefix to invoke gltfjsx, or None if unavailable."""
    direct = shutil.which("gltfjsx")
    if direct:
        return [direct]
    npx = shutil.which("npx")
    if npx:
        return [npx, "--yes", "gltfjsx"]
    return None


def _strip_extras_recursive(node: Any) -> tuple[Any, int]:
    """Recursively strip 'extras' keys and empty extension lists from a glTF dict/list."""
    stripped = 0
    if isinstance(node, dict):
        cleaned: dict[str, Any] = {}
        for key, value in node.items():
            if key == "extras":
                stripped += 1
                continue
            if key in {"extensionsUsed", "extensionsRequired"} and isinstance(value, list) and len(value) == 0:
                continue
            sub_val, sub_count = _strip_extras_recursive(value)
            cleaned[key] = sub_val
            stripped += sub_count
        return cleaned, stripped
    if isinstance(node, list):
        items: list[Any] = []
        for item in node:
            sub_val, sub_count = _strip_extras_recursive(item)
            items.append(sub_val)
            stripped += sub_count
        return items, stripped
    return node, 0


def _count_extras(node: Any) -> int:
    if isinstance(node, dict):
        count = 1 if "extras" in node else 0
        return count + sum(_count_extras(v) for k, v in node.items() if k != "extras")
    if isinstance(node, list):
        return sum(_count_extras(item) for item in node)
    return 0


def inspect_glb(data: bytes) -> dict[str, Any]:
    """Validate binary glTF (.glb) header and chunks and return parsed metadata."""
    if len(data) < 12:
        raise ValueError(f"GLB too short ({len(data)} bytes); minimum 12-byte header required.")

    magic, version, declared_length = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC:
        raise ValueError(
            f"Invalid GLB magic 0x{magic:08X}; expected 0x{GLB_MAGIC:08X} ('glTF')."
        )
    if version != GLB_VERSION:
        raise ValueError(f"Unsupported glTF binary version {version}; expected {GLB_VERSION}.")
    if declared_length != len(data):
        raise ValueError(
            f"GLB header length mismatch: header declares {declared_length} bytes, actual size is {len(data)} bytes."
        )

    chunks: list[tuple[int, bytes]] = []
    offset = 12
    while offset < len(data):
        if offset + 8 > len(data):
            raise ValueError(f"Truncated GLB chunk header at byte offset {offset}.")
        chunk_length, chunk_type = struct.unpack_from("<II", data, offset)
        offset += 8
        if chunk_length % 4 != 0:
            raise ValueError(
                f"GLB chunk 0x{chunk_type:08X} length {chunk_length} is not 4-byte aligned."
            )
        if offset + chunk_length > len(data):
            raise ValueError(
                f"Truncated GLB chunk 0x{chunk_type:08X}: needs {chunk_length} bytes at offset {offset}, only {len(data) - offset} remain."
            )
        chunks.append((chunk_type, data[offset : offset + chunk_length]))
        offset += chunk_length

    if not chunks or chunks[0][0] != CHUNK_TYPE_JSON:
        raise ValueError("First GLB chunk must be JSON (0x4E4F534A).")

    raw_json = chunks[0][1].rstrip(b" \x00")
    try:
        gltf = json.loads(raw_json.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid GLB JSON chunk: {exc}") from exc

    if not isinstance(gltf, dict):
        raise ValueError("GLB JSON chunk root must be a JSON object.")
    asset = gltf.get("asset")
    if not isinstance(asset, dict) or not str(asset.get("version") or "").startswith("2."):
        raise ValueError("GLB JSON missing valid glTF 2.x 'asset.version'.")

    bin_chunk: bytes | None = None
    extra_chunks: list[tuple[int, bytes]] = []
    for chunk_type, chunk_bytes in chunks[1:]:
        if chunk_type == CHUNK_TYPE_BIN:
            if bin_chunk is not None:
                raise ValueError("GLB contains multiple BIN chunks.")
            bin_chunk = chunk_bytes
        else:
            extra_chunks.append((chunk_type, chunk_bytes))

    buffers = gltf.get("buffers") or []
    if bin_chunk is not None and isinstance(buffers, list) and buffers:
        buf0 = buffers[0]
        if isinstance(buf0, dict) and "byteLength" in buf0:
            declared_buf = int(buf0["byteLength"])
            if declared_buf < 0 or declared_buf > len(bin_chunk):
                raise ValueError(
                    f"GLB buffer[0].byteLength ({declared_buf}) exceeds BIN chunk size ({len(bin_chunk)})."
                )
        for idx, bv in enumerate(gltf.get("bufferViews") or []):
            if not isinstance(bv, dict):
                continue
            if int(bv.get("buffer", 0)) != 0:
                continue
            bv_end = int(bv.get("byteOffset", 0)) + int(bv.get("byteLength", 0))
            if bv_end > len(bin_chunk):
                raise ValueError(
                    f"GLB bufferView[{idx}] end ({bv_end}) exceeds BIN chunk size ({len(bin_chunk)})."
                )

    return {
        "valid": True,
        "magic": f"0x{magic:08X}",
        "version": version,
        "total_bytes": len(data),
        "chunk_count": len(chunks),
        "json_chunk_bytes": len(chunks[0][1]),
        "bin_chunk_bytes": len(bin_chunk) if bin_chunk is not None else 0,
        "extras_count": _count_extras(gltf),
        "mesh_count": len(gltf.get("meshes") or []),
        "node_count": len(gltf.get("nodes") or []),
        "gltf": gltf,
        "bin_chunk": bin_chunk,
        "extra_chunks": extra_chunks,
    }


def optimize_glb_bytes(
    data: bytes,
    *,
    strip_extras: bool = True,
    compact_json: bool = True,
    trim_bin_padding: bool = True,
) -> tuple[bytes, dict[str, Any]]:
    """Strip redundant extras/padding and compact JSON/BIN chunks into a valid smaller GLB."""
    info = inspect_glb(data)
    gltf = copy.deepcopy(info["gltf"])
    bin_chunk: bytes | None = info["bin_chunk"]
    extra_chunks: list[tuple[int, bytes]] = info["extra_chunks"]

    extras_stripped = 0
    if strip_extras:
        gltf, extras_stripped = _strip_extras_recursive(gltf)

    compacted_bin: bytes | None = bin_chunk
    if bin_chunk is not None and trim_bin_padding:
        buffers = gltf.get("buffers")
        buffer_views = gltf.get("bufferViews") or []
        max_bv_end = 0
        for bv in buffer_views:
            if isinstance(bv, dict) and int(bv.get("buffer", 0)) == 0:
                max_bv_end = max(max_bv_end, int(bv.get("byteOffset", 0)) + int(bv.get("byteLength", 0)))

        trimmed = bin_chunk
        if isinstance(buffers, list) and buffers and isinstance(buffers[0], dict) and "byteLength" in buffers[0]:
            declared_len = int(buffers[0]["byteLength"])
            if 0 <= max_bv_end <= declared_len <= len(bin_chunk):
                tail = bin_chunk[max_bv_end:declared_len]
                if max_bv_end > 0 and all(b == 0 for b in tail):
                    trimmed = bin_chunk[:max_bv_end]
                    buffers[0]["byteLength"] = max_bv_end
                else:
                    trimmed = bin_chunk[:declared_len]
        elif max_bv_end > 0 and max_bv_end <= len(bin_chunk) and all(b == 0 for b in bin_chunk[max_bv_end:]):
            trimmed = bin_chunk[:max_bv_end]

        bin_pad = (4 - (len(trimmed) % 4)) % 4
        compacted_bin = trimmed + (b"\x00" * bin_pad)

    if compact_json:
        json_raw = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    else:
        json_raw = json.dumps(gltf, indent=2, ensure_ascii=False).encode("utf-8")
    json_pad = (4 - (len(json_raw) % 4)) % 4
    json_chunk = json_raw + (b" " * json_pad)

    out_chunks: list[tuple[int, bytes]] = [(CHUNK_TYPE_JSON, json_chunk)]
    if compacted_bin is not None:
        if len(compacted_bin) > 0 or bool(gltf.get("bufferViews")):
            out_chunks.append((CHUNK_TYPE_BIN, compacted_bin))
        else:
            buffers = gltf.get("buffers")
            if isinstance(buffers, list) and len(buffers) == 1 and isinstance(buffers[0], dict) and int(buffers[0].get("byteLength", 0)) == 0:
                gltf.pop("buffers", None)
                json_raw = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
                json_pad = (4 - (len(json_raw) % 4)) % 4
                out_chunks[0] = (CHUNK_TYPE_JSON, json_raw + (b" " * json_pad))

    for chunk_type, chunk_bytes in extra_chunks:
        extra_pad = (4 - (len(chunk_bytes) % 4)) % 4
        out_chunks.append((chunk_type, chunk_bytes + (b"\x00" * extra_pad)))

    total_length = 12 + sum(8 + len(chunk_bytes) for _, chunk_bytes in out_chunks)
    parts = [struct.pack("<III", GLB_MAGIC, GLB_VERSION, total_length)]
    for chunk_type, chunk_bytes in out_chunks:
        parts.append(struct.pack("<II", len(chunk_bytes), chunk_type))
        parts.append(chunk_bytes)
    optimized = b"".join(parts)

    verified = inspect_glb(optimized)
    stats = {
        "original_bytes": len(data),
        "optimized_bytes": len(optimized),
        "bytes_saved": len(data) - len(optimized),
        "reduction_pct": round(((len(data) - len(optimized)) / len(data)) * 100.0, 2) if data else 0.0,
        "extras_stripped": extras_stripped,
        "json_chunk_bytes": verified["json_chunk_bytes"],
        "bin_chunk_bytes": verified["bin_chunk_bytes"],
        "magic": verified["magic"],
        "version": verified["version"],
    }
    return optimized, stats


class GlbOptimizer(BaseTool):
    """Validate binary GLB magic, strip redundant extras/padding, and bridge gltfjsx."""

    name = "glb_optimizer"
    version = "0.1.0"
    tier = ToolTier.SOURCE
    capability = "3d_asset_acquisition"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL
    dependencies: list[str] = []
    install_instructions = (
        "GLB validation and chunk compaction are pure Python stdlib. "
        "Optional gltfjsx component generation requires Node.js/npx or gltfjsx on PATH."
    )
    agent_skills = ["3d-asset-generation", "threejs-loaders"]
    capabilities = [
        "glb_magic_validation",
        "glb_extras_stripping",
        "glb_chunk_compaction",
        "gltfjsx_component_codegen",
    ]
    supports = {
        "glb": True,
        "gltfjsx": True,
        "magic_validation": True,
        "lossless_compaction": True,
    }
    best_for = [
        "Validating binary glTF 2.0 magic (0x46546C67) and chunk bounds",
        "Stripping redundant exporter extras and padding to shrink .glb payloads",
        "Generating typed React Three Fiber components via gltfjsx --transform --types",
    ]
    not_good_for = [
        "Mesh decimation or texture transcoding when external gltf-transform/Draco encoders are absent",
        "Converting proprietary .fbx or .blend files into .glb",
    ]
    input_schema = {
        "type": "object",
        "required": ["input_path"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["validate", "optimize", "gltfjsx"],
                "default": "optimize",
            },
            "input_path": {"type": "string"},
            "output_path": {"type": "string"},
            "strip_extras": {"type": "boolean", "default": True},
            "compact_json": {"type": "boolean", "default": True},
            "trim_bin_padding": {"type": "boolean", "default": True},
            "run_gltfjsx": {"type": "boolean", "default": False},
            "gltfjsx_output_path": {"type": "string"},
            "gltfjsx_transform": {"type": "boolean", "default": True},
            "gltfjsx_types": {"type": "boolean", "default": True},
        },
    }
    output_schema = {"type": "object"}
    artifact_schema = {"artifact": "3d_asset"}
    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=500, network_required=False
    )
    idempotency_key_fields = [
        "operation",
        "input_path",
        "strip_extras",
        "compact_json",
        "trim_bin_padding",
        "run_gltfjsx",
        "gltfjsx_transform",
        "gltfjsx_types",
    ]
    side_effects = [
        "writes compacted .glb to output_path for optimize",
        "may invoke gltfjsx to emit a typed TSX/JSX component",
    ]
    fallback_tools: list[str] = []
    user_visible_verification = [
        "Confirm optimized .glb passes 0x46546C67 header/chunk validation and is smaller than source",
    ]

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    @staticmethod
    def _invoke_gltfjsx(
        glb_path: Path,
        *,
        output_path: Path | None,
        transform: bool,
        types: bool,
    ) -> tuple[bool, dict[str, Any], list[str], str | None]:
        cmd_prefix = find_gltfjsx()
        if not cmd_prefix:
            return (
                False,
                {},
                [],
                "gltfjsx / npx not found on PATH. Install Node.js or run 'npm i -g gltfjsx'.",
            )

        cmd = [*cmd_prefix, str(glb_path)]
        if transform:
            cmd.append("--transform")
        if types:
            cmd.append("--types")
        if output_path is not None:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            cmd.extend(["--output", str(output_path)])

        proc = subprocess.run(
            cmd,
            cwd=str(output_path.parent if output_path else glb_path.parent),
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        artifacts: list[str] = []
        if output_path is not None and output_path.is_file():
            artifacts.append(str(output_path))
        transformed_glb = (output_path.parent if output_path else glb_path.parent) / f"{glb_path.stem}-transformed.glb"
        if transformed_glb.is_file():
            artifacts.append(str(transformed_glb))

        payload = {
            "command": cmd,
            "returncode": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "output_path": str(output_path) if output_path else None,
        }
        if proc.returncode != 0:
            err = proc.stderr.strip() or proc.stdout.strip() or f"gltfjsx exited {proc.returncode}"
            return False, payload, artifacts, err
        return True, payload, artifacts, None

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        operation = str(inputs.get("operation") or "optimize").lower()
        if operation not in _OPERATIONS:
            return ToolResult(
                success=False,
                error=f"Unknown operation {operation!r}; choose one of {sorted(_OPERATIONS)}",
            )

        raw_input = inputs.get("input_path") or inputs.get("input_glb")
        if not raw_input:
            return ToolResult(success=False, error="input_path is required")
        input_path = Path(str(raw_input)).expanduser().resolve()
        if not input_path.is_file():
            return ToolResult(success=False, error=f"GLB file not found: {input_path}")

        raw_bytes = input_path.read_bytes()
        try:
            inspection = inspect_glb(raw_bytes)
        except ValueError as exc:
            return ToolResult(success=False, error=str(exc))

        if operation == "validate":
            summary = {k: v for k, v in inspection.items() if k not in {"gltf", "bin_chunk", "extra_chunks"}}
            return ToolResult(
                success=True,
                data={"input_path": str(input_path), **summary},
                duration_seconds=round(time.time() - started, 2),
                model="glb-validator-v1",
            )

        if operation == "gltfjsx":
            jsx_out = (
                Path(str(inputs["gltfjsx_output_path"])).expanduser().resolve()
                if inputs.get("gltfjsx_output_path")
                else None
            )
            ok, jsx_data, jsx_artifacts, jsx_err = self._invoke_gltfjsx(
                input_path,
                output_path=jsx_out,
                transform=bool(inputs.get("gltfjsx_transform", True)),
                types=bool(inputs.get("gltfjsx_types", True)),
            )
            return ToolResult(
                success=ok,
                data={"input_path": str(input_path), "gltfjsx": jsx_data},
                artifacts=jsx_artifacts,
                error=jsx_err,
                duration_seconds=round(time.time() - started, 2),
                model="gltfjsx-bridge-v1",
            )

        output_raw = inputs.get("output_path") or inputs.get("output_glb")
        output_path = (
            Path(str(output_raw)).expanduser().resolve()
            if output_raw
            else input_path.with_name(f"{input_path.stem}.optimized.glb")
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            optimized_bytes, stats = optimize_glb_bytes(
                raw_bytes,
                strip_extras=bool(inputs.get("strip_extras", True)),
                compact_json=bool(inputs.get("compact_json", True)),
                trim_bin_padding=bool(inputs.get("trim_bin_padding", True)),
            )
        except ValueError as exc:
            return ToolResult(success=False, error=str(exc))

        output_path.write_bytes(optimized_bytes)
        artifacts = [str(output_path)]
        data: dict[str, Any] = {
            "input_path": str(input_path),
            "output_path": str(output_path),
            **stats,
            "valid": True,
        }

        if inputs.get("run_gltfjsx"):
            jsx_out = (
                Path(str(inputs["gltfjsx_output_path"])).expanduser().resolve()
                if inputs.get("gltfjsx_output_path")
                else output_path.with_suffix(".tsx")
            )
            ok, jsx_data, jsx_artifacts, jsx_err = self._invoke_gltfjsx(
                output_path,
                output_path=jsx_out,
                transform=bool(inputs.get("gltfjsx_transform", True)),
                types=bool(inputs.get("gltfjsx_types", True)),
            )
            data["gltfjsx"] = jsx_data
            artifacts.extend(jsx_artifacts)
            if not ok:
                return ToolResult(
                    success=False,
                    data=data,
                    artifacts=artifacts,
                    error=jsx_err,
                    duration_seconds=round(time.time() - started, 2),
                    model="glb-optimizer-v1",
                )

        return ToolResult(
            success=True,
            data=data,
            artifacts=artifacts,
            duration_seconds=round(time.time() - started, 2),
            model="glb-optimizer-v1",
        )
