"""The script supervisor: continuity across the shot sheet (180-degree line, wardrobe, light, references)."""

from __future__ import annotations

import time
from typing import Any

from lib.film_company.continuity import check_continuity
from tools.base_tool import BaseTool, Determinism, ExecutionMode, ResourceProfile, ToolResult, ToolStability, ToolTier
from tools.film._common import FILM_INPUTS, write_artifact


class ContinuityCheck(BaseTool):
    name = "continuity_check"
    version = "1.0.0"
    tier = ToolTier.CORE
    capability = "film_planning"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    capabilities = ["continuity_report", "axis_180", "screen_direction", "wardrobe_continuity", "light_direction",
                    "jump_cut", "reference_limits"]
    best_for = ["catching continuity errors on paper, before any credit is spent"]
    input_schema = {"type": "object", "required": ["bible", "shot_specs"], "properties": dict(FILM_INPUTS)}
    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=256)
    idempotency_key_fields = ["bible", "shot_specs"]
    side_effects = ["writes the continuity_report to output_path when given"]
    user_visible_verification = ["Every warning is either fixed in the sheet or explained in the shot's continuity.notes"]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        try:
            report = check_continuity(inputs["bible"], inputs["shot_specs"])
        except (KeyError, TypeError, ValueError, FileNotFoundError) as exc:
            return ToolResult(success=False, error=f"could not read the sheet: {exc}")
        return ToolResult(success=True, data=report, artifacts=write_artifact(report, inputs.get("output_path")),
                          duration_seconds=round(time.time() - start, 3))
