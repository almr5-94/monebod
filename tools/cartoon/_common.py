"""Shared output handling for the cartoon tools."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any, Optional


def write_output(text_or_data: Any, output_path: Optional[str]) -> list[str]:
    """Write JSON or ready text to output_path; an earlier file there moves to components/."""
    if not output_path:
        return []
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        keep = out.parent / "components"
        keep.mkdir(exist_ok=True)
        shutil.move(str(out), str(keep / f"{out.stem}.{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 10**6}{out.suffix}"))
    text = text_or_data if isinstance(text_or_data, str) else json.dumps(text_or_data, indent=2, ensure_ascii=False) + "\n"
    out.write_text(text, encoding="utf-8")
    return [str(out)]
