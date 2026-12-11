"""Blender MCP port 9876 socket bridge, PolyHaven CC0 wrapper, and detached CLI batch renderer."""

from __future__ import annotations

import ast
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

import requests

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)
from tools.graphics.blender_world import find_blender


DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 9876
DEFAULT_SOCKET_TIMEOUT = 10.0
POLYHAVEN_API_URL = "https://api.polyhaven.com/assets"
VALID_ENGINES = ("CYCLES", "BLENDER_EEVEE_NEXT")

BLOCKED_ANIMATION_ERROR = (
    "Blocked: animation=True over port 9876 socket deadlocks Blender bpy.app.timers; "
    "save .blend and use detached CLI batch render"
)

_ADDON_FILENAMES = ("addon.py", "blender_mcp_addon.py")
_RENDER_ANIM_RE = re.compile(
    r"render\.render\s*\([^)]*animation\s*=\s*True",
    re.DOTALL,
)
_RENDER_INVOKE_RE = re.compile(
    r"render\.(?:render|opengl)\s*\([^)]*['\"]INVOKE_DEFAULT['\"]",
    re.DOTALL,
)
_INVOKE_DEFAULT_RENDER_RE = re.compile(
    r"\bINVOKE_DEFAULT\b",
)


def _extract_attr_chain(node: ast.AST) -> str:
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    parts.reverse()
    return ".".join(parts)


def detect_blocking_render_payload(code: str) -> str | None:
    """Return an error reason if *code* attempts a blocking/animation render over MCP."""
    if not code or not code.strip():
        return None

    if _RENDER_ANIM_RE.search(code) or _RENDER_INVOKE_RE.search(code):
        return BLOCKED_ANIMATION_ERROR

    if _INVOKE_DEFAULT_RENDER_RE.search(code) and "render" in code.lower():
        return BLOCKED_ANIMATION_ERROR

    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        chain = _extract_attr_chain(node.func)
        if not (chain == "render.render" or chain.endswith(".render.render")):
            continue
        for arg in node.args:
            if isinstance(arg, ast.Constant) and arg.value == "INVOKE_DEFAULT":
                return BLOCKED_ANIMATION_ERROR
        for kw in node.keywords:
            if kw.arg == "animation" and isinstance(kw.value, ast.Constant) and bool(kw.value.value) is True:
                return BLOCKED_ANIMATION_ERROR
            if kw.arg is None and isinstance(kw.value, ast.Dict):
                for k_node, v_node in zip(kw.value.keys, kw.value.values):
                    if (
                        isinstance(k_node, ast.Constant)
                        and k_node.value == "animation"
                        and isinstance(v_node, ast.Constant)
                        and bool(v_node.value) is True
                    ):
                        return BLOCKED_ANIMATION_ERROR
    return None


def _blender_addon_search_dirs() -> list[Path]:
    """Return candidate Blender user addons/extensions directories for the current OS."""
    system = platform.system().lower()
    candidates: list[Path] = []
    if system == "linux":
        base = Path.home() / ".config" / "blender"
    elif system == "darwin":
        base = Path.home() / "Library" / "Application Support" / "Blender"
    else:
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) / "Blender Foundation" / "Blender" if appdata else Path.home() / "AppData" / "Roaming" / "Blender Foundation" / "Blender"

    if base.is_dir():
        for version_dir in sorted(base.iterdir(), reverse=True):
            if not version_dir.is_dir():
                continue
            candidates.append(version_dir / "scripts" / "addons")
            candidates.append(version_dir / "extensions" / "user_default")
    return candidates


def discover_blender_mcp_addons() -> list[Path]:
    """Locate installed ``addon.py`` or ``blender_mcp_addon.py`` files."""
    found: list[Path] = []
    for directory in _blender_addon_search_dirs():
        if not directory.is_dir():
            continue
        for filename in _ADDON_FILENAMES:
            candidate = directory / filename
            if candidate.is_file():
                found.append(candidate)
        for pkg_name in ("blender_mcp", "mcp_for_blender"):
            pkg_dir = directory / pkg_name
            if pkg_dir.is_dir():
                for filename in ("addon.py", "__init__.py"):
                    candidate = pkg_dir / filename
                    if candidate.is_file():
                        found.append(candidate)
    return found


def _read_addon_version(addon_path: Path) -> str | None:
    """Extract bl_info version tuple string from an installed addon file without importing bpy."""
    try:
        head = addon_path.read_text(encoding="utf-8", errors="ignore")[:4096]
    except OSError:
        return None
    match = re.search(r'"version"\s*:\s*\(([^)]+)\)', head)
    if not match:
        return None
    parts = [p.strip() for p in match.group(1).split(",") if p.strip()]
    return ".".join(parts) if parts else None


class BlenderMcpBridge(BaseTool):
    """Port 9876 IPv4 Blender MCP bridge, PolyHaven CC0 wrapper, and detached CLI batch renderer."""

    name = "blender_mcp_bridge"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "3d_world_rendering"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.LOCAL_GPU
    dependencies: list[str] = []
    install_instructions = (
        "Install Blender 4.5 LTS (/Applications/Blender.app on macOS or /opt/blender-4.5/blender on Linux) "
        "with the mcp-for-blender addon (addon.py / blender_mcp_addon.py) listening on 127.0.0.1:9876, "
        "and ensure ffmpeg is on PATH."
    )
    agent_skills = ["3d-asset-generation"]
    capabilities = [
        "mcp_socket_bridge",
        "blender_health_probe",
        "addon_status_check",
        "execute_blender_code",
        "polyhaven_cc0_query",
        "detached_cli_batch_render",
        "ffmpeg_crf16_assembly",
    ]
    supports = {
        "socket_port": DEFAULT_PORT,
        "ipv4_only": True,
        "cycles": True,
        "eevee_next": True,
        "polyhaven_cc0": True,
        "mp4_assembly": True,
        "crf": 16,
    }
    best_for = [
        "Inspecting and mutating a live Blender scene over port 9876 MCP socket",
        "Querying PolyHaven CC0 HDRIs, PBR textures, and models",
        "Detached headless CLI batch rendering with Cycles or EEVEE Next and H.264 CRF 16 assembly",
    ]
    not_good_for = [
        "Blocking bpy.ops.render.render(animation=True) calls over the port 9876 socket",
    ]
    input_schema = {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": [
                    "health_probe",
                    "doctor",
                    "addon_status",
                    "get_scene_info",
                    "get_addon_info",
                    "execute_blender_code",
                    "execute_code",
                    "polyhaven_query",
                    "search_polyhaven_assets",
                    "download_polyhaven_asset",
                    "batch_render_cli",
                ],
            },
            "host": {"type": "string", "default": DEFAULT_HOST},
            "port": {"type": "integer", "minimum": 1, "maximum": 65535, "default": DEFAULT_PORT},
            "timeout": {"type": "number", "minimum": 0.2, "maximum": 600.0, "default": DEFAULT_SOCKET_TIMEOUT},
            "code": {"type": "string"},
            "asset_type": {"type": "string", "enum": ["hdris", "textures", "models", "all"], "default": "hdris"},
            "category": {"type": "string"},
            "categories": {"type": "string"},
            "query": {"type": "string"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
            "asset_id": {"type": "string"},
            "resolution": {"type": "string", "default": "2k"},
            "file_format": {"type": "string"},
            "source": {"type": "string", "enum": ["auto", "socket", "http"], "default": "auto"},
            "blend_path": {"type": "string"},
            "output_dir": {"type": "string"},
            "mp4_path": {"type": "string"},
            "engine": {"type": "string", "enum": ["CYCLES", "BLENDER_EEVEE_NEXT"], "default": "CYCLES"},
            "start_frame": {"type": "integer", "minimum": 0},
            "end_frame": {"type": "integer", "minimum": 0},
            "fps": {"type": "integer", "minimum": 1, "maximum": 120, "default": 30},
            "cycles_device": {"type": "string"},
            "render_format": {"type": "string", "default": "PNG"},
            "assemble_mp4": {"type": "boolean", "default": True},
            "crf": {"type": "integer", "minimum": 0, "maximum": 51, "default": 16},
            "preset": {"type": "string", "default": "slow"},
        },
    }
    output_schema = {"type": "object"}
    artifact_schema = {"artifact": "3d_world"}
    resource_profile = ResourceProfile(cpu_cores=8, ram_mb=8192, vram_mb=6000, disk_mb=20000)
    side_effects = ["communicates with localhost:9876 Blender socket", "may render frames and MP4 via CLI"]
    quality_score = 0.92

    def get_status(self) -> ToolStatus:
        if find_blender() is not None:
            return ToolStatus.AVAILABLE
        probe = self._tcp_ping(DEFAULT_HOST, DEFAULT_PORT, timeout=0.5)
        return ToolStatus.AVAILABLE if probe["reachable"] else ToolStatus.UNAVAILABLE

    def _send_socket_command(
        self,
        cmd_type: str,
        params: dict[str, Any] | None = None,
        *,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        timeout: float = DEFAULT_SOCKET_TIMEOUT,
    ) -> dict[str, Any]:
        """Send a JSON command over an IPv4 TCP socket to Blender's addon.py listener."""
        payload = json.dumps({"type": cmd_type, "params": params or {}}).encode("utf-8")
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(float(timeout))
            sock.connect((host, int(port)))
            sock.sendall(payload)

            chunks: list[bytes] = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
                raw = b"".join(chunks)
                try:
                    decoded = json.loads(raw.decode("utf-8"))
                    if isinstance(decoded, dict):
                        return decoded
                    return {"status": "success", "result": decoded}
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue

        if not chunks:
            raise ConnectionError(f"Empty response from Blender MCP socket at {host}:{port}")
        raw_text = b"".join(chunks).decode("utf-8", errors="replace")
        return json.loads(raw_text)

    def _tcp_ping(
        self,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        timeout: float = 2.0,
    ) -> dict[str, Any]:
        """Probe port 9876 over IPv4 and issue a non-mutating ``ping`` command."""
        try:
            resp = self._send_socket_command("ping", {}, host=host, port=port, timeout=timeout)
            ok = resp.get("status") == "success"
            return {
                "reachable": True,
                "ping_ok": ok,
                "response": resp,
                "error": None if ok else resp.get("message", "ping failed"),
            }
        except Exception as exc:
            return {
                "reachable": False,
                "ping_ok": False,
                "response": None,
                "error": str(exc),
            }

    def check_addon_status(
        self,
        *,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        timeout: float = 2.0,
    ) -> ToolResult:
        """Check local ``addon.py`` / ``blender_mcp_addon.py`` presence and live addon handshake."""
        addon_files = discover_blender_mcp_addons()
        addon_entries = [
            {"path": str(path), "version": _read_addon_version(path)}
            for path in addon_files
        ]
        ping_info = self._tcp_ping(host=host, port=port, timeout=timeout)
        addon_info: dict[str, Any] | None = None
        polyhaven_status: dict[str, Any] | None = None

        if ping_info["reachable"]:
            try:
                info_resp = self._send_socket_command("get_addon_info", {}, host=host, port=port, timeout=timeout)
                if info_resp.get("status") == "success":
                    addon_info = info_resp.get("result")
            except Exception:
                addon_info = None
            try:
                ph_resp = self._send_socket_command("get_polyhaven_status", {}, host=host, port=port, timeout=timeout)
                if ph_resp.get("status") == "success":
                    polyhaven_status = ph_resp.get("result")
            except Exception:
                polyhaven_status = None

        installed = bool(addon_entries)
        return ToolResult(
            success=installed or ping_info["reachable"],
            data={
                "installed": installed,
                "addon_files": addon_entries,
                "host": host,
                "port": int(port),
                "socket_reachable": ping_info["reachable"],
                "addon_info": addon_info,
                "polyhaven_status": polyhaven_status,
            },
            error=None if (installed or ping_info["reachable"]) else (
                "No Blender MCP addon.py / blender_mcp_addon.py found and port 9876 is unreachable."
            ),
            model="blender-mcp-addon",
        )

    def health_probe(
        self,
        *,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        timeout: float = 2.0,
    ) -> ToolResult:
        """Run a full IPv4 port 9876 socket health probe + Blender binary + addon check."""
        blender = find_blender()
        ping_info = self._tcp_ping(host=host, port=port, timeout=timeout)
        addon_result = self.check_addon_status(host=host, port=port, timeout=timeout)
        return ToolResult(
            success=ping_info["reachable"] and ping_info["ping_ok"],
            data={
                "host": host,
                "port": int(port),
                "socket_reachable": ping_info["reachable"],
                "ping_ok": ping_info["ping_ok"],
                "blender_path": str(blender) if blender else None,
                "addon_installed": addon_result.data.get("installed", False),
                "addon_files": addon_result.data.get("addon_files", []),
                "addon_info": addon_result.data.get("addon_info"),
                "polyhaven_status": addon_result.data.get("polyhaven_status"),
            },
            error=ping_info["error"],
            model="blender-mcp-socket-9876",
        )

    def execute_blender_code(
        self,
        code: str,
        *,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        timeout: float = DEFAULT_SOCKET_TIMEOUT,
    ) -> ToolResult:
        """Execute bpy Python code over the port 9876 socket, blocking animation renders."""
        blocked_reason = detect_blocking_render_payload(code)
        if blocked_reason is not None:
            return ToolResult(success=False, error=blocked_reason)

        if not code or not code.strip():
            return ToolResult(success=False, error="code payload must be non-empty")

        started = time.time()
        try:
            resp = self._send_socket_command(
                "execute_code",
                {"code": code},
                host=host,
                port=port,
                timeout=timeout,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                error=f"Blender MCP socket error ({host}:{port}): {exc}",
                duration_seconds=round(time.time() - started, 2),
            )

        if resp.get("status") != "success":
            return ToolResult(
                success=False,
                data={"response": resp},
                error=resp.get("message") or "Blender execute_code failed",
                duration_seconds=round(time.time() - started, 2),
            )

        return ToolResult(
            success=True,
            data={"result": resp.get("result"), "host": host, "port": int(port)},
            duration_seconds=round(time.time() - started, 2),
            model="blender-mcp-socket-9876",
        )

    def query_polyhaven(
        self,
        *,
        asset_type: str = "hdris",
        category: str | None = None,
        categories: str | None = None,
        query: str | None = None,
        limit: int = 20,
        source: str = "auto",
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        timeout: float = 15.0,
    ) -> ToolResult:
        """Query PolyHaven CC0 assets via the live Blender MCP socket or direct HTTPS API."""
        effective_category = category or categories
        socket_params: dict[str, Any] = {
            "asset_type": asset_type,
            "limit": int(limit),
        }
        if effective_category:
            socket_params["category"] = effective_category
        if query:
            socket_params["query"] = query

        if source in ("auto", "socket"):
            try:
                resp = self._send_socket_command(
                    "search_polyhaven_assets",
                    socket_params,
                    host=host,
                    port=port,
                    timeout=min(float(timeout), 10.0),
                )
                if resp.get("status") == "success":
                    result_payload = resp.get("result") or {}
                    if isinstance(result_payload, dict) and "error" in result_payload and source == "socket":
                        return ToolResult(success=False, error=str(result_payload["error"]))
                    if not (isinstance(result_payload, dict) and "error" in result_payload):
                        return ToolResult(
                            success=True,
                            data={
                                "source": "socket",
                                "asset_type": asset_type,
                                "category": effective_category,
                                "query": query,
                                "assets": result_payload,
                            },
                            model="polyhaven-cc0",
                        )
            except Exception as exc:
                if source == "socket":
                    return ToolResult(success=False, error=f"PolyHaven socket query failed: {exc}")

        if source not in ("auto", "http"):
            return ToolResult(success=False, error=f"Unsupported PolyHaven query source: {source}")

        http_params: dict[str, str] = {}
        if asset_type and asset_type != "all":
            http_params["type"] = asset_type
        if effective_category:
            http_params["categories"] = effective_category
        try:
            response = requests.get(
                POLYHAVEN_API_URL,
                params=http_params,
                headers={"User-Agent": "monebod-blender-mcp/0.1"},
                timeout=float(timeout),
            )
            response.raise_for_status()
            raw_assets = response.json()
        except Exception as exc:
            return ToolResult(success=False, error=f"PolyHaven HTTP query failed: {exc}")

        needle = (query or "").strip().lower()
        filtered: dict[str, Any] = {}
        for slug, info in (raw_assets.items() if isinstance(raw_assets, dict) else []):
            if needle:
                haystack = " ".join([
                    str(slug),
                    str(info.get("name", "")),
                    " ".join(str(t) for t in info.get("tags", [])),
                    " ".join(str(c) for c in info.get("categories", [])),
                ]).lower()
                if needle not in haystack:
                    continue
            filtered[slug] = info
            if len(filtered) >= int(limit):
                break

        return ToolResult(
            success=True,
            data={
                "source": "http",
                "license": "CC0",
                "asset_type": asset_type,
                "category": effective_category,
                "query": query,
                "count": len(filtered),
                "assets": filtered,
            },
            model="polyhaven-cc0",
        )

    def download_polyhaven_asset(
        self,
        asset_id: str,
        asset_type: str = "hdris",
        resolution: str = "2k",
        file_format: str | None = None,
        *,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        timeout: float = 60.0,
    ) -> ToolResult:
        """Download and bind a PolyHaven CC0 asset inside live Blender via port 9876."""
        if not asset_id:
            return ToolResult(success=False, error="asset_id is required")
        params: dict[str, Any] = {
            "asset_id": asset_id,
            "asset_type": asset_type,
            "resolution": resolution,
        }
        if file_format:
            params["file_format"] = file_format
        try:
            resp = self._send_socket_command(
                "download_polyhaven_asset",
                params,
                host=host,
                port=port,
                timeout=timeout,
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"PolyHaven download failed ({host}:{port}): {exc}")
        if resp.get("status") != "success":
            return ToolResult(success=False, error=resp.get("message") or "PolyHaven download failed", data={"response": resp})
        return ToolResult(
            success=True,
            data={"asset_id": asset_id, "asset_type": asset_type, "result": resp.get("result")},
            model="polyhaven-cc0",
        )

    def batch_render_cli(
        self,
        blend_path: str | Path,
        output_dir: str | Path | None = None,
        *,
        engine: str = "CYCLES",
        start_frame: int | None = None,
        end_frame: int | None = None,
        fps: int = 30,
        cycles_device: str | None = None,
        render_format: str = "PNG",
        assemble_mp4: bool = True,
        mp4_path: str | Path | None = None,
        crf: int = 16,
        preset: str = "slow",
        timeout: int = 3600,
    ) -> ToolResult:
        """Run detached ``blender --background <blend> --engine ... --render-anim`` and optional FFmpeg CRF 16 MP4 assembly."""
        blender = find_blender()
        if not blender:
            return ToolResult(success=False, error="Blender not found. " + self.install_instructions)

        engine_norm = str(engine or "CYCLES").upper()
        if engine_norm not in VALID_ENGINES:
            return ToolResult(
                success=False,
                error=f"Unsupported render engine {engine!r}; expected one of {VALID_ENGINES}",
            )

        blend = Path(blend_path).expanduser().resolve()
        if not blend.is_file():
            return ToolResult(success=False, error=f".blend file not found: {blend}")

        frames_dir = (
            Path(output_dir).expanduser().resolve()
            if output_dir
            else blend.parent / f"{blend.stem}_frames"
        )
        frames_dir.mkdir(parents=True, exist_ok=True)

        cmd: list[str] = [
            str(blender),
            "--background",
            str(blend),
            "--engine",
            engine_norm,
            "--render-output",
            str(frames_dir / "frame_####"),
            "--render-format",
            str(render_format),
        ]
        if start_frame is not None:
            cmd.extend(["--frame-start", str(int(start_frame))])
        if end_frame is not None:
            cmd.extend(["--frame-end", str(int(end_frame))])
        cmd.append("--render-anim")
        if engine_norm == "CYCLES" and cycles_device:
            cmd.extend(["--", "--cycles-device", str(cycles_device)])

        started = time.time()
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=int(timeout),
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"Detached Blender CLI render failed: {exc}")

        if proc.returncode != 0:
            return ToolResult(
                success=False,
                data={"command": cmd, "frames_dir": str(frames_dir)},
                error="Blender CLI render failed: " + (proc.stderr or proc.stdout)[-3000:],
            )

        frames = sorted(frames_dir.glob("frame_*.png"))
        artifacts: list[str] = [str(blend), str(frames_dir)]
        if frames:
            artifacts.extend(str(frame) for frame in frames)

        ffmpeg_cmd: list[str] | None = None
        resolved_mp4: str | None = None
        if assemble_mp4:
            if not frames:
                return ToolResult(
                    success=False,
                    data={"command": cmd, "frames_dir": str(frames_dir)},
                    error=f"No rendered PNG frames found in {frames_dir} for MP4 assembly.",
                )
            ffmpeg_bin = shutil.which("ffmpeg")
            if not ffmpeg_bin:
                return ToolResult(
                    success=False,
                    data={"command": cmd, "frames_dir": str(frames_dir), "frame_count": len(frames)},
                    error="ffmpeg not found on PATH; cannot assemble MP4.",
                )
            first_match = re.search(r"(\d+)\.png$", frames[0].name)
            start_number = int(first_match.group(1)) if first_match else int(start_frame or 1)
            target_mp4 = (
                Path(mp4_path).expanduser().resolve()
                if mp4_path
                else frames_dir.parent / f"{blend.stem}.mp4"
            )
            target_mp4.parent.mkdir(parents=True, exist_ok=True)
            ffmpeg_cmd = [
                ffmpeg_bin,
                "-y",
                "-framerate",
                str(int(fps)),
                "-start_number",
                str(start_number),
                "-i",
                str(frames_dir / "frame_%04d.png"),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-crf",
                str(int(crf)),
                "-preset",
                str(preset),
                "-movflags",
                "+faststart",
                str(target_mp4),
            ]
            try:
                ff_proc = subprocess.run(
                    ffmpeg_cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=600,
                )
            except Exception as exc:
                return ToolResult(success=False, error=f"FFmpeg assembly failed: {exc}")
            if ff_proc.returncode != 0:
                return ToolResult(
                    success=False,
                    data={"command": cmd, "ffmpeg_command": ffmpeg_cmd, "frames_dir": str(frames_dir)},
                    error="FFmpeg assembly failed: " + (ff_proc.stderr or ff_proc.stdout)[-3000:],
                )
            resolved_mp4 = str(target_mp4)
            artifacts.append(resolved_mp4)

        return ToolResult(
            success=True,
            data={
                "blender_path": str(blender),
                "blend_path": str(blend),
                "engine": engine_norm,
                "frames_dir": str(frames_dir),
                "frame_count": len(frames),
                "mp4_path": resolved_mp4,
                "crf": int(crf) if assemble_mp4 else None,
                "command": cmd,
                "ffmpeg_command": ffmpeg_cmd,
            },
            artifacts=artifacts,
            duration_seconds=round(time.time() - started, 2),
            model=f"blender-cli-{engine_norm.lower()}",
        )

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        operation = str(inputs.get("operation") or "")
        host = str(inputs.get("host") or DEFAULT_HOST)
        port = int(inputs.get("port") or DEFAULT_PORT)
        timeout = float(inputs.get("timeout") or DEFAULT_SOCKET_TIMEOUT)

        if operation in ("health_probe", "doctor"):
            return self.health_probe(host=host, port=port, timeout=min(timeout, 5.0))

        if operation == "addon_status":
            return self.check_addon_status(host=host, port=port, timeout=min(timeout, 5.0))

        if operation in ("get_scene_info", "get_addon_info"):
            try:
                resp = self._send_socket_command(operation, {}, host=host, port=port, timeout=timeout)
            except Exception as exc:
                return ToolResult(success=False, error=f"Blender MCP socket error ({host}:{port}): {exc}")
            if resp.get("status") != "success":
                return ToolResult(success=False, error=resp.get("message") or f"{operation} failed")
            return ToolResult(success=True, data=resp.get("result") or {}, model="blender-mcp-socket-9876")

        if operation in ("execute_blender_code", "execute_code"):
            return self.execute_blender_code(
                str(inputs.get("code") or ""),
                host=host,
                port=port,
                timeout=timeout,
            )

        if operation in ("polyhaven_query", "search_polyhaven_assets"):
            return self.query_polyhaven(
                asset_type=str(inputs.get("asset_type") or "hdris"),
                category=inputs.get("category"),
                categories=inputs.get("categories"),
                query=inputs.get("query"),
                limit=int(inputs.get("limit") or 20),
                source=str(inputs.get("source") or "auto"),
                host=host,
                port=port,
                timeout=timeout,
            )

        if operation == "download_polyhaven_asset":
            return self.download_polyhaven_asset(
                asset_id=str(inputs.get("asset_id") or ""),
                asset_type=str(inputs.get("asset_type") or "hdris"),
                resolution=str(inputs.get("resolution") or "2k"),
                file_format=inputs.get("file_format"),
                host=host,
                port=port,
                timeout=max(timeout, 60.0),
            )

        if operation == "batch_render_cli":
            blend_raw = inputs.get("blend_path")
            if not blend_raw:
                return ToolResult(success=False, error="blend_path is required for batch_render_cli")
            return self.batch_render_cli(
                blend_path=str(blend_raw),
                output_dir=inputs.get("output_dir"),
                engine=str(inputs.get("engine") or "CYCLES"),
                start_frame=inputs.get("start_frame"),
                end_frame=inputs.get("end_frame"),
                fps=int(inputs.get("fps") or 30),
                cycles_device=inputs.get("cycles_device"),
                render_format=str(inputs.get("render_format") or "PNG"),
                assemble_mp4=bool(inputs.get("assemble_mp4", True)),
                mp4_path=inputs.get("mp4_path"),
                crf=int(inputs.get("crf") if inputs.get("crf") is not None else 16),
                preset=str(inputs.get("preset") or "slow"),
                timeout=int(inputs.get("timeout") or 3600),
            )

        return ToolResult(success=False, error=f"Unknown operation: {operation}")
