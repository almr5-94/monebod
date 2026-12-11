"""Canonical repository paths — single source of truth.

The projects root is the most load-bearing path in the system: checkpoints
are written under it, tool events are attributed against it, and the Backlot
board watches it. Define it once.
"""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

def get_projects_dir() -> Path:
    """Resolve the active projects root from env override or repo default."""
    return Path(
        os.environ.get("MONEBOD_PROJECTS_DIR")
        or os.environ.get("OPENMONTAGE_PROJECTS_DIR")
        or (REPO_ROOT / "projects")
    )


# Overridable for staging/screenshots/tests. Everything — checkpoint writes,
# event attribution, the Backlot board — follows the same root.
PROJECTS_DIR = get_projects_dir()
