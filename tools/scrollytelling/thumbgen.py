"""Reference + sketch multimodal YouTube thumbnail generator.

Implements §2.5 of the Nano Banana Web Relighting specification:
- Enforces explicit multimodal delimiter ordering:
  ``@img1 (Style reference):`` + style image, followed by
  ``@img2 (Layout sketch):`` + layout sketch, followed by the prompt.
- Validates ``hook_rect`` against the YouTube bottom-right timestamp danger zone
  (``x2 > 0.84 and y2 > 0.84``), rejecting overlapping placements immediately.
- Renders ``1280x720`` thumbnails (with optional safe-zone QA overlay PNG) and
  steps JPEG quality across ``[94, 90, 86, 82, 76]`` (4:4:4 chroma subsampling)
  until ``size <= 2,097,152`` bytes (2 MiB YouTube cap).
"""

from __future__ import annotations

import io
import time
from pathlib import Path
from typing import Any, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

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
from tools.google_credentials import get_genai_client, has_google_credentials
from tools.nanobanana.nanobanana_core import (
    _build_generate_content_config,
    _extract_image_bytes_from_generate_content,
    with_nanobanana_retry,
)
from tools.scrollytelling.parallax_builder import to_latin_digits

NANOBANANA_MODEL = "gemini-nano-banana-3"
YT_WIDTH = 1280
YT_HEIGHT = 720
MAX_YT_BYTES = 2 * 1024 * 1024  # 2,097,152 bytes
DANGER_ZONE_THRESHOLD = 0.84
JPEG_QUALITY_LADDER = (94, 90, 86, 82, 76)
DEFAULT_HOOK_RECT = (0.15, 0.74, 0.82, 0.90)

DELIM_STYLE_REF = "@img1 (Style reference):"
DELIM_LAYOUT_SKETCH = "@img2 (Layout sketch):"


def _mime_from_path(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in {".jpg", ".jpeg"}:
        return "image/jpeg"
    if ext == ".webp":
        return "image/webp"
    return "image/png"


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(c * 2 for c in cleaned)
    if len(cleaned) != 6:
        return (217, 30, 42)
    try:
        return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
    except ValueError:
        return (217, 30, 42)


def normalize_hook_rect(raw_rect: Any) -> tuple[float, float, float, float]:
    """Normalize hook_rect ([x1, y1, x2, y2] or dict) to [0, 1] normalized coordinates."""
    if raw_rect is None:
        return DEFAULT_HOOK_RECT

    if isinstance(raw_rect, dict):
        if all(k in raw_rect for k in ("x1", "y1", "x2", "y2")):
            x1, y1, x2, y2 = (
                float(raw_rect["x1"]),
                float(raw_rect["y1"]),
                float(raw_rect["x2"]),
                float(raw_rect["y2"]),
            )
        elif all(k in raw_rect for k in ("x", "y", "w", "h")):
            x1 = float(raw_rect["x"])
            y1 = float(raw_rect["y"])
            x2 = x1 + float(raw_rect["w"])
            y2 = y1 + float(raw_rect["h"])
        else:
            raise ValueError(f"Unsupported hook_rect dict keys: {list(raw_rect.keys())}")
    elif isinstance(raw_rect, (list, tuple)) and len(raw_rect) == 4:
        x1, y1, x2, y2 = (float(v) for v in raw_rect)
    else:
        raise ValueError("hook_rect must be a 4-element [x1, y1, x2, y2] sequence or dict")

    if max(abs(x1), abs(x2), abs(y1), abs(y2)) > 1.5:
        x1, x2 = x1 / YT_WIDTH, x2 / YT_WIDTH
        y1, y2 = y1 / YT_HEIGHT, y2 / YT_HEIGHT

    if x2 <= x1 or y2 <= y1:
        raise ValueError(f"Invalid hook_rect with non-positive area: {[x1, y1, x2, y2]}")
    if x1 < 0.0 or y1 < 0.0 or x2 > 1.0 or y2 > 1.0:
        raise ValueError(f"Normalized hook_rect out of [0, 1] bounds: {[x1, y1, x2, y2]}")
    return (x1, y1, x2, y2)


def check_youtube_danger_zone(rect: tuple[float, float, float, float]) -> Optional[str]:
    """Return an error reason if rect overlaps YouTube bottom-right timestamp danger zone."""
    x1, y1, x2, y2 = rect
    if x2 > DANGER_ZONE_THRESHOLD and y2 > DANGER_ZONE_THRESHOLD:
        return (
            f"hook_rect {[round(x1, 4), round(y1, 4), round(x2, 4), round(y2, 4)]} "
            f"overlaps YouTube bottom-right timestamp danger zone "
            f"(x2 > {DANGER_ZONE_THRESHOLD} and y2 > {DANGER_ZONE_THRESHOLD})."
        )
    return None


def _distill_hook_text(title: str, explicit_hook: Optional[str]) -> str:
    if explicit_hook and explicit_hook.strip():
        return to_latin_digits(explicit_hook.strip())
    words = [w for w in to_latin_digits(title).split() if w]
    if not words:
        return "THE MASTERPLAN"
    return " ".join(words[:3])


def build_thumbgen_prompt(
    title: str,
    hook_text: str,
    accent_color: str,
    variant_idx: int,
) -> str:
    """Build multimodal prompt anchoring @img1 style and @img2 spatial composition."""
    tweaks = (
        "Variant A: Charcoal vignette, warm key light on center subject, grayscale flanking subjects with horizontal motion-blur eye bars.",
        "Variant B: Tighter 85mm crop, stronger rim-light separation on hair/shoulders, vivid center skin tones.",
        "Variant C: Subtle backlight haze behind center portrait, tactile editorial contrast.",
        "Variant D: Ultra-crisp documentary contrast optimized for 320px mobile feed legibility.",
    )
    clean_title = to_latin_digits(title)
    clean_hook = to_latin_digits(hook_text)
    return "\n".join(
        [
            f'Create @img1 is reference. @img2 is the sketch, generate a thumbnail for the title "{clean_title}".',
            "Strictly enforce @img2 spatial geometry, subject count, and margins; transfer @img1 lighting drama and motif.",
            "Render center subject in vivid full color and flanking subjects in high-contrast monochrome.",
            (
                f'Render exact text "{clean_hook}" centered in lower safe third (y: 74%-90%), '
                f"white bold sans-serif with thick {accent_color} underline. "
                "Keep bottom-right (x: 84%-100%, y: 84%-100%) clear of text/faces for YouTube timestamp badge."
            ),
            tweaks[variant_idx % len(tweaks)],
        ]
    )


def build_multimodal_contents(
    style_part: Any,
    sketch_part: Any,
    prompt_text: str,
) -> list[Any]:
    """Assemble multimodal contents with strictly ordered @img1 and @img2 delimiters."""
    contents = [
        DELIM_STYLE_REF,
        style_part,
        DELIM_LAYOUT_SKETCH,
        sketch_part,
        prompt_text,
    ]
    assert_delimiter_order(contents)
    return contents


def assert_delimiter_order(contents: list[Any]) -> None:
    """Verify @img1 (Style reference) precedes @img2 (Layout sketch) in multimodal contents."""
    if len(contents) < 5:
        raise ValueError("Multimodal thumbgen contents must contain 5 ordered elements.")
    first = contents[0].get("text") if isinstance(contents[0], dict) else str(contents[0])
    third = contents[2].get("text") if isinstance(contents[2], dict) else str(contents[2])
    if "@img1 (Style reference)" not in first:
        raise ValueError(f"Expected '@img1 (Style reference)' delimiter at index 0, got {first!r}")
    if "@img2 (Layout sketch)" not in third:
        raise ValueError(f"Expected '@img2 (Layout sketch)' delimiter at index 2, got {third!r}")


def _load_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    )
    for fp in candidates:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _render_offline_thumbnail(
    style_img: Image.Image,
    sketch_img: Image.Image,
    *,
    hook_text: str,
    hook_rect: tuple[float, float, float, float],
    accent_color: str,
    variant_idx: int,
) -> Image.Image:
    """Deterministically blend @img1 palette/lighting with @img2 layout into 1280x720."""
    style_fit = ImageOps.fit(style_img.convert("RGB"), (YT_WIDTH, YT_HEIGHT), method=Image.Resampling.LANCZOS)
    sketch_fit = ImageOps.fit(sketch_img.convert("RGB"), (YT_WIDTH, YT_HEIGHT), method=Image.Resampling.LANCZOS)

    s_arr = np.asarray(style_fit, dtype=np.float32)
    l_arr = np.asarray(sketch_fit, dtype=np.float32)

    # Blend style mood + layout contrast with radial center spotlight vignette
    yy, xx = np.mgrid[0:YT_HEIGHT, 0:YT_WIDTH]
    nx = (xx / (YT_WIDTH - 1)) * 2.0 - 1.0
    ny = (yy / (YT_HEIGHT - 1)) * 2.0 - 1.0
    vignette = np.clip(1.08 - 0.52 * (nx * nx + ny * ny), 0.28, 1.08)[..., None]

    mix = 0.58 if variant_idx % 2 == 0 else 0.48
    blended = np.clip((s_arr * mix + l_arr * (1.0 - mix)) * vignette, 0, 255).astype(np.uint8)
    canvas = Image.fromarray(blended, mode="RGB")

    draw = ImageDraw.Draw(canvas)
    x1, y1, x2, y2 = hook_rect
    box_x1 = int(round(x1 * YT_WIDTH))
    box_y1 = int(round(y1 * YT_HEIGHT))
    box_x2 = int(round(x2 * YT_WIDTH))
    box_y2 = int(round(y2 * YT_HEIGHT))
    cx = (box_x1 + box_x2) // 2
    cy = (box_y1 + box_y2) // 2

    # Dark backing strip inside hook_rect for high mobile legibility
    pad_y = max(6, (box_y2 - box_y1) // 10)
    draw.rounded_rectangle(
        (box_x1, box_y1, box_x2, box_y2),
        radius=10,
        fill=(14, 14, 18),
    )

    font_size = max(24, min(68, int((box_y2 - box_y1) * 0.52)))
    font = _load_font(font_size)
    text_str = to_latin_digits(hook_text)
    bbox = draw.textbbox((0, 0), text_str, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = cx - tw // 2
    ty = cy - th // 2 - pad_y // 2
    draw.text((tx, ty), text_str, fill=(255, 255, 255), font=font)

    accent_rgb = _hex_to_rgb(accent_color)
    underline_y = min(box_y2 - 6, ty + th + 10)
    draw.rectangle(
        (max(box_x1 + 12, tx), underline_y, min(box_x2 - 12, tx + tw), underline_y + 6),
        fill=accent_rgb,
    )
    return canvas


def _generate_nanobanana_thumbnail(
    style_bytes: bytes,
    style_mime: str,
    sketch_bytes: bytes,
    sketch_mime: str,
    prompt_text: str,
    *,
    model: str,
) -> Image.Image:
    """Invoke gemini-nano-banana-3 with ordered @img1/@img2 delimiters."""
    from google.genai import types

    client = get_genai_client()
    style_part = types.Part.from_bytes(data=style_bytes, mime_type=style_mime)
    sketch_part = types.Part.from_bytes(data=sketch_bytes, mime_type=sketch_mime)
    contents = build_multimodal_contents(style_part, sketch_part, prompt_text)

    cfg = _build_generate_content_config(
        types,
        thinking_level="LOW",
        image_size="2K",
        aspect_ratio="16:9",
        background="opaque",
        task=None,
        output_gcs_uri=None,
    )

    def _call() -> Any:
        return client.models.generate_content(model=model, contents=contents, config=cfg)

    resp = with_nanobanana_retry(_call)
    raw = _extract_image_bytes_from_generate_content(resp)
    if not raw:
        raise RuntimeError(f"Empty image payload from {model}")
    with Image.open(io.BytesIO(raw)) as im:
        return ImageOps.fit(im.convert("RGB"), (YT_WIDTH, YT_HEIGHT), method=Image.Resampling.LANCZOS)


def export_youtube_thumbnail(
    img: Image.Image,
    out_base: Path,
    *,
    debug_safe_zones: bool = False,
) -> dict[str, Any]:
    """Resize to 1280x720, emit optional safe-zone QA overlay, and step JPEG quality [94..76] <= 2MB."""
    fitted = ImageOps.fit(img.convert("RGB"), (YT_WIDTH, YT_HEIGHT), method=Image.Resampling.LANCZOS)
    out_base.parent.mkdir(parents=True, exist_ok=True)

    qa_path: Optional[Path] = None
    if debug_safe_zones:
        qa_img = fitted.convert("RGBA")
        overlay = Image.new("RGBA", (YT_WIDTH, YT_HEIGHT), (0, 0, 0, 0))
        odraw = ImageDraw.Draw(overlay)
        # 90% safe area guide
        odraw.rectangle((64, 36, 1216, 684), outline=(0, 255, 136, 230), width=3)
        # Bottom-right YouTube timestamp danger zone (x > 0.84, y > 0.84)
        dz_x1 = int(round(DANGER_ZONE_THRESHOLD * YT_WIDTH))
        dz_y1 = int(round(DANGER_ZONE_THRESHOLD * YT_HEIGHT))
        odraw.rectangle(
            (dz_x1, dz_y1, YT_WIDTH - 1, YT_HEIGHT - 1),
            fill=(255, 0, 0, 110),
            outline=(255, 51, 51, 255),
            width=3,
        )
        qa_comp = Image.alpha_composite(qa_img, overlay)
        qa_path = Path(f"{out_base}_safezone_qa.png")
        qa_comp.save(qa_path, format="PNG")

    for q in JPEG_QUALITY_LADDER:
        buf = io.BytesIO()
        try:
            fitted.save(
                buf,
                format="JPEG",
                quality=q,
                optimize=True,
                progressive=True,
                subsampling=0,  # 4:4:4 chroma subsampling
            )
        except OSError:
            # High-entropy images can overflow libjpeg's progressive/optimize buffer;
            # fall back to baseline 4:2:0 JPEG encoding at the same quality ladder step.
            buf = io.BytesIO()
            fitted.save(
                buf,
                format="JPEG",
                quality=q,
                optimize=False,
                progressive=False,
                subsampling=2,
            )
        raw = buf.getvalue()
        if len(raw) <= MAX_YT_BYTES:
            out_path = Path(f"{out_base}.jpg")
            out_path.write_bytes(raw)
            return {
                "path": str(out_path),
                "bytes": len(raw),
                "quality": q,
                "width": YT_WIDTH,
                "height": YT_HEIGHT,
                "qa_overlay_path": str(qa_path) if qa_path else None,
            }

    raise RuntimeError(f"Exceeded {MAX_YT_BYTES} byte YouTube thumbnail cap for {out_base}")


class MultimodalThumbgen(BaseTool):
    """Dual-input (@img1 style ref + @img2 layout sketch) YouTube 1280x720 thumbnail engine."""

    name = "multimodal_thumbgen"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "image_generation"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.HYBRID

    dependencies = ["python:PIL", "python:numpy"]
    install_instructions = (
        "pip install pillow numpy\n"
        "Optional: set GEMINI_API_KEY or GOOGLE_API_KEY to enable Nano Banana 3 multimodal conditioning."
    )

    capabilities = [
        "multimodal_style_sketch_conditioning",
        "youtube_safe_zone_validation",
        "jpeg_quality_ladder_2mb_cap",
        "safe_zone_qa_overlay",
    ]
    supports = {
        "img1_style_ref_delimiter": True,
        "img2_layout_sketch_delimiter": True,
        "youtube_danger_zone_guard": True,
        "dimensions": [YT_WIDTH, YT_HEIGHT],
        "max_bytes": MAX_YT_BYTES,
        "quality_ladder": list(JPEG_QUALITY_LADDER),
    }
    best_for = [
        "YouTube 1280x720 thumbnails combining @img1 lighting style with @img2 layout sketch",
        "Automated safe-zone enforcement avoiding the bottom-right timestamp badge",
    ]
    not_good_for = [
        "Transparent RGBA foreground cutouts (use nanobanana_core or parallax_site_builder)",
    ]

    input_schema = {
        "type": "object",
        "required": ["style_ref", "layout_sketch", "title"],
        "properties": {
            "style_ref": {"type": "string", "description": "@img1 style reference image path."},
            "layout_sketch": {"type": "string", "description": "@img2 layout sketch image path."},
            "title": {"type": "string", "description": "Video title."},
            "hook_text": {"type": "string", "description": "Optional explicit thumbnail hook text."},
            "hook_rect": {
                "type": "array",
                "description": "Normalized [x1, y1, x2, y2] placement box for hook text.",
            },
            "variants": {"type": "integer", "default": 1, "minimum": 1, "maximum": 8},
            "accent_color": {"type": "string", "default": "#D91E2A"},
            "output_dir": {"type": "string", "description": "Directory for output thumbnails."},
            "debug_safe_zones": {"type": "boolean", "default": False},
            "use_nanobanana": {"type": "boolean", "default": False},
            "offline_fallback": {"type": "boolean", "default": False},
            "strict_nanobanana": {"type": "boolean", "default": False},
            "model": {"type": "string", "default": NANOBANANA_MODEL},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2,
        ram_mb=512,
        vram_mb=0,
        disk_mb=100,
        network_required=False,
    )
    idempotency_key_fields = ["style_ref", "layout_sketch", "title", "hook_text", "hook_rect", "variants"]
    side_effects = [
        "writes 1280x720 JPEG thumbnails (<= 2,097,152 bytes) and optional *_safezone_qa.png overlays",
    ]

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        if bool(inputs.get("use_nanobanana")) and not bool(inputs.get("offline_fallback")) and has_google_credentials():
            return 0.04 * max(1, int(inputs.get("variants") or 1))
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        raw_style = inputs.get("style_ref") or inputs.get("style_ref_path")
        raw_sketch = inputs.get("layout_sketch") or inputs.get("layout_sketch_path")
        title = str(inputs.get("title") or "").strip()

        if not raw_style:
            return ToolResult(success=False, error="style_ref is required")
        if not raw_sketch:
            return ToolResult(success=False, error="layout_sketch is required")
        if not title:
            return ToolResult(success=False, error="title is required")

        style_path = Path(raw_style)
        sketch_path = Path(raw_sketch)
        if not style_path.is_file():
            return ToolResult(success=False, error=f"style_ref not found: {style_path}")
        if not sketch_path.is_file():
            return ToolResult(success=False, error=f"layout_sketch not found: {sketch_path}")

        try:
            hook_rect = normalize_hook_rect(inputs.get("hook_rect"))
        except ValueError as exc:
            return ToolResult(success=False, error=str(exc))

        danger_err = check_youtube_danger_zone(hook_rect)
        if danger_err:
            return ToolResult(success=False, error=danger_err)

        raw_out = inputs.get("output_dir") or inputs.get("output_path")
        output_dir = Path(raw_out) if raw_out else style_path.parent / "thumbnails"
        output_dir.mkdir(parents=True, exist_ok=True)

        variants = max(1, min(8, int(inputs.get("variants") or 1)))
        accent_color = str(inputs.get("accent_color") or "#D91E2A")
        hook_text = _distill_hook_text(title, inputs.get("hook_text"))
        debug_safe_zones = bool(inputs.get("debug_safe_zones", False))

        use_nanobanana = (
            bool(inputs.get("use_nanobanana", False))
            and not bool(inputs.get("offline_fallback", False))
            and has_google_credentials()
        )
        strict_nanobanana = bool(inputs.get("strict_nanobanana", False))
        model = str(inputs.get("model") or NANOBANANA_MODEL)

        with Image.open(style_path) as sim:
            style_img = sim.copy()
        with Image.open(sketch_path) as kim:
            sketch_img = kim.copy()

        style_bytes = style_path.read_bytes()
        sketch_bytes = sketch_path.read_bytes()
        style_mime = _mime_from_path(style_path)
        sketch_mime = _mime_from_path(sketch_path)

        exported_variants: list[dict[str, Any]] = []
        artifacts: list[str] = []
        used_nanobanana = False
        ordered_delimiters = [DELIM_STYLE_REF, DELIM_LAYOUT_SKETCH]

        for idx in range(variants):
            prompt_text = build_thumbgen_prompt(title, hook_text, accent_color, idx)
            # Always validate delimiter ordering contract
            _ = build_multimodal_contents(
                {"ref": "@img1", "mime_type": style_mime},
                {"ref": "@img2", "mime_type": sketch_mime},
                prompt_text,
            )

            thumb_img: Optional[Image.Image] = None
            if use_nanobanana:
                try:
                    thumb_img = _generate_nanobanana_thumbnail(
                        style_bytes,
                        style_mime,
                        sketch_bytes,
                        sketch_mime,
                        prompt_text,
                        model=model,
                    )
                    used_nanobanana = True
                except Exception as exc:
                    if strict_nanobanana:
                        return ToolResult(success=False, error=f"Nano Banana 3 thumbgen failed: {exc}")

            if thumb_img is None:
                thumb_img = _render_offline_thumbnail(
                    style_img,
                    sketch_img,
                    hook_text=hook_text,
                    hook_rect=hook_rect,
                    accent_color=accent_color,
                    variant_idx=idx,
                )

            out_base = output_dir / f"thumb_v{idx + 1:02d}"
            meta = export_youtube_thumbnail(thumb_img, out_base, debug_safe_zones=debug_safe_zones)
            exported_variants.append(meta)
            artifacts.append(meta["path"])
            if meta.get("qa_overlay_path"):
                artifacts.append(meta["qa_overlay_path"])

        elapsed = time.time() - started
        return ToolResult(
            success=True,
            data={
                "output_dir": str(output_dir),
                "title": to_latin_digits(title),
                "hook_text": hook_text,
                "hook_rect": list(hook_rect),
                "delimiter_order": ordered_delimiters,
                "dimensions": [YT_WIDTH, YT_HEIGHT],
                "max_bytes": MAX_YT_BYTES,
                "quality_ladder": list(JPEG_QUALITY_LADDER),
                "thumbnail_path": exported_variants[0]["path"] if exported_variants else None,
                "variants": exported_variants,
            },
            artifacts=artifacts,
            cost_usd=0.04 * len(exported_variants) if used_nanobanana else 0.0,
            duration_seconds=round(elapsed, 2),
            model=model if used_nanobanana else "deterministic-multimodal-thumbgen",
        )
