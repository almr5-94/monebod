"""Subprocess & policy client for Google Flow (`gflow-cli`) inside Monebod."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

FLOW_IMAGE_MODEL = "nano3"
FLOW_IMAGE_MODEL_WIRE = "BELUGA_THINKING_MED"
FLOW_IMAGE_ALIASES = frozenset(
    {
        "nano3",
        "nano-3",
        "nanobanana3",
        "nano-banana-3",
        "beluga_thinking_med",
        "gemini-nano-banana-3",
    }
)
FLOW_IMAGE_ASPECTS = (
    "9:16",
    "16:9",
    "1:1",
    "4:3",
    "3:4",
    "8:1",
    "4:1",
    "21:9",
    "3:2",
    "5:4",
    "1:8",
    "1:4",
    "2:3",
    "4:5",
)

FLOW_VIDEO_MODELS: dict[str, str] = {
    "omni-1.2-flash": "omni-1.2-flash",
    "omni-1.2": "omni-1.2-flash",
    "omni_1_2_flash": "omni-1.2-flash",
    "veo-lite": "veo-lite",
    "veo_3_1_lite": "veo-lite",
    "veo-lite-lp": "veo-lite-lp",
    "veo_3_1_lite_lower_priority": "veo-lite-lp",
}
RETIRED_VIDEO_MODELS = frozenset(
    {
        "omni-flash",
        "omni_flash",
        "veo-fast",
        "veo_3_1_fast",
        "veo-quality",
        "veo_3_1_quality",
    }
)
FLOW_VIDEO_ASPECTS = ("16:9", "9:16")


class GoogleFlowError(RuntimeError):
    """Raised when `gflow` fails or returns a structured failure payload."""

    def __init__(
        self,
        message: str,
        *,
        exit_code: int = 1,
        payload: Optional[dict[str, Any]] = None,
        stderr: str = "",
    ) -> None:
        super().__init__(message)
        self.exit_code = exit_code
        self.payload = payload or {}
        self.stderr = stderr


def find_gflow_binary() -> Optional[str]:
    """Locate the `gflow` executable on PATH or standard uv tool locations."""
    env_bin = os.environ.get("GFLOW_CLI_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return env_bin
    found = shutil.which("gflow")
    if found:
        return found
    for candidate in (
        Path.home() / ".local" / "bin" / "gflow",
        Path("/usr/local/bin/gflow"),
        Path("/opt/homebrew/bin/gflow"),
    ):
        if candidate.is_file():
            return str(candidate)
    return None


def gflow_home_dir() -> Path:
    """Return the configured or default `gflow-cli` profile home directory."""
    env_home = os.environ.get("GFLOW_CLI_HOME", "").strip()
    if env_home:
        return Path(env_home).expanduser()
    xdg_data = os.environ.get("XDG_DATA_HOME", "").strip()
    if xdg_data:
        return Path(xdg_data).expanduser() / "gflow-cli"
    return Path.home() / ".local" / "share" / "gflow-cli"


def has_saved_profile() -> bool:
    """Return True when at least one authenticated Flow profile directory exists on disk."""
    home = gflow_home_dir()
    if not home.is_dir():
        return False
    for entry in home.iterdir():
        if not entry.is_dir() or not entry.name.startswith("profile_"):
            continue
        if (entry / "Default" / "Cookies").exists() or (entry / "Cookies").exists():
            return True
    return False


def is_google_flow_available() -> bool:
    """Return True when both `gflow` and a saved Flow browser profile are present."""
    return find_gflow_binary() is not None and has_saved_profile()


def resolve_flow_image_model(requested: Optional[str] = None) -> str:
    """Enforce Monebod's mandatory Nano Banana 3 policy for Google Flow images."""
    if requested is None or not str(requested).strip():
        return FLOW_IMAGE_MODEL
    norm = str(requested).strip().lower()
    if norm in FLOW_IMAGE_ALIASES:
        return FLOW_IMAGE_MODEL
    raise ValueError(
        f"Google Flow image generation in Monebod is pinned to Nano Banana 3 "
        f"('{FLOW_IMAGE_MODEL}' / '{FLOW_IMAGE_MODEL_WIRE}'); got {requested!r}."
    )


def resolve_flow_video_model(
    requested: Optional[str] = None,
    *,
    default: str = "omni-1.2-flash",
) -> str:
    """Normalize and validate an active Google Flow video model alias."""
    if requested is None or not str(requested).strip():
        return default
    norm = str(requested).strip().lower()
    if norm in RETIRED_VIDEO_MODELS:
        raise ValueError(
            f"Google Flow video model {requested!r} is retired; use one of "
            f"{sorted(set(FLOW_VIDEO_MODELS.values()))}."
        )
    resolved = FLOW_VIDEO_MODELS.get(norm)
    if resolved is None:
        raise ValueError(
            f"Unsupported Google Flow video model {requested!r}; expected one of "
            f"{sorted(set(FLOW_VIDEO_MODELS.values()))}."
        )
    return resolved


def archive_existing_media(target: Path) -> Optional[Path]:
    """Archive an existing file into `components/` before overwriting (never delete media)."""
    if not target.exists():
        return None
    comp_dir = target.parent / "components"
    comp_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = comp_dir / f"{target.stem}.{stamp}{target.suffix}"
    counter = 1
    while dest.exists():
        dest = comp_dir / f"{target.stem}.{stamp}-{counter}{target.suffix}"
        counter += 1
    shutil.move(str(target), str(dest))
    return dest


def parse_gflow_json(stdout: str) -> dict[str, Any]:
    """Parse JSON from `gflow --json` stdout, tolerating leading banners or notices."""
    text = (stdout or "").strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {"result": parsed}
    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()
    for idx, ch in enumerate(text):
        if ch in "{[":
            try:
                obj, _ = decoder.raw_decode(text[idx:])
                if isinstance(obj, dict):
                    return obj
                return {"result": obj}
            except json.JSONDecodeError:
                continue
    return {"raw_stdout": text}


def extract_output_paths(
    payload: dict[str, Any],
    explicit_out: Optional[str] = None,
) -> list[str]:
    """Collect local file paths produced by a `gflow` command."""
    paths: list[str] = []
    seen: set[str] = set()

    def _add(candidate: Any) -> None:
        if isinstance(candidate, str) and candidate.strip():
            c = candidate.strip()
            if c not in seen and Path(c).exists():
                seen.add(c)
                paths.append(c)

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            for key in (
                "output_path",
                "output_file",
                "out_file",
                "file",
                "path",
                "svg_path",
                "local_path",
                "srt_path",
            ):
                _add(node.get(key))
            for key in (
                "files",
                "outputs",
                "output_files",
                "images",
                "videos",
                "layers",
                "media",
                "artifacts",
                "items",
            ):
                val = node.get(key)
                if isinstance(val, list):
                    for item in val:
                        _walk(item)
                elif isinstance(val, dict):
                    _walk(val)
        elif isinstance(node, list):
            for item in node:
                _walk(item)
        elif isinstance(node, str):
            _add(node)

    _walk(payload)
    if explicit_out:
        _add(explicit_out)
    return paths


def run_gflow(
    args: list[str],
    *,
    profile: Optional[str] = None,
    timeout: int = 600,
    cwd: Optional[Path] = None,
    append_json: bool = True,
) -> dict[str, Any]:
    """Execute `gflow` with structured JSON output and raise `GoogleFlowError` on failure."""
    binary = find_gflow_binary()
    if not binary:
        raise GoogleFlowError(
            "gflow binary not found. Install with `uv tool install gflow-cli`.",
            exit_code=127,
        )

    cmd = [binary, *args]
    if profile and "--profile" not in cmd:
        cmd.extend(["--profile", profile])
    if append_json and "--json" not in cmd and "-o" not in cmd and "--output" not in cmd:
        cmd.append("--json")

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        cwd=str(cwd) if cwd else None,
        check=False,
    )
    payload = parse_gflow_json(proc.stdout)
    stderr_text = (proc.stderr or "").strip()

    if proc.returncode != 0 or payload.get("status") == "fail":
        err_obj = payload.get("error")
        if isinstance(err_obj, dict):
            msg = err_obj.get("detail") or err_obj.get("title") or json.dumps(err_obj)
        elif isinstance(err_obj, str):
            msg = err_obj
        else:
            msg = stderr_text or payload.get("raw_stdout") or f"gflow exited with code {proc.returncode}"
        raise GoogleFlowError(
            msg,
            exit_code=proc.returncode or 1,
            payload=payload,
            stderr=stderr_text,
        )
    return payload
