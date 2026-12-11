"""RGBA alpha-matting QA gate & C2PA PNG chunk inspection/preservation.

Implements §1.1.4 (binary PNG chunk walker for C2PA ``caBX`` chunks and
metadata-preserving save) and §1.8.2 (automated alpha-matting audit:
4-channel RGBA check, diffusion haze stripping ``alpha < 12 -> 0``,
``zero_ratio``, ``haze_ratio``, and border-leak ``clipped`` pixel checks).
"""

from __future__ import annotations

import io
import struct
import time
from pathlib import Path
from typing import Any, Optional

import numpy as np
from PIL import Image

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
from tools.nanobanana.nanobanana_core import archive_to_components

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
C2PA_CHUNK_TYPE = "caBX"


def walk_png_chunks(png_bytes: bytes) -> list[dict[str, Any]]:
    """Walk binary PNG chunks using big-endian uint32 length unpacking."""
    if len(png_bytes) < 8 or png_bytes[:8] != PNG_SIGNATURE:
        raise ValueError("Invalid PNG data: missing 8-byte PNG signature.")

    chunks: list[dict[str, Any]] = []
    pos = 8
    total_len = len(png_bytes)
    while pos + 8 <= total_len:
        length = struct.unpack(">I", png_bytes[pos : pos + 4])[0]
        chunk_type = png_bytes[pos + 4 : pos + 8].decode("ascii", errors="replace")
        chunk_end = pos + 12 + length
        if chunk_end > total_len:
            raise ValueError(
                f"Truncated PNG chunk {chunk_type!r} at offset {pos}: "
                f"declared {length} bytes, remaining {total_len - pos - 8}."
            )
        chunks.append(
            {
                "type": chunk_type,
                "length": length,
                "offset": pos,
                "end": chunk_end,
            }
        )
        pos = chunk_end
        if chunk_type == "IEND":
            break
    return chunks


def extract_c2pa_raw_chunks(png_bytes: bytes) -> list[bytes]:
    """Return raw serialized PNG chunk slices for every ``caBX`` chunk."""
    chunks = walk_png_chunks(png_bytes)
    return [png_bytes[c["offset"] : c["end"]] for c in chunks if c["type"] == C2PA_CHUNK_TYPE]


def check_png_c2pa(png_bytes: bytes) -> dict[str, Any]:
    """Inspect a PNG byte stream and report whether a C2PA ``caBX`` chunk exists."""
    chunks = walk_png_chunks(png_bytes)
    c2pa_chunks = [c for c in chunks if c["type"] == C2PA_CHUNK_TYPE]
    return {
        "has_c2pa": len(c2pa_chunks) > 0,
        "c2pa_chunk_count": len(c2pa_chunks),
        "chunks": [{"type": c["type"], "length": c["length"]} for c in chunks],
    }


def preserve_c2pa_save(
    image: Image.Image,
    output_path: str | Path,
    *,
    source_png_bytes: Optional[bytes] = None,
    source_path: Optional[str | Path] = None,
    archive_existing: bool = True,
) -> Path:
    """Save a Pillow Image as PNG while preserving any ``caBX`` C2PA chunk(s).

    Standard Pillow ``Image.save()`` drops unknown ancillary chunks like ``caBX``.
    This helper copies raw ``caBX`` chunks from ``source_png_bytes`` or
    ``source_path`` and injects them immediately after ``IHDR``.
    """
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    raw_source: Optional[bytes] = source_png_bytes
    if raw_source is None and source_path is not None:
        src = Path(source_path)
        if src.is_file():
            raw_source = src.read_bytes()

    if archive_existing:
        archive_to_components(out_path)

    buf = io.BytesIO()
    image.save(buf, format="PNG")
    out_bytes = buf.getvalue()

    if raw_source and raw_source[:8] == PNG_SIGNATURE:
        c2pa_raw = extract_c2pa_raw_chunks(raw_source)
        if c2pa_raw:
            out_chunks = walk_png_chunks(out_bytes)
            ihdr = next((c for c in out_chunks if c["type"] == "IHDR"), None)
            if ihdr is not None:
                insert_at = ihdr["end"]
                out_bytes = (
                    out_bytes[:insert_at]
                    + b"".join(c2pa_raw)
                    + out_bytes[insert_at:]
                )

    out_path.write_bytes(out_bytes)
    return out_path


def audit_rgba_bytes(
    png_bytes: bytes,
    *,
    clean: bool = False,
    haze_alpha_floor: int = 12,
) -> tuple[dict[str, Any], Optional[Image.Image]]:
    """Audit RGBA PNG bytes for alpha integrity, haze, and border clipping.

    Returns ``(metrics_dict, cleaned_image_or_none)``.
    """
    with Image.open(io.BytesIO(png_bytes)) as img:
        bands = img.getbands()
        channels = len(bands)
        has_alpha = "A" in bands
        width, height = img.size

        if channels != 4 or not has_alpha:
            return (
                {
                    "passed": False,
                    "pass": False,
                    "channels": channels,
                    "has_alpha": has_alpha,
                    "width": width,
                    "height": height,
                    "zero_ratio": 0.0,
                    "transparent_ratio": 0.0,
                    "haze_ratio": 0.0,
                    "border_leak_pixels": 0,
                    "clipped": 0,
                    "cleaned": False,
                    "issues": ["Missing 4th alpha channel (expected RGBA8888 PNG)."],
                },
                None,
            )

        arr = np.array(img, dtype=np.uint8)

    cleaned_img: Optional[Image.Image] = None
    haze_stripped_pixels = 0
    if clean:
        alpha_raw = arr[:, :, 3]
        haze_mask = (alpha_raw > 0) & (alpha_raw < haze_alpha_floor)
        haze_stripped_pixels = int(np.count_nonzero(haze_mask))
        arr = arr.copy()
        arr[arr[:, :, 3] < haze_alpha_floor, 3] = 0
        cleaned_img = Image.fromarray(arr, mode="RGBA")

    alpha = arr[:, :, 3]
    total = int(alpha.shape[0] * alpha.shape[1])
    zero_count = int(np.count_nonzero(alpha == 0))
    haze_count = int(np.count_nonzero((alpha >= 1) & (alpha <= 15)))

    perimeter = np.zeros(alpha.shape, dtype=bool)
    perimeter[0, :] = True
    perimeter[-1, :] = True
    perimeter[:, 0] = True
    perimeter[:, -1] = True
    clipped = int(np.count_nonzero(perimeter & (alpha > 15)))

    zero_ratio = zero_count / total if total else 0.0
    haze_ratio = haze_count / total if total else 0.0

    issues: list[str] = []
    if zero_ratio < 0.12:
        issues.append(f"Likely opaque background (zero_ratio={zero_ratio:.3f} < 0.12)")
    if haze_ratio > 0.03:
        issues.append(
            f"Low-alpha halo haze (haze_ratio={haze_ratio:.4f} > 0.03); apply alpha < 12 floor."
        )
    if clipped > 8:
        issues.append(f"Subject clipped on frame border ({clipped} perimeter pixels > 8).")

    passed = len(issues) == 0
    return (
        {
            "passed": passed,
            "pass": passed,
            "channels": channels,
            "has_alpha": has_alpha,
            "width": width,
            "height": height,
            "zero_ratio": round(zero_ratio, 6),
            "transparent_ratio": round(zero_ratio, 6),
            "haze_ratio": round(haze_ratio, 6),
            "border_leak_pixels": clipped,
            "clipped": clipped,
            "cleaned": bool(clean),
            "haze_stripped_pixels": haze_stripped_pixels,
            "issues": issues,
        },
        cleaned_img,
    )


class RgbaAssetAuditor(BaseTool):
    """RGBA sprite alpha-matting QA gate & binary PNG C2PA chunk auditor."""

    name = "rgba_asset_auditor"
    version = "0.1.0"
    tier = ToolTier.ENHANCE
    capability = "enhancement"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["python:PIL", "python:numpy"]
    install_instructions = "pip install pillow numpy"
    agent_skills: list[str] = []

    capabilities = [
        "rgba_alpha_audit",
        "diffusion_haze_strip",
        "border_leak_detection",
        "c2pa_chunk_check",
        "c2pa_preserve_save",
    ]
    supports = {
        "rgba_audit": True,
        "haze_stripping": True,
        "c2pa_check": True,
        "c2pa_preserve": True,
    }
    best_for = [
        "Auditing generated RGBA sprites before atlas packing",
        "Stripping low-alpha diffusion halo haze (alpha < 12 -> 0)",
        "Verifying and preserving C2PA caBX PNG chunks",
    ]
    not_good_for = ["Generating new images (use nanobanana_core)"]

    input_schema = {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["audit", "check_c2pa"],
                "default": "audit",
            },
            "input_path": {"type": "string", "description": "Path to PNG asset"},
            "output_path": {"type": "string", "description": "Optional output path when cleaning"},
            "clean": {
                "type": "boolean",
                "default": False,
                "description": "Strip diffusion haze (alpha < 12 -> 0) before measuring/saving",
            },
            "haze_alpha_floor": {
                "type": "integer",
                "default": 12,
                "minimum": 1,
                "maximum": 255,
            },
        },
    }
    output_schema = {"type": "object"}
    artifact_schema = {"artifact": "image"}
    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=256, disk_mb=50, network_required=False)
    idempotency_key_fields = ["operation", "input_path", "clean", "haze_alpha_floor"]
    side_effects = ["optionally writes cleaned PNG preserving caBX chunks; archives prior output to components/"]

    def get_status(self) -> ToolStatus:
        try:
            self.check_dependencies()
            return ToolStatus.AVAILABLE
        except Exception:
            return ToolStatus.UNAVAILABLE

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        operation = str(inputs.get("operation") or "audit").lower()

        raw_bytes: Optional[bytes] = inputs.get("png_bytes")
        input_path_raw = inputs.get("input_path") or inputs.get("image_path")
        input_path = Path(input_path_raw) if input_path_raw else None

        if raw_bytes is None:
            if input_path is None:
                return ToolResult(
                    success=False,
                    error="input_path (or png_bytes) is required.",
                    duration_seconds=time.monotonic() - started,
                )
            if not input_path.is_file():
                return ToolResult(
                    success=False,
                    error=f"Input file does not exist: {input_path}",
                    duration_seconds=time.monotonic() - started,
                )
            raw_bytes = input_path.read_bytes()

        if operation == "check_c2pa":
            try:
                c2pa_info = check_png_c2pa(raw_bytes)
            except ValueError as exc:
                return ToolResult(
                    success=False,
                    error=str(exc),
                    data={"has_c2pa": False, "chunks": []},
                    duration_seconds=time.monotonic() - started,
                )
            if input_path is not None:
                c2pa_info["input_path"] = str(input_path)
            return ToolResult(
                success=True,
                data=c2pa_info,
                duration_seconds=time.monotonic() - started,
            )

        if operation != "audit":
            return ToolResult(
                success=False,
                error=f"Unsupported operation {operation!r}; expected 'audit' or 'check_c2pa'.",
                duration_seconds=time.monotonic() - started,
            )

        clean = bool(inputs.get("clean", False))
        haze_floor = int(inputs.get("haze_alpha_floor", 12))
        metrics, cleaned_img = audit_rgba_bytes(
            raw_bytes,
            clean=clean,
            haze_alpha_floor=haze_floor,
        )

        artifacts: list[str] = []
        output_path_raw = inputs.get("output_path")
        if cleaned_img is not None and (output_path_raw or input_path is not None):
            if output_path_raw:
                out_path = Path(output_path_raw)
            else:
                assert input_path is not None
                out_path = input_path.with_name(f"{input_path.stem}_cleaned.png")
            saved = preserve_c2pa_save(
                cleaned_img,
                out_path,
                source_png_bytes=raw_bytes,
                archive_existing=True,
            )
            metrics["output_path"] = str(saved)
            artifacts.append(str(saved))

        if input_path is not None:
            metrics["input_path"] = str(input_path)

        passed = bool(metrics["passed"])
        return ToolResult(
            success=passed,
            data=metrics,
            artifacts=artifacts,
            error="; ".join(metrics["issues"]) if not passed else None,
            duration_seconds=time.monotonic() - started,
        )
