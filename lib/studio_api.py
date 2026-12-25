"""The studio's single source of truth.

The MCP server (``mcp_server/openmontage_mcp.py``) and the ``om`` CLI (``cli/om.py``) are thin
wrappers: every action they expose is one function here, so a stage run from Claude Desktop, from
Claude Code or from a terminal produces the same files and a decision-log entry of the same shape.
Only ``actor`` differs (claude, human, local_model).

Rules enforced here, not in the wrappers:
  * a paid action needs an approved election ID (``lib/election.py``) -- no election, no call;
  * images and video are generated only through the Runway MCP connector, which this process
    cannot call: ``prepare_runway_call`` quotes it and returns the exact call for the agent to
    make once the human has elected it;
  * export of a Maison project requires a passing ``quality_gate``;
  * nothing is deleted: tools move superseded media to ``components/``.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import yaml

from lib import decision_log, election
from lib.paths import REPO_ROOT, get_projects_dir

HOUSES = REPO_ROOT / "maison" / "houses"
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff")
PRINT_PIPELINES = ("image-studio", "magazine", "editorial-magazine", "maison-issue", "maison-drawing-series",
                   "maison-campaign", "family-tree")
NEW_FAMILIES = ("image_crop", "generative_art", "collage", "editorial_layout")


class StudioError(ValueError):
    """A request the studio refuses, with the reason in plain words."""


# ---------------------------------------------------------------- projects
def projects_dir() -> Path:
    return get_projects_dir()


def project_dir(project_id: str) -> Path:
    pd = projects_dir() / project_id
    if not (pd / "project.json").exists():
        raise StudioError(f"no project {project_id!r} in {projects_dir()} (create it with init_project)")
    return pd


def _marker(project_id: str) -> dict[str, Any]:
    return json.loads((project_dir(project_id) / "project.json").read_text(encoding="utf-8"))


def _registry():
    from tools.tool_registry import registry

    registry.ensure_discovered()
    return registry


def list_pipelines(category: Optional[str] = None) -> list[dict[str, Any]]:
    """Return all pipeline manifests with stage metadata. Read-only."""
    from lib.pipeline_loader import PIPELINE_DEFS_DIR, list_pipelines as _list_pipeline_names, load_pipeline_readonly

    entries: list[dict[str, Any]] = []
    for name in sorted(_list_pipeline_names()):
        try:
            manifest = load_pipeline_readonly(name)
        except Exception:
            raw_path = PIPELINE_DEFS_DIR / f"{name}.yaml"
            manifest = yaml.safe_load(raw_path.read_text(encoding="utf-8")) if raw_path.exists() else {}
        if not isinstance(manifest, dict):
            continue
        cat = manifest.get("category", "custom")
        if category and cat != category:
            continue
        raw_stages = manifest.get("stages") or []
        stage_names = [s["name"] if isinstance(s, dict) else str(s) for s in raw_stages]
        stage_details = [
            {
                "name": s["name"],
                "description": s.get("description", ""),
                "tools_available": list(s.get("tools_available") or []),
                "human_approval_default": bool(s.get("human_approval_default", False)),
            }
            for s in raw_stages
            if isinstance(s, dict) and s.get("name")
        ]
        entries.append({
            "id": name,
            "name": manifest.get("name", name),
            "version": manifest.get("version"),
            "category": cat,
            "description": manifest.get("description", ""),
            "stages": stage_names,
            "stage_names": stage_names,
            "stage_details": stage_details,
            "stage_count": len(stage_names),
        })
    return entries


def list_capabilities(families_only: bool = False) -> dict[str, Any]:
    """Tool families, their tools and status, plus pipelines and profiles. Read-only."""
    from lib.media_profiles import ALL_PROFILES
    from lib.pipeline_loader import list_pipelines as _list_pipeline_names

    reg = _registry()
    cat = reg.capability_catalog()
    fams = {
        cap: [
            {
                "name": t["name"],
                "provider": t["provider"],
                "status": t.get("status"),
                "stability": t.get("stability"),
                "tier": t.get("tier"),
                "runtime": t.get("runtime"),
                "capability": t.get("capability"),
            }
            for t in tools
        ]
        for cap, tools in cat.items()
    }
    if families_only:
        fams = {k: v for k, v in fams.items() if k in NEW_FAMILIES}
    pipeline_names = sorted(_list_pipeline_names())
    all_tools = [t for tools in cat.values() for t in tools]
    return {
        "families": fams,
        "family_count": len(fams),
        "tool_count": len(all_tools),
        "available_count": sum(1 for t in all_tools if t.get("status") == "available"),
        "providers": sorted({t["provider"] for t in all_tools if t.get("provider")}),
        "tier_summary": reg.tier_summary(),
        "pipelines": pipeline_names,
        "pipeline_count": len(pipeline_names),
        "print_pipelines": list(PRINT_PIPELINES),
        "new_families": {k: k in cat for k in NEW_FAMILIES},
        "media_profiles": sorted(ALL_PROFILES.keys()),
        "profile_count": len(ALL_PROFILES),
        "workbenches": [
            "command-hub",
            "co-production",
            "nanobanana-lab",
            "3d-relight",
            "print-qa",
            "app-simulator",
        ],
        "image_generation": "Dual-provider (Google Flow Nano Banana 3 + Runway MCP), after election (prepare_flow_call / prepare_runway_call)",
        "video_generation": "Dual-provider (Google Flow Omni 1.2 Flash / Veo 3.1 Lite + Runway MCP), after election (prepare_flow_call / prepare_runway_call)",
        "dual_provider_policy": {
            "required_providers": ["google_flow", "runway_mcp"],
            "flow_enforced_image_model": "nano3",
            "flow_enforced_image_model_wire": "BELUGA_THINKING_MED",
            "flow_active_video_models": ["omni-1.2-flash", "veo-lite", "veo-lite-lp"],
            "local_video_diffusion_blocked": True,
        },
    }


def _probe_cmd(cmd: list[str], timeout: float = 4.0) -> tuple[bool, str]:
    """Run a quick version/status probe command without ever throwing."""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        out = (proc.stdout or proc.stderr or "").strip()
        return proc.returncode == 0, out.splitlines()[0].strip() if out else ""
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)


def _doctor_entry(
    check_id: str,
    name: str,
    category: str,
    ok: bool,
    version: str,
    detail: str,
    status: Optional[str] = None,
) -> dict[str, Any]:
    resolved_status = status or ("ready" if ok else "offline")
    return {
        "id": check_id,
        "name": name,
        "category": category,
        "ok": ok,
        "status": resolved_status,
        "version": version,
        "detail": detail,
    }


def doctor_report() -> dict[str, Any]:
    """Probe local studio runtimes, GPU CUDA capability, and ToolRegistry count."""
    checks: list[dict[str, Any]] = []

    # 1. Blender 4.5
    blender_bin = shutil.which("blender")
    if not blender_bin:
        try:
            from tools.graphics.blender_world import find_blender

            found_blender = find_blender()
            blender_bin = str(found_blender) if found_blender else None
        except Exception:
            for cand in (
                "/Applications/Blender.app/Contents/MacOS/Blender",
                "/opt/blender-4.5/blender",
                "/usr/local/bin/blender",
            ):
                if Path(cand).exists():
                    blender_bin = cand
                    break
    if blender_bin:
        ok, line = _probe_cmd([blender_bin, "--version"])
        ver = line.replace("Blender", "").strip() if line else "detected"
        is_45 = "4.5" in ver
        checks.append(_doctor_entry(
            "blender-4.5", "Blender 4.5", "3D / MCP", ok and is_45, ver,
            f"{blender_bin} ({line})" if line else blender_bin,
            status="ready" if (ok and is_45) else ("standby" if ok else "offline"),
        ))
    else:
        checks.append(_doctor_entry("blender-4.5", "Blender 4.5", "3D / MCP", False, "missing", "blender not on PATH"))

    # 2. FFmpeg
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        ok, line = _probe_cmd([ffmpeg_bin, "-version"])
        m = re.search(r"ffmpeg version\s+([^\s]+)", line)
        ver = m.group(1) if m else (line or "detected")
        checks.append(_doctor_entry("ffmpeg", "FFmpeg", "Mux / Encode", ok, ver, line or ffmpeg_bin))
    else:
        checks.append(_doctor_entry("ffmpeg", "FFmpeg", "Mux / Encode", False, "missing", "ffmpeg not on PATH"))

    # 3. Node 22
    node_bin = shutil.which("node")
    if node_bin:
        ok, line = _probe_cmd([node_bin, "-v"])
        major = 0
        m = re.match(r"v?(\d+)", line)
        if m:
            major = int(m.group(1))
        node_ok = ok and major >= 22
        checks.append(_doctor_entry(
            "node-22", "Node 22", "JS Runtime", node_ok, line or "detected",
            f"{node_bin} ({line})", status="ready" if node_ok else ("standby" if ok else "offline"),
        ))
    else:
        checks.append(_doctor_entry("node-22", "Node 22", "JS Runtime", False, "missing", "node not on PATH"))

    # 4. HyperFrames
    hf_bin = shutil.which("hyperframes") or (
        str(REPO_ROOT / "node_modules" / ".bin" / "hyperframes")
        if (REPO_ROOT / "node_modules" / ".bin" / "hyperframes").exists()
        else None
    )
    if hf_bin:
        ok, line = _probe_cmd([hf_bin, "--version"])
        checks.append(_doctor_entry("hyperframes", "HyperFrames", "HTML -> MP4", ok, line or "installed", hf_bin))
    else:
        npx_bin = shutil.which("npx")
        if npx_bin:
            ok, line = _probe_cmd([npx_bin, "--no-install", "hyperframes", "--version"], timeout=5.0)
            checks.append(_doctor_entry(
                "hyperframes", "HyperFrames", "HTML -> MP4", ok, line if ok else "missing",
                f"npx hyperframes {line}" if ok else "hyperframes not installed",
            ))
        else:
            checks.append(_doctor_entry("hyperframes", "HyperFrames", "HTML -> MP4", False, "missing", "npx/hyperframes unavailable"))

    # 5. Remotion
    rem_pkg = REPO_ROOT / "remotion-composer" / "package.json"
    if rem_pkg.is_file():
        try:
            pkg_data = json.loads(rem_pkg.read_text(encoding="utf-8"))
            rem_ver = (pkg_data.get("dependencies") or {}).get("remotion", "declared")
        except Exception:
            rem_ver = "declared"
        rem_installed = (REPO_ROOT / "remotion-composer" / "node_modules" / "remotion").exists()
        checks.append(_doctor_entry(
            "remotion", "Remotion", "React Video", rem_installed, rem_ver,
            f"remotion-composer ({'node_modules ready' if rem_installed else 'manifest present, install node_modules'})",
            status="ready" if rem_installed else "standby",
        ))
    else:
        checks.append(_doctor_entry("remotion", "Remotion", "React Video", False, "missing", "remotion-composer missing"))

    # 6. ComfyUI
    comfy_url = os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
    comfy_ok = False
    comfy_ver = "offline"
    comfy_detail = f"unreachable at {comfy_url}"
    try:
        with urllib.request.urlopen(f"{comfy_url}/system_stats", timeout=0.6) as resp:
            if resp.status == 200:
                payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
                comfy_ok = True
                comfy_ver = (payload.get("system") or {}).get("comfyui_version", "online")
                comfy_detail = comfy_url
    except Exception:
        comfy_dir = os.environ.get("COMFYUI_DIR")
        if comfy_dir and Path(comfy_dir).exists():
            comfy_ver = "installed"
            comfy_detail = f"installed at {comfy_dir}, server offline"
    checks.append(_doctor_entry(
        "comfyui", "ComfyUI", "Local Diffusion", comfy_ok, comfy_ver, comfy_detail,
        status="ready" if comfy_ok else "standby",
    ))

    # 7. Playwright
    pw_spec = importlib.util.find_spec("playwright")
    if pw_spec is not None:
        try:
            pw_ver = importlib.metadata.version("playwright")
        except importlib.metadata.PackageNotFoundError:
            pw_ver = "installed"
        checks.append(_doctor_entry("playwright", "Playwright", "Browser / Capture", True, pw_ver, "python playwright module ready"))
    else:
        checks.append(_doctor_entry("playwright", "Playwright", "Browser / Capture", False, "missing", "playwright package not installed"))

    # 8. GDAL
    gdal_bin = shutil.which("gdalinfo")
    if gdal_bin:
        ok, line = _probe_cmd([gdal_bin, "--version"])
        checks.append(_doctor_entry("gdal", "GDAL", "Geospatial", ok, line or "detected", gdal_bin))
    elif importlib.util.find_spec("osgeo") is not None:
        checks.append(_doctor_entry("gdal", "GDAL", "Geospatial", True, "osgeo", "python osgeo.gdal available"))
    else:
        checks.append(_doctor_entry("gdal", "GDAL", "Geospatial", False, "missing", "gdalinfo / osgeo not found"))

    # 9. Flutter
    flutter_bin = shutil.which("flutter") or next(
        (
            str(p)
            for p in (
                Path.home() / "flutter" / "bin" / "flutter",
                Path.home() / "development" / "flutter" / "bin" / "flutter",
                Path("/opt/homebrew/bin/flutter"),
            )
            if p.is_file()
        ),
        None,
    )
    if flutter_bin:
        fl_ver = ""
        for parent in Path(flutter_bin).resolve().parents:
            vf = parent / "version"
            if vf.is_file():
                fl_ver = vf.read_text(encoding="utf-8").strip()
                break
        if not fl_ver:
            _, line = _probe_cmd([flutter_bin, "--version", "--suppress-analytics"], timeout=5.0)
            fl_ver = line or "detected"
        checks.append(_doctor_entry("flutter", "Flutter", "Cross-Platform", True, fl_ver, flutter_bin))
    else:
        checks.append(_doctor_entry("flutter", "Flutter", "Cross-Platform", False, "missing", "flutter not on PATH"))

    # 10. Android SDK / macOS Xcode
    sdk_candidates = [
        os.environ.get("ANDROID_HOME"),
        os.environ.get("ANDROID_SDK_ROOT"),
        str(Path.home() / "Library" / "Android" / "sdk"),
        str(Path.home() / "Android" / "Sdk"),
        "/opt/android-sdk",
    ]
    sdk_dir = next((p for p in sdk_candidates if p and Path(p).is_dir()), None)
    adb_bin = shutil.which("adb")
    xcode_bin = shutil.which("xcodebuild") if sys.platform == "darwin" else None
    sdk_ok = bool(sdk_dir or adb_bin)
    checks.append(_doctor_entry(
        "android-sdk",
        "Android / Xcode" if sys.platform == "darwin" and not sdk_ok and xcode_bin else "Android SDK",
        "ADB / Xcode" if xcode_bin else "ADB / Emulator",
        sdk_ok or bool(xcode_bin),
        "installed" if sdk_ok else ("xcode" if xcode_bin else "missing"),
        (
            f"sdk={sdk_dir or 'none'}, adb={adb_bin or 'none'}"
            + (f", xcodebuild={xcode_bin}" if xcode_bin else "")
        ),
        status="ready" if sdk_ok else ("standby" if xcode_bin else "offline"),
    ))

    # 11. GPU Compute (CUDA on Linux/Windows, Apple Silicon Metal/MPS on macOS)
    cuda_ok = False
    gpu_label = "PyTorch CUDA SM 12.0"
    gpu_cat = "GPU / CUDA"
    cuda_ver = "unavailable"
    cuda_detail = "torch not installed"
    if sys.platform == "darwin":
        gpu_cat = "GPU / Metal"
        try:
            brand = subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                text=True,
                timeout=3,
            ).strip()
        except Exception:
            brand = platform.processor() or "Apple Silicon"
        try:
            mem_gb = int(
                int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=3).strip())
                // (1024 ** 3)
            )
        except Exception:
            mem_gb = 0
        gpu_label = f"{brand} (Metal)" if brand else "Apple Silicon (Metal)"
        cuda_ver = f"{mem_gb} GB Unified" if mem_gb else "Metal"
        cuda_detail = f"{gpu_label} · Unified Memory"
        is_arm = platform.machine().lower() in ("arm64", "aarch64") or "apple" in brand.lower()
        cuda_ok = is_arm
        try:
            import torch  # type: ignore

            mps_backend = getattr(getattr(torch, "backends", None), "mps", None)
            if mps_backend and mps_backend.is_available():
                cuda_ok = True
                cuda_ver = f"{torch.__version__} (MPS)"
                cuda_detail = f"{brand} · PyTorch MPS · {mem_gb} GB Unified"
        except ImportError:
            pass
    else:
        try:
            import torch  # type: ignore

            cuda_available = bool(torch.cuda.is_available())
            if cuda_available:
                cap = torch.cuda.get_device_capability(0)
                dev_name = torch.cuda.get_device_name(0)
                sm = f"SM {cap[0]}.{cap[1]}"
                cuda_ok = cap >= (12, 0)
                cuda_ver = f"{torch.__version__} ({sm})"
                cuda_detail = f"{dev_name} · CUDA {torch.version.cuda or '?'} · {sm}"
            else:
                cuda_ver = f"{torch.__version__} (CPU)"
                cuda_detail = "torch installed without active CUDA device"
        except ImportError:
            pass
    cuda_entry = _doctor_entry(
        "rtx-5060-ti", gpu_label, gpu_cat, cuda_ok, cuda_ver, cuda_detail,
        status="ready" if cuda_ok else "standby",
    )
    checks.append(cuda_entry)

    # 12. Google Flow (gflow-cli)
    from tools._google_flow.client import find_gflow_binary, has_saved_profile

    gflow_bin = find_gflow_binary()
    if gflow_bin:
        ok, line = _probe_cmd([gflow_bin, "--version"])
        ver_m = re.search(r"([0-9]+\.[0-9]+\.[0-9]+)", line)
        gflow_ver = ver_m.group(1) if ver_m else (line or "detected")
        has_prof = has_saved_profile()
        checks.append(_doctor_entry(
            "google-flow",
            "Google Flow (gflow)",
            "AI Media / MCP",
            ok and has_prof,
            gflow_ver,
            f"{gflow_bin} ({'authenticated profile ready' if has_prof else 'needs gflow auth login --browser chrome'})",
            status="ready" if (ok and has_prof) else ("standby" if ok else "offline"),
        ))
    else:
        checks.append(_doctor_entry("google-flow", "Google Flow (gflow)", "AI Media / MCP", False, "missing", "gflow not on PATH"))

    # 13. ToolRegistry count
    reg_count = 0
    reg_ok = False
    reg_detail = ""
    try:
        reg = _registry()
        reg_count = len(reg.list_all())
        reg_ok = reg_count > 0
        reg_detail = f"{reg_count} registered tools"
    except Exception as exc:
        from tools.tool_registry import registry as _partial_reg

        reg_count = len(_partial_reg.list_all())
        reg_detail = f"partial discovery ({reg_count} tools): {exc}"
    checks.append(_doctor_entry(
        "tool-registry", "ToolRegistry", "Tool Catalog", reg_ok, str(reg_count), reg_detail,
        status="ready" if reg_ok else "standby",
    ))

    tools_map = {c["id"]: c for c in checks}
    tools_map["pytorch-cuda"] = cuda_entry
    return {
        "ok": all(c["ok"] for c in checks if c["id"] in ("ffmpeg", "node-22", "tool-registry")),
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tool_registry_count": reg_count,
        "tools": tools_map,
        "checks": checks,
        "summary": {
            "total": len(checks),
            "ready": sum(1 for c in checks if c["status"] == "ready"),
            "standby": sum(1 for c in checks if c["status"] == "standby"),
            "offline": sum(1 for c in checks if c["status"] == "offline"),
        },
    }


def init_project(project_id: str, pipeline: str, title: str, *, actor: str = "claude",
                 extra: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    from lib.checkpoint import init_project as _init
    from lib.pipeline_loader import load_pipeline

    load_pipeline(pipeline)  # raises on an unknown pipeline
    pd = _init(project_id, title=title, pipeline_type=pipeline, pipeline_dir=projects_dir())
    if extra:
        m = json.loads((pd / "project.json").read_text(encoding="utf-8"))
        m.update(extra)
        (pd / "project.json").write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    if not any(d["category"] == "pipeline_selection" for d in decision_log.load(pd)["decisions"]):
        decision_log.record(pd, stage="init", category="pipeline_selection", subject=f"pipeline for {title}",
                            options=[{"option_id": pipeline, "label": pipeline, "score": 1, "reason": "requested"}],
                            selected=pipeline, reason="pipeline named when the project was created", actor=actor)
    return {"project_id": project_id, "project_dir": str(pd), "pipeline": pipeline,
            "stages": _stages(pipeline)}


def _stages(pipeline: str) -> list[str]:
    from lib.checkpoint import get_pipeline_stages

    return get_pipeline_stages(pipeline)


def get_project_status(project_id: str) -> dict[str, Any]:
    pd = project_dir(project_id)
    m = _marker(project_id)
    stages = _stages(m["pipeline_type"])
    done: dict[str, str] = {}
    for s in stages:
        cp = pd / f"checkpoint_{s}.json"
        if cp.exists():
            done[s] = json.loads(cp.read_text(encoding="utf-8")).get("status", "?")
    nxt = next((s for s in stages if done.get(s) != "completed"), None)
    qa = {}
    for name in ("anti_ai_tells.json", "maison_critique.json", "quality_gate.json"):
        f = pd / "qa" / name
        if f.exists():
            qa[name.split(".")[0]] = json.loads(f.read_text(encoding="utf-8")).get("pass")
    return {"project_id": project_id, "title": m.get("title"), "pipeline": m["pipeline_type"],
            "house": m.get("house"), "theme": m.get("theme"), "stages": stages, "stage_status": done,
            "next_stage": nxt, "gates": qa, "decisions": len(decision_log.load(pd)["decisions"])}


def list_assets(project_id: str) -> dict[str, Any]:
    from lib import provenance

    pd = project_dir(project_id)
    recs = {a["path"]: a for a in provenance.load(pd)["assets"]}
    out = []
    for p in sorted(pd.rglob("*")):
        if p.suffix.lower() in IMG_EXT and "components" not in p.parts and "qa" not in p.relative_to(pd).parts:
            rp = str(p.relative_to(pd))
            r = recs.get(rp, {})
            out.append({"path": rp, "kind": r.get("kind"), "licence": r.get("licence"), "source": r.get("source_url")
                        or r.get("source"), "has_provenance": bool(r)})
    return {"project_id": project_id, "count": len(out), "assets": out}


def get_decision_log(project_id: str) -> dict[str, Any]:
    return decision_log.load(project_dir(project_id))


# ---------------------------------------------------------------- stages
_STAGE_ALIASES: dict[str, str] = {
    "product_brief": "brief",
}


def _resolve_stage_name(pipeline: str, stage: str) -> str:
    """Resolve exact pipeline stage name, falling back to documented aliases."""
    from lib.pipeline_loader import load_pipeline

    names = [s["name"] for s in load_pipeline(pipeline)["stages"]]
    if stage in names:
        return stage
    aliased = _STAGE_ALIASES.get(stage)
    if aliased and aliased in names:
        return aliased
    return stage


def _stage_def(pipeline: str, stage: str) -> dict[str, Any]:
    from lib.pipeline_loader import load_pipeline

    resolved = _resolve_stage_name(pipeline, stage)
    for s in load_pipeline(pipeline)["stages"]:
        if s["name"] == resolved:
            return s
    raise StudioError(f"stage {stage!r} is not in pipeline {pipeline!r}: {_stages(pipeline)}")


_QUOTES_MEM: dict[tuple[str, str], dict[str, Any]] = {}


def _quotes_path(pd: Path) -> Path:
    return pd / "runway_quotes.json"


def _load_quotes(pd: Path) -> dict[str, dict[str, Any]]:
    qp = _quotes_path(pd)
    if qp.exists():
        try:
            data = json.loads(qp.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {}


def _save_quote(pd: Path, quote: dict[str, Any]) -> None:
    qid = quote["quote_id"]
    _QUOTES_MEM[(str(pd.resolve()), qid)] = dict(quote)
    quotes = _load_quotes(pd)
    quotes[qid] = dict(quote)
    qp = _quotes_path(pd)
    tmp = qp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(quotes, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, qp)


def _requires_election(tool_name: str, tool_obj: Any, inputs: dict[str, Any]) -> tuple[bool, float]:
    """Return (requires_election, estimated_cost_usd) for a tool invocation."""
    name_l = (tool_name or "").lower()
    provider_l = (getattr(tool_obj, "provider", "") or "").lower()
    tier_val = getattr(getattr(tool_obj, "tier", None), "value", None)
    runtime_val = getattr(getattr(tool_obj, "runtime", None), "value", None)
    is_runway = "runway" in name_l or "runway" in provider_l
    is_google_flow_gen = name_l in ("google_flow_image", "google_flow_video")
    is_paid_generate = tier_val == "generate" and runtime_val == "api"
    try:
        cost = float(tool_obj.estimate_cost(inputs) or 0.0)
    except Exception:
        return (is_runway or is_google_flow_gen or is_paid_generate), 0.0
    return (cost > 0 or is_runway or is_google_flow_gen or is_paid_generate), cost


def _require_election_or_403(pd: Optional[Path], election_id: Optional[str]) -> None:
    """Enforce paid/Runway election gate; raises PermissionError (ElectionRequired) on failure."""
    if pd is None:
        raise election.ElectionRequired("Election required before paid/Runway execution")
    try:
        election.require(pd, election_id)
    except election.ElectionRequired as exc:
        raise election.ElectionRequired(f"Election required before paid/Runway execution: {exc}") from exc


def run_stage(project_id: str, stage: str, *, tool: Optional[str] = None, inputs: Optional[dict[str, Any]] = None,
              artifacts: Optional[dict[str, Any]] = None, status: str = "completed", reason: str = "",
              actor: str = "claude", election_id: Optional[str] = None, human_approved: bool = False) -> dict[str, Any]:
    """Run one stage step: optionally execute one of the stage's tools, log the decision, and
    write the stage checkpoint when artifacts are given."""
    pd = project_dir(project_id)
    pipeline = _marker(project_id)["pipeline_type"]
    sd = _stage_def(pipeline, stage)
    stage = sd["name"]
    result: dict[str, Any] | None = None
    cost = 0.0
    if tool:
        if "runway" in tool.lower():
            _require_election_or_403(pd, election_id)
        if tool not in sd.get("tools_available", []):
            raise StudioError(f"tool {tool!r} is not available in stage {stage!r}; allowed: {sd.get('tools_available')}")
        t = _registry().get(tool)
        if t is None:
            raise StudioError(f"tool {tool!r} is not registered")
        inputs = dict(inputs or {})
        if "project_dir" in (t.input_schema.get("properties") or {}) and "project_dir" not in inputs:
            inputs["project_dir"] = str(pd)
        needs_election, cost = _requires_election(tool, t, inputs)
        if needs_election:
            _require_election_or_403(pd, election_id)
        r = t.execute(inputs)
        result = {"success": r.success, "data": r.data, "artifacts": r.artifacts, "error": r.error,
                  "cost_usd": r.cost_usd}
    entry = decision_log.record(
        pd, stage=stage, category="stage_run", subject=f"{stage}: {tool or 'artifacts'}",
        options=[{"option_id": tool or "artifacts", "label": tool or "write stage artifacts", "score": 1,
                  "reason": f"estimated cost {cost:.2f} USD"}],
        selected=tool or "artifacts", reason=reason or f"run {stage}", actor=actor,
        user_approved=bool(human_approved), election_id=election_id)
    cp = None
    if artifacts is not None:
        from lib.checkpoint import write_checkpoint

        norm_artifacts = dict(artifacts)
        if isinstance(norm_artifacts.get("brief"), dict):
            brief_obj = dict(norm_artifacts["brief"])
            title_fallback = str(brief_obj.get("title") or project_id).strip() or project_id
            brief_obj.setdefault("version", "1.0")
            brief_obj.setdefault("title", title_fallback)
            brief_obj.setdefault("hook", title_fallback)
            brief_obj.setdefault("key_points", [title_fallback])
            brief_obj.setdefault("tone", "clean-professional")
            brief_obj.setdefault("style", "clean-professional")
            brief_obj.setdefault("target_platform", "generic")
            brief_obj.setdefault("target_duration_seconds", 60)
            norm_artifacts["brief"] = brief_obj

        cp = str(write_checkpoint(projects_dir(), project_id, stage, status, norm_artifacts, pipeline_type=pipeline,
                                  human_approval_required=bool(sd.get("human_approval_default")),
                                  human_approved=human_approved))
    return {"project_id": project_id, "stage": stage, "tool": tool, "result": result, "decision": entry,
            "checkpoint": cp}


def approve_stage(
    project_id: str,
    stage: str,
    *,
    reason: str = "",
    actor: str = "human",
    artifacts: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Approve a gated stage checkpoint and record the human approval decision."""
    from lib.checkpoint import read_checkpoint, write_checkpoint

    pd = project_dir(project_id)
    pipeline = _marker(project_id)["pipeline_type"]
    stage = _stage_def(pipeline, stage)["name"]
    cp = read_checkpoint(projects_dir(), project_id, stage)
    if cp is None and artifacts is None:
        raise StudioError(f"no checkpoint for stage {stage!r} in project {project_id!r} to approve")
    cp_artifacts = artifacts if artifacts is not None else (cp.get("artifacts") if cp else {})
    review = dict((cp or {}).get("review") or {})
    review.update({"approved": True, "approved_by": actor, "approval_reason": reason or f"approved stage {stage}"})
    metadata = dict((cp or {}).get("metadata") or {})
    metadata["revision_requested"] = False
    cp_path = write_checkpoint(
        projects_dir(),
        project_id,
        stage,
        "completed",
        cp_artifacts,
        pipeline_type=pipeline,
        style_playbook=(cp or {}).get("style_playbook"),
        checkpoint_policy=(cp or {}).get("checkpoint_policy", "guided"),
        human_approval_required=True,
        human_approved=True,
        review=review,
        cost_snapshot=(cp or {}).get("cost_snapshot"),
        metadata=metadata,
    )
    entry = decision_log.record(
        pd,
        stage=stage,
        category="stage_run",
        subject=f"approve stage {stage}",
        options=[
            {"option_id": "approve", "label": f"approve {stage}", "score": 1,
             "reason": reason or f"approved by {actor}"},
            {"option_id": "revise", "label": f"request revision on {stage}", "score": 0,
             "reason": "not requested"},
        ],
        selected="approve",
        reason=reason or f"human approved stage {stage}",
        actor=actor,
        user_approved=True,
    )
    out = {
        "project_id": project_id,
        "stage": stage,
        "status": "completed",
        "human_approved": True,
        "checkpoint": str(cp_path),
        "decision": entry,
    }
    if pipeline == "cartoon-series" or _marker(project_id).get("show"):
        from lib.cartoon.series import on_stage_approved

        try:
            out["facts_made_canon"] = [f["id"] for f in on_stage_approved(project_id, stage)]
        except ValueError as exc:  # the approval stands; the show's ledger needs a look
            out["ledger_problem"] = str(exc)
    return out


def request_stage_revision(
    project_id: str,
    stage: str,
    *,
    reason: str = "",
    feedback: Optional[str] = None,
    actor: str = "human",
    target_status: str = "in_progress",
) -> dict[str, Any]:
    """Send a stage back for revision, clearing human_approved and logging feedback."""
    from lib.checkpoint import read_checkpoint, write_checkpoint

    pd = project_dir(project_id)
    pipeline = _marker(project_id)["pipeline_type"]
    sd = _stage_def(pipeline, stage)
    stage = sd["name"]
    msg = (reason or feedback or "").strip()
    if not msg:
        raise StudioError("request_stage_revision requires a non-empty reason or feedback")
    if target_status not in ("in_progress", "awaiting_human"):
        raise StudioError(f"target_status must be 'in_progress' or 'awaiting_human', got {target_status!r}")
    cp = read_checkpoint(projects_dir(), project_id, stage)
    if cp is None:
        raise StudioError(f"no checkpoint for stage {stage!r} in project {project_id!r} to revise")
    review = dict(cp.get("review") or {})
    review.update({"revision_requested": True, "feedback": msg, "requested_by": actor})
    metadata = dict(cp.get("metadata") or {})
    metadata.update({
        "revision_requested": True,
        "revision_reason": msg,
        "revision_count": int(metadata.get("revision_count", 0)) + 1,
    })
    cp_path = write_checkpoint(
        projects_dir(),
        project_id,
        stage,
        target_status,
        cp.get("artifacts", {}),
        pipeline_type=pipeline,
        style_playbook=cp.get("style_playbook"),
        checkpoint_policy=cp.get("checkpoint_policy", "guided"),
        human_approval_required=bool(cp.get("human_approval_required") or sd.get("human_approval_default")),
        human_approved=False,
        review=review,
        cost_snapshot=cp.get("cost_snapshot"),
        metadata=metadata,
    )
    entry = decision_log.record(
        pd,
        stage=stage,
        category="stage_run",
        subject=f"revision requested for {stage}",
        options=[
            {"option_id": "revise", "label": f"revise {stage}", "score": 1, "reason": msg},
            {"option_id": "approve", "label": f"approve {stage} as-is", "score": 0, "reason": "rejected"},
        ],
        selected="revise",
        reason=msg,
        actor=actor,
        user_approved=False,
    )
    return {
        "project_id": project_id,
        "stage": stage,
        "status": target_status,
        "human_approved": False,
        "reason": msg,
        "checkpoint": str(cp_path),
        "decision": entry,
    }


def save_artifact(
    project_id: str,
    artifact_name: str,
    data: dict[str, Any],
    *,
    stage: Optional[str] = None,
    validate: bool = True,
    actor: str = "human",
) -> dict[str, Any]:
    """Validate (when a schema exists), archive any prior version, and save artifacts/<name>.json."""
    from schemas.artifacts import ARTIFACT_NAMES, validate_artifact

    pd = project_dir(project_id)
    if not isinstance(artifact_name, str) or not artifact_name.strip():
        raise StudioError("artifact_name must be a non-empty string")
    clean_name = artifact_name.strip()
    if clean_name.endswith(".json"):
        clean_name = clean_name[:-5]
    if "/" in clean_name or "\\" in clean_name or ".." in clean_name or not clean_name:
        raise StudioError(f"invalid artifact_name {artifact_name!r}")
    if not isinstance(data, dict):
        raise StudioError("artifact data must be a JSON object")

    validated = False
    if validate and clean_name in ARTIFACT_NAMES:
        try:
            validate_artifact(clean_name, data)
            validated = True
        except Exception as exc:
            raise StudioError(f"artifact {clean_name!r} failed schema validation: {exc}") from exc

    art_dir = pd / "artifacts"
    art_dir.mkdir(parents=True, exist_ok=True)
    out_path = art_dir / f"{clean_name}.json"
    if out_path.exists():
        arch_dir = pd / "components" / "artifacts"
        arch_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        shutil.copy2(out_path, arch_dir / f"{clean_name}_{stamp}.json")

    tmp_path = out_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, out_path)

    if clean_name != "decision_log":
        decision_log.record(
            pd,
            stage=stage or "artifacts",
            category="stage_run",
            subject=f"save artifact {clean_name}",
            options=[{"option_id": clean_name, "label": f"save {clean_name}.json", "score": 1, "reason": "persisted"}],
            selected=clean_name,
            reason=f"saved artifact {clean_name}",
            actor=actor,
            user_approved=actor == "human",
        )
    return {
        "project_id": project_id,
        "artifact_name": clean_name,
        "path": str(out_path),
        "validated": validated,
    }


def run_workbench_tool(
    tool_name: str,
    inputs: Optional[dict[str, Any]] = None,
    *,
    actor: str = "human",
    project_id: Optional[str] = None,
    election_id: Optional[str] = None,
) -> dict[str, Any]:
    """Execute a registered studio tool from a workbench with strict paid/Runway gating."""
    pd = project_dir(project_id) if project_id else None
    if "runway" in (tool_name or "").lower():
        _require_election_or_403(pd, election_id)
    t = _registry().get(tool_name)
    if t is None:
        raise StudioError(f"tool {tool_name!r} is not registered")
    inp = dict(inputs or {})
    if pd is not None and "project_dir" in (t.input_schema.get("properties") or {}) and "project_dir" not in inp:
        inp["project_dir"] = str(pd)
    needs_election, cost = _requires_election(tool_name, t, inp)
    if needs_election:
        _require_election_or_403(pd, election_id)
    r = t.execute(inp)
    result = {
        "tool": tool_name,
        "actor": actor,
        "success": r.success,
        "data": r.data,
        "artifacts": r.artifacts,
        "error": r.error,
        "cost_usd": r.cost_usd,
        "estimated_cost_usd": cost,
    }
    if pd is not None:
        entry = decision_log.record(
            pd,
            stage="workbench",
            category="stage_run",
            subject=f"workbench: {tool_name}",
            options=[{"option_id": tool_name, "label": tool_name, "score": 1,
                      "reason": f"workbench execution (est {cost:.2f} USD)"}],
            selected=tool_name,
            reason=f"workbench tool {tool_name} invoked by {actor}",
            actor=actor,
            user_approved=actor == "human",
            election_id=election_id,
        )
        result["decision"] = entry
    return result


def launch_copilot(
    project_id: str,
    prompt: str,
    actor: str = "human",
    *,
    timeout: int = 120,
) -> dict[str, Any]:
    """Invoke subscription-authenticated `claude -p` for project copilot guidance.

    Never imports the Anthropic SDK or forwards ANTHROPIC_API_KEY.
    """
    pd = project_dir(project_id)
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        raise StudioError("copilot prompt must be a non-empty string")
    claude_bin = shutil.which("claude")
    if not claude_bin:
        raise StudioError("claude CLI not found on PATH; install Claude Code and sign in with subscription")

    st = get_project_status(project_id)
    full_prompt = (
        f"Project: {project_id} (pipeline={st.get('pipeline')}, next_stage={st.get('next_stage')}, "
        f"project_dir={pd})\n\n{clean_prompt}"
    )
    env = os.environ.copy()
    env.pop("ANTHROPIC_API_KEY", None)
    try:
        proc = subprocess.run(
            [claude_bin, "-p", full_prompt],
            cwd=str(pd),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise StudioError(f"claude -p timed out after {timeout}s") from exc
    if proc.returncode != 0:
        err_msg = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
        raise StudioError(f"claude -p failed (exit {proc.returncode}): {err_msg}")

    entry = decision_log.record(
        pd,
        stage=st.get("next_stage") or "copilot",
        category="stage_run",
        subject="copilot prompt",
        options=[{"option_id": "claude-p", "label": "claude -p (subscription)", "score": 1,
                  "reason": "subscription-first copilot"}],
        selected="claude-p",
        reason=clean_prompt[:200],
        actor=actor,
        user_approved=actor == "human",
    )
    return {
        "project_id": project_id,
        "actor": actor,
        "backend": "claude-subscription-cli",
        "command": [claude_bin, "-p", "<prompt>"],
        "response": (proc.stdout or "").strip(),
        "decision": entry,
    }


def validate_election_request(
    project_id: str,
    quote_id: Optional[str | dict[str, Any]] = None,
    *,
    stage: Optional[str] = None,
    model: Optional[str] = None,
    count: Optional[int] = None,
    resolution: Optional[str] = None,
) -> dict[str, Any]:
    """Validate that an election request references a real prior quote from prepare_runway_call."""
    pd = project_dir(project_id)
    if isinstance(quote_id, dict):
        payload = quote_id
        qid = payload.get("quote_id")
        stage = stage or payload.get("stage")
        model = model or payload.get("model")
        count = count if count is not None else payload.get("count")
        resolution = resolution or payload.get("resolution")
    else:
        qid = quote_id

    if not qid or not isinstance(qid, str) or not qid.strip():
        raise StudioError("valid quote_id from prepare_runway_call / prepare_flow_call is required before recording an election")
    qid = qid.strip()

    stored = _load_quotes(pd).get(qid) or _QUOTES_MEM.get((str(pd.resolve()), qid))
    if not stored:
        raise StudioError(f"unknown or missing quote_id {qid!r} for project {project_id!r}; call prepare_runway_call or prepare_flow_call first")
    if stage is not None and stored.get("stage") and stored["stage"] != stage:
        raise StudioError(f"quote {qid!r} was issued for stage {stored['stage']!r}, not {stage!r}")
    if model is not None and stored.get("model") and stored["model"] != model:
        raise StudioError(f"quote {qid!r} was issued for model {stored['model']!r}, not {model!r}")
    if count is not None and stored.get("count") is not None and int(stored["count"]) != int(count):
        raise StudioError(f"quote {qid!r} was issued for count {stored['count']}, not {count}")
    if resolution is not None and stored.get("resolution") and stored["resolution"] != resolution:
        raise StudioError(f"quote {qid!r} was issued for resolution {stored['resolution']!r}, not {resolution!r}")
    return stored


def record_election(project_id: str, *, stage: str, subject: str, model: str = "gen4_image", count: int = 1,
                    resolution: str = "1080p", seconds: float = 0, reason: str, actor: str = "human",
                    quote_id: Optional[str] = None, require_quote: bool = False,
                    provider: Optional[str] = None, operation: str = "t2i") -> dict[str, Any]:
    stored: Optional[dict[str, Any]] = None
    if quote_id is not None or require_quote:
        stored = validate_election_request(
            project_id,
            quote_id=quote_id,
            stage=stage,
            model=model,
            count=count,
            resolution=resolution,
        )
    resolved_provider = (
        provider
        or (stored.get("provider") if stored else None)
        or "runway_mcp"
    )
    resolved_op = (stored.get("operation") if stored else None) or operation
    if resolved_provider == "google_flow":
        q = election.quote_flow(
            model=model,
            count=count,
            operation=resolved_op,
            aspect=(stored.get("aspect") if stored else None) or "16:9",
            duration=int((stored.get("duration") if stored else 0) or seconds or 0),
            resolution=resolution,
        )
    else:
        q = election.quote_runway(model, count, resolution, seconds)
    return election.record_election(project_dir(project_id), stage=stage, subject=subject, quote=q, reason=reason,
                                    actor=actor)


def prepare_runway_call(project_id: str, *, stage: str, prompt: str, model: str = "gen4_image", count: int = 1,
                        ratio: str = "1080:1350", resolution: str = "1080p", seconds: float = 0,
                        reference_images: Optional[list[str]] = None) -> dict[str, Any]:
    """Quote a Runway generation and lint its prompt. Spends nothing and records nothing:
    the human elects it (record_election), then the agent makes the call on the Runway MCP."""
    from maison.critique.brand_lint import scan_text

    pd = project_dir(project_id)
    hits = [h for h in scan_text(prompt, "prompt", set()) if h["severity"] == "block"]
    if hits:
        raise StudioError("the prompt names a protected brand or artist: " + ", ".join(h["term"] for h in hits))
    q = election.quote_runway(model, count, resolution, seconds)
    quote_id = "q-" + uuid.uuid4().hex[:10]
    q["quote_id"] = quote_id
    _save_quote(pd, {
        "quote_id": quote_id,
        "provider": "runway_mcp",
        "project_id": project_id,
        "stage": stage,
        "model": model,
        "count": count,
        "resolution": resolution,
        "seconds": seconds,
        "credits": q["credits"],
        "usd": q["usd"],
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    return {"quote_id": quote_id, "quote": q, "status": "awaiting_election",
            "connector_call": {"server": "Runway MCP", "model": model, "prompt": prompt, "ratio": ratio,
                               "count": count, "reference_images": reference_images or []},
            "after_generation": ["save into assets/generated/ with provenance kind 'generated'",
                                 "run_face_gate on every image that shows a person"],
            "ask_human": f"Generate {count} image(s) with {model} on Runway for {q['credits']} credits "
                         f"(about ${q['usd']})?"}


def prepare_flow_call(
    project_id: str,
    *,
    stage: str,
    prompt: str,
    operation: str = "t2i",
    model: str = "nano3",
    count: int = 1,
    aspect: str = "16:9",
    duration: int = 0,
    resolution: str = "720p",
    reference_images: Optional[list[str]] = None,
    character_ids: Optional[list[str]] = None,
    flow_project: Optional[str] = None,
    thinking_level: Optional[str] = None,
) -> dict[str, Any]:
    """Quote a Google Flow generation (Nano Banana 3 enforced for images) and lint its prompt."""
    from maison.critique.brand_lint import scan_text

    pd = project_dir(project_id)
    hits = [h for h in scan_text(prompt, "prompt", set()) if h["severity"] == "block"]
    if hits:
        raise StudioError("the prompt names a protected brand or artist: " + ", ".join(h["term"] for h in hits))

    q = election.quote_flow(
        model=model,
        count=count,
        operation=operation,
        aspect=aspect,
        duration=duration,
        resolution=resolution,
    )
    quote_id = "q-" + uuid.uuid4().hex[:10]
    q["quote_id"] = quote_id
    op = q["operation"]
    resolved_model = q["model"]

    mcp_tool_map = {
        "image": "gflow_generate_image",
        "t2i": "gflow_generate_image",
        "i2i": "gflow_generate_image",
        "layers": "gflow_decompose_image_layers",
        "svg": "gflow_generate_svg_layers",
        "image_upscale": "gflow_upscale_image",
        "upscale_2k": "gflow_upscale_image",
        "upscale_4k": "gflow_upscale_image",
        "video": "gflow_generate_video",
        "t2v": "gflow_generate_video",
        "i2v": "gflow_generate_video",
        "r2v": "gflow_generate_video",
        "video_edit": "gflow_edit_video",
        "extend": "gflow_extend_video",
        "video_extend": "gflow_extend_video",
        "video_upscale": "gflow_upscale_video",
        "movie_run": "gflow_movie_run",
    }
    is_video = op in election._FLOW_VIDEO_OPS
    monebod_tool = "google_flow_video" if is_video else "google_flow_image"

    _save_quote(pd, {
        "quote_id": quote_id,
        "provider": "google_flow",
        "project_id": project_id,
        "stage": stage,
        "operation": op,
        "model": resolved_model,
        "count": count,
        "aspect": aspect,
        "duration": duration,
        "resolution": resolution,
        "credits": q["credits"],
        "usd": q["usd"],
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    return {
        "quote_id": quote_id,
        "quote": q,
        "status": "awaiting_election",
        "connector_call": {
            "server": "google-flow MCP",
            "tool": mcp_tool_map.get(op, "gflow_generate_image"),
            "monebod_tool": monebod_tool,
            "operation": op,
            "model": resolved_model,
            "model_wire": q.get("model_wire"),
            "prompt": prompt,
            "aspect": aspect,
            "count": count,
            "duration": duration or None,
            "resolution": resolution,
            "reference_images": reference_images or [],
            "character_ids": character_ids or [],
            "flow_project": flow_project,
            "thinking_level": thinking_level,
        },
        "after_generation": [
            "save into assets/generated/ with provenance kind 'generated'",
            "run_face_gate on every image that shows a person",
        ],
        "ask_human": (
            f"Run Google Flow ({op}) with {resolved_model} x{count} "
            f"(~{q['credits']} Flow credits from Google AI plan)?"
        ),
    }


def prepare_dual_generation_plan(
    project_id: str,
    *,
    stage: str,
    assets: list[dict[str, Any]],
) -> dict[str, Any]:
    """Quote a dual-provider plan assigning assets across BOTH Google Flow and Runway MCP."""
    if not assets:
        raise StudioError("assets list must not be empty")

    _RUNWAY_HINTS = {"aleph", "video_edit", "multishot", "expand", "localize_ad", "hdr", "frame_rate", "gen4_image", "gen4_image_turbo", "gen4_turbo", "gen4_aleph", "seedance-2"}
    _FLOW_HINTS = {"nano3", "nano-3", "layers", "svg", "omni-1.2-flash", "veo-lite", "veo-lite-lp", "extend", "movie_run"}

    assigned: list[str] = []
    for item in assets:
        explicit = str(item.get("provider") or "").strip().lower()
        if explicit in ("google_flow", "flow"):
            assigned.append("google_flow")
            continue
        if explicit in ("runway", "runway_mcp"):
            assigned.append("runway_mcp")
            continue
        op = str(item.get("operation") or item.get("kind") or "t2i").strip().lower()
        model_hint = str(item.get("model") or "").strip().lower()
        if op in _RUNWAY_HINTS or model_hint in _RUNWAY_HINTS:
            assigned.append("runway_mcp")
        elif op in _FLOW_HINTS or model_hint in _FLOW_HINTS or item.get("character_ids") or len(item.get("reference_images") or []) > 1:
            assigned.append("google_flow")
        else:
            assigned.append("google_flow" if len(assigned) % 2 == 0 else "runway_mcp")

    # Enforce BOTH providers whenever >= 2 assets are planned.
    if len(assets) >= 2:
        if "runway_mcp" not in assigned:
            assigned[-1] = "runway_mcp"
        elif "google_flow" not in assigned:
            assigned[0] = "google_flow"

    legs: list[dict[str, Any]] = []
    for item, prov in zip(assets, assigned):
        prompt = str(item.get("prompt") or "").strip()
        if not prompt:
            raise StudioError("each asset in dual generation plan requires 'prompt'")
        kind = str(item.get("kind") or "image").strip().lower()
        if prov == "google_flow":
            default_op = "t2v" if kind == "video" else "t2i"
            op = str(item.get("operation") or default_op)
            default_model = "omni-1.2-flash" if op in election._FLOW_VIDEO_OPS else "nano3"
            leg = prepare_flow_call(
                project_id,
                stage=stage,
                prompt=prompt,
                operation=op,
                model=str(item.get("model") or default_model),
                count=int(item.get("count", 1)),
                aspect=str(item.get("aspect") or "16:9"),
                duration=int(item.get("duration") or (5 if op in election._FLOW_VIDEO_OPS else 0)),
                resolution=str(item.get("resolution") or "720p"),
                reference_images=item.get("reference_images"),
                character_ids=item.get("character_ids"),
                flow_project=item.get("flow_project"),
                thinking_level=item.get("thinking_level"),
            )
            leg["provider"] = "google_flow"
        else:
            default_model = "gen4_turbo" if kind == "video" else "gen4_image"
            model = str(item.get("model") or default_model)
            seconds = float(item.get("seconds") or item.get("duration") or (5 if model in ("gen4_turbo", "gen4_aleph") else 0))
            leg = prepare_runway_call(
                project_id,
                stage=stage,
                prompt=prompt,
                model=model,
                count=int(item.get("count", 1)),
                ratio=str(item.get("ratio") or "1080:1350"),
                resolution=str(item.get("resolution") or "1080p"),
                seconds=seconds,
                reference_images=item.get("reference_images"),
            )
            leg["provider"] = "runway_mcp"
        legs.append(leg)

    providers_planned = sorted({leg["provider"] for leg in legs})
    return {
        "project_id": project_id,
        "stage": stage,
        "providers_planned": providers_planned,
        "dual_provider_satisfied": set(providers_planned) >= {"google_flow", "runway_mcp"},
        "legs": legs,
        "quote_ids": [leg["quote_id"] for leg in legs],
    }


def check_dual_provider_coverage(project_id: str) -> dict[str, Any]:
    """Return dual-provider election coverage for a project."""
    return election.check_dual_provider_coverage(project_dir(project_id))


def search_free_images(project_id: str, query: str, source: str = "pexels", count: int = 5,
                       orientation: Optional[str] = None) -> dict[str, Any]:
    """Pexels / Pixabay search and download (free; needs the free API key in .env)."""
    name = {"pexels": "pexels_image", "pixabay": "pixabay_image"}[source]
    t = _registry().get(name)
    pd = project_dir(project_id)
    slug = "".join(c if c.isalnum() else "-" for c in query.lower()).strip("-")[:40]
    inp: dict[str, Any] = {"query": query, "per_page": max(3, count),
                           "output_path": str(pd / "assets" / "images" / source / f"{slug}.jpg")}
    if orientation:
        inp["orientation"] = orientation
    if source == "pexels":
        inp["download_size"] = "original"  # print needs the full file, not the 1300 px web size
    r = t.execute(inp)
    out = r.data.get("output") or r.data.get("output_path") or (r.artifacts or [None])[0]
    if r.success and out and Path(out).exists():
        from lib import provenance

        provenance.record(pd, out, kind="stock", source=source, licence=f"{source}-license",
                          source_url=r.data.get("pexels_url") or r.data.get("pageURL") or r.data.get("page_url"),
                          creator=r.data.get("photographer") or r.data.get("user"), title=r.data.get("alt"),
                          tool=name)
    return {"success": r.success, "data": r.data, "artifacts": r.artifacts, "error": r.error}


# ---------------------------------------------------------------- gates
def run_face_gate(image: str, mode: str = "auto", face_profile: Optional[str] = None,
                  reference_image: Optional[str] = None, expected_eyes: Optional[int] = None,
                  characters: int = 1) -> dict[str, Any]:
    from lib.face_gate import run_face_gate as _fg

    return _fg(image, mode=mode, face_profile=face_profile, reference_image=reference_image,
               expected_eyes=expected_eyes, characters=characters)


def face_gate_project(project_id: str, images: Optional[list[str]] = None, mode: str = "auto",
                      face_profile: Optional[str] = None, reference_image: Optional[str] = None,
                      expected_eyes: Optional[int] = None, characters: int = 1) -> dict[str, Any]:
    pd = project_dir(project_id)
    paths = [pd / i for i in images] if images else [pd / a["path"] for a in list_assets(project_id)["assets"]]
    res = [run_face_gate(str(p), mode, face_profile, reference_image, expected_eyes, characters) for p in paths]
    failed = [r["image"] for r in res if not r["pass"]]
    return {"pass": not failed, "checked": len(res), "people": sum(1 for r in res if r.get("person")),
            "failed": failed, "results": res}


def _latest(pd: Path, pattern: str) -> Optional[Path]:
    c = sorted((pd / "layout" / "out").glob(pattern), key=lambda p: p.stat().st_mtime) if (pd / "layout" / "out").exists() else []
    return c[-1] if c else None


def qa_anti_ai_tells(project_id: str, pdf: Optional[str] = None, html: Optional[str] = None, vision: bool = True,
                     offline: bool = False, critics: bool = True) -> dict[str, Any]:
    from qa.anti_ai_tells import run_gate

    pd = project_dir(project_id)
    pdf_p = Path(pdf) if pdf else _latest(pd, "*-screen.pdf")
    if pdf_p is None:
        raise StudioError("no screen PDF yet: run the layout stage first")
    html_p = Path(html) if html else pd / "layout" / (pdf_p.name.replace("-screen.pdf", ".screen.html"))
    res = run_gate(pdf_p, pd, html_p if html_p.exists() else None, vision=vision, offline=offline, critics=critics)
    return {k: v for k, v in res.items() if k in ("pass", "codes", "failed_pages", "report", "pages")}


def brand_lint(project_id: str) -> dict[str, Any]:
    from maison.critique.brand_lint import lint

    return lint([project_dir(project_id)])


def issue_images(issue: Any) -> list[str]:
    out: list[str] = []
    if isinstance(issue, dict):
        for v in issue.values():
            out += issue_images(v)
    elif isinstance(issue, list):
        for v in issue:
            out += issue_images(v)
    elif isinstance(issue, str):
        if issue.lower().endswith(IMG_EXT):
            out.append(issue)
        # freeform pages name their pictures inside HTML as {{img:path}}
        out += [m.strip() for m in re.findall(r"\{\{img:([^}]+)\}\}", issue) if m.strip().lower().endswith(IMG_EXT)]
    return list(dict.fromkeys(out))


def quality_gate(project_id: str, issue_json: Optional[str] = None, face_mode: str = "auto",
                 face_results: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Assemble the blocking quality_gate from the gates' own outputs and write qa/quality_gate.json."""
    from lib import provenance
    from schemas.artifacts import validate_artifact

    pd = project_dir(project_id)
    ij = Path(issue_json) if issue_json else _latest_issue(pd)
    issue = json.loads(ij.read_text(encoding="utf-8"))
    used = issue_images(issue)
    ai_f = pd / "qa" / "anti_ai_tells.json"
    if not ai_f.exists():
        raise StudioError("run qa_anti_ai_tells first")
    ai = json.loads(ai_f.read_text(encoding="utf-8"))
    fg = face_results or face_gate_project(project_id, used, face_mode)
    prov = provenance.check_complete(pd, [pd / u for u in used])
    bl = brand_lint(project_id)
    mc = pd / "qa" / "maison_critique.json"
    gate = {"version": "1.0", "pdf": str(ai.get("pdf") or _latest(pd, "*-screen.pdf") or ""),
            "anti_ai_tells": {"pass": bool(ai["pass"]), "report": str(pd / "qa" / "anti_ai_tells.md"),
                              "codes": sorted(ai.get("codes", [])), "failed_pages": ai.get("failed_pages", [])},
            "face_gate": {"pass": fg["pass"], "checked": fg["checked"], "people": fg["people"], "failed": fg["failed"]},
            "provenance": prov,
            "brand_lint": {"pass": bl["pass"], "notes": f"{len(bl['findings'])} block, {len(bl['review'])} review"},
            "pass": False}
    ok = ai["pass"] and fg["pass"] and prov["pass"] and bl["pass"]
    if _marker(project_id)["pipeline_type"].startswith("maison-"):
        gate["maison_critique_ref"] = str(mc)
        ok = ok and mc.exists() and json.loads(mc.read_text(encoding="utf-8"))["pass"]
    gate["pass"] = bool(ok)
    validate_artifact("quality_gate", gate)
    (pd / "qa").mkdir(exist_ok=True)
    (pd / "qa" / "quality_gate.json").write_text(json.dumps(gate, indent=2, ensure_ascii=False), encoding="utf-8")
    return gate


def _latest_issue(pd: Path) -> Path:
    c = sorted((pd / "layout").glob("*.issue.json"), key=lambda p: p.stat().st_mtime) if (pd / "layout").exists() else []
    if not c:
        raise StudioError("no issue JSON in layout/: run the layout stage first")
    return c[-1]


# ---------------------------------------------------------------- export
def export_pdf(project_id: str, issue: dict[str, Any] | str, name: str = "issue",
               outputs: Optional[list[str]] = None, proof_stock: Optional[str] = None) -> dict[str, Any]:
    from tools.graphics.editorial_layout import EditorialLayout

    pd = project_dir(project_id)
    if isinstance(issue, str):
        issue = json.loads(Path(issue).read_text(encoding="utf-8"))
    inp: dict[str, Any] = {"issue": issue, "project_dir": str(pd), "name": name,
                           "outputs": outputs or ["print_pdf", "screen_pdf", "pngs"]}
    if proof_stock:
        inp["proof_stock"] = proof_stock
    r = EditorialLayout().execute(inp)
    if not r.success:
        raise StudioError(r.error or "layout failed")
    return {"data": r.data, "artifacts": r.artifacts}


# ---------------------------------------------------------------- maison
def house_layout(project_id_or_house: str) -> dict[str, Any]:
    """The Maison grid preset for editorial_layout, read from a house file: tokens, masthead, trim, bleed."""
    snap = projects_dir() / project_id_or_house / "house.yaml"
    hp = snap if snap.exists() else _house_path(project_id_or_house)
    h = yaml.safe_load(hp.read_text(encoding="utf-8"))
    pal, typ, grid = h.get("palette", {}), h.get("type", {}), h.get("grid", {})
    m = grid.get("margins_mm", {})
    tokens = {"paper": pal.get("paper"), "ink": pal.get("ink"), "ink_soft": pal.get("ink_soft"), "accent": pal.get("accent"),
              "rule": pal.get("rule"), "font_display": typ.get("latin_display"), "font_text": typ.get("latin_text"),
              "baseline_pt": grid.get("baseline_pt", 13)}
    tokens.update({f"margin_{k}": v for k, v in m.items()})
    prod = h.get("production", {})
    return {"tokens": {k: v for k, v in tokens.items() if v is not None}, "masthead": h.get("masthead"),
            "trim": prod.get("trim", "a4"), "bleed_mm": prod.get("bleed_mm", 3), "house": h.get("name")}


def maison_list_houses() -> list[dict[str, Any]]:
    out = []
    for f in sorted(HOUSES.glob("*/house.yaml")):
        h = yaml.safe_load(f.read_text(encoding="utf-8"))
        out.append({"id": f.parent.name, "name": h.get("name"), "brand_owner": h.get("brand_owner"),
                    "languages": h.get("languages"), "path": str(f)})
    return out


def maison_new_house(house_id: str, name: str, *, brand_owner: str = "invented", languages: Optional[list[str]] = None,
                     based_on: str = "maison-example") -> dict[str, Any]:
    from maison.critique.brand_lint import lint

    if brand_owner not in ("self", "client", "invented"):
        raise StudioError("brand_owner must be self, client or invented")
    dst = HOUSES / house_id / "house.yaml"
    if dst.exists():
        raise StudioError(f"house {house_id!r} already exists at {dst}")
    h = yaml.safe_load((HOUSES / based_on / "house.yaml").read_text(encoding="utf-8"))
    h.update({"id": house_id, "name": name, "brand_owner": brand_owner})
    if languages:
        h["languages"] = languages
    dst.parent.mkdir(parents=True)
    dst.write_text(f"# House file, started from {based_on}; edit every field to the real house.\n"
                   + yaml.safe_dump(h, sort_keys=False, allow_unicode=True), encoding="utf-8")
    bl = lint([dst])
    return {"id": house_id, "path": str(dst), "brand_lint": {"pass": bl["pass"], "findings": bl["findings"]}}


def _house_path(house: str) -> Path:
    p = HOUSES / house / "house.yaml"
    if not p.exists():
        raise StudioError(f"no house {house!r}; known: {[h['id'] for h in maison_list_houses()]}")
    return p


def maison_new(kind: str, project_id: str, house: str, theme: str, title: Optional[str] = None,
               actor: str = "claude") -> dict[str, Any]:
    """kind: issue | series | campaign."""
    pipeline = {"issue": "maison-issue", "series": "maison-drawing-series", "campaign": "maison-campaign"}[kind]
    hp = _house_path(house)
    res = init_project(project_id, pipeline, title or f"{house}: {theme}", actor=actor,
                       extra={"house": house, "theme": theme})
    pd = Path(res["project_dir"])
    shutil.copy2(hp, pd / "house.yaml")  # the house as it was when this project started
    return {**res, "house": house, "theme": theme, "house_snapshot": str(pd / "house.yaml")}


def _require_maison(project_id: str) -> None:
    if not _marker(project_id)["pipeline_type"].startswith("maison-"):
        raise StudioError(f"{project_id!r} is not a Maison project")


def maison_run_stage(project_id: str, stage: str, **kw: Any) -> dict[str, Any]:
    _require_maison(project_id)
    return run_stage(project_id, stage, **kw)


def maison_critique(project_id: str, *, pdf: Optional[str] = None, claude_scores: Optional[dict[str, Any] | str] = None,
                    offline: bool = False, local: bool = True) -> dict[str, Any]:
    from maison.critique.critique import run_critique

    _require_maison(project_id)
    pd = project_dir(project_id)
    pdf_p = Path(pdf) if pdf else _latest(pd, "*-screen.pdf")
    if pdf_p is None:
        raise StudioError("no screen PDF yet: run the layout stage first")
    if isinstance(claude_scores, str):
        claude_scores = json.loads(Path(claude_scores).read_text(encoding="utf-8"))
    pngs = None
    pages = pdf_p.parent / (pdf_p.name.replace("-screen.pdf", "") + "-pages")
    if pages.exists():
        pngs = sorted(pages.glob("*.png"))
    res = run_critique(pd, pdf_p, pd / "house.yaml", claude_scores=claude_scores, offline=offline, local=local,
                       pngs=pngs)
    return res


def approve_critique(project_id: str, *, criterion: str, critic: str = "local", reason: str,
                     pdf: Optional[str] = None, actor: str = "human") -> dict[str, Any]:
    """Record the HUMAN's approval of a critic's low score on one criterion, for the PDF last
    critiqued (or ``pdf``). Only the score it saw is covered; a re-render needs a new approval.
    Re-run maison_critique and quality_gate afterwards."""
    import hashlib

    from lib import decision_log

    _require_maison(project_id)
    pd = project_dir(project_id)
    mc = pd / "qa" / "maison_critique.json"
    if not mc.exists():
        raise StudioError("run maison_critique first: there is no send-back to approve")
    res = json.loads(mc.read_text(encoding="utf-8"))
    pdf_p = Path(pdf) if pdf else Path(res["target"])
    if str(pdf_p.resolve()) != str(Path(res["target"]).resolve()):
        raise StudioError(f"the last critique was of {res['target']}, not {pdf_p}: critique it first")
    score = None
    for c in res["critics"]:
        if c["critic"] == critic:
            score = (c["scores"].get(criterion) or {}).get("score")
    if score is None or score >= 4:
        raise StudioError(f"{critic} has no score below 4 on {criterion!r} in the last critique: nothing to approve")
    sha = hashlib.sha256(pdf_p.read_bytes()).hexdigest()
    d = decision_log.record_critique_override(pd, criterion=criterion, critic=critic, score=int(score),
                                              pdf_sha256=sha, reason=reason, actor=actor)
    return {"decision_id": d["decision_id"], "criterion": criterion, "critic": critic, "score": score,
            "pdf": str(pdf_p), "pdf_sha256": sha}


def maison_export(project_id: str, issue: Optional[dict[str, Any] | str] = None, name: Optional[str] = None,
                  proof_stock: Optional[str] = None) -> dict[str, Any]:
    _require_maison(project_id)
    pd = project_dir(project_id)
    qg = pd / "qa" / "quality_gate.json"
    if not qg.exists() or not json.loads(qg.read_text(encoding="utf-8"))["pass"]:
        raise StudioError("export is blocked: qa/quality_gate.json is missing or failing (run the critique stage)")
    ij = Path(issue) if isinstance(issue, str) else None
    if issue is None:
        ij = _latest_issue(pd)
    nm = name or (ij.name.replace(".issue.json", "") if ij else "issue")
    # the export never overwrites the PDF that was reviewed and gated: its hash is what the verdicts certify
    if not nm.endswith("-final"):
        nm += "-final"
    house = yaml.safe_load((pd / "house.yaml").read_text(encoding="utf-8"))
    stock = proof_stock or (house.get("production") or {}).get("paper_stock", "uncoated_offwhite")
    return export_pdf(project_id, str(ij) if ij else issue, nm, ["print_pdf", "screen_pdf", "pngs", "proofs"], stock)


# ---------------------------------------------------------------- film company (campaign-film pipeline)
# Implemented in lib/film_company/api.py; exposed here so the CLI, the MCP server and the Studio share one door.
from lib.film_company.api import (  # noqa: E402  (kept at the end: lib.film_company.api imports this module lazily)
    film_animatic,
    film_company_roster,
    film_compile_shots,
    film_continuity_check,
    film_deliverables_plan,
    film_production_office,
    film_qc,
    film_quote_shot,
    film_resolve_shots,
    film_templates,
)

# ---------------------------------------------------------------- cartoon shows
from lib.cartoon.api import (  # noqa: E402
    cartoon_series_add_facts,
    cartoon_series_create,
    cartoon_series_episode_inputs,
    cartoon_series_facts,
    cartoon_series_library,
    cartoon_series_link_episode,
    cartoon_series_list,
    cartoon_series_make_canon,
    cartoon_series_save,
    cartoon_series_status,
    cartoon_style_gate,
    cartoon_style_import,
    cartoon_style_packs,
    cartoon_style_resolve,
)
