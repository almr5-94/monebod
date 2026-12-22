"""Compile atomic shot specs into exact Google Flow and Runway requests (spends nothing)."""

from __future__ import annotations

import time
from typing import Any

from lib.film_company.compiler import compile_sheet
from tools.base_tool import BaseTool, Determinism, ExecutionMode, ResourceProfile, ToolResult, ToolStability, ToolTier
from tools.film._common import FILM_INPUTS, write_artifact


class FilmShotCompiler(BaseTool):
    name = "film_shot_compiler"
    version = "1.0.0"
    tier = ToolTier.CORE
    capability = "film_planning"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    agent_skills = ["google-flow"]
    capabilities = ["resolve_shot_inheritance", "compile_flow_requests", "compile_runway_requests", "prompt_blocks"]
    best_for = ["turning a directed shot sheet into word-for-word generator requests",
                "showing which atomic decisions are still open or defaulted"]
    not_good_for = ["making the media itself: hand each request to prepare_flow_call / prepare_runway_call, then elect"]
    input_schema = {
        "type": "object",
        "required": ["bible", "shot_specs"],
        "properties": {**FILM_INPUTS,
                       "aspect": {"type": "string", "description": "Override the master aspect (e.g. 9:16 for a vertical master)"},
                       "shot_ids": {"type": "array", "items": {"type": "string"}},
                       "stage": {"type": "string", "default": "shoot"}},
    }
    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=256)
    idempotency_key_fields = ["bible", "shot_specs", "aspect", "shot_ids"]
    side_effects = ["writes the compiled sheet to output_path when given"]
    user_visible_verification = ["Read each shot's keyframe and video prompt aloud: it should describe exactly the frame the director pictured",
                                 "Check atomic_gaps is empty for hero shots"]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        try:
            data = compile_sheet(inputs["bible"], inputs["shot_specs"], stage=inputs.get("stage", "shoot"),
                                 aspect=inputs.get("aspect"), shot_ids=inputs.get("shot_ids"))
        except (KeyError, TypeError, ValueError, FileNotFoundError) as exc:
            return ToolResult(success=False, error=f"could not compile the shot sheet: {exc}")
        return ToolResult(success=True, data=data, artifacts=write_artifact(data, inputs.get("output_path")),
                          duration_seconds=round(time.time() - start, 3))
