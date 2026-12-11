"""OpenCV optical-flow and pose/bbox motion-tracked callout & HUD video compositor.

Implements ``CvTrackedOverlay`` (``name="cv_tracked_overlay"``,
``capability="cv_analytics"``, ``provider="monebod"``):
- Tracks arbitrary point anchors, bounding boxes, and MediaPipe Pose landmarks
  across video frames using pyramidal Lucas-Kanade optical flow with
  forward-backward consistency filtering and automatic feature re-seeding.
- Composites motion-tracked callout cards, corner-bracket bbox reticles,
  targeting reticles, motion trails, and a configurable dark telemetry HUD,
  piping ``bgr24`` frames directly into FFmpeg H.264.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np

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

DEFAULT_POSE_MODEL_PATH = Path("/home/abood/.monebod/models/pose_landmarker_heavy.task")

POSE_LANDMARK_INDEX: dict[str, int] = {
    "nose": 0,
    "left_eye_inner": 1,
    "left_eye": 2,
    "left_eye_outer": 3,
    "right_eye_inner": 4,
    "right_eye": 5,
    "right_eye_outer": 6,
    "left_ear": 7,
    "right_ear": 8,
    "mouth_left": 9,
    "mouth_right": 10,
    "left_shoulder": 11,
    "right_shoulder": 12,
    "left_elbow": 13,
    "right_elbow": 14,
    "left_wrist": 15,
    "right_wrist": 16,
    "left_pinky": 17,
    "right_pinky": 18,
    "left_index": 19,
    "right_index": 20,
    "left_thumb": 21,
    "right_thumb": 22,
    "left_hip": 23,
    "right_hip": 24,
    "left_knee": 25,
    "right_knee": 26,
    "left_ankle": 27,
    "right_ankle": 28,
    "left_heel": 29,
    "right_heel": 30,
    "left_foot_index": 31,
    "right_foot_index": 32,
}


def _parse_color_bgr(value: Any, default: tuple[int, int, int] = (240, 208, 77)) -> tuple[int, int, int]:
    """Parse hex '#RRGGBB' or 3-element BGR sequence into an OpenCV BGR tuple."""
    if isinstance(value, (list, tuple)) and len(value) == 3:
        return tuple(int(max(0, min(255, c))) for c in value)  # type: ignore[return-value]
    if isinstance(value, str):
        text = value.strip().lstrip("#")
        if len(text) == 6:
            try:
                r = int(text[0:2], 16)
                g = int(text[2:4], 16)
                b = int(text[4:6], 16)
                return (b, g, r)
            except ValueError:
                return default
    return default


def _parse_bbox(raw: Any, vw: int, vh: int, normalized: bool) -> Optional[list[float]]:
    """Normalize bbox input ([x, y, w, h] or dict) to pixel [x, y, w, h]."""
    if raw is None:
        return None
    if isinstance(raw, dict):
        vals = [
            float(raw.get("x", 0.0)),
            float(raw.get("y", 0.0)),
            float(raw.get("width", raw.get("w", 0.0))),
            float(raw.get("height", raw.get("h", 0.0))),
        ]
    elif isinstance(raw, (list, tuple)) and len(raw) == 4:
        vals = [float(v) for v in raw]
    else:
        return None
    if normalized:
        vals = [vals[0] * vw, vals[1] * vh, vals[2] * vw, vals[3] * vh]
    return vals


def _parse_anchor(
    raw: Any,
    bbox: Optional[list[float]],
    vw: int,
    vh: int,
    normalized: bool,
) -> tuple[float, float]:
    """Resolve initial (x, y) pixel anchor from explicit anchor or bbox center."""
    if isinstance(raw, (list, tuple)) and len(raw) >= 2:
        ax, ay = float(raw[0]), float(raw[1])
        if normalized:
            ax *= vw
            ay *= vh
        return ax, ay
    if isinstance(raw, dict) and "x" in raw and "y" in raw:
        ax, ay = float(raw["x"]), float(raw["y"])
        if normalized:
            ax *= vw
            ay *= vh
        return ax, ay
    if bbox is not None:
        return bbox[0] + 0.5 * bbox[2], bbox[1] + 0.5 * bbox[3]
    return vw * 0.5, vh * 0.5


def _resolve_landmark_index(landmark: Any) -> Optional[int]:
    """Map a MediaPipe landmark name or integer index to 0..32."""
    if landmark is None:
        return None
    if isinstance(landmark, int):
        return landmark if 0 <= landmark <= 32 else None
    key = str(landmark).strip().lower().replace(" ", "_")
    return POSE_LANDMARK_INDEX.get(key)


@dataclass
class _TargetTrackState:
    """Mutable per-target tracking state across video frames."""

    target_id: str
    label: str
    sublabel: str
    tracking_mode: str
    style: str
    color_bgr: tuple[int, int, int]
    offset: tuple[int, int]
    start_frame: int
    end_frame: int
    trail_enabled: bool
    smoothing: float
    anchor_x: float
    anchor_y: float
    bbox: Optional[list[float]] = None
    landmark_idx: Optional[int] = None
    keyframes: list[dict[str, Any]] = field(default_factory=list)
    flow_pts: Optional[np.ndarray] = None
    frames_since_seed: int = 0
    initialized: bool = False
    trail: list[tuple[int, int]] = field(default_factory=list)
    history: list[dict[str, Any]] = field(default_factory=list)


def _seed_flow_points(
    gray: np.ndarray,
    cx: float,
    cy: float,
    bbox: Optional[list[float]],
    patch_radius: int = 40,
) -> np.ndarray:
    """Detect corner features around anchor/bbox, falling back to a local grid."""
    import cv2

    h, w = gray.shape
    if bbox is not None and bbox[2] >= 10 and bbox[3] >= 10:
        x0 = max(0, int(bbox[0]))
        y0 = max(0, int(bbox[1]))
        x1 = min(w, int(bbox[0] + bbox[2]))
        y1 = min(h, int(bbox[1] + bbox[3]))
    else:
        x0 = max(0, int(cx) - patch_radius)
        y0 = max(0, int(cy) - patch_radius)
        x1 = min(w, int(cx) + patch_radius)
        y1 = min(h, int(cy) + patch_radius)

    if x1 - x0 >= 8 and y1 - y0 >= 8:
        roi = gray[y0:y1, x0:x1]
        corners = cv2.goodFeaturesToTrack(
            roi,
            maxCorners=24,
            qualityLevel=0.01,
            minDistance=6,
            blockSize=5,
        )
        if corners is not None and len(corners) >= 3:
            pts = corners.reshape(-1, 2).astype(np.float32)
            pts[:, 0] += float(x0)
            pts[:, 1] += float(y0)
            return pts.reshape(-1, 1, 2)

    grid: list[list[float]] = []
    step = max(6, min(14, (x1 - x0) // 4 if x1 > x0 else 10))
    for dy in (-step, 0, step):
        for dx in (-step, 0, step):
            px = float(np.clip(cx + dx, 1, max(1, w - 2)))
            py = float(np.clip(cy + dy, 1, max(1, h - 2)))
            grid.append([px, py])
    return np.asarray(grid, dtype=np.float32).reshape(-1, 1, 2)


def _step_optical_flow(
    prev_gray: np.ndarray,
    gray: np.ndarray,
    pts: np.ndarray,
    fb_thresh: float = 2.5,
) -> tuple[float, float, float, np.ndarray]:
    """Run forward-backward PyrLK optical flow and return robust (dx, dy, scale, good_pts)."""
    import cv2

    if pts is None or len(pts) == 0:
        return 0.0, 0.0, 1.0, np.empty((0, 1, 2), dtype=np.float32)

    fwd, st_fwd, _ = cv2.calcOpticalFlowPyrLK(
        prev_gray, gray, pts, None, winSize=(21, 21), maxLevel=3
    )
    if fwd is None or st_fwd is None:
        return 0.0, 0.0, 1.0, np.empty((0, 1, 2), dtype=np.float32)

    bwd, st_bwd, _ = cv2.calcOpticalFlowPyrLK(
        gray, prev_gray, fwd, None, winSize=(21, 21), maxLevel=3
    )
    if bwd is None or st_bwd is None:
        mask = st_fwd.reshape(-1) == 1
    else:
        fb_err = np.linalg.norm((pts - bwd).reshape(-1, 2), axis=1)
        mask = (st_fwd.reshape(-1) == 1) & (st_bwd.reshape(-1) == 1) & (fb_err < fb_thresh)

    if not np.any(mask):
        mask = st_fwd.reshape(-1) == 1
    if not np.any(mask):
        return 0.0, 0.0, 1.0, np.empty((0, 1, 2), dtype=np.float32)

    p0 = pts.reshape(-1, 2)[mask]
    p1 = fwd.reshape(-1, 2)[mask]
    deltas = p1 - p0
    dx = float(np.median(deltas[:, 0]))
    dy = float(np.median(deltas[:, 1]))

    scale = 1.0
    if len(p0) >= 4:
        c0 = np.median(p0, axis=0)
        c1 = np.median(p1, axis=0)
        r0 = np.linalg.norm(p0 - c0, axis=1)
        r1 = np.linalg.norm(p1 - c1, axis=1)
        valid = r0 > 4.0
        if np.any(valid):
            med_ratio = float(np.median(r1[valid] / r0[valid]))
            if 0.85 <= med_ratio <= 1.18:
                scale = med_ratio

    return dx, dy, scale, p1.reshape(-1, 1, 2).astype(np.float32)


def _interpolate_keyframes(
    keyframes: list[dict[str, Any]],
    frame_idx: int,
    fps: float,
    vw: int,
    vh: int,
    normalized: bool,
) -> Optional[tuple[float, float, Optional[list[float]]]]:
    """Linearly interpolate anchor/bbox across user-supplied keyframes."""
    if not keyframes:
        return None

    parsed: list[tuple[int, float, float, Optional[list[float]]]] = []
    for kf in keyframes:
        if "frame" in kf:
            f_idx = int(kf["frame"])
        elif "t" in kf or "timestamp_s" in kf:
            t_val = float(kf.get("t", kf.get("timestamp_s", 0.0)))
            f_idx = int(round(t_val * fps))
        else:
            continue
        bbox = _parse_bbox(kf.get("bbox"), vw, vh, normalized)
        ax, ay = _parse_anchor(kf.get("anchor", kf), bbox, vw, vh, normalized)
        parsed.append((f_idx, ax, ay, bbox))

    if not parsed:
        return None
    parsed.sort(key=lambda item: item[0])
    if frame_idx <= parsed[0][0]:
        _, ax, ay, bb = parsed[0]
        return ax, ay, bb
    if frame_idx >= parsed[-1][0]:
        _, ax, ay, bb = parsed[-1]
        return ax, ay, bb

    for idx in range(len(parsed) - 1):
        f0, x0, y0, b0 = parsed[idx]
        f1, x1, y1, b1 = parsed[idx + 1]
        if f0 <= frame_idx <= f1:
            alpha = (frame_idx - f0) / max(1, f1 - f0)
            ax = x0 + alpha * (x1 - x0)
            ay = y0 + alpha * (y1 - y0)
            bb = None
            if b0 is not None and b1 is not None:
                bb = [b0[k] + alpha * (b1[k] - b0[k]) for k in range(4)]
            return ax, ay, bb
    return None


def _draw_alpha_rect(
    img: np.ndarray,
    pt1: tuple[int, int],
    pt2: tuple[int, int],
    color_bgr: tuple[int, int, int],
    alpha: float = 0.82,
) -> None:
    """Blend a filled rectangle onto ``img`` in place."""
    import cv2

    h, w = img.shape[:2]
    x0 = max(0, min(pt1[0], pt2[0]))
    y0 = max(0, min(pt1[1], pt2[1]))
    x1 = min(w, max(pt1[0], pt2[0]))
    y1 = min(h, max(pt1[1], pt2[1]))
    if x1 <= x0 or y1 <= y0:
        return
    roi = img[y0:y1, x0:x1]
    overlay = np.full_like(roi, color_bgr)
    cv2.addWeighted(overlay, alpha, roi, 1.0 - alpha, 0.0, dst=roi)


def _draw_callout_card(
    frame: np.ndarray,
    ax: int,
    ay: int,
    offset: tuple[int, int],
    label: str,
    sublabel: str,
    color_bgr: tuple[int, int, int],
) -> None:
    """Draw an anchor dot, elbow leader line, and clamped dark callout card."""
    import cv2

    vh, vw = frame.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    (tw1, th1), _ = cv2.getTextSize(label, font, 0.52, 1)
    (tw2, th2), _ = cv2.getTextSize(sublabel, font, 0.40, 1) if sublabel else ((0, 0), 0)
    card_w = max(tw1, tw2) + 26
    card_h = (th1 + 16) + (th2 + 10 if sublabel else 0)

    dx, dy = offset
    if ax + dx + card_w > vw - 12:
        dx = -abs(dx) - card_w
    if ax + dx < 12:
        dx = 12 - ax
    if ay + dy < 12:
        dy = abs(dy)
    if ay + dy + card_h > vh - 12:
        dy = vh - 12 - card_h - ay

    cx = int(np.clip(ax + dx, 12, max(12, vw - card_w - 12)))
    cy = int(np.clip(ay + dy, 12, max(12, vh - card_h - 12)))

    # Leader line from anchor to nearest card edge
    edge_x = cx if cx >= ax else cx + card_w
    edge_y = cy + card_h // 2
    elbow_x = int(ax + 0.45 * (edge_x - ax))
    cv2.line(frame, (ax, ay), (elbow_x, edge_y), color_bgr, 2, cv2.LINE_AA)
    cv2.line(frame, (elbow_x, edge_y), (edge_x, edge_y), color_bgr, 2, cv2.LINE_AA)

    # Anchor pulse dot
    cv2.circle(frame, (ax, ay), 8, (20, 22, 26), -1, cv2.LINE_AA)
    cv2.circle(frame, (ax, ay), 8, color_bgr, 2, cv2.LINE_AA)
    cv2.circle(frame, (ax, ay), 3, color_bgr, -1, cv2.LINE_AA)

    # Card background + accent bar
    _draw_alpha_rect(frame, (cx, cy), (cx + card_w, cy + card_h), (26, 28, 34), alpha=0.84)
    cv2.rectangle(frame, (cx, cy), (cx + 4, cy + card_h), color_bgr, -1)
    cv2.rectangle(frame, (cx, cy), (cx + card_w, cy + card_h), (70, 76, 88), 1)
    cv2.putText(frame, label, (cx + 12, cy + th1 + 8), font, 0.52, (242, 245, 248), 1, cv2.LINE_AA)
    if sublabel:
        cv2.putText(
            frame,
            sublabel,
            (cx + 12, cy + th1 + th2 + 16),
            font,
            0.40,
            (175, 185, 196),
            1,
            cv2.LINE_AA,
        )


def _draw_bbox_reticle(
    frame: np.ndarray,
    bbox: list[float],
    label: str,
    sublabel: str,
    color_bgr: tuple[int, int, int],
) -> None:
    """Draw corner-bracket HUD bounding box and top tag."""
    import cv2

    vh, vw = frame.shape[:2]
    x0 = int(np.clip(bbox[0], 2, vw - 4))
    y0 = int(np.clip(bbox[1], 2, vh - 4))
    x1 = int(np.clip(bbox[0] + bbox[2], x0 + 6, vw - 2))
    y1 = int(np.clip(bbox[1] + bbox[3], y0 + 6, vh - 2))
    tick = max(8, min(24, (x1 - x0) // 4, (y1 - y0) // 4))

    _draw_alpha_rect(frame, (x0, y0), (x1, y1), color_bgr, alpha=0.08)
    corners = [
        ((x0, y0), (x0 + tick, y0), (x0, y0 + tick)),
        ((x1, y0), (x1 - tick, y0), (x1, y0 + tick)),
        ((x0, y1), (x0 + tick, y1), (x0, y1 - tick)),
        ((x1, y1), (x1 - tick, y1), (x1, y1 - tick)),
    ]
    for c, h_pt, v_pt in corners:
        cv2.line(frame, c, h_pt, color_bgr, 2, cv2.LINE_AA)
        cv2.line(frame, c, v_pt, color_bgr, 2, cv2.LINE_AA)

    tag = f"{label} | {sublabel}" if sublabel else label
    font = cv2.FONT_HERSHEY_SIMPLEX
    (tw, th), _ = cv2.getTextSize(tag, font, 0.44, 1)
    ty1 = max(th + 10, y0)
    ty0 = ty1 - th - 10
    _draw_alpha_rect(frame, (x0, ty0), (min(vw - 2, x0 + tw + 14), ty1), (22, 24, 30), alpha=0.86)
    cv2.rectangle(frame, (x0, ty0), (x0 + 3, ty1), color_bgr, -1)
    cv2.putText(frame, tag, (x0 + 8, ty1 - 5), font, 0.44, (240, 244, 248), 1, cv2.LINE_AA)


def _draw_reticle_target(
    frame: np.ndarray,
    ax: int,
    ay: int,
    offset: tuple[int, int],
    label: str,
    sublabel: str,
    color_bgr: tuple[int, int, int],
) -> None:
    """Draw concentric crosshair reticle plus compact label card."""
    import cv2

    cv2.circle(frame, (ax, ay), 16, color_bgr, 1, cv2.LINE_AA)
    cv2.circle(frame, (ax, ay), 6, color_bgr, 2, cv2.LINE_AA)
    cv2.line(frame, (ax - 22, ay), (ax - 10, ay), color_bgr, 1, cv2.LINE_AA)
    cv2.line(frame, (ax + 10, ay), (ax + 22, ay), color_bgr, 1, cv2.LINE_AA)
    cv2.line(frame, (ax, ay - 22), (ax, ay - 10), color_bgr, 1, cv2.LINE_AA)
    cv2.line(frame, (ax, ay + 10), (ax, ay + 22), color_bgr, 1, cv2.LINE_AA)
    _draw_callout_card(frame, ax, ay, offset, label, sublabel, color_bgr)


def _draw_global_hud(
    frame: np.ndarray,
    hud_cfg: dict[str, Any],
    frame_idx: int,
    total_frames: int,
    fps: float,
    active_count: int,
) -> None:
    """Draw the top-left HUD bar with title, active tracks, and timestamp."""
    import cv2

    show_ts = bool(hud_cfg.get("show_timestamp", True))
    title = str(hud_cfg.get("title") or "").strip()
    if not title and not show_ts:
        return

    vh, vw = frame.shape[:2]
    bar_h = 34
    _draw_alpha_rect(frame, (0, 0), (vw, bar_h), (20, 22, 28), alpha=0.78)
    cv2.line(frame, (0, bar_h), (vw, bar_h), (64, 72, 84), 1)
    font = cv2.FONT_HERSHEY_SIMPLEX
    header = title if title else "CV MOTION HUD"
    cv2.putText(frame, header, (14, 22), font, 0.52, (240, 244, 248), 1, cv2.LINE_AA)

    if show_ts:
        cur_s = frame_idx / max(fps, 1e-6)
        mins = int(cur_s // 60)
        secs = cur_s - mins * 60
        meta = f"TRACKS {active_count}   F{frame_idx:04d}/{total_frames:04d}   {mins:02d}:{secs:04.1f}"
        (tw, _), _ = cv2.getTextSize(meta, font, 0.44, 1)
        cv2.putText(
            frame,
            meta,
            (max(14, vw - tw - 14), 22),
            font,
            0.44,
            (130, 224, 238),
            1,
            cv2.LINE_AA,
        )


class CvTrackedOverlay(BaseTool):
    """OpenCV optical-flow & pose/bbox motion-tracked callout/HUD compositor."""

    name = "cv_tracked_overlay"
    version = "0.1.0"
    tier = ToolTier.ANALYZE
    capability = "cv_analytics"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL
    dependencies: list[str] = []
    install_instructions = (
        "Requires opencv-python, numpy, and ffmpeg on PATH. "
        "Optional MediaPipe Pose tracking uses mediapipe and "
        "/home/abood/.monebod/models/pose_landmarker_heavy.task."
    )
    capabilities = [
        "optical_flow_tracking",
        "bbox_motion_tracking",
        "pose_anchor_tracking",
        "callout_compositing",
        "hud_overlay_compositing",
    ]
    best_for = [
        "Pinning callout cards and reticles onto moving objects via PyrLK optical flow",
        "Compositing motion-tracked bounding-box HUDs and pose-anchored labels onto footage",
        "Extracting per-frame anchor trajectories and velocities without manual keyframing",
    ]
    not_good_for = [
        "Full-frame background replacement or generative video synthesis",
    ]
    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=1024, vram_mb=0, disk_mb=150, network_required=False
    )
    side_effects = ["writes composited MP4 video and/or tracking JSON"]
    idempotency_key_fields = ["operation", "input_path", "output_path"]

    input_schema = {
        "type": "object",
        "required": ["input_path"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["compose", "track", "doctor"],
                "default": "compose",
            },
            "input_path": {"type": "string", "description": "Source video file path"},
            "output_path": {"type": "string", "description": "Output MP4 or JSON track path"},
            "track_output_path": {"type": "string", "description": "Optional JSON trajectory export"},
            "targets": {
                "type": "array",
                "items": {"type": "object"},
                "description": "List of tracked callouts/bboxes/pose anchors",
            },
            "callouts": {
                "type": "array",
                "items": {"type": "object"},
                "description": "Alias for 'targets'",
            },
            "normalized": {"type": "boolean", "default": False},
            "reseed_interval": {"type": "integer", "default": 15, "minimum": 1},
            "preserve_audio": {"type": "boolean", "default": True},
            "model_path": {"type": "string", "default": str(DEFAULT_POSE_MODEL_PATH)},
            "hud": {"type": "object", "description": "Global HUD overlay config (title, show_timestamp, show_telemetry)"},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "operation": {"type": "string"},
            "frame_count": {"type": "integer"},
            "fps": {"type": "number"},
            "video_width": {"type": "integer"},
            "video_height": {"type": "integer"},
            "target_count": {"type": "integer"},
            "tracks": {"type": "array"},
            "output_path": {"type": ["string", "null"]},
        },
    }

    @staticmethod
    def _has_module(name: str) -> bool:
        try:
            __import__(name)
            return True
        except ImportError:
            return False

    def _resolve_model_path(self, explicit: Optional[str] = None) -> Path:
        if explicit:
            return Path(explicit).expanduser()
        return DEFAULT_POSE_MODEL_PATH

    def get_status(self) -> ToolStatus:
        if not (self._has_module("cv2") and self._has_module("numpy")):
            return ToolStatus.UNAVAILABLE
        if shutil.which("ffmpeg") is None:
            return ToolStatus.DEGRADED
        return ToolStatus.AVAILABLE

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        operation = (inputs.get("operation") or "compose").strip().lower()
        start = time.time()
        try:
            if operation == "doctor":
                result = self._run_doctor(inputs)
            elif operation in ("compose", "track"):
                result = self._run_pipeline(inputs, render_video=(operation == "compose"))
            else:
                result = ToolResult(
                    success=False,
                    error=f"Unsupported operation {operation!r}; expected compose, track, or doctor.",
                )
        except Exception as exc:
            result = ToolResult(success=False, error=f"CvTrackedOverlay failed: {exc}")

        result.duration_seconds = round(time.time() - start, 3)
        return result

    def _run_doctor(self, inputs: dict[str, Any]) -> ToolResult:
        model_path = self._resolve_model_path(inputs.get("model_path"))
        checks = {
            "cv2": self._has_module("cv2"),
            "numpy": self._has_module("numpy"),
            "ffmpeg": shutil.which("ffmpeg") is not None,
            "mediapipe": self._has_module("mediapipe"),
            "pose_landmarker_model": model_path.is_file(),
        }
        return ToolResult(
            success=checks["cv2"] and checks["numpy"] and checks["ffmpeg"],
            data={
                "operation": "doctor",
                "status": self.get_status().value,
                "checks": checks,
            },
        )

    def _build_targets(
        self,
        raw_targets: list[dict[str, Any]],
        vw: int,
        vh: int,
        fps: float,
        total_frames: int,
        normalized: bool,
    ) -> list[_TargetTrackState]:
        states: list[_TargetTrackState] = []
        for idx, cfg in enumerate(raw_targets):
            tid = str(cfg.get("id") or f"target_{idx + 1}")
            label = str(cfg.get("label") or tid)
            sublabel = str(cfg.get("sublabel") or "")
            landmark_idx = _resolve_landmark_index(cfg.get("landmark"))
            bbox = _parse_bbox(cfg.get("bbox"), vw, vh, normalized)
            ax, ay = _parse_anchor(cfg.get("anchor"), bbox, vw, vh, normalized)

            mode = str(cfg.get("tracking_mode") or "auto").strip().lower()
            if mode == "auto":
                if landmark_idx is not None:
                    mode = "pose"
                elif cfg.get("keyframes"):
                    mode = "keyframes"
                elif bbox is not None:
                    mode = "bbox"
                else:
                    mode = "optical_flow"

            style = str(cfg.get("style") or ("bbox" if mode == "bbox" else "callout")).strip().lower()
            raw_off = cfg.get("offset") or (44, -46)
            offset = (int(raw_off[0]), int(raw_off[1]))

            start_f = (
                int(cfg["start_frame"])
                if "start_frame" in cfg
                else int(round(float(cfg.get("start_time", 0.0)) * fps))
            )
            end_f = (
                int(cfg["end_frame"])
                if "end_frame" in cfg
                else (
                    int(round(float(cfg["end_time"]) * fps))
                    if "end_time" in cfg
                    else total_frames - 1
                )
            )
            smoothing = float(np.clip(float(cfg.get("smoothing", 0.4)), 0.0, 0.95))
            states.append(
                _TargetTrackState(
                    target_id=tid,
                    label=label,
                    sublabel=sublabel,
                    tracking_mode=mode,
                    style=style,
                    color_bgr=_parse_color_bgr(cfg.get("color")),
                    offset=offset,
                    start_frame=max(0, start_f),
                    end_frame=max(0, end_f),
                    trail_enabled=bool(cfg.get("trail", False)),
                    smoothing=smoothing,
                    anchor_x=ax,
                    anchor_y=ay,
                    bbox=bbox,
                    landmark_idx=landmark_idx,
                    keyframes=list(cfg.get("keyframes") or []),
                )
            )
        return states

    def _run_pipeline(self, inputs: dict[str, Any], *, render_video: bool) -> ToolResult:
        raw_input = inputs.get("input_path") or inputs.get("video_path")
        if not raw_input:
            return ToolResult(success=False, error="CvTrackedOverlay requires 'input_path'.")

        video_path = Path(raw_input)
        if not video_path.is_file():
            return ToolResult(success=False, error=f"Input video not found: {video_path}")

        if render_video and shutil.which("ffmpeg") is None:
            return ToolResult(success=False, error="ffmpeg binary not found on PATH.")

        import cv2

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return ToolResult(success=False, error=f"Unable to open video: {video_path}")

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if fps <= 0.0:
            fps = float(inputs.get("fps") or 30.0)
        vw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        vh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        est_frames = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1))

        raw_targets = inputs.get("targets")
        if raw_targets is None:
            raw_targets = inputs.get("callouts") or []
        if not isinstance(raw_targets, list):
            cap.release()
            return ToolResult(success=False, error="'targets'/'callouts' must be a list.")

        normalized = bool(inputs.get("normalized", False))
        reseed_interval = max(1, int(inputs.get("reseed_interval", 15)))
        hud_cfg = inputs.get("hud") if isinstance(inputs.get("hud"), dict) else {}
        show_telemetry = bool(hud_cfg.get("show_telemetry", True))
        show_flow = bool(hud_cfg.get("show_flow_vectors", False))

        targets = self._build_targets(raw_targets, vw, vh, fps, est_frames * 2, normalized)
        needs_pose = any(t.tracking_mode == "pose" and t.landmark_idx is not None for t in targets)

        landmarker = None
        mp_module = None
        if needs_pose:
            model_path = self._resolve_model_path(inputs.get("model_path"))
            if not model_path.is_file():
                cap.release()
                return ToolResult(
                    success=False,
                    error=f"Pose tracking requested, but model not found: {model_path}",
                )
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision as mp_vision

            mp_module = mp
            opts = mp_vision.PoseLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
                running_mode=mp_vision.RunningMode.VIDEO,
                num_poses=1,
                min_pose_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            landmarker = mp_vision.PoseLandmarker.create_from_options(opts)

        out_w = vw if vw % 2 == 0 else vw + 1
        out_h = vh if vh % 2 == 0 else vh + 1
        out_mp4: Optional[Path] = None
        proc: Optional[subprocess.Popen[bytes]] = None
        if render_video:
            out_mp4 = Path(
                inputs.get("output_path")
                or str(video_path.with_name(f"{video_path.stem}_tracked.mp4"))
            )
            out_mp4.parent.mkdir(parents=True, exist_ok=True)
            preserve_audio = bool(inputs.get("preserve_audio", True))
            cmd = [
                "ffmpeg",
                "-y",
                "-f",
                "rawvideo",
                "-vcodec",
                "rawvideo",
                "-pix_fmt",
                "bgr24",
                "-s",
                f"{out_w}x{out_h}",
                "-r",
                f"{fps:.3f}",
                "-i",
                "-",
            ]
            if preserve_audio:
                cmd.extend(["-i", str(video_path), "-map", "0:v:0", "-map", "1:a?"])
            cmd.extend(
                [
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    "18",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                ]
            )
            if preserve_audio:
                cmd.extend(["-c:a", "aac", "-shortest"])
            cmd.append(str(out_mp4))
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

        prev_gray: Optional[np.ndarray] = None
        frame_idx = 0
        last_ts_ms = -1

        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

                pose_pts = None
                if landmarker is not None and mp_module is not None:
                    ts_ms = max(last_ts_ms + 1, int(round(frame_idx * 1000.0 / fps)))
                    last_ts_ms = ts_ms
                    mp_img = mp_module.Image(
                        image_format=mp_module.ImageFormat.SRGB,
                        data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB),
                    )
                    res = landmarker.detect_for_video(mp_img, ts_ms)
                    if res.pose_landmarks:
                        pose_pts = res.pose_landmarks[0]

                vis = frame.copy() if render_video else None
                active_count = 0

                for tgt in targets:
                    if frame_idx < tgt.start_frame or frame_idx > tgt.end_frame:
                        continue
                    active_count += 1
                    prev_x, prev_y = tgt.anchor_x, tgt.anchor_y
                    method_used = tgt.tracking_mode

                    if tgt.tracking_mode == "keyframes" and tgt.keyframes:
                        kf_val = _interpolate_keyframes(
                            tgt.keyframes, frame_idx, fps, vw, vh, normalized
                        )
                        if kf_val is not None:
                            raw_x, raw_y, raw_bb = kf_val
                            if tgt.initialized and tgt.smoothing > 0:
                                alpha = 1.0 - tgt.smoothing
                                tgt.anchor_x = alpha * raw_x + (1.0 - alpha) * prev_x
                                tgt.anchor_y = alpha * raw_y + (1.0 - alpha) * prev_y
                            else:
                                tgt.anchor_x, tgt.anchor_y = raw_x, raw_y
                            if raw_bb is not None:
                                tgt.bbox = raw_bb
                        tgt.initialized = True
                    elif tgt.tracking_mode == "pose" and tgt.landmark_idx is not None and pose_pts is not None:
                        lm_pt = pose_pts[tgt.landmark_idx]
                        raw_x = float(lm_pt.x * vw)
                        raw_y = float(lm_pt.y * vh)
                        if tgt.initialized and tgt.smoothing > 0:
                            alpha = 1.0 - tgt.smoothing
                            tgt.anchor_x = alpha * raw_x + (1.0 - alpha) * prev_x
                            tgt.anchor_y = alpha * raw_y + (1.0 - alpha) * prev_y
                        else:
                            tgt.anchor_x, tgt.anchor_y = raw_x, raw_y
                        tgt.flow_pts = _seed_flow_points(gray, tgt.anchor_x, tgt.anchor_y, tgt.bbox)
                        tgt.initialized = True
                    else:
                        if not tgt.initialized or prev_gray is None:
                            tgt.flow_pts = _seed_flow_points(gray, tgt.anchor_x, tgt.anchor_y, tgt.bbox)
                            tgt.frames_since_seed = 0
                            tgt.initialized = True
                        else:
                            dx, dy, scale, good_pts = _step_optical_flow(prev_gray, gray, tgt.flow_pts)
                            method_used = "optical_flow_fallback" if tgt.tracking_mode == "pose" else tgt.tracking_mode
                            raw_x = float(np.clip(prev_x + dx, 0.0, max(0.0, vw - 1.0)))
                            raw_y = float(np.clip(prev_y + dy, 0.0, max(0.0, vh - 1.0)))
                            alpha = 1.0 - tgt.smoothing
                            tgt.anchor_x = alpha * raw_x + (1.0 - alpha) * prev_x
                            tgt.anchor_y = alpha * raw_y + (1.0 - alpha) * prev_y
                            if tgt.bbox is not None:
                                bx, by, bw, bh = tgt.bbox
                                new_bw = max(8.0, bw * scale)
                                new_bh = max(8.0, bh * scale)
                                cx_b = bx + 0.5 * bw + (tgt.anchor_x - prev_x)
                                cy_b = by + 0.5 * bh + (tgt.anchor_y - prev_y)
                                tgt.bbox = [cx_b - 0.5 * new_bw, cy_b - 0.5 * new_bh, new_bw, new_bh]
                            tgt.frames_since_seed += 1
                            if len(good_pts) < 4 or tgt.frames_since_seed >= reseed_interval:
                                tgt.flow_pts = _seed_flow_points(gray, tgt.anchor_x, tgt.anchor_y, tgt.bbox)
                                tgt.frames_since_seed = 0
                            else:
                                tgt.flow_pts = good_pts

                    vx = (tgt.anchor_x - prev_x) * fps if len(tgt.history) > 0 else 0.0
                    vy = (tgt.anchor_y - prev_y) * fps if len(tgt.history) > 0 else 0.0
                    speed_px_s = math.hypot(vx, vy)
                    ix, iy = int(round(tgt.anchor_x)), int(round(tgt.anchor_y))
                    tgt.trail.append((ix, iy))
                    tgt.history.append(
                        {
                            "frame": frame_idx,
                            "timestamp_s": round(frame_idx / fps, 4),
                            "x": round(tgt.anchor_x, 2),
                            "y": round(tgt.anchor_y, 2),
                            "vx_px_s": round(vx, 2),
                            "vy_px_s": round(vy, 2),
                            "speed_px_s": round(speed_px_s, 2),
                            "bbox": [round(v, 2) for v in tgt.bbox] if tgt.bbox is not None else None,
                            "method": method_used,
                        }
                    )

                    if vis is not None:
                        if show_flow and tgt.flow_pts is not None:
                            for pt in tgt.flow_pts.reshape(-1, 2):
                                cv2.circle(vis, (int(pt[0]), int(pt[1])), 2, tgt.color_bgr, -1)
                        if tgt.trail_enabled and len(tgt.trail) >= 2:
                            recent = tgt.trail[-40:]
                            for j in range(1, len(recent)):
                                cv2.line(vis, recent[j - 1], recent[j], tgt.color_bgr, 2, cv2.LINE_AA)

                        sub = tgt.sublabel
                        if not sub and show_telemetry:
                            sub = f"({ix}, {iy})  {speed_px_s:.0f} px/s"

                        if tgt.style == "bbox" and tgt.bbox is not None:
                            _draw_bbox_reticle(vis, tgt.bbox, tgt.label, sub, tgt.color_bgr)
                        elif tgt.style == "reticle":
                            _draw_reticle_target(vis, ix, iy, tgt.offset, tgt.label, sub, tgt.color_bgr)
                        else:
                            _draw_callout_card(vis, ix, iy, tgt.offset, tgt.label, sub, tgt.color_bgr)

                if vis is not None and proc is not None and proc.stdin is not None:
                    _draw_global_hud(vis, hud_cfg, frame_idx, est_frames, fps, active_count)
                    if out_w != vw or out_h != vh:
                        padded = np.zeros((out_h, out_w, 3), dtype=np.uint8)
                        padded[:vh, :vw] = vis
                        vis = padded
                    proc.stdin.write(vis.tobytes())

                prev_gray = gray
                frame_idx += 1
        finally:
            cap.release()
            if landmarker is not None:
                landmarker.close()
            if proc is not None and proc.stdin is not None:
                proc.stdin.close()

        if proc is not None:
            stderr_bytes = proc.stderr.read() if proc.stderr else b""
            rc = proc.wait()
            if rc != 0:
                err_msg = stderr_bytes.decode("utf-8", errors="replace").strip()
                return ToolResult(success=False, error=f"FFmpeg exited with code {rc}: {err_msg}")

        if frame_idx == 0:
            return ToolResult(success=False, error=f"Video contains 0 readable frames: {video_path}")

        tracks_out = [
            {
                "id": t.target_id,
                "label": t.label,
                "tracking_mode": t.tracking_mode,
                "style": t.style,
                "tracked_frames": len(t.history),
                "trajectory": t.history,
            }
            for t in targets
        ]

        artifacts: list[str] = []
        if out_mp4 is not None:
            artifacts.append(str(out_mp4))

        data: dict[str, Any] = {
            "operation": "compose" if render_video else "track",
            "input_path": str(video_path),
            "output_path": str(out_mp4) if out_mp4 else None,
            "fps": fps,
            "video_width": vw,
            "video_height": vh,
            "frame_count": frame_idx,
            "duration_seconds": round(frame_idx / fps, 3),
            "target_count": len(tracks_out),
            "tracks": tracks_out,
        }

        track_json_raw = inputs.get("track_output_path") or (
            inputs.get("output_path") if not render_video else None
        )
        if track_json_raw:
            track_path = Path(track_json_raw)
            track_path.parent.mkdir(parents=True, exist_ok=True)
            track_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            artifacts.append(str(track_path))
            data["track_output_path"] = str(track_path)

        return ToolResult(success=True, data=data, artifacts=artifacts)
