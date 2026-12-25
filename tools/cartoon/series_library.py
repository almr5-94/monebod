"""A show's reusable parts: add, find, get, retire, count and verify."""

from __future__ import annotations

import time
from typing import Any

from lib.cartoon import ledger, library, series
from tools.base_tool import BaseTool, Determinism, ExecutionMode, ResourceProfile, ToolResult, ToolStability, ToolTier


class SeriesLibrary(BaseTool):
    name = "series_library"
    version = "1.0.0"
    tier = ToolTier.CORE
    capability = "cartoon_series"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    capabilities = ["asset_library", "asset_reuse", "asset_verify"]
    best_for = ["reusing a show's rigs, plates, props, sounds and music from one episode to the next"]
    not_good_for = ["files that belong to one episode only (its asset_manifest holds those)"]
    input_schema = {
        "type": "object",
        "required": ["operation", "series_id"],
        "properties": {
            "operation": {"enum": ["add", "find", "get", "retire", "stats", "verify"]},
            "series_id": {"type": "string", "description": "the show's project id"},
            "item": {"type": "object", "description": "add: what to store. get and retire: id, and version when not the newest",
                     "properties": {"id": {"type": "string"}, "kind": {"enum": list(library.FOLDERS)},
                                    "source": {"type": "string", "description": "the file or folder to copy in"},
                                    "version": {"type": "integer"}, "licence": {"type": "string"},
                                    "states": {"type": "array", "items": {"type": "string"}},
                                    "head_angles": {"type": "array", "items": {"type": "string"}},
                                    "origin": {"type": "string", "description": "the tool, job or person it came from"},
                                    "note": {"type": "string"},
                                    "episode": {"type": "string", "description": "get: record the use, e.g. s01e03"},
                                    "why": {"type": "string", "description": "retire: the reason"}}},
            "query": {"type": "object", "description": "find: any of id, kind, state, head_angle, episode, text, retired"},
        },
    }
    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=128)
    idempotency_key_fields = ["operation", "series_id", "item", "query"]
    side_effects = ["add copies the file into the show's library/; nothing there is ever changed or removed",
                    "get with an episode records the use in library/index.json"]
    user_visible_verification = ["verify re-reads every file and names any that is missing or changed",
                                 "stats shows how much of each episode was reused"]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        op, item = inputs.get("operation"), dict(inputs.get("item") or {})
        try:
            show = series.show_dir(str(inputs.get("series_id") or ""))
            if op in ("get", "retire") and not item.get("id"):
                return ToolResult(success=False, error=f"{op} needs item.id")
            if op == "add":
                data = library.add(show, item)
            elif op == "find":
                found = library.find(show, inputs.get("query"))
                data = {"count": len(found), "items": found}
            elif op == "get":
                data = library.get(show, item["id"], version=item.get("version"), episode=item.get("episode"))
            elif op == "retire":
                data = library.retire(show, item["id"], item.get("why"), version=item.get("version"))
            elif op == "stats":
                data = library.stats(show)
            elif op == "verify":
                data = library.verify(show)
            else:
                return ToolResult(success=False, error=f"operation must be add, find, get, retire, stats or verify, not {op!r}")
        except (library.LibraryError, ledger.LedgerError, series.SeriesError, series._api().StudioError, OSError) as exc:
            return ToolResult(success=False, error=str(exc))
        return ToolResult(success=True, data=data, duration_seconds=round(time.time() - start, 3))
