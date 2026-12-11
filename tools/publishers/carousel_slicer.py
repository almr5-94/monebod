"""Panoramic carousel slicer — slices N*1080 x 1350 artwork into slides + LinkedIn PDF.

Takes a seamless panoramic canvas (defaulting to 1080x1350 per slide) and slices
it into N exact 1080x1350 PNG and WebP slides in reading order, plus a multi-page
swipeable LinkedIn PDF carousel.
"""

from __future__ import annotations

import shutil
from datetime import datetime, timezone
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


DEFAULT_SLIDE_WIDTH = 1080
DEFAULT_SLIDE_HEIGHT = 1350


class CarouselSlicer(BaseTool):
    name = "carousel_slicer"
    version = "0.1.0"
    tier = ToolTier.PUBLISH
    capability = "publishing"
    provider = "local"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["python:PIL"]
    install_instructions = "Install Pillow (`pip install pillow`) to slice carousel panoramas."

    agent_skills = []
    capabilities = ["slice_panorama", "export_carousel_slides", "export_linkedin_pdf"]
    supports = {
        "local_offline": True,
        "free": True,
        "formats": ["png", "webp", "pdf"],
    }
    best_for = [
        "slicing N*1080 x 1350 panoramic artwork into exact 1080x1350 Instagram/LinkedIn slides",
        "building a multi-page swipeable LinkedIn PDF carousel from panoramic art",
    ]
    not_good_for = [
        "generating artwork or typesetting text (use image tools and page_render first)",
    ]

    input_schema = {
        "type": "object",
        "required": ["image_path"],
        "properties": {
            "image_path": {
                "type": "string",
                "description": "Path to the panoramic artwork (ideally N*1080 x 1350 px).",
            },
            "slices": {
                "type": "integer",
                "minimum": 1,
                "description": "Number of vertical slices N. Inferred from image_width / slide_width if omitted.",
            },
            "output_dir": {
                "type": "string",
                "description": "Output directory for PNG/WebP slides and carousel.pdf.",
            },
            "slide_width": {
                "type": "integer",
                "default": DEFAULT_SLIDE_WIDTH,
                "minimum": 1,
            },
            "slide_height": {
                "type": "integer",
                "default": DEFAULT_SLIDE_HEIGHT,
                "minimum": 1,
            },
            "formats": {
                "type": "array",
                "items": {"type": "string", "enum": ["png", "webp"]},
                "default": ["png", "webp"],
                "description": "Raster slide formats to emit.",
            },
            "format": {
                "type": "string",
                "enum": ["png", "webp", "both"],
                "description": "Shorthand format selector ('png', 'webp', or 'both').",
            },
            "generate_pdf": {
                "type": "boolean",
                "default": True,
                "description": "Whether to emit a swipeable multi-page LinkedIn PDF carousel.",
            },
            "pdf": {
                "type": "boolean",
                "description": "Alias for generate_pdf.",
            },
            "pdf_filename": {
                "type": "string",
                "default": "carousel.pdf",
            },
            "pdf_dpi": {
                "type": "number",
                "default": 150.0,
            },
            "strict_dimensions": {
                "type": "boolean",
                "default": False,
                "description": "Fail instead of resizing when source dimensions differ from (N*slide_width, slide_height).",
            },
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "output_dir": {"type": "string"},
            "slide_count": {"type": "integer"},
            "slide_size": {"type": "object"},
            "slides": {"type": "array", "items": {"type": "object"}},
            "png_paths": {"type": "array", "items": {"type": "string"}},
            "webp_paths": {"type": "array", "items": {"type": "string"}},
            "pdf_path": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=50, network_required=False
    )
    side_effects = ["writes sliced PNG/WebP slide images and carousel.pdf to output_dir"]
    user_visible_verification = [
        "Inspect each slide PNG/WebP for exact 1080x1350 dimensions and clean seam alignment",
        "Open carousel.pdf and confirm N swipeable pages in reading order",
    ]

    @staticmethod
    def _archive_if_exists(target: Path, components_dir: Path) -> None:
        """Archive an existing media file under components/ rather than deleting it."""
        if not target.is_file():
            return
        components_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        archived = components_dir / f"{target.stem}.{stamp}{target.suffix}"
        counter = 1
        while archived.exists():
            archived = components_dir / f"{target.stem}.{stamp}_{counter}{target.suffix}"
            counter += 1
        shutil.move(str(target), str(archived))

    @staticmethod
    def _resolve_formats(inputs: dict[str, Any]) -> list[str]:
        fmt_single = inputs.get("format")
        if fmt_single:
            fmt_single = str(fmt_single).lower().strip()
            if fmt_single == "both":
                return ["png", "webp"]
            if fmt_single in ("png", "webp"):
                return [fmt_single]
            raise ValueError(f"Unsupported format: {fmt_single}")
        fmts = inputs.get("formats")
        if fmts is None:
            return ["png", "webp"]
        out: list[str] = []
        for item in fmts:
            norm = str(item).lower().strip()
            if norm not in ("png", "webp"):
                raise ValueError(f"Unsupported slide format: {item}")
            if norm not in out:
                out.append(norm)
        if not out:
            raise ValueError("formats must contain at least one of 'png' or 'webp'")
        return out

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        from PIL import Image

        image_path = Path(inputs["image_path"]).expanduser()
        if not image_path.is_file():
            return ToolResult(success=False, error=f"image_path not found: {image_path}")

        slide_w = int(inputs.get("slide_width", DEFAULT_SLIDE_WIDTH))
        slide_h = int(inputs.get("slide_height", DEFAULT_SLIDE_HEIGHT))
        if slide_w <= 0 or slide_h <= 0:
            return ToolResult(success=False, error="slide_width and slide_height must be positive")

        try:
            formats = self._resolve_formats(inputs)
        except ValueError as exc:
            return ToolResult(success=False, error=str(exc))

        generate_pdf = bool(
            inputs["pdf"] if "pdf" in inputs else inputs.get("generate_pdf", True)
        )
        strict_dimensions = bool(inputs.get("strict_dimensions", False))
        pdf_filename = str(inputs.get("pdf_filename") or "carousel.pdf")
        pdf_dpi = float(inputs.get("pdf_dpi", 150.0))

        output_dir = (
            Path(inputs["output_dir"]).expanduser()
            if inputs.get("output_dir")
            else image_path.parent / f"carousel_{image_path.stem}"
        )
        output_dir.mkdir(parents=True, exist_ok=True)
        components_dir = output_dir / "components"

        with Image.open(image_path) as src:
            src.load()
            src_w, src_h = src.size

            slices_raw = inputs.get("slices")
            if slices_raw is not None:
                slices = int(slices_raw)
            elif src_w >= slide_w and src_w % slide_w == 0:
                slices = src_w // slide_w
            else:
                return ToolResult(
                    success=False,
                    error=(
                        f"Cannot infer slices from image width {src_w} with slide_width={slide_w}; "
                        "pass 'slices' explicitly."
                    ),
                )

            if slices < 1:
                return ToolResult(success=False, error="slices must be >= 1")

            expected_w = slices * slide_w
            if (src_w, src_h) != (expected_w, slide_h):
                if strict_dimensions:
                    return ToolResult(
                        success=False,
                        error=(
                            f"Expected panorama dimensions {expected_w}x{slide_h} for {slices} slices, "
                            f"got {src_w}x{src_h}"
                        ),
                    )
                canvas = src.resize((expected_w, slide_h), Image.Resampling.LANCZOS)
            else:
                canvas = src.copy()

        slides_meta: list[dict[str, Any]] = []
        png_paths: list[str] = []
        webp_paths: list[str] = []
        rgb_pages: list[Any] = []
        artifacts: list[str] = []

        try:
            for idx in range(slices):
                x0 = idx * slide_w
                x1 = x0 + slide_w
                crop = canvas.crop((x0, 0, x1, slide_h))
                slide_num = idx + 1
                stem = f"slide_{slide_num:02d}"

                entry: dict[str, Any] = {
                    "index": slide_num,
                    "width": slide_w,
                    "height": slide_h,
                    "slice_bbox": [x0, 0, x1, slide_h],
                }

                if "png" in formats:
                    png_out = output_dir / f"{stem}.png"
                    self._archive_if_exists(png_out, components_dir)
                    crop.save(png_out, format="PNG")
                    png_paths.append(str(png_out))
                    artifacts.append(str(png_out))
                    entry["png_path"] = str(png_out)
                    entry.setdefault("path", str(png_out))

                if "webp" in formats:
                    webp_out = output_dir / f"{stem}.webp"
                    self._archive_if_exists(webp_out, components_dir)
                    crop.save(webp_out, format="WEBP", quality=92, method=4)
                    webp_paths.append(str(webp_out))
                    artifacts.append(str(webp_out))
                    entry["webp_path"] = str(webp_out)
                    entry.setdefault("path", str(webp_out))

                if generate_pdf:
                    rgb_pages.append(crop.convert("RGB"))

                slides_meta.append(entry)
        finally:
            canvas.close()

        pdf_path_str: str | None = None
        if generate_pdf and rgb_pages:
            pdf_out = output_dir / pdf_filename
            self._archive_if_exists(pdf_out, components_dir)
            try:
                rgb_pages[0].save(
                    pdf_out,
                    format="PDF",
                    resolution=pdf_dpi,
                    save_all=True,
                    append_images=rgb_pages[1:],
                )
            finally:
                for page in rgb_pages:
                    page.close()
            pdf_path_str = str(pdf_out)
            artifacts.append(pdf_path_str)

        data: dict[str, Any] = {
            "output_dir": str(output_dir),
            "slide_count": slices,
            "slide_size": {"width_px": slide_w, "height_px": slide_h},
            "slides": slides_meta,
            "slide_paths": png_paths or webp_paths,
            "png_paths": png_paths,
            "webp_paths": webp_paths,
            "pdf_path": pdf_path_str,
        }

        return ToolResult(
            success=True,
            data=data,
            artifacts=artifacts,
        )
