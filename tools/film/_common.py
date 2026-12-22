"""Shared input handling for the film company tools."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

FILM_INPUTS = {
    "bible": {"description": "production_bible artifact: an object, JSON text or a path"},
    "shot_specs": {"description": "shot_specs artifact: an object, JSON text or a path"},
    "output_path": {"type": "string", "description": "Where to write the resulting artifact JSON (under projects/<id>/artifacts/)"},
}


def write_artifact(data: dict[str, Any], output_path: Optional[str]) -> list[str]:
    if not output_path:
        return []
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return [str(out)]
