"""Sprite Hop: 4-frame transparent RGBA sprite sheet & TexturePacker atlas builder."""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import time
from typing import Any, Literal

import numpy as np
from PIL import Image, ImageDraw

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

SpriteView = Literal["platformer", "isometric", "top-down"]
PoseId = Literal["idle", "walk_1", "walk_2", "action"]

CELL_SIZE = 256
PADDING = 16
FOOT_Y = CELL_SIZE - 14  # 242
JUMP_LIFT_PX = 14
ALPHA_THRESHOLD = 12
DEFAULT_MODEL = "gemini-nano-banana-3"

VIEW_PROMPTS: dict[SpriteView, str] = {
    "platformer": (
        "2D side-scroller platformer view, strictly facing right, "
        "orthographic camera, no floor or shadow."
    ),
    "isometric": (
        "30-degree isometric 2.5D RPG view, facing front-right diagonal, "
        "orthographic camera, no ground tile or shadow."
    ),
    "top-down": (
        "3/4 top-down 2D adventure view, slight overhead angle showing "
        "top and front, no ground shadow."
    ),
}


@dataclass(frozen=True)
class FrameSpec:
    """Definition of one sprite animation pose."""

    id: PoseId
    label: str
    pose: str
    airborne: bool


def _build_frame_specs(action: str) -> list[FrameSpec]:
    act = (action or "").strip() or "Jump"
    return [
        FrameSpec(
            id="idle",
            label="Idle",
            pose="Neutral relaxed standing idle pose, balanced stance, calm expression.",
            airborne=False,
        ),
        FrameSpec(
            id="walk_1",
            label="Walk 1",
            pose="Walk stride A: front limb forward, rear limb pushing off, slight lean.",
            airborne=False,
        ),
        FrameSpec(
            id="walk_2",
            label="Walk 2",
            pose=(
                "Walk stride B (opposite to Walk 1): opposite limb forward, "
                "slight mid-step lift."
            ),
            airborne=False,
        ),
        FrameSpec(
            id="action",
            label=act,
            pose=f'Dynamic "{act}" action pose, energetic expressive silhouette distinct from walk.',
            airborne="jump" in act.lower(),
        ),
    ]


def _clamp_u8(val: float) -> int:
    return max(0, min(255, int(round(val))))


def _scale_rgb(rgb: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return (_clamp_u8(rgb[0] * factor), _clamp_u8(rgb[1] * factor), _clamp_u8(rgb[2] * factor))


def _blend_rgb(
    a: tuple[int, int, int], b: tuple[int, int, int], t: float
) -> tuple[int, int, int]:
    return (
        _clamp_u8(a[0] + (b[0] - a[0]) * t),
        _clamp_u8(a[1] + (b[1] - a[1]) * t),
        _clamp_u8(a[2] + (b[2] - a[2]) * t),
    )


def _rgb_distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _extract_palette(ref_image: Image.Image) -> dict[str, tuple[int, int, int, int]]:
    """Derive a deterministic high-contrast shading palette from reference_image."""
    rgba = ref_image.convert("RGBA")
    thumb = rgba.resize((64, 64), Image.Resampling.BILINEAR)
    arr = np.asarray(thumb, dtype=np.uint8)
    fg_mask = arr[:, :, 3] >= ALPHA_THRESHOLD
    pixels = arr[fg_mask][:, :3] if np.any(fg_mask) else arr[:, :, :3].reshape(-1, 3)

    if len(pixels) == 0:
        primary = (96, 168, 224)
        secondary = (236, 152, 72)
    else:
        sample_img = Image.fromarray(
            pixels[: min(len(pixels), 4096)].reshape(-1, 1, 3), mode="RGB"
        )
        quant = sample_img.quantize(colors=6, method=Image.Quantize.MEDIANCUT)
        raw_pal = quant.getpalette() or []
        counts = sorted(quant.getcolors() or [(1, 0)], key=lambda x: x[0], reverse=True)
        candidates: list[tuple[int, int, int]] = []
        for _, idx in counts:
            base = idx * 3
            if base + 2 < len(raw_pal):
                candidates.append((raw_pal[base], raw_pal[base + 1], raw_pal[base + 2]))
        if not candidates:
            mean_rgb = tuple(int(v) for v in pixels.mean(axis=0))
            candidates = [(mean_rgb[0], mean_rgb[1], mean_rgb[2])]

        primary = candidates[0]
        # Ensure primary isn't pure near-black or near-white so shading reads cleanly.
        lum = 0.299 * primary[0] + 0.587 * primary[1] + 0.114 * primary[2]
        if lum < 38:
            primary = _blend_rgb(primary, (110, 140, 190), 0.55)
        elif lum > 232:
            primary = _blend_rgb(primary, (160, 185, 215), 0.35)

        secondary = candidates[0]
        best_dist = -1.0
        for cand in candidates[1:]:
            d = _rgb_distance(primary, cand)
            if d > best_dist:
                best_dist = d
                secondary = cand
        if best_dist < 42.0:
            # Synthesize a crisp complementary accent when reference is monochrome.
            secondary = (
                _clamp_u8(255 - primary[0] * 0.75),
                _clamp_u8(min(240, primary[2] + 65)),
                _clamp_u8(max(45, 230 - primary[1] * 0.65)),
            )

    highlight = _blend_rgb(primary, (255, 255, 255), 0.42)
    shadow = _scale_rgb(primary, 0.56)
    outline = (22, 24, 34)
    eye = (248, 250, 255)
    pupil = (20, 24, 34)

    return {
        "primary": (*primary, 255),
        "secondary": (*secondary, 255),
        "highlight": (*highlight, 255),
        "shadow": (*shadow, 255),
        "outline": (*outline, 255),
        "eye": (*eye, 255),
        "pupil": (*pupil, 255),
    }


def _draw_capsule(
    draw: ImageDraw.ImageDraw,
    p0: tuple[float, float],
    p1: tuple[float, float],
    radius: float,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int],
    stroke: int = 6,
) -> None:
    """Draw a rounded limb/capsule with a crisp dark outline."""
    x0, y0 = p0
    x1, y1 = p1
    draw.line([(x0, y0), (x1, y1)], fill=outline, width=int(radius * 2 + stroke * 2))
    r_out = radius + stroke
    draw.ellipse([x0 - r_out, y0 - r_out, x0 + r_out, y0 + r_out], fill=outline)
    draw.ellipse([x1 - r_out, y1 - r_out, x1 + r_out, y1 + r_out], fill=outline)

    draw.line([(x0, y0), (x1, y1)], fill=fill, width=int(radius * 2))
    draw.ellipse([x0 - radius, y0 - radius, x0 + radius, y0 + radius], fill=fill)
    draw.ellipse([x1 - radius, y1 - radius, x1 + radius, y1 + radius], fill=fill)


def _render_offline_frame(
    palette: dict[str, tuple[int, int, int, int]],
    view: SpriteView,
    spec: FrameSpec,
    action_name: str,
) -> bytes:
    """Generate a deterministic, shaded RGBA character pose at 2x then downsample."""
    from io import BytesIO

    scale = 2
    size = CELL_SIZE * scale  # 512x512
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    outline = palette["outline"]
    primary = palette["primary"]
    secondary = palette["secondary"]
    highlight = palette["highlight"]
    shadow = palette["shadow"]
    eye = palette["eye"]
    pupil = palette["pupil"]

    # Pose kinematics in 512x512 space (char height ~310px, strictly inside [80..456])
    cx = 256.0
    hip_y = 338.0
    torso_dx = 0.0
    torso_dy = 0.0
    front_foot = (cx + 22, 434.0)
    rear_foot = (cx - 26, 434.0)
    front_hand = (cx + 52, 326.0)
    rear_hand = (cx - 48, 326.0)
    body_squash_x = 1.0
    body_squash_y = 1.0

    if spec.id == "walk_1":
        torso_dx = 6.0
        torso_dy = -4.0
        front_foot = (cx + 58, 430.0)
        rear_foot = (cx - 56, 436.0)
        front_hand = (cx - 38, 332.0)
        rear_hand = (cx + 62, 306.0)
    elif spec.id == "walk_2":
        torso_dx = 2.0
        torso_dy = -8.0
        front_foot = (cx - 44, 434.0)
        rear_foot = (cx + 52, 418.0)
        front_hand = (cx + 66, 312.0)
        rear_hand = (cx - 46, 330.0)
    elif spec.id == "action":
        if "jump" in action_name.lower():
            torso_dx = 8.0
            torso_dy = -10.0
            body_squash_x = 0.96
            body_squash_y = 1.02
            front_foot = (cx + 46, 376.0)
            rear_foot = (cx - 44, 384.0)
            front_hand = (cx + 76, 250.0)
            rear_hand = (cx - 66, 256.0)
        else:
            # Lunge / strike / dash action pose
            torso_dx = 18.0
            torso_dy = 6.0
            body_squash_x = 1.06
            body_squash_y = 0.95
            front_foot = (cx + 76, 434.0)
            rear_foot = (cx - 70, 434.0)
            front_hand = (cx + 112, 276.0)
            rear_hand = (cx - 64, 308.0)

    # View projection adjustments
    if view == "isometric":
        front_foot = (front_foot[0] + 6, front_foot[1] + 6)
        rear_foot = (rear_foot[0] - 8, rear_foot[1] - 8)
    elif view == "top-down":
        hip_y -= 10.0
        body_squash_x *= 1.08
        body_squash_y *= 0.86
        front_foot = (front_foot[0], min(434.0, front_foot[1] - 12.0))
        rear_foot = (rear_foot[0], min(434.0, rear_foot[1] - 18.0))

    hip_x = cx + torso_dx * 0.4
    shoulder_x = cx + torso_dx
    shoulder_y = hip_y - 68.0 * body_squash_y + torso_dy
    head_cx = shoulder_x + (10.0 if view == "platformer" else 4.0)
    head_cy = shoulder_y - 64.0 * body_squash_y

    # 1. Rear arm & rear leg (shadowed for depth separation)
    _draw_capsule(draw, (shoulder_x - 16, shoulder_y + 8), rear_hand, 12, shadow, outline)
    _draw_capsule(draw, (hip_x - 14, hip_y), rear_foot, 15, shadow, outline)

    # 2. Action motion crest / cape accent on action frame
    if spec.id == "action":
        crest_pts = [
            (shoulder_x - 36, shoulder_y + 4),
            (shoulder_x - 94, shoulder_y + 38),
            (shoulder_x - 56, hip_y + 18),
        ]
        draw.polygon(crest_pts, fill=secondary, outline=outline, width=6)

    # 3. Torso (outlined + shaded + accent sash)
    tw = 52.0 * body_squash_x
    th = 54.0 * body_squash_y
    tx0, ty0 = shoulder_x - tw, shoulder_y - 8
    tx1, ty1 = shoulder_x + tw, hip_y + 14
    draw.rounded_rectangle([tx0 - 6, ty0 - 6, tx1 + 6, ty1 + 6], radius=34, fill=outline)
    draw.rounded_rectangle([tx0, ty0, tx1, ty1], radius=30, fill=primary)
    # Shadow bottom-left of torso
    draw.rounded_rectangle(
        [tx0 + 2, ty0 + th * 0.45, tx1 - 12, ty1 - 2], radius=20, fill=shadow
    )
    # Accent belt / scarf band
    draw.rounded_rectangle(
        [tx0 + 4, ty0 + th * 0.25, tx1 - 4, ty0 + th * 0.50],
        radius=12,
        fill=secondary,
        outline=outline,
        width=4,
    )

    # 4. Front leg (primary color)
    _draw_capsule(draw, (hip_x + 14, hip_y), front_foot, 15, primary, outline)
    # Boot tip highlight
    draw.ellipse(
        [front_foot[0] - 10, front_foot[1] - 8, front_foot[0] + 18, front_foot[1] + 12],
        fill=secondary,
        outline=outline,
        width=5,
    )

    # 5. Head / crest
    hr_x = 58.0 * body_squash_x
    hr_y = 54.0 * body_squash_y
    hx0, hy0 = head_cx - hr_x, head_cy - hr_y
    hx1, hy1 = head_cx + hr_x, head_cy + hr_y
    draw.ellipse([hx0 - 6, hy0 - 6, hx1 + 6, hy1 + 6], fill=outline)
    draw.ellipse([hx0, hy0, hx1, hy1], fill=primary)
    # Specular top-right highlight
    draw.ellipse(
        [head_cx - hr_x * 0.35, head_cy - hr_y * 0.78, head_cx + hr_x * 0.55, head_cy - hr_y * 0.15],
        fill=highlight,
    )
    # Crest / hood fin
    fin_pts = [
        (head_cx - 18, hy0 + 4),
        (head_cx - 52, hy0 - 24),
        (head_cx + 12, hy0 - 6),
    ]
    draw.polygon(fin_pts, fill=secondary, outline=outline, width=6)

    # 6. Eyes oriented per camera view
    if view == "platformer":
        ex, ey = head_cx + hr_x * 0.42, head_cy - 4
        draw.ellipse([ex - 13, ey - 15, ex + 13, ey + 15], fill=eye, outline=outline, width=4)
        draw.ellipse([ex - 2, ey - 7, ex + 9, ey + 7], fill=pupil)
    elif view == "isometric":
        for offset_x, r_eye in ((10, 10), (36, 9)):
            ex, ey = head_cx + offset_x, head_cy + 4
            draw.ellipse([ex - r_eye, ey - 12, ex + r_eye, ey + 12], fill=eye, outline=outline, width=4)
            draw.ellipse([ex - 2, ey - 5, ex + 6, ey + 5], fill=pupil)
    else:  # top-down
        for offset_x in (-18, 18):
            ex, ey = head_cx + offset_x, head_cy + 18
            draw.ellipse([ex - 10, ey - 10, ex + 10, ey + 10], fill=eye, outline=outline, width=4)
            draw.ellipse([ex - 4, ey - 3, ex + 4, ey + 5], fill=pupil)

    # 7. Front arm (highlight/primary)
    _draw_capsule(draw, (shoulder_x + 18, shoulder_y + 10), front_hand, 12, highlight, outline)

    downsampled = canvas.resize((CELL_SIZE, CELL_SIZE), Image.Resampling.LANCZOS)
    buf = BytesIO()
    downsampled.save(buf, format="PNG")
    return buf.getvalue()


def _generate_frame_nano_banana(
    client: Any,
    ref_b64: str,
    ref_mime: str,
    view: SpriteView,
    spec: FrameSpec,
    model: str,
) -> bytes:
    """Invoke a single Nano Banana 3 transparent-RGBA character frame call."""
    prompt = " ".join(
        [
            "Single isolated 2D game character sprite faithful to reference photo; "
            "identical identity, palette, and proportions.",
            VIEW_PROMPTS[view],
            f"Frame ({spec.label}): {spec.pose}",
            "Crisp edges, full character with margin, pure transparent RGBA (alpha=0), "
            "NO shadow, NO pedestal, NO text.",
        ]
    )

    is_real = hasattr(client, "_api_client")
    resp_fmt = (
        {"type": "image", "mime_type": "image/png"}
        if is_real
        else {"background": "transparent", "mime_type": "image/png"}
    )
    res = client.interactions.create(
        model=model,
        input=[
            {"type": "image", "mime_type": ref_mime, "data": ref_b64},
            {"type": "text", "text": prompt},
        ],
        response_modalities=["image"],
        response_format=resp_fmt,
        generation_config={
            "thinking_level": "minimal",
            "image_config": {"aspect_ratio": "1:1", "image_size": "1K"},
        },
    )

    outputs = getattr(res, "outputs", None)
    if outputs is None and isinstance(res, dict):
        outputs = res.get("outputs", [])

    for out in outputs or []:
        out_type = out.get("type") if isinstance(out, dict) else getattr(out, "type", None)
        out_data = out.get("data") if isinstance(out, dict) else getattr(out, "data", None)
        if out_type == "image" and out_data:
            if isinstance(out_data, (bytes, bytearray)):
                return bytes(out_data)
            return base64.b64decode(out_data)

    oi = res.get("output_image") if isinstance(res, dict) else getattr(res, "output_image", None)
    if oi is None and hasattr(res, "model_dump"):
        try:
            oi = res.model_dump().get("output_image")
        except Exception:
            oi = None
    if isinstance(oi, dict) and oi.get("data"):
        raw = oi["data"]
        return bytes(raw) if isinstance(raw, (bytes, bytearray)) else base64.b64decode(raw)
    if oi is not None and getattr(oi, "data", None):
        raw = oi.data
        return bytes(raw) if isinstance(raw, (bytes, bytearray)) else base64.b64decode(raw)

    raise RuntimeError(f"Missing image output for frame {spec.id}")


def _generate_frames_parallel(
    api_key: str,
    ref_bytes: bytes,
    ref_mime: str,
    view: SpriteView,
    specs: list[FrameSpec],
    model: str,
) -> list[bytes]:
    """Generate all 4 sprite frames concurrently via Nano Banana 3."""
    from google import genai

    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    ref_b64 = base64.b64encode(ref_bytes).decode("ascii")

    with ThreadPoolExecutor(max_workers=len(specs)) as pool:
        futures = [
            pool.submit(
                _generate_frame_nano_banana,
                client,
                ref_b64,
                ref_mime,
                view,
                spec,
                model,
            )
            for spec in specs
        ]
        return [fut.result() for fut in futures]


def _verify_and_clean_frame(raw_png: bytes, spec: FrameSpec) -> dict[str, Any]:
    """Zero alpha < 12 haze, verify RGBA bounds, and extract tight trimBox."""
    from io import BytesIO

    with Image.open(BytesIO(raw_png)) as opened:
        orig_channels = len(opened.getbands())
        has_alpha = "A" in opened.mode or orig_channels == 4
        rgba = opened.convert("RGBA")

    arr = np.array(rgba, dtype=np.uint8, copy=True)
    height, width, _ = arr.shape

    # If the model returned an opaque backdrop without alpha channel transparency,
    # key out pixels closely matching the 4-corner median color.
    if float((arr[:, :, 3] >= ALPHA_THRESHOLD).mean()) > 0.94:
        corners = np.array([
            arr[2, 2, :3], arr[2, -3, :3], arr[-3, 2, :3], arr[-3, -3, :3],
            arr[0, width // 2, :3], arr[-1, width // 2, :3],
        ], dtype=np.float32)
        bg = np.median(corners, axis=0)
        dist = np.linalg.norm(arr[:, :, :3].astype(np.float32) - bg[None, None, :], axis=2)
        arr[dist < 22.0, 3] = 0

    haze_mask = arr[:, :, 3] < ALPHA_THRESHOLD
    arr[haze_mask] = 0

    opaque_mask = arr[:, :, 3] >= ALPHA_THRESHOLD
    ys, xs = np.where(opaque_mask)
    if len(xs) == 0 or len(ys) == 0:
        raise ValueError(f"Frame {spec.id} is completely transparent after alpha cleanup.")

    min_x, max_x = int(xs.min()), int(xs.max())
    min_y, max_y = int(ys.min()), int(ys.max())
    opaque_count = int(len(xs))

    border_mask = np.zeros((height, width), dtype=bool)
    border_mask[0, :] = True
    border_mask[-1, :] = True
    border_mask[:, 0] = True
    border_mask[:, -1] = True
    border_leaks = int(np.count_nonzero(opaque_mask & border_mask))

    cleaned_img = Image.fromarray(arr, mode="RGBA")
    trim_box = {
        "left": min_x,
        "top": min_y,
        "width": max_x - min_x + 1,
        "height": max_y - min_y + 1,
    }

    return {
        "spec": spec,
        "image": cleaned_img,
        "trimBox": trim_box,
        "qa": {
            "frameId": spec.id,
            "channels": orig_channels,
            "hasAlpha": has_alpha,
            "opaquePixelRatio": round(opaque_count / (width * height), 4),
            "borderLeakPixels": border_leaks,
            "trimBox": trim_box,
        },
    }


def _infer_mime(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in (".jpg", ".jpeg"):
        return "image/jpeg"
    if ext == ".webp":
        return "image/webp"
    return "image/png"


class SpriteSheetBuilder(BaseTool):
    """Build a 1024x256 RGBA8888 4-pose sprite sheet and TexturePacker JSON atlas."""

    name = "sprite_sheet_builder"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "game_assets"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.HYBRID
    dependencies: list[str] = ["python:PIL", "python:numpy"]
    install_instructions = "Requires Pillow and numpy (plus optional GEMINI_API_KEY for Nano Banana 3)."
    agent_skills: list[str] = []

    capabilities = [
        "sprite_sheet_generation",
        "rgba_alpha_cleanup",
        "texturepacker_atlas_export",
        "multi_pose_character_sprites",
    ]
    supports = {
        "views": list(VIEW_PROMPTS.keys()),
        "transparent_rgba": True,
        "texturepacker_json_hash": True,
        "offline_fallback": True,
    }
    best_for = [
        "Converting a character reference photo into a 4-frame 1024x256 RGBA sprite strip",
        "Deterministic offline palette-derived sprite sheet prototyping",
    ]
    not_good_for = [
        "Skeletal bone-rigged spine animations",
        "High-frame-count cinematic sprite sheets (>4 poses per sheet)",
    ]
    input_schema = {
        "type": "object",
        "required": ["reference_image"],
        "properties": {
            "reference_image": {
                "type": "string",
                "description": "Path to the character reference image (PNG/JPEG/WEBP).",
            },
            "view": {
                "type": "string",
                "enum": ["platformer", "isometric", "top-down"],
                "default": "platformer",
            },
            "action": {
                "type": "string",
                "default": "Jump",
                "description": "Action pose label (jump triggers 14px airborne lift).",
            },
            "output_dir": {
                "type": "string",
                "description": "Directory to write sheet.png, atlas.json, and frames/.",
            },
            "offline_fallback": {
                "type": "boolean",
                "default": False,
                "description": "Force deterministic palette-derived sprite generator.",
            },
            "api_key": {
                "type": "string",
                "description": "Optional Gemini API key overriding GEMINI_API_KEY.",
            },
            "model": {
                "type": "string",
                "default": DEFAULT_MODEL,
            },
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "sheet_path": {"type": "string"},
            "atlas_path": {"type": "string"},
            "frame_paths": {"type": "array", "items": {"type": "string"}},
            "qa_report": {"type": "array"},
            "mode": {"type": "string"},
        },
    }
    artifact_schema = {"artifact": "sprite_sheet"}
    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=1024, vram_mb=0, disk_mb=50, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=1, backoff_seconds=1.0)
    idempotency_key_fields = ["reference_image", "view", "action", "offline_fallback"]
    side_effects = ["writes sheet.png, atlas.json, and 4 frame PNGs to output_dir"]

    def get_status(self) -> ToolStatus:
        try:
            self.check_dependencies()
            return ToolStatus.AVAILABLE
        except Exception:
            return ToolStatus.UNAVAILABLE

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        ref_raw = inputs.get("reference_image") or inputs.get("reference_image_path")
        if not ref_raw:
            return ToolResult(success=False, error="Missing required input: reference_image")

        ref_path = Path(str(ref_raw)).expanduser().resolve()
        if not ref_path.is_file():
            return ToolResult(success=False, error=f"Reference image not found: {ref_path}")

        view = str(inputs.get("view") or "platformer")
        if view not in VIEW_PROMPTS:
            return ToolResult(
                success=False,
                error=f"Invalid view {view!r}; expected one of {list(VIEW_PROMPTS.keys())}",
            )

        action = str(inputs.get("action") or "Jump").strip() or "Jump"
        out_dir_raw = inputs.get("output_dir") or inputs.get("output_path")
        out_dir = (
            Path(str(out_dir_raw)).expanduser().resolve()
            if out_dir_raw
            else ref_path.parent / f"{ref_path.stem}_sprites"
        )
        frames_dir = out_dir / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)

        offline_requested = bool(inputs.get("offline_fallback", False))
        api_key = str(inputs.get("api_key") or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
        model = str(inputs.get("model") or DEFAULT_MODEL)

        specs = _build_frame_specs(action)

        # Stage 1: Pose generation (parallel Nano Banana 3 or deterministic offline fallback)
        if not offline_requested and api_key:
            mode = "nano_banana_3"
            try:
                raw_frames = _generate_frames_parallel(
                    api_key=api_key,
                    ref_bytes=ref_path.read_bytes(),
                    ref_mime=_infer_mime(ref_path),
                    view=view,  # type: ignore[arg-type]
                    specs=specs,
                    model=model,
                )
            except Exception as exc:
                return ToolResult(
                    success=False,
                    error=f"Nano Banana 3 sprite generation failed: {exc}",
                    duration_seconds=round(time.time() - started, 2),
                )
        else:
            mode = "offline_fallback"
            with Image.open(ref_path) as ref_img:
                palette = _extract_palette(ref_img)
            raw_frames = [
                _render_offline_frame(palette, view, spec, action)  # type: ignore[arg-type]
                for spec in specs
            ]

        # Stage 2: Alpha verification & tight bounding-box extraction
        try:
            verified = [
                _verify_and_clean_frame(raw_png, spec)
                for raw_png, spec in zip(raw_frames, specs)
            ]
        except Exception as exc:
            return ToolResult(
                success=False,
                error=f"Sprite alpha verification failed: {exc}",
                duration_seconds=round(time.time() - started, 2),
            )

        # Stage 3: Unified scale normalization across all 4 frames
        max_dim = max(
            max(v["trimBox"]["width"], v["trimBox"]["height"]) for v in verified
        )
        scale = (CELL_SIZE - PADDING * 2) / max_dim

        cell_images: list[Image.Image] = []
        frame_paths: list[str] = []
        atlas_frames: dict[str, Any] = {}
        pivot_y = FOOT_Y / CELL_SIZE

        for idx, item in enumerate(verified):
            spec: FrameSpec = item["spec"]
            trim = item["trimBox"]
            cleaned_img: Image.Image = item["image"]

            sw = max(1, round(trim["width"] * scale))
            sh = max(1, round(trim["height"] * scale))
            cropped = cleaned_img.crop(
                (
                    trim["left"],
                    trim["top"],
                    trim["left"] + trim["width"],
                    trim["top"] + trim["height"],
                )
            ).resize((sw, sh), Image.Resampling.LANCZOS)

            ox = (CELL_SIZE - sw) // 2
            foot_target = (FOOT_Y - JUMP_LIFT_PX) if spec.airborne else FOOT_Y
            oy = max(PADDING, min(CELL_SIZE - sh, foot_target - sh))

            cell = Image.new("RGBA", (CELL_SIZE, CELL_SIZE), (0, 0, 0, 0))
            cell.paste(cropped, (ox, oy), cropped)

            frame_path = frames_dir / f"{spec.id}.png"
            cell.save(frame_path, format="PNG")
            frame_paths.append(str(frame_path))
            cell_images.append(cell)

            atlas_frames[f"{spec.id}.png"] = {
                "frame": {"x": idx * CELL_SIZE, "y": 0, "w": CELL_SIZE, "h": CELL_SIZE},
                "rotated": False,
                "trimmed": False,
                "spriteSourceSize": {"x": ox, "y": oy, "w": sw, "h": sh},
                "sourceSize": {"w": CELL_SIZE, "h": CELL_SIZE},
                "pivot": {"x": 0.5, "y": pivot_y},
            }

        # Stage 4: Horizontal 1024x256 RGBA8888 sprite sheet stitching + atlas export
        sheet_width = CELL_SIZE * len(specs)
        sheet_img = Image.new("RGBA", (sheet_width, CELL_SIZE), (0, 0, 0, 0))
        for idx, cell in enumerate(cell_images):
            sheet_img.paste(cell, (idx * CELL_SIZE, 0), cell)

        sheet_path = out_dir / "sheet.png"
        sheet_img.save(sheet_path, format="PNG")

        atlas = {
            "frames": atlas_frames,
            "animations": {
                "idle": ["idle.png"],
                "walk": ["walk_1.png", "idle.png", "walk_2.png", "idle.png"],
                "action": ["action.png"],
            },
            "meta": {
                "app": "Sprite Hop (Nano Banana 3)",
                "version": "1.0.0",
                "image": "sheet.png",
                "format": "RGBA8888",
                "size": {"w": sheet_width, "h": CELL_SIZE},
                "scale": "1",
                "view": view,
                "actionName": action,
            },
        }
        atlas_path = out_dir / "atlas.json"
        atlas_path.write_text(json.dumps(atlas, indent=2), encoding="utf-8")

        qa_report = [item["qa"] for item in verified]
        artifacts = [str(sheet_path), str(atlas_path), *frame_paths]

        return ToolResult(
            success=True,
            data={
                "sheet_path": str(sheet_path),
                "atlas_path": str(atlas_path),
                "frame_paths": frame_paths,
                "qa_report": qa_report,
                "mode": mode,
                "atlas": atlas,
            },
            artifacts=artifacts,
            duration_seconds=round(time.time() - started, 2),
            model=model if mode == "nano_banana_3" else "offline-palette-sprite",
        )
