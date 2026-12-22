"""The departments of the film company, read from ``skills/studio/roster.yaml`` (the single source of truth)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
ROSTER = REPO_ROOT / "skills" / "studio" / "roster.yaml"


def load_roster(path: Optional[Path] = None) -> dict[str, Any]:
    p = path or ROSTER
    if not p.exists():
        raise FileNotFoundError(f"the department roster is missing: {p}")
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def departments(*, stage: Optional[str] = None, division: Optional[str] = None) -> list[dict[str, Any]]:
    out = load_roster().get("departments") or []
    if stage:
        out = [d for d in out if stage in (d.get("stages") or [])]
    if division:
        out = [d for d in out if d.get("division") == division]
    return out


def department(dept_id: str, *, include_card: bool = False) -> dict[str, Any]:
    for d in load_roster().get("departments") or []:
        if d.get("id") == dept_id:
            d = dict(d)
            if include_card:
                d["card_text"] = (REPO_ROOT / d["card"]).read_text(encoding="utf-8")
            return d
    raise ValueError(f"no department {dept_id!r} in {ROSTER.relative_to(REPO_ROOT)}")
