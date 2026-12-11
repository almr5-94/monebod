#!/usr/bin/env bash
# Native macOS (Apple Silicon arm64 / Intel x86_64) installer for Monebod Omnimedia & App Studio.
# Safe to re-run (idempotent); never uses GNU `timeout` (unavailable by default on macOS).
set -euo pipefail

if [ "$(uname -s)" != "Darwin" ]; then
  echo "ERROR: scripts/setup_mac.sh must run on macOS (Darwin)." >&2
  exit 1
fi

export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

ARCH="$(uname -m)"
echo "==> Setting up Monebod on macOS ($ARCH) at $REPO"

# 1. Core CLI toolchains via Homebrew (skip already-installed formulae)
if command -v brew >/dev/null 2>&1; then
  for pkg in ffmpeg webp ghostscript gdal uv node; do
    if ! command -v "${pkg%% *}" >/dev/null 2>&1 && ! brew list --formula "$pkg" >/dev/null 2>&1; then
      echo "==> Installing Homebrew formula: $pkg"
      brew install "$pkg" || true
    fi
  done
else
  echo "WARN: Homebrew not found; assuming ffmpeg/node/uv/webp/gs are installed manually." >&2
fi

# 2. Python 3.12 virtualenv via uv (avoids Python 3.14 wheel build gaps)
if ! command -v uv >/dev/null 2>&1; then
  echo "==> Installing uv into ~/.local/bin..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "==> Creating .venv with Python 3.12..."
  uv venv --python 3.12 .venv
fi

echo "==> Installing core Monebod + Omnimedia + CV + Geospatial Python packages..."
uv pip install --python .venv/bin/python \
  fastapi "uvicorn[standard]" starlette typer pydantic pyyaml jsonschema \
  pillow numpy scipy opencv-python matplotlib soundfile \
  h3 shapely rasterio geopandas playwright httpx requests python-dotenv \
  websockets websocket-client pytest pytest-asyncio mcp mediapipe google-genai

# Optional Apple Silicon PyTorch (MPS Metal GPU)
if [ "$ARCH" = "arm64" ]; then
  if ! .venv/bin/python -c "import torch" >/dev/null 2>&1; then
    echo "==> Installing Apple Silicon PyTorch (MPS Metal)..."
    uv pip install --python .venv/bin/python torch || echo "WARN: optional torch install skipped"
  fi
fi

# 3. Blender MCP bridge (`mcp-for-blender`) + addon wiring
if ! command -v uvx >/dev/null 2>&1 || ! uv tool list 2>/dev/null | grep -q "mcp-for-blender"; then
  uv tool install mcp-for-blender || true
fi
MAC_BLENDER_ADDONS="$HOME/Library/Application Support/Blender/4.5/scripts/addons"
if command -v mcp-for-blender >/dev/null 2>&1; then
  mkdir -p "$MAC_BLENDER_ADDONS"
  BLENDERMCP_ADDONS_DIR="$MAC_BLENDER_ADDONS" mcp-for-blender install-addon || true
  echo "==> Installed Blender MCP addon into $MAC_BLENDER_ADDONS"
fi

# 4. MediaPipe pose model
POSE_MODEL="$HOME/.monebod/models/pose_landmarker_heavy.task"
if [ ! -s "$POSE_MODEL" ]; then
  mkdir -p "$(dirname "$POSE_MODEL")"
  echo "==> Downloading MediaPipe pose_landmarker_heavy.task..."
  curl -fsSL "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/latest/pose_landmarker_heavy.task" \
    -o "$POSE_MODEL" || echo "WARN: could not download pose_landmarker_heavy.task (offline?)"
fi

# 5. Playwright Chromium headless shell (~190 MB; ensures default chromium.launch works)
.venv/bin/python -m playwright install chromium --only-shell || true

# 6. CLI & Blender symlinks + default .env
mkdir -p "$HOME/.local/bin"
ln -sf "$REPO/bin/monebod" "$HOME/.local/bin/monebod"
ln -sf "$REPO/bin/mb" "$HOME/.local/bin/mb"
if [ -x "/Applications/Blender.app/Contents/MacOS/Blender" ] && ! command -v blender >/dev/null 2>&1; then
  ln -sf "/Applications/Blender.app/Contents/MacOS/Blender" "$HOME/.local/bin/blender"
fi
chmod +x "$REPO/bin/monebod" "$REPO/bin/mb" "$REPO/bin/om" "$REPO/scripts/met_mcp.sh" "$REPO/scripts/setup_mac.sh"
if [ ! -f "$REPO/.env" ] && [ -f "$REPO/.env.example" ]; then
  cp "$REPO/.env.example" "$REPO/.env"
fi

echo "==> Checking Blender & Doctor..."
./bin/monebod version
./bin/monebod doctor --json | head -c 400
echo ""
echo "Done! Start Monebod Studio anytime with: monebod studio --port 4750"
