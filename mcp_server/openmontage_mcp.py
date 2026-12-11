"""Backwards-compatibility shim for the Monebod studio MCP server."""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from mcp_server.monebod_mcp import main, mcp  # noqa: E402

__all__ = ["mcp", "main"]

if __name__ == "__main__":
    main()
