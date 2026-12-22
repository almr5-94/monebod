"""The production office: budget in Flow and Runway credits, shoot days, call sheets, elections owed."""

from __future__ import annotations

import time
from typing import Any

from lib.film_company.office import office_summary, plan_office
from tools.base_tool import BaseTool, Determinism, ExecutionMode, ResourceProfile, ToolResult, ToolStability, ToolTier
from tools.film._common import FILM_INPUTS, write_artifact


class ProductionOffice(BaseTool):
    name = "production_office"
    version = "1.0.0"
    tier = ToolTier.CORE
    capability = "film_planning"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    capabilities = ["budget", "shoot_schedule", "call_sheets", "elections_needed"]
    best_for = ["pricing a film before the first paid call", "ordering the shoot so references stay locked"]
    input_schema = {"type": "object", "required": ["bible", "shot_specs"],
                    "properties": {**FILM_INPUTS, "include_alternates": {"type": "boolean", "default": False}}}
    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=256)
    idempotency_key_fields = ["bible", "shot_specs", "include_alternates"]
    side_effects = ["writes the production_office artifact to output_path when given"]
    user_visible_verification = ["The totals match the quotes shown before each election",
                                 "within_ceiling is true, or the owner raised the ceiling"]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        try:
            office = plan_office(inputs["bible"], inputs["shot_specs"],
                                 include_alternates=bool(inputs.get("include_alternates")))
        except (KeyError, TypeError, ValueError, FileNotFoundError) as exc:
            return ToolResult(success=False, error=f"could not plan the production: {exc}")
        office["metadata"]["summary"] = office_summary(office)
        return ToolResult(success=True, data=office, artifacts=write_artifact(office, inputs.get("output_path")),
                          duration_seconds=round(time.time() - start, 3))
