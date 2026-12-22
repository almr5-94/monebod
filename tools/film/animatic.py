"""The animatic: the storyboard played back at the cut's real timing, free, with FFmpeg."""

from __future__ import annotations

import shutil
import time
from typing import Any

from lib.film_company.animatic import plan_animatic, render_animatic
from tools.base_tool import BaseTool, Determinism, ExecutionMode, ResourceProfile, ToolResult, ToolStability, ToolTier
from tools.film._common import FILM_INPUTS


class Animatic(BaseTool):
    name = "animatic"
    version = "1.0.0"
    tier = ToolTier.CORE
    capability = "film_planning"
    provider = "ffmpeg"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    dependencies = ["cmd:ffmpeg"]
    capabilities = ["animatic", "storyboard_timing", "previs"]
    best_for = ["judging pace and timing before any video credit is spent",
                "showing the owner the whole film as frames on the scratch read"]
    input_schema = {
        "type": "object",
        "required": ["bible", "shot_specs", "output_path"],
        "properties": {
            **{k: v for k, v in FILM_INPUTS.items() if k != "output_path"},
            "output_path": {"type": "string", "description": "The animatic .mp4, under projects/<id>/renders/"},
            "frames": {"type": "object", "additionalProperties": {"type": "string"},
                       "description": "shot_id -> storyboard frame path (overrides generation.keyframe)"},
            "frames_dir": {"type": "string",
                           "description": "Folder of <shot_id>_v<n>.png frames; the newest version of each is used"},
            "aspect": {"type": "string", "description": "e.g. 16:9 or 9:16 (default: the bible's look.aspect_ratio)"},
            "long_side": {"type": "integer", "default": 1280, "minimum": 320, "maximum": 3840},
            "audio_path": {"type": "string", "description": "Scratch read or temp track to lay under the frames"},
            "burn_band": {"type": "boolean", "default": True,
                          "description": "Burn the shot id, size, lens, move, running time and next cut along the bottom"},
            "plan_only": {"type": "boolean", "default": False, "description": "Return the timing plan without rendering"},
        },
    }
    resource_profile = ResourceProfile(cpu_cores=2, ram_mb=512)
    idempotency_key_fields = ["bible", "shot_specs", "frames", "frames_dir", "aspect", "long_side", "audio_path"]
    side_effects = ["writes the animatic mp4 to output_path; an earlier file there moves to components/"]
    user_visible_verification = ["Every shot holds for its own duration and the total matches the shot sheet",
                                 "Shots without a storyboard frame show a slate card, never a blank"]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        try:
            plan = plan_animatic(inputs["bible"], inputs["shot_specs"], frames=inputs.get("frames"),
                                 frames_dir=inputs.get("frames_dir"), aspect=inputs.get("aspect"),
                                 long_side=int(inputs.get("long_side") or 1280))
        except (KeyError, TypeError, ValueError, FileNotFoundError) as exc:
            return ToolResult(success=False, error=f"could not plan the animatic: {exc}")
        if inputs.get("plan_only"):
            return ToolResult(success=True, data=plan, duration_seconds=round(time.time() - start, 3))
        if not shutil.which("ffmpeg"):
            return ToolResult(success=False, error="ffmpeg is not installed", data=plan)
        try:
            out = render_animatic(plan, inputs["output_path"], audio_path=inputs.get("audio_path"),
                                  burn_band=inputs.get("burn_band", True) is not False)
        except (RuntimeError, FileNotFoundError, OSError) as exc:
            return ToolResult(success=False, error=str(exc), data=plan)
        plan.update(out)
        return ToolResult(success=True, data=plan, artifacts=[out["path"]],
                          duration_seconds=round(time.time() - start, 3))
