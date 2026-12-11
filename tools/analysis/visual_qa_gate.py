"""Automated Visual QA Gate with BT.709 luminance, clipping, motion, and contact-sheet checks.

Implements the §6.1.4 / §6.3.5 visual verification gate:
- Extracts stratified sampled frames from video via FFmpeg
- Computes BT.709 luminance ``Y = 0.2126*R + 0.7152*G + 0.0722*B``
- Rejects blank/flat frames (``min(std(Y)) < 3.5``)
- Rejects clipped/saturated frames (``> 96%`` black ``Y < 4`` or white ``Y > 251``)
- Rejects frozen/duplicate sequences (``mean_diff < 1.2`` across sampled frames)
- Emits a labeled ``contact_sheet.png`` via FFmpeg ``tile`` filter
"""

from __future__ import annotations

import json
import math
import subprocess
import time
from pathlib import Path
from typing import Any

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
    ToolTier,
)

DEFAULT_NUM_FRAMES = 12
DEFAULT_MIN_LUMA_STD = 3.5
DEFAULT_MAX_SATURATED_PCT = 96.0
DEFAULT_MIN_MEAN_DIFF = 1.2


def compute_bt709_luminance(image_path: str | Path) -> np.ndarray:
    """Load an image as RGB float32 and return BT.709 luminance ``Y``."""
    rgb = np.asarray(Image.open(image_path).convert("RGB"), dtype=np.float32)
    return 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]


def evaluate_frames(
    frame_paths: list[Path],
    *,
    min_luma_std: float = DEFAULT_MIN_LUMA_STD,
    max_saturated_pct: float = DEFAULT_MAX_SATURATED_PCT,
    min_mean_diff: float = DEFAULT_MIN_MEAN_DIFF,
    require_motion: bool = True,
) -> dict[str, Any]:
    """Evaluate extracted frames for blank, clipped, and frozen-motion defects."""
    if not frame_paths:
        return {
            "passed": False,
            "frame_count": 0,
            "min_luma_std": 0.0,
            "mean_diff": 0.0,
            "blank_frames": [],
            "clipped_frames": [],
            "frozen": True,
            "frames": [],
            "failure_reasons": ["No frames extracted for visual QA"],
        }

    lumas: list[np.ndarray] = []
    blank_frames: list[str] = []
    clipped_frames: list[str] = []
    frame_stats: list[dict[str, Any]] = []

    for path in frame_paths:
        y = compute_bt709_luminance(path)
        lumas.append(y)
        std_v = float(np.std(y))
        mean_v = float(np.mean(y))
        black_pct = float(np.mean(y < 4.0) * 100.0)
        white_pct = float(np.mean(y > 251.0) * 100.0)
        sat_pct = max(black_pct, white_pct)

        if std_v < min_luma_std:
            blank_frames.append(path.name)
        if black_pct > max_saturated_pct or white_pct > max_saturated_pct:
            clipped_frames.append(path.name)

        frame_stats.append(
            {
                "file": path.name,
                "mean_luma": round(mean_v, 3),
                "std_luma": round(std_v, 3),
                "black_pct": round(black_pct, 2),
                "white_pct": round(white_pct, 2),
                "saturated_pct": round(sat_pct, 2),
            }
        )

    min_std = min(item["std_luma"] for item in frame_stats)

    if len(lumas) >= 2:
        # Compare consecutive frames resized to the first frame's shape if needed
        base_shape = lumas[0].shape
        diffs = [
            float(np.mean(np.abs(lumas[i] - lumas[i - 1])))
            for i in range(1, len(lumas))
            if lumas[i].shape == base_shape and lumas[i - 1].shape == base_shape
        ]
        mean_diff = float(np.mean(diffs)) if diffs else 0.0
    else:
        mean_diff = 0.0

    frozen = bool(require_motion and len(lumas) >= 2 and mean_diff < min_mean_diff)

    failure_reasons: list[str] = []
    if blank_frames:
        failure_reasons.append(
            f"Blank/flat frames detected (min_luma_std={min_std:.3f} < {min_luma_std}): {blank_frames}"
        )
    if clipped_frames:
        failure_reasons.append(
            f"Clipped/saturated frames detected (>{max_saturated_pct}% saturated): {clipped_frames}"
        )
    if frozen:
        failure_reasons.append(
            f"Frozen/duplicate sequence detected (mean_diff={mean_diff:.3f} < {min_mean_diff})"
        )

    passed = len(failure_reasons) == 0
    return {
        "passed": passed,
        "frame_count": len(frame_paths),
        "min_luma_std": round(min_std, 3),
        "mean_diff": round(mean_diff, 3),
        "blank_frames": blank_frames,
        "clipped_frames": clipped_frames,
        "frozen": frozen,
        "frames": frame_stats,
        "failure_reasons": failure_reasons,
    }


def build_contact_sheet(frame_paths: list[Path], sheet_path: Path) -> Path:
    """Tile sampled frames into a labeled contact sheet image via FFmpeg."""
    if not frame_paths:
        raise ValueError("Cannot build contact sheet from empty frame list")

    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    concat_file = sheet_path.parent / "concat.txt"
    lines = [
        f"file '{str(p.resolve()).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'"
        for p in frame_paths
    ]
    concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    n = len(frame_paths)
    cols = 4 if n >= 4 else n
    rows = max(1, math.ceil(n / cols))
    if n == 12:
        cols, rows = 4, 3

    from tools.video.ffmpeg_mastering import ffmpeg_has_filter, stamp_grid_badges

    has_drawtext = ffmpeg_has_filter("drawtext")
    vf_parts = [
        "scale=480:270:force_original_aspect_ratio=decrease",
        "pad=480:270:(ow-iw)/2:(oh-ih)/2:color=black",
    ]
    if has_drawtext:
        vf_parts.append(
            "drawtext=text='T%{n}':x=10:y=10:fontsize=20:fontcolor=yellow:box=1:boxcolor=black@0.65"
        )
    vf_parts.append(f"tile={cols}x{rows}:padding=4:margin=4:color=0x111111")
    vf = ",".join(vf_parts)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_file),
            "-vf",
            vf,
            "-frames:v",
            "1",
            str(sheet_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    if not has_drawtext:
        stamp_grid_badges(
            sheet_path,
            columns=cols,
            rows=rows,
            tile_width=480,
            tile_height=270,
            labels=[f"T{i}" for i in range(n)],
            margin=4,
            padding=4,
        )
    return sheet_path


def _probe_video_duration(video_path: Path) -> float:
    """Return video duration in seconds via ffprobe, or 0.0 if unknown."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        return 0.0
    try:
        data = json.loads(proc.stdout)
        return max(0.0, float(data.get("format", {}).get("duration", 0.0) or 0.0))
    except Exception:
        return 0.0


def extract_sampled_frames(
    video_path: Path,
    out_dir: Path,
    *,
    num_frames: int = DEFAULT_NUM_FRAMES,
) -> list[Path]:
    """Extract *num_frames* stratified PNG frames from *video_path* via FFmpeg."""
    out_dir.mkdir(parents=True, exist_ok=True)
    duration = _probe_video_duration(video_path)
    extracted: list[Path] = []

    if duration > 0.0:
        end_ts = max(0.0, duration - max(0.04, duration * 0.02))
        timestamps = (
            [0.0]
            if num_frames <= 1 or end_ts <= 0.0
            else [float(t) for t in np.linspace(0.0, end_ts, num_frames)]
        )
        for idx, ts in enumerate(timestamps):
            dst = out_dir / f"frame_{idx:02d}.png"
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-ss",
                    f"{ts:.4f}",
                    "-i",
                    str(video_path),
                    "-frames:v",
                    "1",
                    str(dst),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            if dst.is_file():
                extracted.append(dst)
    else:
        fps_expr = "4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(video_path),
                "-vf",
                f"fps={fps_expr}",
                "-frames:v",
                str(num_frames),
                str(out_dir / "frame_%02d.png"),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        extracted = sorted(out_dir.glob("frame_*.png"))

    return extracted


class VisualQaGate(BaseTool):
    name = "visual_qa_gate"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "analysis"
    provider = "ffmpeg"
    stability = ToolStability.PRODUCTION
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["cmd:ffmpeg", "cmd:ffprobe", "python:numpy", "python:PIL"]
    install_instructions = "Install FFmpeg, numpy, and Pillow."
    agent_skills = ["ffmpeg"]
    capabilities = [
        "visual_qa_gate",
        "luminance_telemetry",
        "frozen_frame_detection",
        "contact_sheet",
    ]
    best_for = [
        "gating rendered videos against blank, clipped, or frozen-duplicate frames",
        "producing a 4x3 labeled contact_sheet.png for visual review",
    ]

    input_schema = {
        "type": "object",
        "required": ["input_path"],
        "properties": {
            "input_path": {
                "type": "string",
                "description": "Path to video file to inspect.",
            },
            "output_dir": {
                "type": "string",
                "description": "Directory for sampled frames and contact_sheet.png.",
            },
            "contact_sheet_path": {
                "type": "string",
                "description": "Optional explicit output path for contact_sheet.png.",
            },
            "num_frames": {
                "type": "integer",
                "default": DEFAULT_NUM_FRAMES,
                "description": "Number of stratified frames to sample (default 12).",
            },
            "min_luma_std": {
                "type": "number",
                "default": DEFAULT_MIN_LUMA_STD,
            },
            "max_saturated_pct": {
                "type": "number",
                "default": DEFAULT_MAX_SATURATED_PCT,
            },
            "min_mean_diff": {
                "type": "number",
                "default": DEFAULT_MIN_MEAN_DIFF,
            },
            "require_motion": {
                "type": "boolean",
                "default": True,
            },
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=512, vram_mb=0, disk_mb=200, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = ["input_path", "num_frames", "min_luma_std", "min_mean_diff"]
    side_effects = ["writes sampled PNG frames and contact_sheet.png to output_dir"]

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        raw_input = inputs.get("input_path") or inputs.get("video_path")
        if not raw_input:
            return ToolResult(success=False, error="input_path is required")
        video_path = Path(raw_input)
        if not video_path.is_file():
            return ToolResult(success=False, error=f"Input video not found: {video_path}")

        start = time.time()
        out_dir = Path(inputs.get("output_dir") or (video_path.parent / "visual_qa_gate"))
        sheet_path = Path(inputs.get("contact_sheet_path") or (out_dir / "contact_sheet.png"))
        num_frames = max(1, int(inputs.get("num_frames", DEFAULT_NUM_FRAMES)))
        min_luma_std = float(inputs.get("min_luma_std", DEFAULT_MIN_LUMA_STD))
        max_saturated_pct = float(inputs.get("max_saturated_pct", DEFAULT_MAX_SATURATED_PCT))
        min_mean_diff = float(inputs.get("min_mean_diff", DEFAULT_MIN_MEAN_DIFF))
        require_motion = bool(inputs.get("require_motion", True))

        try:
            frames = extract_sampled_frames(video_path, out_dir, num_frames=num_frames)
            evaluation = evaluate_frames(
                frames,
                min_luma_std=min_luma_std,
                max_saturated_pct=max_saturated_pct,
                min_mean_diff=min_mean_diff,
                require_motion=require_motion,
            )
            artifacts: list[str] = []
            if frames:
                built_sheet = build_contact_sheet(frames, sheet_path)
                evaluation["contact_sheet"] = str(built_sheet)
                artifacts.append(str(built_sheet))
                artifacts.extend(str(p) for p in frames)
            else:
                evaluation["contact_sheet"] = None
        except Exception as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                duration_seconds=round(time.time() - start, 3),
            )

        elapsed = round(time.time() - start, 3)
        if not evaluation["passed"]:
            return ToolResult(
                success=False,
                error="; ".join(evaluation["failure_reasons"]),
                data=evaluation,
                artifacts=artifacts,
                duration_seconds=elapsed,
            )
        return ToolResult(
            success=True,
            data=evaluation,
            artifacts=artifacts,
            duration_seconds=elapsed,
        )
