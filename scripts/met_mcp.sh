#!/usr/bin/env bash
# Start the audited Met Museum MCP server (cyanheads, pinned 0.10.1) on Node 24+, which it needs.
# Uses system/Homebrew Node 24+ if already on PATH, otherwise falls back to ~/.local/node24.
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
NODE24_DIR="${NODE24_DIR:-$HOME/.local/node24}"
if command -v node >/dev/null 2>&1; then
  NODE_MAJOR="$(node -p "parseInt(process.versions.node.split('.')[0], 10)" 2>/dev/null || echo 0)"
else
  NODE_MAJOR=0
fi
if [ "$NODE_MAJOR" -lt 24 ]; then
  if [ ! -x "$NODE24_DIR/bin/node" ]; then
    echo "Node 24+ not found on PATH or in $NODE24_DIR (see START_HERE.md)" >&2
    exit 1
  fi
  export PATH="$NODE24_DIR/bin:$PATH"
fi
exec npx -y @cyanheads/met-museum-mcp-server@0.10.1
