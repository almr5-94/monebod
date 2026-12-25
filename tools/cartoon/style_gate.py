"""The style gate: measured rules from the pixels, then three questions to the local vision model."""

from __future__ import annotations

import time
from typing import Any

from lib.cartoon import gate, style
from tools.base_tool import BaseTool, Determinism, ExecutionMode, ResourceProfile, ToolResult, ToolStability, ToolTier
from tools.cartoon._common import write_output


class StyleGate(BaseTool):
    name = "style_gate"
    version = "1.0.0"
    tier = ToolTier.CORE
    capability = "cartoon_style"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    dependencies = ["python:cv2", "python:numpy", "python:PIL"]
    capabilities = ["style_match", "palette_check", "line_check", "model_sheet_check"]
    best_for = ["refusing a frame that does not belong to the show, with the rule and the number"]
    not_good_for = ["checking that faces are whole (run_face_gate does that)"]
    input_schema = {
        "type": "object",
        "required": ["images", "pack"],
        "properties": {
            "images": {"type": "array", "items": {"type": "string"}, "minItems": 1},
            "pack": {"description": "a pack id, a path, or a resolved pack. Reads extras.gate and extras.line.px"},
            "model_sheet": {"description": "path, or list of paths, or {cast_id: path}: the approved drawings of the cast"},
            "cast_ids": {"type": "array", "items": {"type": "string"},
                         "description": "with a {cast_id: path} model_sheet: who is in these frames. "
                                        "Name only them: sheets of absent characters make the cast check less reliable"},
            "measured_only": {"type": "boolean", "default": False,
                              "description": "skip the vision model; the result is then incomplete, never a pass"},
            "output_path": {"type": "string", "description": "Where to save the report JSON"},
        },
    }
    resource_profile = ResourceProfile(cpu_cores=2, ram_mb=1024)
    idempotency_key_fields = ["images", "pack", "model_sheet", "cast_ids", "measured_only"]
    side_effects = ["writes the report to output_path when given; an earlier file there moves to components/"]
    user_visible_verification = ["Every failed frame names the rule, the measured number and the limit"]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        try:
            pack = style.load_pack(inputs["pack"])
            sheets = inputs.get("model_sheet") or []
            if isinstance(sheets, dict):
                wanted = inputs.get("cast_ids") or list(sheets)
                missing = [c for c in wanted if c not in sheets]
                if missing:
                    return ToolResult(success=False, error=f"No model sheet for {', '.join(missing)}")
                sheets = [sheets[c] for c in wanted]
            elif isinstance(sheets, str):
                sheets = [sheets]
            if not inputs.get("images"):
                return ToolResult(success=False, error="images is empty")
            results = [gate.gate_image(p, pack, model_sheets=sheets, measured_only=bool(inputs.get("measured_only")))
                       for p in inputs["images"]]
        except KeyError as exc:
            return ToolResult(success=False, error=f"{exc.args[0]} is missing")
        except (ValueError, OSError) as exc:
            return ToolResult(success=False, error=str(exc))
        count = {s: sum(r["status"] == s for r in results) for s in ("passed", "failed", "incomplete")}
        data = {"pack_id": pack["id"], "pack_sha256": style.pack_sha256(pack), "lane": pack["lane"],
                "passed": count["passed"] == len(results), "counts": count, "results": results}
        return ToolResult(success=True, data=data, artifacts=write_output(data, inputs.get("output_path")),
                          duration_seconds=round(time.time() - start, 3))
