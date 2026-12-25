"""Style packs: list them, import a short-form note, or resolve one with a show's overrides."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import yaml

from lib.cartoon import style
from tools.base_tool import BaseTool, Determinism, ExecutionMode, ResourceProfile, ToolResult, ToolStability, ToolTier
from tools.cartoon._common import write_output


def _data(value: Any) -> Any:
    """An object as given, or the YAML/JSON file at a path."""
    if isinstance(value, str):
        return yaml.safe_load(Path(value).read_text(encoding="utf-8"))
    return value


class StylePackLoader(BaseTool):
    name = "style_pack_loader"
    version = "1.0.0"
    tier = ToolTier.CORE
    capability = "cartoon_style"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    capabilities = ["style_pack", "style_overrides", "short_form_import"]
    best_for = ["giving every tool of a cartoon show the same strict style values",
                "turning a written style note into a pack, with every interpreted value listed"]
    not_good_for = ["print and page playbooks (those live in styles/)"]
    input_schema = {
        "type": "object",
        "properties": {
            "mode": {"enum": ["resolve", "import", "list"], "default": "resolve"},
            "pack": {"description": "resolve: a pack id or path. import: the short-form note, as an object or a path"},
            "overrides": {"type": "array", "description": "resolve: the show's changes, applied in order",
                          "items": {"type": "object", "required": ["key", "value", "who", "at", "why"],
                                    "properties": {"key": {"type": "string", "description": "dotted, e.g. shot_seconds.max"},
                                                   "value": {}, "who": {"type": "string"}, "at": {"type": "string"},
                                                   "why": {"type": "string"}}}},
            "decisions": {"description": "import: {key: {value, why}} for what the note leaves open, as an object or a path"},
            "output_path": {"type": "string", "description": "Where to save the pack: .yaml for import, .json for resolve"},
        },
    }
    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=128)
    idempotency_key_fields = ["mode", "pack", "overrides", "decisions"]
    side_effects = ["writes the pack to output_path when given; an earlier file there moves to components/"]
    user_visible_verification = ["Every interpreted value is listed with the words it came from",
                                 "unread_extras names the settings no tool acts on yet"]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        mode = inputs.get("mode") or "resolve"
        try:
            if mode == "list":
                data: dict[str, Any] = {"packs": style.list_packs()}
                body: Any = data
            elif not inputs.get("pack"):
                return ToolResult(success=False, error=f"{mode} needs a pack")
            elif mode == "import":
                data = style.import_short_form(_data(inputs["pack"]), _data(inputs.get("decisions")))
                body = style.dump_pack(data["pack"])
            elif mode == "resolve":
                data = style.resolve(inputs["pack"], inputs.get("overrides"))
                body = data["pack"]
            else:
                return ToolResult(success=False, error=f"mode must be resolve, import or list, not {mode!r}")
        except (style.PackError, OSError, yaml.YAMLError) as exc:
            return ToolResult(success=False, error=str(exc))
        return ToolResult(success=True, data=data, artifacts=write_output(body, inputs.get("output_path")),
                          duration_seconds=round(time.time() - start, 3))
