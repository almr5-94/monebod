"""Live surface text editing on specular curved surfaces (§1.5).

Provides:
- Strict binary 0/255 polygon mask generation from a normalized 4-point quad
  with outward centroid dilation (default 14 px) and hard thresholding (>= 128).
- Immutable BASE_IMAGE_0 + MASK_0 anchored text inpainting with optional ``|``
  caret, strict unmasked-pixel preservation, and deterministic Pillow
  cylindrical-lighting fallback labeled ``mode="offline_deterministic"``.
"""

from __future__ import annotations

import hashlib
import io
import math
import os
import time
from pathlib import Path
from typing import Any, Optional, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)
from tools.nanobanana.nanobanana_core import (
    NANOBANANA_MODEL,
    _build_generate_content_config,
    _build_reference_part,
    _extract_image_bytes_from_generate_content,
    archive_to_components,
    with_nanobanana_retry,
)
from tools.nanobanana.rgba_qa import preserve_c2pa_save

_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
)


def _normalize_quad_points(quad: Any) -> tuple[list[tuple[float, float]], Optional[float]]:
    """Parse normalized 4-point quad from list of dicts, tuples, or OrientedQuad dict."""
    quad_dilation: Optional[float] = None
    points_raw = quad
    if isinstance(quad, dict):
        points_raw = quad.get("points")
        if "dilation_px" in quad and quad["dilation_px"] is not None:
            quad_dilation = float(quad["dilation_px"])
        elif "dilationPx" in quad and quad["dilationPx"] is not None:
            quad_dilation = float(quad["dilationPx"])

    if not isinstance(points_raw, Sequence) or len(points_raw) != 4:
        raise ValueError("quad must contain exactly 4 normalized vertices.")

    pts: list[tuple[float, float]] = []
    for pt in points_raw:
        if isinstance(pt, dict):
            x = float(pt["x"])
            y = float(pt["y"])
        elif isinstance(pt, Sequence) and len(pt) == 2:
            x = float(pt[0])
            y = float(pt[1])
        else:
            raise ValueError(f"Invalid quad vertex {pt!r}; expected {{'x', 'y'}} or (x, y).")
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError(f"Non-finite quad coordinate in {pt!r}.")
        pts.append((x, y))
    return pts, quad_dilation


def build_strict_binary_mask(
    width: int,
    height: int,
    quad: Any,
    dilation_px: float = 14.0,
) -> tuple[Image.Image, np.ndarray, list[tuple[float, float]]]:
    """Build a strict {0, 255} 1-channel PNG mask from a normalized 4-point quad.

    Vertices are converted to pixel coordinates, expanded outward from their
    centroid by ``dilation_px`` pixels, rasterized without anti-aliasing, and
    hard-thresholded (``>= 128 -> 255`` else ``0``).
    """
    if width <= 0 or height <= 0:
        raise ValueError(f"Invalid mask dimensions: {width}x{height}.")

    pts, quad_dilation = _normalize_quad_points(quad)
    effective_dilation = float(quad_dilation if quad_dilation is not None else dilation_px)

    px_pts = [(x * width, y * height) for x, y in pts]
    cx = sum(p[0] for p in px_pts) / 4.0
    cy = sum(p[1] for p in px_pts) / 4.0

    expanded: list[tuple[float, float]] = []
    for px, py in px_pts:
        dx = px - cx
        dy = py - cy
        length = math.hypot(dx, dy) or 1.0
        expanded.append(
            (
                px + (dx / length) * effective_dilation,
                py + (dy / length) * effective_dilation,
            )
        )

    canvas = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(canvas)
    draw.polygon([(round(x), round(y)) for x, y in expanded], fill=255)

    arr = np.array(canvas, dtype=np.uint8)
    binary = np.where(arr >= 128, 255, 0).astype(np.uint8)
    return Image.fromarray(binary, mode="L"), binary, expanded


def _parse_hex_color(hex_color: str) -> tuple[int, int, int]:
    """Parse #RRGGBB or #RGB into an RGB tuple."""
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    if len(cleaned) != 6:
        raise ValueError(f"Invalid hex_color {hex_color!r}; expected #RRGGBB.")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a crisp bold TrueType font scaled to ``size``."""
    clamped = max(10, int(size))
    for path in _FONT_CANDIDATES:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, clamped)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=clamped)
    except TypeError:
        return ImageFont.load_default()


def _render_offline_cylindrical_overlay(
    base_img: Image.Image,
    mask_arr: np.ndarray,
    literal_text: str,
    hex_color: str,
) -> Image.Image:
    """Deterministically render text inside the mask with cylindrical specular lighting.

    Strictly preserves all unmasked (``mask_arr < 128``) pixels from ``base_img``.
    """
    base_mode = base_img.mode
    base_rgba = base_img.convert("RGBA")
    base_arr = np.array(base_rgba, dtype=np.uint8)
    h, w = mask_arr.shape

    editable = mask_arr >= 128
    if not np.any(editable):
        return base_img.copy()

    ys, xs = np.where(editable)
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    box_w = max(8, x1 - x0 + 1)
    box_h = max(8, y1 - y0 + 1)

    # Fit literal text comfortably inside the editable mask bounding box.
    target_w = max(6, int(box_w * 0.84))
    target_h = max(6, int(box_h * 0.72))
    font_size = max(10, min(target_h, int(box_w / max(1, len(literal_text)) * 1.45)))

    probe_draw = ImageDraw.Draw(Image.new("L", (1, 1), 0))
    font = _load_font(font_size)
    while font_size > 10:
        bbox = probe_draw.textbbox((0, 0), literal_text, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        if tw <= target_w and th <= target_h:
            break
        font_size = max(10, int(font_size * 0.85))
        font = _load_font(font_size)

    bbox = probe_draw.textbbox((0, 0), literal_text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = x0 + (box_w - tw) / 2.0 - bbox[0]
    ty = y0 + (box_h - th) / 2.0 - bbox[1]

    glyph_mask_img = Image.new("L", (w, h), 0)
    glyph_draw = ImageDraw.Draw(glyph_mask_img)
    glyph_draw.text((tx, ty), literal_text, fill=255, font=font)
    glyph_alpha = np.array(glyph_mask_img, dtype=np.float32) / 255.0

    # Cylindrical Lambertian + specular highlight curve across horizontal axis of box.
    rgb_ink = np.array(_parse_hex_color(hex_color), dtype=np.float32)
    x_coords = np.arange(w, dtype=np.float32)[None, :]
    u = np.clip(((x_coords - x0) / max(1.0, float(box_w))) * 2.0 - 1.0, -1.0, 1.0)
    lambert = 0.62 + 0.38 * np.sqrt(np.clip(1.0 - (u ** 2) * 0.65, 0.0, 1.0))
    spec_band = 0.22 * np.exp(-((u + 0.28) ** 2) / 0.045)

    lit_rgb = np.clip(
        rgb_ink[None, None, :] * lambert[:, :, None] + 255.0 * spec_band[:, :, None],
        0.0,
        255.0,
    )

    # Blend glyphs ONLY inside editable mask region; unmasked pixels remain bit-for-bit intact.
    out_arr = base_arr.copy()
    alpha_masked = np.where(editable, glyph_alpha, 0.0)[:, :, None]
    blended_rgb = (
        base_arr[:, :, :3].astype(np.float32) * (1.0 - alpha_masked)
        + lit_rgb * alpha_masked
    )
    out_arr[:, :, :3] = np.clip(np.round(blended_rgb), 0, 255).astype(np.uint8)
    out_arr[~editable] = base_arr[~editable]

    out_img = Image.fromarray(out_arr, mode="RGBA")
    return out_img if base_mode == "RGBA" else out_img.convert(base_mode)


class LiveSurfaceTextEdit(BaseTool):
    """Live in-image typography & strict binary quad-mask generator (§1.5)."""

    name = "live_surface_text"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "image_generation"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.HYBRID

    dependencies = ["python:PIL", "python:numpy"]
    install_instructions = (
        "pip install google-genai pillow numpy\n"
        "Set GEMINI_API_KEY for live gemini-nano-banana-3 surface text inpainting, "
        "or run offline_deterministic cylindrical Pillow overlay."
    )
    agent_skills: list[str] = []

    capabilities = [
        "generate_mask",
        "strict_binary_mask",
        "inpaint_text",
        "live_surface_typography",
        "offline_fallback",
    ]
    supports = {
        "strict_binary_mask": True,
        "immutable_base_anchoring": True,
        "caret_preview": True,
        "unmasked_preservation": True,
        "offline_fallback": True,
    }
    best_for = [
        "Generating strict {0, 255} dilated quad masks for specular curved-surface text",
        "Live keystroke-style text edits anchored to immutable BASE_IMAGE_0 + MASK_0",
    ]
    not_good_for = ["Multi-turn chained re-edits of previous outputs"]

    input_schema = {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["generate_mask", "inpaint_text"],
            },
            "base_image_path": {"type": "string"},
            "mask_path": {"type": "string"},
            "output_path": {"type": "string"},
            "width": {"type": "integer", "minimum": 1},
            "height": {"type": "integer", "minimum": 1},
            "quad": {
                "description": "Normalized 4-point quad ([{x,y},...], [(x,y),...], or {points, dilation_px})",
            },
            "dilation_px": {"type": "number", "default": 14},
            "text": {"type": "string"},
            "show_caret": {"type": "boolean", "default": False},
            "font_family": {"type": "string", "default": "Bold Condensed Helvetica Neue"},
            "hex_color": {"type": "string", "default": "#F5F7FA"},
            "surface_hint": {
                "type": "string",
                "default": "brushed aluminum cylinder with soap foam",
            },
            "thinking_level": {
                "type": "string",
                "enum": ["minimal", "medium", "high"],
                "default": "minimal",
            },
            "image_size": {
                "type": "string",
                "enum": ["1K", "2K", "4K", "8K"],
                "default": "1K",
            },
            "use_api": {"type": "boolean", "default": True},
            "offline_fallback": {"type": "boolean", "default": False},
        },
    }
    output_schema = {"type": "object"}
    artifact_schema = {"artifact": "image"}
    resource_profile = ResourceProfile(cpu_cores=2, ram_mb=512, disk_mb=100, network_required=False)
    retry_policy = RetryPolicy(max_retries=4, backoff_seconds=1.2, retryable_errors=["429", "500", "503"])
    idempotency_key_fields = [
        "operation",
        "base_image_path",
        "mask_path",
        "quad",
        "dilation_px",
        "text",
        "show_caret",
        "font_family",
        "hex_color",
    ]
    side_effects = ["writes binary mask or edited PNG; archives prior outputs to components/"]

    def get_status(self) -> ToolStatus:
        try:
            self.check_dependencies()
            return ToolStatus.AVAILABLE
        except Exception:
            return ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        if inputs.get("operation") == "generate_mask":
            return 0.0
        if inputs.get("offline_fallback") or not inputs.get("use_api", True) or not os.environ.get("GEMINI_API_KEY"):
            return 0.0
        return 0.04

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        operation = str(inputs.get("operation") or "").lower()

        if operation == "generate_mask":
            return self._run_generate_mask(inputs, started)
        if operation == "inpaint_text":
            return self._run_inpaint_text(inputs, started)
        return ToolResult(
            success=False,
            error=f"Unsupported operation {operation!r}; expected 'generate_mask' or 'inpaint_text'.",
            duration_seconds=time.monotonic() - started,
        )

    def _run_generate_mask(self, inputs: dict[str, Any], started: float) -> ToolResult:
        quad = inputs.get("quad")
        if quad is None:
            return ToolResult(
                success=False,
                error="quad is required for operation='generate_mask'.",
                duration_seconds=time.monotonic() - started,
            )

        base_path_raw = inputs.get("base_image_path") or inputs.get("image_path")
        base_path = Path(base_path_raw) if base_path_raw else None
        width = inputs.get("width")
        height = inputs.get("height")

        if (width is None or height is None) and base_path is not None:
            if not base_path.is_file():
                return ToolResult(
                    success=False,
                    error=f"base_image_path does not exist: {base_path}",
                    duration_seconds=time.monotonic() - started,
                )
            with Image.open(base_path) as b_img:
                width, height = b_img.size

        if width is None or height is None:
            return ToolResult(
                success=False,
                error="Provide width & height or base_image_path for generate_mask.",
                duration_seconds=time.monotonic() - started,
            )

        dilation_px = float(inputs.get("dilation_px", 14))
        try:
            mask_img, mask_arr, expanded = build_strict_binary_mask(
                int(width),
                int(height),
                quad,
                dilation_px=dilation_px,
            )
        except ValueError as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                duration_seconds=time.monotonic() - started,
            )

        output_path_raw = inputs.get("output_path")
        if output_path_raw:
            out_path = Path(output_path_raw)
        elif base_path is not None:
            out_path = base_path.with_name(f"{base_path.stem}_mask.png")
        else:
            out_path = Path("live_surface_mask.png")

        out_path.parent.mkdir(parents=True, exist_ok=True)
        archived_prior = archive_to_components(out_path)
        mask_img.save(out_path, format="PNG")

        unique_vals = sorted(int(v) for v in np.unique(mask_arr))
        data: dict[str, Any] = {
            "operation": "generate_mask",
            "output_path": str(out_path),
            "width": int(width),
            "height": int(height),
            "dilation_px": dilation_px,
            "unique_pixel_values": unique_vals,
            "white_pixel_count": int(np.count_nonzero(mask_arr == 255)),
            "expanded_vertices": [[round(x, 2), round(y, 2)] for x, y in expanded],
        }
        if archived_prior is not None:
            data["archived_prior"] = str(archived_prior)

        return ToolResult(
            success=True,
            data=data,
            artifacts=[str(out_path)],
            duration_seconds=time.monotonic() - started,
        )

    def _run_inpaint_text(self, inputs: dict[str, Any], started: float) -> ToolResult:
        base_path_raw = inputs.get("base_image_path") or inputs.get("original_base_image")
        if not base_path_raw:
            return ToolResult(
                success=False,
                error="base_image_path (immutable BASE_IMAGE_0) is required.",
                duration_seconds=time.monotonic() - started,
            )
        base_path = Path(base_path_raw)
        if not base_path.is_file():
            return ToolResult(
                success=False,
                error=f"base_image_path does not exist: {base_path}",
                duration_seconds=time.monotonic() - started,
            )

        if "text" not in inputs or inputs.get("text") is None:
            return ToolResult(
                success=False,
                error="text is required for operation='inpaint_text'.",
                duration_seconds=time.monotonic() - started,
            )

        text = str(inputs["text"])
        show_caret = bool(inputs.get("show_caret", False))
        literal_text = f"{text}|" if show_caret else text
        font_family = str(inputs.get("font_family") or "Bold Condensed Helvetica Neue")
        hex_color = str(inputs.get("hex_color") or "#F5F7FA")
        surface_hint = str(inputs.get("surface_hint") or "brushed aluminum cylinder with soap foam")
        thinking_level = str(inputs.get("thinking_level") or "minimal").lower()
        image_size = str(inputs.get("image_size") or "1K").upper()

        try:
            _parse_hex_color(hex_color)
        except ValueError as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                duration_seconds=time.monotonic() - started,
            )

        base_bytes = base_path.read_bytes()
        base_sha256 = hashlib.sha256(base_bytes).hexdigest()
        with Image.open(io.BytesIO(base_bytes)) as opened_base:
            base_img = opened_base.copy()
        w, h = base_img.size

        mask_path_raw = inputs.get("mask_path")
        generated_mask_path: Optional[Path] = None
        if mask_path_raw:
            mask_path = Path(mask_path_raw)
            if not mask_path.is_file():
                return ToolResult(
                    success=False,
                    error=f"mask_path does not exist: {mask_path}",
                    duration_seconds=time.monotonic() - started,
                )
            with Image.open(mask_path) as m_img:
                if m_img.size != (w, h):
                    return ToolResult(
                        success=False,
                        error=(
                            f"MASK_0 dimensions {m_img.size[0]}x{m_img.size[1]} do not match "
                            f"BASE_IMAGE_0 dimensions {w}x{h}."
                        ),
                        duration_seconds=time.monotonic() - started,
                    )
                raw_mask = np.array(m_img.convert("L"), dtype=np.uint8)
            mask_arr = np.where(raw_mask >= 128, 255, 0).astype(np.uint8)
            mask_buf = io.BytesIO()
            Image.fromarray(mask_arr, mode="L").save(mask_buf, format="PNG")
            mask_bytes = mask_buf.getvalue()
        else:
            quad = inputs.get("quad")
            if quad is None:
                return ToolResult(
                    success=False,
                    error="Either mask_path (MASK_0) or quad must be provided for inpaint_text.",
                    duration_seconds=time.monotonic() - started,
                )
            dilation_px = float(inputs.get("dilation_px", 14))
            try:
                mask_img, mask_arr, _ = build_strict_binary_mask(w, h, quad, dilation_px=dilation_px)
            except ValueError as exc:
                return ToolResult(
                    success=False,
                    error=str(exc),
                    duration_seconds=time.monotonic() - started,
                )
            mask_buf = io.BytesIO()
            mask_img.save(mask_buf, format="PNG")
            mask_bytes = mask_buf.getvalue()
            if inputs.get("save_mask_path"):
                generated_mask_path = Path(inputs["save_mask_path"])
                generated_mask_path.parent.mkdir(parents=True, exist_ok=True)
                archive_to_components(generated_mask_path)
                generated_mask_path.write_bytes(mask_bytes)

        mask_sha256 = hashlib.sha256(mask_bytes).hexdigest()

        output_path = (
            Path(inputs["output_path"])
            if inputs.get("output_path")
            else base_path.with_name(f"{base_path.stem}_text_edit.png")
        )

        api_key = inputs.get("api_key") or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        use_api = bool(inputs.get("use_api", True)) and not bool(inputs.get("offline_fallback", False))

        mode = "offline_deterministic"
        model_used = "offline_deterministic"
        edited_img: Optional[Image.Image] = None

        if use_api and api_key:
            try:
                from google import genai
                from google.genai import types
            except ImportError as exc:
                return ToolResult(
                    success=False,
                    error=f"google-genai SDK is required for live API calls: {exc}",
                    duration_seconds=time.monotonic() - started,
                )

            client = inputs.get("_client") or genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
            prompt = " ".join(
                [
                    f"Edit ONLY the white masked region on the {surface_hint}.",
                    f'Render exact literal text "{literal_text}" vertically along the cylinder axis.',
                    "Keep every letter completely inside the white masked region with clear margin from the top and bottom mask edges — never clip the first or last glyph.",
                    f"Change font to {font_family}, uppercase, crisp screenprinted edges.",
                    f"Use exact ink color {hex_color} with physically accurate cylindrical perspective and specular roll-off.",
                    "Preserve every unmasked pixel identically: retain all soap foam bubbles, condensation droplets, brushed metal reflections, and studio background gradient.",
                    "Allow translucent overlapping foam edges to naturally occlude glyph edges.",
                ]
            )
            contents = [
                _build_reference_part(types, base_bytes, "image/png", "BASE_IMAGE"),
                _build_reference_part(types, mask_bytes, "image/png", "MASK"),
                prompt,
            ]
            config = _build_generate_content_config(
                types,
                thinking_level=thinking_level,
                image_size=image_size,
                aspect_ratio=None,
                background="opaque",
                task=None,
                output_gcs_uri=None,
            )
            try:
                response = with_nanobanana_retry(
                    lambda: client.models.generate_content(
                        model=NANOBANANA_MODEL,
                        contents=contents,
                        config=config,
                    )
                )
                edited_bytes = _extract_image_bytes_from_generate_content(response)
            except Exception as exc:
                return ToolResult(
                    success=False,
                    error=f"Nano Banana 3 live surface text edit failed: {exc}",
                    duration_seconds=time.monotonic() - started,
                    model=NANOBANANA_MODEL,
                )

            if not edited_bytes:
                return ToolResult(
                    success=False,
                    error="Nano Banana 3 returned no inline image bytes for inpaint_text.",
                    duration_seconds=time.monotonic() - started,
                    model=NANOBANANA_MODEL,
                )

            with Image.open(io.BytesIO(edited_bytes)) as raw_edit:
                edited_img = raw_edit.copy()
            if edited_img.size != (w, h):
                edited_img = edited_img.resize((w, h), Image.Resampling.LANCZOS)
            mode = "api_generate_content"
            model_used = NANOBANANA_MODEL
        else:
            edited_img = _render_offline_cylindrical_overlay(
                base_img=base_img,
                mask_arr=mask_arr,
                literal_text=literal_text,
                hex_color=hex_color,
            )

        # Strictly preserve every unmasked pixel from immutable BASE_IMAGE_0.
        base_mode = base_img.mode
        base_rgba = np.array(base_img.convert("RGBA"), dtype=np.uint8)
        edit_rgba = np.array(edited_img.convert("RGBA"), dtype=np.uint8)
        editable = mask_arr >= 128
        final_rgba = base_rgba.copy()
        final_rgba[editable] = edit_rgba[editable]
        final_img = Image.fromarray(final_rgba, mode="RGBA")
        if base_mode != "RGBA":
            final_img = final_img.convert(base_mode)

        saved_path = preserve_c2pa_save(
            final_img,
            output_path,
            source_png_bytes=base_bytes,
            archive_existing=True,
        )

        artifacts = [str(saved_path)]
        if generated_mask_path is not None:
            artifacts.append(str(generated_mask_path))

        data: dict[str, Any] = {
            "operation": "inpaint_text",
            "mode": mode,
            "output_path": str(saved_path),
            "base_image_path": str(base_path),
            "base_image_sha256": base_sha256,
            "mask_sha256": mask_sha256,
            "text": text,
            "literal_text": literal_text,
            "show_caret": show_caret,
            "font_family": font_family,
            "hex_color": hex_color,
            "surface_hint": surface_hint,
            "width": w,
            "height": h,
            "unmasked_pixels_preserved": True,
        }
        if mask_path_raw:
            data["mask_path"] = str(mask_path_raw)
        elif generated_mask_path is not None:
            data["mask_path"] = str(generated_mask_path)

        return ToolResult(
            success=True,
            data=data,
            artifacts=artifacts,
            cost_usd=0.0 if mode == "offline_deterministic" else self.estimate_cost(inputs),
            duration_seconds=time.monotonic() - started,
            model=model_used,
        )
