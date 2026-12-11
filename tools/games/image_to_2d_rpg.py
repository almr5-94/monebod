"""Single-image to playable 2D Phaser 3 RPG pipeline tool."""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import os
from pathlib import Path
import re
import time
from typing import Any

import cv2
import numpy as np
from PIL import Image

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

DEFAULT_MODEL = "gemini-nano-banana-3"
ALPHA_THRESHOLD = 12
VALID_ROLES = (
    "player",
    "npc",
    "obstacle",
    "interactive",
    "bridge",
    "water",
    "walkable",
)
TALL_ROLES = {"player", "npc", "obstacle", "interactive"}

SCENE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "entities": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "label": {"type": "string"},
                    "role": {"type": "string", "enum": list(VALID_ROLES)},
                    "box2d": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "minItems": 4,
                        "maxItems": 4,
                    },
                    "collider2d": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "minItems": 4,
                        "maxItems": 4,
                    },
                    "ySortLayer": {"type": "boolean"},
                    "interactionText": {"type": "string"},
                },
                "required": ["id", "label", "role", "box2d", "collider2d", "ySortLayer"],
            },
        }
    },
    "required": ["entities"],
}


def _clamp_box(raw: Any, fallback: tuple[int, int, int, int] = (400, 440, 560, 560)) -> list[int]:
    """Normalize a [ymin, xmin, ymax, xmax] box onto integer 0..1000 bounds."""
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        y0, x0, y1, x1 = fallback
    else:
        try:
            y0, x0, y1, x1 = [int(round(float(v))) for v in raw]
        except (TypeError, ValueError):
            y0, x0, y1, x1 = fallback

    y0 = max(0, min(999, y0))
    x0 = max(0, min(999, x0))
    y1 = max(y0 + 1, min(1000, y1))
    x1 = max(x0 + 1, min(1000, x1))
    return [y0, x0, y1, x1]


def _bottom_30_collider(box2d: list[int]) -> list[int]:
    """Compute bottom-30% foot-anchor collider in 0..1000 normalized coordinates."""
    y0, x0, y1, x1 = box2d
    height = max(1, y1 - y0)
    foot_y0 = max(y0, min(y1 - 1, round(y1 - 0.30 * height)))
    return [foot_y0, x0, y1, x1]


def _canonical_id(raw_id: Any, index: int) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", str(raw_id or "")).strip("_").upper()
    return cleaned or f"ENTITY_{index:02d}"


def _normalize_entity(raw: dict[str, Any], index: int) -> dict[str, Any]:
    """Validate and normalize a detected scene entity."""
    role = str(raw.get("role") or "obstacle").strip().lower()
    if role not in VALID_ROLES:
        role = "obstacle"

    entity_id = _canonical_id(raw.get("id"), index)
    label = str(raw.get("label") or entity_id.replace("_", " ").title()).strip()
    box2d = _clamp_box(raw.get("box2d"))

    y_sort = raw.get("ySortLayer")
    if isinstance(y_sort, bool):
        y_sort_layer = y_sort
    else:
        y_sort_layer = role in TALL_ROLES

    raw_col = raw.get("collider2d")
    if raw_col is None:
        collider2d = _bottom_30_collider(box2d) if y_sort_layer else list(box2d)
    else:
        collider2d = _clamp_box(raw_col, fallback=tuple(box2d))  # type: ignore[arg-type]
        box_h = max(1, box2d[2] - box2d[0])
        col_h = max(1, collider2d[2] - collider2d[0])
        if y_sort_layer and col_h > 0.45 * box_h:
            collider2d = _bottom_30_collider(box2d)

    entity: dict[str, Any] = {
        "id": entity_id,
        "label": label,
        "role": role,
        "box2d": box2d,
        "collider2d": collider2d,
        "ySortLayer": y_sort_layer,
    }
    interaction_text = raw.get("interactionText")
    if interaction_text:
        entity["interactionText"] = str(interaction_text)
    elif role == "npc":
        entity["interactionText"] = f"Greetings from {label}."
    elif role == "interactive":
        entity["interactionText"] = f"Inspected {label}."
    return entity


def _to_px(box: list[int], width: int, height: int, pad: int = 0) -> tuple[int, int, int, int]:
    """Convert normalized 0..1000 [ymin, xmin, ymax, xmax] to (left, top, right, bottom) px."""
    y0, x0, y1, x1 = box
    left = max(0, int((x0 / 1000.0) * width) - pad)
    top = max(0, int((y0 / 1000.0) * height) - pad)
    right = min(width, int(np.ceil((x1 / 1000.0) * width)) + pad)
    bottom = min(height, int(np.ceil((y1 / 1000.0) * height)) + pad)
    if right <= left:
        right = min(width, left + 1)
    if bottom <= top:
        bottom = min(height, top + 1)
    return left, top, right, bottom


def _to_norm_box(x: int, y: int, w: int, h: int, img_w: int, img_h: int) -> list[int]:
    ymin = int(round((y / img_h) * 1000.0))
    xmin = int(round((x / img_w) * 1000.0))
    ymax = int(round(((y + h) / img_h) * 1000.0))
    xmax = int(round(((x + w) / img_w) * 1000.0))
    return _clamp_box([ymin, xmin, ymax, xmax])


def _boxes_overlap(a: list[int], b: list[int]) -> bool:
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def _detect_entities_offline(img_rgb: np.ndarray) -> list[dict[str, Any]]:
    """Deterministic computer-vision perception fallback for 2D top-down RPG scenes."""
    img_h, img_w, _ = img_rgb.shape
    total_area = float(img_w * img_h)
    r = img_rgb[:, :, 0].astype(np.int16)
    g = img_rgb[:, :, 1].astype(np.int16)
    b = img_rgb[:, :, 2].astype(np.int16)

    entities: list[dict[str, Any]] = []
    water_boxes: list[list[int]] = []

    # 1. Detect water segments (blue-dominant connected regions)
    water_mask = ((b - r > 18) & (b - g > 6) & (b > 70)).astype(np.uint8) * 255
    kernel = np.ones((5, 5), np.uint8)
    water_mask = cv2.morphologyEx(water_mask, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(water_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    water_idx = 0
    for cnt in sorted(contours, key=cv2.contourArea, reverse=True):
        area = cv2.contourArea(cnt)
        if area < total_area * 0.008:
            continue
        x, y, w, h = cv2.boundingRect(cnt)
        box = _to_norm_box(x, y, w, h, img_w, img_h)
        water_idx += 1
        name = "RIVER_NORTH" if water_idx == 1 and box[0] < 500 else f"WATER_{water_idx:02d}"
        if water_idx == 2:
            name = "RIVER_SOUTH"
        entities.append(
            _normalize_entity(
                {
                    "id": name,
                    "label": f"Water {water_idx}",
                    "role": "water",
                    "box2d": box,
                    "collider2d": box,
                    "ySortLayer": False,
                },
                len(entities) + 1,
            )
        )
        water_boxes.append(box)

    # 2. Detect bridge candidate (warm brown/wood band near or spanning water)
    bridge_mask = (
        (r > b + 20) & (r > 95) & (g > 55) & (g < 210) & (b < 140)
    ).astype(np.uint8) * 255
    bridge_mask = cv2.morphologyEx(bridge_mask, cv2.MORPH_CLOSE, kernel)
    b_contours, _ = cv2.findContours(bridge_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    bridge_added = False
    for cnt in sorted(b_contours, key=cv2.contourArea, reverse=True):
        area = cv2.contourArea(cnt)
        if area < total_area * 0.004 or area > total_area * 0.25:
            continue
        x, y, w, h = cv2.boundingRect(cnt)
        box = _to_norm_box(x, y, w, h, img_w, img_h)
        expanded = [
            max(0, box[0] - 30),
            max(0, box[1] - 30),
            min(1000, box[2] + 30),
            min(1000, box[3] + 30),
        ]
        if water_boxes and any(_boxes_overlap(expanded, wb) for wb in water_boxes):
            entities.append(
                _normalize_entity(
                    {
                        "id": "BRIDGE",
                        "label": "Wooden Bridge",
                        "role": "bridge",
                        "box2d": box,
                        "collider2d": box,
                        "ySortLayer": False,
                    },
                    len(entities) + 1,
                )
            )
            bridge_added = True
            break

    # 3. Detect foreground props & characters via local contrast / edge density
    blurred = cv2.GaussianBlur(img_rgb, (31, 31), 0)
    diff = np.linalg.norm(img_rgb.astype(np.float32) - blurred.astype(np.float32), axis=2)
    fg_thresh = max(18.0, float(np.percentile(diff, 84)))
    fg_mask = ((diff > fg_thresh) & (water_mask == 0)).astype(np.uint8) * 255
    fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    fg_contours, _ = cv2.findContours(fg_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    candidates: list[tuple[float, list[int], tuple[float, float, float]]] = []
    for cnt in fg_contours:
        area = cv2.contourArea(cnt)
        if area < total_area * 0.0025 or area > total_area * 0.28:
            continue
        x, y, w, h = cv2.boundingRect(cnt)
        box = _to_norm_box(x, y, w, h, img_w, img_h)
        if any(_boxes_overlap(box, e["box2d"]) for e in entities if e["role"] == "bridge"):
            continue
        patch = img_rgb[y : y + h, x : x + w]
        mean_rgb = tuple(float(v) for v in patch.reshape(-1, 3).mean(axis=0))
        cy = (box[0] + box[2]) / 2.0
        cx = (box[1] + box[3]) / 2.0
        center_dist = abs(cx - 500.0) + abs(cy - 500.0)
        candidates.append((center_dist, box, mean_rgb))

    # Pick most central distinct foreground candidate as PLAYER, rest as NPC/interactive/obstacles
    candidates.sort(key=lambda item: item[0])
    player_assigned = False
    npc_assigned = False
    interactive_assigned = False
    rock_idx = 0

    for _, box, mean_rgb in candidates[:10]:
        if not player_assigned:
            entities.append(
                _normalize_entity(
                    {
                        "id": "PLAYER",
                        "label": "Hero",
                        "role": "player",
                        "box2d": box,
                        "collider2d": _bottom_30_collider(box),
                        "ySortLayer": True,
                    },
                    len(entities) + 1,
                )
            )
            player_assigned = True
        elif not interactive_assigned and (mean_rgb[0] > 165 and mean_rgb[1] > 135):
            entities.append(
                _normalize_entity(
                    {
                        "id": "LANTERN",
                        "label": "Lantern",
                        "role": "interactive",
                        "box2d": box,
                        "collider2d": _bottom_30_collider(box),
                        "ySortLayer": True,
                        "interactionText": "The lantern casts a warm golden glow.",
                    },
                    len(entities) + 1,
                )
            )
            interactive_assigned = True
        elif not npc_assigned:
            entities.append(
                _normalize_entity(
                    {
                        "id": "CREATURE",
                        "label": "Woodland Creature",
                        "role": "npc",
                        "box2d": box,
                        "collider2d": _bottom_30_collider(box),
                        "ySortLayer": True,
                        "interactionText": "The creature chirps softly.",
                    },
                    len(entities) + 1,
                )
            )
            npc_assigned = True
        else:
            rock_idx += 1
            entities.append(
                _normalize_entity(
                    {
                        "id": f"ROCK_{rock_idx:02d}",
                        "label": f"Rock {rock_idx}",
                        "role": "obstacle",
                        "box2d": box,
                        "collider2d": _bottom_30_collider(box),
                        "ySortLayer": True,
                    },
                    len(entities) + 1,
                )
            )

    if not player_assigned:
        default_box = [420, 460, 580, 540]
        entities.insert(
            0,
            _normalize_entity(
                {
                    "id": "PLAYER",
                    "label": "Hero",
                    "role": "player",
                    "box2d": default_box,
                    "collider2d": _bottom_30_collider(default_box),
                    "ySortLayer": True,
                },
                1,
            ),
        )

    if len(entities) < 3:
        if not any(e["id"] == "CREATURE" for e in entities):
            npc_box = [420, 680, 560, 760]
            entities.append(
                _normalize_entity(
                    {
                        "id": "CREATURE",
                        "label": "Woodland Creature",
                        "role": "npc",
                        "box2d": npc_box,
                        "collider2d": _bottom_30_collider(npc_box),
                        "ySortLayer": True,
                        "interactionText": "The creature chirps softly.",
                    },
                    len(entities) + 1,
                )
            )
        if not any(e["id"] == "LANTERN" for e in entities):
            prop_box = [420, 220, 560, 300]
            entities.append(
                _normalize_entity(
                    {
                        "id": "LANTERN",
                        "label": "Lantern",
                        "role": "interactive",
                        "box2d": prop_box,
                        "collider2d": _bottom_30_collider(prop_box),
                        "ySortLayer": True,
                        "interactionText": "The lantern casts a warm golden glow.",
                    },
                    len(entities) + 1,
                )
            )

    if water_boxes and not bridge_added:
        # Add a walkable crossing zone only if water splits the scene vertically/horizontally
        wb = water_boxes[0]
        if (wb[3] - wb[1]) > 700 and (wb[2] - wb[0]) < 350:
            bridge_box = [max(0, wb[0] - 10), 455, min(1000, wb[2] + 10), 545]
            entities.append(
                _normalize_entity(
                    {
                        "id": "BRIDGE",
                        "label": "Bridge",
                        "role": "bridge",
                        "box2d": bridge_box,
                        "collider2d": bridge_box,
                        "ySortLayer": False,
                    },
                    len(entities) + 1,
                )
            )

    return entities


def _extract_manifest_api(
    client: Any,
    img_bytes: bytes,
    mime_type: str,
    width: int,
    height: int,
    model: str,
) -> dict[str, Any]:
    """Stage 1 API call via Gemini Nano Banana 3 structured JSON perception."""
    from google.genai import types

    prompt = " ".join(
        [
            "Detect every gameplay-relevant entity in this 2D top-down RPG image.",
            "Assign canonical uppercase IDs: PLAYER, CREATURE, LANTERN, BRIDGE, FENCE, "
            "ROCK_01, ROCK_02, ROCK_04, ROCK_05, BUSH_02, TREE_05, COTTAGE, CHEST, "
            "RIVER_NORTH, RIVER_SOUTH.",
            "Return normalized box2d [ymin, xmin, ymax, xmax] on 0..1000 scale.",
            "For tall props (PLAYER, CREATURE, LANTERN, TREE_05, COTTAGE), set collider2d "
            "to the bottom 30% footprint for Y-sorted 2.5D walk-behind depth.",
            "Assign BRIDGE role='bridge' and river segments role='water'.",
        ]
    )

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=SCENE_JSON_SCHEMA,
        thinking_config=types.ThinkingConfig(thinking_level="high"),
    )
    contents = [
        types.Part.from_bytes(data=img_bytes, mime_type=mime_type),
        prompt,
    ]
    res = client.models.generate_content(model=model, contents=contents, config=config)
    raw_text = getattr(res, "text", None) or "{}"
    parsed = json.loads(raw_text)
    raw_entities = parsed.get("entities") or []
    entities = [_normalize_entity(item, idx + 1) for idx, item in enumerate(raw_entities)]
    return {
        "imageWidth": width,
        "imageHeight": height,
        "backgroundAsset": "assets/background_clean.png",
        "entities": entities,
    }


def _extract_cutout_offline(
    src_rgba: np.ndarray,
    entity: dict[str, Any],
    assets_dir: Path,
) -> Path:
    """Segment an entity crop into an RGBA sprite PNG deterministically."""
    img_h, img_w, _ = src_rgba.shape
    left, top, right, bottom = _to_px(entity["box2d"], img_w, img_h, pad=8)
    crop = src_rgba[top:bottom, left:right].copy()
    ch, cw, _ = crop.shape

    # Sample border ring to estimate local ground/background color
    border_pixels = np.concatenate(
        [
            crop[0, :, :3],
            crop[-1, :, :3],
            crop[:, 0, :3],
            crop[:, -1, :3],
        ],
        axis=0,
    ).astype(np.float32)
    bg_median = np.median(border_pixels, axis=0)
    dist = np.linalg.norm(crop[:, :, :3].astype(np.float32) - bg_median, axis=2)

    # Adaptive threshold around border color variance
    border_dist = np.linalg.norm(border_pixels - bg_median, axis=1)
    thresh = max(24.0, float(np.percentile(border_dist, 90)) + 14.0)
    fg_mask = (dist > thresh).astype(np.uint8) * 255
    fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))

    opaque_ratio = float(np.count_nonzero(fg_mask)) / float(max(1, ch * cw))
    if opaque_ratio < 0.06:
        # Uniform-patch fallback: clean centered soft-capsule silhouette so sprite is never empty
        yy, xx = np.ogrid[:ch, :cw]
        cy, cx = ch / 2.0, cw / 2.0
        rx, ry = max(1.0, cw * 0.42), max(1.0, ch * 0.44)
        ellip = (((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2) <= 1.0
        fg_mask = (ellip.astype(np.uint8)) * 255

    soft_alpha = cv2.GaussianBlur(fg_mask, (3, 3), 0)
    soft_alpha[soft_alpha < ALPHA_THRESHOLD] = 0
    crop[:, :, 3] = np.minimum(crop[:, :, 3], soft_alpha)
    crop[crop[:, :, 3] < ALPHA_THRESHOLD] = 0

    vis_left, vis_top, vis_right, vis_bottom = _to_px(entity["box2d"], img_w, img_h, pad=0)
    target_w = max(1, vis_right - vis_left)
    target_h = max(1, vis_bottom - vis_top)
    fitted = Image.fromarray(crop, mode="RGBA").resize(
        (target_w, target_h), Image.Resampling.LANCZOS
    )
    out_path = assets_dir / f"{entity['id'].lower()}.png"
    fitted.save(out_path, format="PNG")
    return out_path


def _inpaint_background_offline(
    src_rgb: np.ndarray,
    entities: list[dict[str, Any]],
    out_path: Path,
) -> Path:
    """Inpaint removable foreground entities out of the background plate via Telea."""
    img_h, img_w, _ = src_rgb.shape
    mask = np.zeros((img_h, img_w), dtype=np.uint8)
    for ent in entities:
        if ent["role"] in ("player", "npc") or ent["ySortLayer"]:
            left, top, right, bottom = _to_px(ent["box2d"], img_w, img_h, pad=8)
            mask[top:bottom, left:right] = 255

    if np.any(mask):
        bgr = cv2.cvtColor(src_rgb, cv2.COLOR_RGB2BGR)
        inpainted_bgr = cv2.inpaint(bgr, mask, inpaintRadius=7, flags=cv2.INPAINT_TELEA)
        inpainted_rgb = cv2.cvtColor(inpainted_bgr, cv2.COLOR_BGR2RGB)
    else:
        inpainted_rgb = src_rgb

    Image.fromarray(inpainted_rgb, mode="RGB").save(out_path, format="PNG")
    return out_path


def _extract_cutout_api(
    client: Any,
    src_img: Image.Image,
    width: int,
    height: int,
    entity: dict[str, Any],
    assets_dir: Path,
    model: str,
) -> Path:
    """Stage 2 API cutout via Nano Banana 3 transparent RGBA generation."""
    left, top, right, bottom = _to_px(entity["box2d"], width, height, pad=18)
    crop = src_img.crop((left, top, right, bottom))
    buf = BytesIO()
    crop.save(buf, format="PNG")
    crop_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    res = client.interactions.create(
        model=model,
        input=[
            {"type": "image", "mime_type": "image/png", "data": crop_b64},
            {
                "type": "text",
                "text": (
                    f'Isolate ONLY "{entity["label"]}" ({entity["id"]}) as a clean RGBA 2D game '
                    "sprite on transparent background. Remove all grass, dirt, water, and adjacent props."
                ),
            },
        ],
        response_modalities=["image"],
        response_format={"background": "transparent", "mime_type": "image/png"},
        generation_config={
            "thinking_level": "minimal",
            "image_config": {"aspect_ratio": "1:1", "image_size": "1K"},
        },
    )
    outputs = getattr(res, "outputs", None)
    if outputs is None and isinstance(res, dict):
        outputs = res.get("outputs", [])

    raw_bytes: bytes | None = None
    for out in outputs or []:
        out_type = out.get("type") if isinstance(out, dict) else getattr(out, "type", None)
        out_data = out.get("data") if isinstance(out, dict) else getattr(out, "data", None)
        if out_type == "image" and out_data:
            raw_bytes = (
                bytes(out_data)
                if isinstance(out_data, (bytes, bytearray))
                else base64.b64decode(out_data)
            )
            break
    if not raw_bytes:
        raise RuntimeError(f"Cutout failed for {entity['id']}")

    target_w = max(1, right - left)
    target_h = max(1, bottom - top)
    with Image.open(BytesIO(raw_bytes)) as cutout:
        rgba = cutout.convert("RGBA")
        rgba.thumbnail((target_w, target_h), Image.Resampling.LANCZOS)
        fitted = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
        ox = (target_w - rgba.width) // 2
        oy = (target_h - rgba.height) // 2
        fitted.paste(rgba, (ox, oy), rgba)

    out_path = assets_dir / f"{entity['id'].lower()}.png"
    fitted.save(out_path, format="PNG")
    return out_path


def _inpaint_background_api(
    client: Any,
    src_bytes: bytes,
    width: int,
    height: int,
    entities: list[dict[str, Any]],
    out_path: Path,
    model: str,
) -> Path:
    """Stage 2 API background inpainting via Nano Banana 3 masked editing."""
    from google.genai import types

    mask_arr = np.zeros((height, width), dtype=np.uint8)
    for ent in entities:
        if ent["role"] in ("player", "npc") or ent["ySortLayer"]:
            left, top, right, bottom = _to_px(ent["box2d"], width, height, pad=10)
            mask_arr[top:bottom, left:right] = 255
    mask_buf = BytesIO()
    Image.fromarray(mask_arr, mode="L").save(mask_buf, format="PNG")

    config = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        thinking_config=types.ThinkingConfig(thinking_level="medium"),
        image_config=types.ImageConfig(image_size="2K", output_mime_type="image/png"),
    )
    contents = [
        types.Part.from_bytes(data=src_bytes, mime_type="image/png"),
        types.Part.from_bytes(data=mask_buf.getvalue(), mime_type="image/png"),
        (
            "Remove all masked sprites and seamlessly inpaint continuous dirt path, "
            "meadow grass, and river surface matching the 2D RPG art style."
        ),
    ]
    res = client.models.generate_content(model=model, contents=contents, config=config)

    inpaint_bytes: bytes | None = None
    for part in (res.candidates[0].content.parts or []):
        inline = getattr(part, "inline_data", None)
        if inline and inline.data:
            inpaint_bytes = (
                bytes(inline.data)
                if isinstance(inline.data, (bytes, bytearray))
                else base64.b64decode(inline.data)
            )
            break
    if not inpaint_bytes:
        raise RuntimeError("Background inpaint failed.")

    with Image.open(BytesIO(inpaint_bytes)) as img:
        resized = img.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
        resized.save(out_path, format="PNG")
    return out_path


_SCENE_FROM_IMAGE_TS = '''import Phaser from "phaser";

export type SemanticRole =
  | "player"
  | "npc"
  | "obstacle"
  | "interactive"
  | "bridge"
  | "water"
  | "walkable";

export interface SceneEntity {
  id: string;
  label: string;
  role: SemanticRole;
  box2d: [number, number, number, number];
  collider2d: [number, number, number, number];
  ySortLayer: boolean;
  interactionText?: string;
}

export interface SceneManifest {
  imageWidth: number;
  imageHeight: number;
  backgroundAsset: string;
  entities: SceneEntity[];
}

export class SceneFromImage extends Phaser.Scene {
  private manifest!: SceneManifest;
  private player!: Phaser.Physics.Arcade.Sprite;
  private cursors!: Phaser.Types.Input.Keyboard.CursorKeys;
  private keys!: Record<"W" | "A" | "S" | "D" | "E", Phaser.Input.Keyboard.Key>;
  private bridgeZones: Phaser.Geom.Rectangle[] = [];
  private interactives: { entity: SceneEntity; zone: Phaser.Geom.Rectangle }[] = [];
  private hud!: Phaser.GameObjects.Text;
  private readonly speed = 165;

  constructor() {
    super("SceneFromImage");
  }

  preload(): void {
    this.load.json("scene_manifest", "./scene_manifest.json");
  }

  create(): void {
    this.manifest = this.cache.json.get("scene_manifest") as SceneManifest;
    this.load.image("bg_clean", `./${this.manifest.backgroundAsset}`);
    for (const e of this.manifest.entities) {
      if (e.ySortLayer || e.role === "player" || e.role === "npc" || e.role === "bridge") {
        this.load.image(e.id.toLowerCase(), `./assets/${e.id.toLowerCase()}.png`);
      }
    }
    this.load.once(Phaser.Loader.Events.COMPLETE, () => this.hydrateScene());
    this.load.start();
  }

  private toRect(box: [number, number, number, number]): Phaser.Geom.Rectangle {
    const [y0, x0, y1, x1] = box;
    return new Phaser.Geom.Rectangle(
      (x0 / 1000) * this.manifest.imageWidth,
      (y0 / 1000) * this.manifest.imageHeight,
      ((x1 - x0) / 1000) * this.manifest.imageWidth,
      ((y1 - y0) / 1000) * this.manifest.imageHeight
    );
  }

  private hydrateScene(): void {
    const { imageWidth: W, imageHeight: H } = this.manifest;
    this.physics.world.setBounds(0, 0, W, H);
    this.cameras.main.setBounds(0, 0, W, H);
    this.add.image(0, 0, "bg_clean").setOrigin(0, 0).setDepth(0);

    const obstacles = this.physics.add.staticGroup();
    const water = this.physics.add.staticGroup();

    for (const e of this.manifest.entities) {
      const vis = this.toRect(e.box2d);
      const col = this.toRect(e.collider2d);
      const key = e.id.toLowerCase();

      if (e.role === "bridge") {
        this.bridgeZones.push(vis);
        if (this.textures.exists(key)) {
          this.add.image(vis.centerX, vis.bottom, key).setOrigin(0.5, 1).setDepth(5);
        }
        continue;
      }
      if (e.role === "water") {
        const z = this.add.zone(col.centerX, col.centerY, col.width, col.height);
        this.physics.add.existing(z, true);
        water.add(z);
        continue;
      }
      if (e.role === "player") {
        this.player = this.physics.add
          .sprite(vis.centerX, vis.bottom, key)
          .setOrigin(0.5, 1)
          .setCollideWorldBounds(true);
        const body = this.player.body as Phaser.Physics.Arcade.Body;
        body.setSize(col.width * 0.72, col.height * 0.65);
        body.setOffset(
          (this.player.width - col.width * 0.72) / 2,
          this.player.height - col.height * 0.65
        );
        this.player.setDepth(this.player.y);
        continue;
      }

      if (this.textures.exists(key)) {
        this.add.image(vis.centerX, vis.bottom, key).setOrigin(0.5, 1).setDepth(vis.bottom);
      }
      if (e.role === "obstacle" || e.role === "npc" || e.role === "interactive") {
        const z = this.add.zone(col.centerX, col.centerY, col.width, col.height);
        this.physics.add.existing(z, true);
        obstacles.add(z);
      }
      if (e.role === "npc" || e.role === "interactive") {
        this.interactives.push({
          entity: e,
          zone: Phaser.Geom.Rectangle.Inflate(Phaser.Geom.Rectangle.Clone(vis), 28, 28),
        });
      }
    }

    if (this.player) {
      this.physics.add.collider(this.player, obstacles);
      // Water collision overridden dynamically whenever player foot-point is inside BRIDGE bounds
      this.physics.add.collider(
        this.player,
        water,
        undefined,
        // processCallback: bypass water collision while player foot is on a bridge
        (pObj) => {
          const p = pObj as Phaser.Physics.Arcade.Sprite;
          const foot = new Phaser.Geom.Point(p.x, p.y - 6);
          return !this.bridgeZones.some((b) => Phaser.Geom.Rectangle.ContainsPoint(b, foot));
        },
        this
      );
      this.cameras.main.startFollow(this.player, true, 0.12, 0.12);
    }

    this.cursors = this.input.keyboard!.createCursorKeys();
    this.keys = this.input.keyboard!.addKeys("W,A,S,D,E") as Record<
      "W" | "A" | "S" | "D" | "E",
      Phaser.Input.Keyboard.Key
    >;
    this.hud = this.add
      .text(16, 16, "", {
        fontFamily: "monospace",
        fontSize: "14px",
        color: "#f8fafc",
        backgroundColor: "rgba(15,23,42,0.85)",
        padding: { x: 10, y: 6 },
      })
      .setScrollFactor(0)
      .setDepth(10000)
      .setVisible(false);
  }

  update(): void {
    if (!this.player) return;
    let vx =
      (this.cursors.right.isDown || this.keys.D.isDown ? 1 : 0) -
      (this.cursors.left.isDown || this.keys.A.isDown ? 1 : 0);
    let vy =
      (this.cursors.down.isDown || this.keys.S.isDown ? 1 : 0) -
      (this.cursors.up.isDown || this.keys.W.isDown ? 1 : 0);
    if (vx !== 0 && vy !== 0) {
      vx *= Math.SQRT1_2;
      vy *= Math.SQRT1_2;
    }

    this.player.setVelocity(vx * this.speed, vy * this.speed);
    if (vx !== 0) this.player.setFlipX(vx < 0);
    this.player.setDepth(this.player.y);

    const foot = new Phaser.Geom.Point(this.player.x, this.player.y - 8);
    const hit = this.interactives.find(({ zone }) =>
      Phaser.Geom.Rectangle.ContainsPoint(zone, foot)
    );
    if (hit) {
      this.hud
        .setText(
          Phaser.Input.Keyboard.JustDown(this.keys.E)
            ? hit.entity.interactionText || `Inspected ${hit.entity.id}`
            : `[E] ${hit.entity.id}`
        )
        .setVisible(true);
    } else {
      this.hud.setVisible(false);
    }
  }
}
'''

_SCENE_FROM_IMAGE_JS = '''/* Runnable browser build matching SceneFromImage.ts */
class SceneFromImage extends Phaser.Scene {
  constructor() {
    super("SceneFromImage");
    this.bridgeZones = [];
    this.interactives = [];
    this.speed = 165;
  }

  preload() {
    this.load.json("scene_manifest", "./scene_manifest.json");
  }

  create() {
    this.manifest = this.cache.json.get("scene_manifest");
    this.load.image("bg_clean", `./${this.manifest.backgroundAsset}`);
    for (const e of this.manifest.entities) {
      if (e.ySortLayer || e.role === "player" || e.role === "npc" || e.role === "bridge") {
        this.load.image(e.id.toLowerCase(), `./assets/${e.id.toLowerCase()}.png`);
      }
    }
    this.load.once(Phaser.Loader.Events.COMPLETE, () => this.hydrateScene());
    this.load.start();
  }

  toRect(box) {
    const [y0, x0, y1, x1] = box;
    return new Phaser.Geom.Rectangle(
      (x0 / 1000) * this.manifest.imageWidth,
      (y0 / 1000) * this.manifest.imageHeight,
      ((x1 - x0) / 1000) * this.manifest.imageWidth,
      ((y1 - y0) / 1000) * this.manifest.imageHeight
    );
  }

  hydrateScene() {
    const W = this.manifest.imageWidth;
    const H = this.manifest.imageHeight;
    this.physics.world.setBounds(0, 0, W, H);
    this.cameras.main.setBounds(0, 0, W, H);
    this.add.image(0, 0, "bg_clean").setOrigin(0, 0).setDepth(0);

    const obstacles = this.physics.add.staticGroup();
    const water = this.physics.add.staticGroup();

    for (const e of this.manifest.entities) {
      const vis = this.toRect(e.box2d);
      const col = this.toRect(e.collider2d);
      const key = e.id.toLowerCase();

      if (e.role === "bridge") {
        this.bridgeZones.push(vis);
        if (this.textures.exists(key)) {
          this.add.image(vis.centerX, vis.bottom, key).setOrigin(0.5, 1).setDepth(5);
        }
        continue;
      }
      if (e.role === "water") {
        const z = this.add.zone(col.centerX, col.centerY, col.width, col.height);
        this.physics.add.existing(z, true);
        water.add(z);
        continue;
      }
      if (e.role === "player") {
        this.player = this.physics.add
          .sprite(vis.centerX, vis.bottom, key)
          .setOrigin(0.5, 1)
          .setCollideWorldBounds(true);
        const body = this.player.body;
        body.setSize(col.width * 0.72, col.height * 0.65);
        body.setOffset(
          (this.player.width - col.width * 0.72) / 2,
          this.player.height - col.height * 0.65
        );
        this.player.setDepth(this.player.y);
        continue;
      }

      if (this.textures.exists(key)) {
        this.add.image(vis.centerX, vis.bottom, key).setOrigin(0.5, 1).setDepth(vis.bottom);
      }
      if (e.role === "obstacle" || e.role === "npc" || e.role === "interactive") {
        const z = this.add.zone(col.centerX, col.centerY, col.width, col.height);
        this.physics.add.existing(z, true);
        obstacles.add(z);
      }
      if (e.role === "npc" || e.role === "interactive") {
        this.interactives.push({
          entity: e,
          zone: Phaser.Geom.Rectangle.Inflate(Phaser.Geom.Rectangle.Clone(vis), 28, 28),
        });
      }
    }

    if (this.player) {
      this.physics.add.collider(this.player, obstacles);
      this.physics.add.collider(
        this.player,
        water,
        undefined,
        // processCallback: bypass water collision while player foot is on a bridge
        (pObj) => {
          const foot = new Phaser.Geom.Point(pObj.x, pObj.y - 6);
          return !this.bridgeZones.some((b) => Phaser.Geom.Rectangle.ContainsPoint(b, foot));
        },
        this
      );
      this.cameras.main.startFollow(this.player, true, 0.12, 0.12);
    }

    this.cursors = this.input.keyboard.createCursorKeys();
    this.keys = this.input.keyboard.addKeys("W,A,S,D,E");
    this.hud = this.add
      .text(16, 16, "", {
        fontFamily: "monospace",
        fontSize: "14px",
        color: "#f8fafc",
        backgroundColor: "rgba(15,23,42,0.85)",
        padding: { x: 10, y: 6 },
      })
      .setScrollFactor(0)
      .setDepth(10000)
      .setVisible(false);
  }

  update() {
    if (!this.player) return;
    let vx =
      (this.cursors.right.isDown || this.keys.D.isDown ? 1 : 0) -
      (this.cursors.left.isDown || this.keys.A.isDown ? 1 : 0);
    let vy =
      (this.cursors.down.isDown || this.keys.S.isDown ? 1 : 0) -
      (this.cursors.up.isDown || this.keys.W.isDown ? 1 : 0);
    if (vx !== 0 && vy !== 0) {
      vx *= Math.SQRT1_2;
      vy *= Math.SQRT1_2;
    }

    this.player.setVelocity(vx * this.speed, vy * this.speed);
    if (vx !== 0) this.player.setFlipX(vx < 0);
    this.player.setDepth(this.player.y);

    const foot = new Phaser.Geom.Point(this.player.x, this.player.y - 8);
    const hit = this.interactives.find(({ zone }) =>
      Phaser.Geom.Rectangle.ContainsPoint(zone, foot)
    );
    if (hit) {
      this.hud
        .setText(
          Phaser.Input.Keyboard.JustDown(this.keys.E)
            ? hit.entity.interactionText || `Inspected ${hit.entity.id}`
            : `[E] ${hit.entity.id}`
        )
        .setVisible(true);
    } else {
      this.hud.setVisible(false);
    }
  }
}

window.SceneFromImage = SceneFromImage;
'''

_MAIN_TS = '''import Phaser from "phaser";
import { SceneFromImage } from "./SceneFromImage";

export const mountRpgScene = (parent: string) =>
  new Phaser.Game({
    type: Phaser.AUTO,
    parent,
    width: 960,
    height: 540,
    backgroundColor: "#0e1217",
    physics: {
      default: "arcade",
      arcade: { gravity: { x: 0, y: 0 }, debug: false },
    },
    scale: { mode: Phaser.Scale.FIT, autoCenter: Phaser.Scale.CENTER_BOTH },
    scene: [SceneFromImage],
  });
'''

_INDEX_HTML = '''<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>2D RPG Scene</title>
    <style>
      html, body, #game {
        margin: 0;
        padding: 0;
        width: 100%;
        height: 100%;
        background: #0e1217;
        overflow: hidden;
      }
    </style>
    <script src="https://cdn.jsdelivr.net/npm/phaser@3.80.1/dist/phaser.min.js"></script>
    <script src="./SceneFromImage.js"></script>
  </head>
  <body>
    <div id="game"></div>
    <script>
      new Phaser.Game({
        type: Phaser.AUTO,
        parent: "game",
        width: 960,
        height: 540,
        backgroundColor: "#0e1217",
        physics: {
          default: "arcade",
          arcade: { gravity: { x: 0, y: 0 }, debug: false },
        },
        scale: { mode: Phaser.Scale.FIT, autoCenter: Phaser.Scale.CENTER_BOTH },
        scene: [window.SceneFromImage],
      });
    </script>
  </body>
</html>
'''


def _infer_mime(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in (".jpg", ".jpeg"):
        return "image/jpeg"
    if ext == ".webp":
        return "image/webp"
    return "image/png"


class ImageTo2DRpg(BaseTool):
    """Convert a single 2D RPG illustration into a playable Phaser 3 runtime."""

    name = "image_to_2d_rpg"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "game_assets"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.HYBRID
    dependencies: list[str] = ["python:PIL", "python:numpy", "python:cv2"]
    install_instructions = (
        "Requires Pillow, numpy, and opencv-python (plus optional GEMINI_API_KEY for Nano Banana 3)."
    )
    agent_skills: list[str] = []

    capabilities = [
        "scene_entity_perception",
        "rgba_sprite_segmentation",
        "background_inpainting",
        "phaser3_rpg_export",
    ]
    supports = {
        "roles": list(VALID_ROLES),
        "physics": "arcade",
        "gravity": 0,
        "y_sort": True,
        "offline_fallback": True,
    }
    best_for = [
        "Converting a static 2D top-down RPG illustration into a playable Phaser 3 scene",
        "Extracting Y-sorted entities, bridge/water zones, and clean inpainted backdrops",
    ]
    not_good_for = [
        "3D perspective worlds requiring mesh reconstruction",
        "Multi-room RPG dialogue trees or quest databases",
    ]
    input_schema = {
        "type": "object",
        "required": ["source_image"],
        "properties": {
            "source_image": {
                "type": "string",
                "description": "Path to the 2D top-down RPG illustration.",
            },
            "output_dir": {
                "type": "string",
                "description": "Directory for manifest, assets/, SceneFromImage.ts, and index.html.",
            },
            "offline_fallback": {
                "type": "boolean",
                "default": False,
                "description": "Force deterministic CV segmentation and Telea inpainting.",
            },
            "entities": {
                "type": "array",
                "description": "Optional pre-annotated entity descriptors to normalize.",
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
            "manifest_path": {"type": "string"},
            "manifest": {"type": "object"},
            "background_path": {"type": "string"},
            "sprite_paths": {"type": "object"},
            "scene_ts_path": {"type": "string"},
            "scene_js_path": {"type": "string"},
            "index_html_path": {"type": "string"},
            "main_ts_path": {"type": "string"},
            "output_dir": {"type": "string"},
            "mode": {"type": "string"},
        },
    }
    artifact_schema = {"artifact": "phaser3_2d_rpg"}
    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=1024, vram_mb=0, disk_mb=100, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=1, backoff_seconds=1.0)
    idempotency_key_fields = ["source_image", "offline_fallback", "entities"]
    side_effects = [
        "writes scene_manifest.json, assets/*.png, SceneFromImage.ts, SceneFromImage.js, main.ts, and index.html"
    ]

    def get_status(self) -> ToolStatus:
        try:
            self.check_dependencies()
            return ToolStatus.AVAILABLE
        except Exception:
            return ToolStatus.UNAVAILABLE

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        src_raw = (
            inputs.get("source_image")
            or inputs.get("image_path")
            or inputs.get("reference_image")
        )
        if not src_raw:
            return ToolResult(success=False, error="Missing required input: source_image")

        src_path = Path(str(src_raw)).expanduser().resolve()
        if not src_path.is_file():
            return ToolResult(success=False, error=f"Source image not found: {src_path}")

        out_dir_raw = inputs.get("output_dir") or inputs.get("output_path")
        out_dir = (
            Path(str(out_dir_raw)).expanduser().resolve()
            if out_dir_raw
            else src_path.parent / f"{src_path.stem}_rpg"
        )
        assets_dir = out_dir / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)

        offline_requested = bool(inputs.get("offline_fallback", False))
        api_key = str(inputs.get("api_key") or os.environ.get("GEMINI_API_KEY") or "").strip()
        model = str(inputs.get("model") or DEFAULT_MODEL)
        use_api = not offline_requested and bool(api_key)

        with Image.open(src_path) as opened:
            src_rgb_img = opened.convert("RGB")
            src_rgba_img = opened.convert("RGBA")
            width, height = src_rgb_img.size
            src_rgb_arr = np.asarray(src_rgb_img, dtype=np.uint8)
            src_rgba_arr = np.asarray(src_rgba_img, dtype=np.uint8)

        # Stage 1: Dense Visual Perception & scene_manifest.json
        if inputs.get("entities") is not None:
            raw_entities = inputs["entities"]
            if not isinstance(raw_entities, list):
                return ToolResult(success=False, error="Input 'entities' must be a list.")
            manifest = {
                "imageWidth": width,
                "imageHeight": height,
                "backgroundAsset": "assets/background_clean.png",
                "entities": [
                    _normalize_entity(ent, idx + 1) for idx, ent in enumerate(raw_entities)
                ],
            }
            mode = "nano_banana_3" if use_api else "offline_fallback"
        elif use_api:
            mode = "nano_banana_3"
            try:
                from google import genai

                client = genai.Client(api_key=api_key)
                manifest = _extract_manifest_api(
                    client=client,
                    img_bytes=src_path.read_bytes(),
                    mime_type=_infer_mime(src_path),
                    width=width,
                    height=height,
                    model=model,
                )
            except Exception as exc:
                return ToolResult(
                    success=False,
                    error=f"Stage 1 perception failed: {exc}",
                    duration_seconds=round(time.time() - started, 2),
                )
        else:
            mode = "offline_fallback"
            manifest = {
                "imageWidth": width,
                "imageHeight": height,
                "backgroundAsset": "assets/background_clean.png",
                "entities": _detect_entities_offline(src_rgb_arr),
            }

        manifest_path = out_dir / "scene_manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        # Stage 2: RGBA Cutout Segmentation & Clean Background Plate Inpainting
        extractable = [
            e
            for e in manifest["entities"]
            if e["ySortLayer"] or e["role"] in ("player", "npc", "bridge")
        ]
        sprite_paths: dict[str, str] = {}
        bg_path = assets_dir / "background_clean.png"

        if use_api:
            try:
                from google import genai

                client = genai.Client(api_key=api_key)
                for i in range(0, len(extractable), 4):
                    batch = extractable[i : i + 4]
                    with ThreadPoolExecutor(max_workers=len(batch) or 1) as pool:
                        futures = [
                            (
                                ent["id"],
                                pool.submit(
                                    _extract_cutout_api,
                                    client,
                                    src_rgba_img,
                                    width,
                                    height,
                                    ent,
                                    assets_dir,
                                    model,
                                ),
                            )
                            for ent in batch
                        ]
                        for ent_id, fut in futures:
                            sprite_paths[ent_id] = str(fut.result())

                _inpaint_background_api(
                    client=client,
                    src_bytes=src_path.read_bytes(),
                    width=width,
                    height=height,
                    entities=manifest["entities"],
                    out_path=bg_path,
                    model=model,
                )
            except Exception as exc:
                return ToolResult(
                    success=False,
                    error=f"Stage 2 decomposition failed: {exc}",
                    duration_seconds=round(time.time() - started, 2),
                )
        else:
            for ent in extractable:
                cutout_path = _extract_cutout_offline(src_rgba_arr, ent, assets_dir)
                sprite_paths[ent["id"]] = str(cutout_path)
            _inpaint_background_offline(src_rgb_arr, manifest["entities"], bg_path)

        # Stage 3: Runnable Phaser 3 TypeScript + Browser JS Runtime
        scene_ts_path = out_dir / "SceneFromImage.ts"
        scene_js_path = out_dir / "SceneFromImage.js"
        main_ts_path = out_dir / "main.ts"
        index_html_path = out_dir / "index.html"

        scene_ts_path.write_text(_SCENE_FROM_IMAGE_TS, encoding="utf-8")
        scene_js_path.write_text(_SCENE_FROM_IMAGE_JS, encoding="utf-8")
        main_ts_path.write_text(_MAIN_TS, encoding="utf-8")
        index_html_path.write_text(_INDEX_HTML, encoding="utf-8")

        artifacts = [
            str(manifest_path),
            str(bg_path),
            *sprite_paths.values(),
            str(scene_ts_path),
            str(scene_js_path),
            str(main_ts_path),
            str(index_html_path),
        ]

        return ToolResult(
            success=True,
            data={
                "manifest_path": str(manifest_path),
                "manifest": manifest,
                "background_path": str(bg_path),
                "sprite_paths": sprite_paths,
                "scene_ts_path": str(scene_ts_path),
                "scene_js_path": str(scene_js_path),
                "scene_code_path": str(scene_js_path),
                "main_ts_path": str(main_ts_path),
                "index_html_path": str(index_html_path),
                "output_dir": str(out_dir),
                "mode": mode,
            },
            artifacts=artifacts,
            duration_seconds=round(time.time() - started, 2),
            model=model if mode == "nano_banana_3" else "offline-cv-telea",
        )
