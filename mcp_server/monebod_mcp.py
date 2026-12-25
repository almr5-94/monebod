"""Monebod studio MCP server (official MCP Python SDK, stdio).

Every tool delegates to ``lib/studio_api.py`` (and its underlying studio modules) so Claude
Desktop, Claude Code, and the terminal produce identical files and decision-log entries.
Paid actions require an ``election_id`` from ``record_election``; AI images and video are
generated using BOTH Google Flow (Nano Banana 3 for images; Omni 1.2 Flash / Veo 3.1 Lite
for video; full Flow stack) AND the Runway MCP connector (``prepare_flow_call`` /
``prepare_runway_call`` / ``prepare_dual_generation_plan`` quote and lint).

Run:  python -m mcp_server.monebod_mcp      (stdio)
"""

from __future__ import annotations

import functools
import inspect
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Optional

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402

from lib import decision_log, election  # noqa: E402
from lib import studio_api as api  # noqa: E402

ACTOR = "claude"
RO = ToolAnnotations(readOnlyHint=True)

WORKBENCH_TOOLS: tuple[str, ...] = (
    "GoogleFlowImage",
    "GoogleFlowVideo",
    "GoogleFlowStudio",
    "SpriteHop",
    "LiveSurfaceText",
    "ImageTo2DRpg",
    "Parallax",
    "Relight",
    "Thumbgen",
    "BlenderFilm",
    "ThreeJS",
    "Babylon",
    "GlbOptimizer",
    "MotionCanvas",
    "FfmpegMastering",
    "DspSynth",
    "PodcastMaster",
    "BiomechanicsGrader",
    "H3StrategyMap",
    "WebScaffold",
    "MobileScaffold",
    "CarouselSlicer",
    "ExportBundle",
)

_WORKBENCH_ALIASES: dict[str, tuple[str, ...]] = {
    "GoogleFlowImage": ("google_flow_image", "flow_image"),
    "GoogleFlowVideo": ("google_flow_video", "flow_video"),
    "GoogleFlowStudio": ("google_flow_studio", "flow_studio"),
    "SpriteHop": ("sprite_hop",),
    "LiveSurfaceText": ("live_surface_text",),
    "ImageTo2DRpg": ("image_to_2d_rpg", "image_to_rpg"),
    "Parallax": ("parallax", "parallax_scrolly", "parallax_layers"),
    "Relight": ("relight", "deferred_relight", "pbr_relight"),
    "Thumbgen": ("thumbgen", "thumbnail_gen"),
    "BlenderFilm": ("blender_film", "blender_procedural_film", "blender_world", "blender_mcp_bridge"),
    "ThreeJS": ("threejs", "threejs_world", "threejs_asset_catalog"),
    "Babylon": ("babylon", "babylon_world"),
    "GlbOptimizer": ("glb_optimizer",),
    "MotionCanvas": ("motion_canvas",),
    "FfmpegMastering": ("ffmpeg_mastering",),
    "DspSynth": ("dsp_synth",),
    "PodcastMaster": ("podcast_master",),
    "BiomechanicsGrader": ("biomechanics_grader",),
    "H3StrategyMap": ("h3_strategy_map",),
    "WebScaffold": ("web_scaffold",),
    "MobileScaffold": ("mobile_scaffold",),
    "CarouselSlicer": ("carousel_slicer",),
    "ExportBundle": ("export_bundle",),
}

mcp = MCPServer(
    name="monebod",
    instructions=(
        "Monebod omnimedia, 3D, website & mobile studio: video pipelines, editorial magazines, "
        "Maison issues, drawing series, NanoBanana labs, 3D relighting, and app scaffolds. "
        "Read AGENT_GUIDE.md first. Free sources first; AI images and video MUST use BOTH "
        "Google Flow (image model pinned strictly to Nano Banana 3 `nano3` / `BELUGA_THINKING_MED`; "
        "video via Omni 1.2 Flash / Veo 3.1 Lite; full Flow layers/SVG/characters/instructions/scenes) "
        "AND the Runway MCP connector after human election (prepare_flow_call / prepare_runway_call / "
        "prepare_dual_generation_plan -> ask -> record_election). Local video diffusion remains blocked. "
        "Blocking gates: qa_anti_ai_tells, run_face_gate, maison_critique, brand_lint."
    ),
)


# The SDK hides the text of any exception that is not its own ToolError, so an agent saw only "Error executing tool
# approve_stage" when Monebod had a plain reason ("no checkpoint for stage 'compose'", "this needs an election").
# The studio's deliberate refusals are passed on with their reason; a real crash stays hidden as before.
_REFUSALS = (ValueError, PermissionError, FileNotFoundError)
_register_tool = mcp.tool


def _tool_with_reasons(*args: Any, **kwargs: Any):
    register = _register_tool(*args, **kwargs)

    def wrap(fn):
        @functools.wraps(fn)
        def with_reason(*a: Any, **kw: Any):
            try:
                return fn(*a, **kw)
            except _REFUSALS as exc:
                raise ToolError(f"{type(exc).__name__}: {exc}") from exc
        return register(with_reason)
    return wrap


mcp.tool = _tool_with_reasons  # type: ignore[method-assign]


def _call_api_if_present(fn_name: str, **kwargs: Any) -> tuple[bool, Any]:
    """Delegate to ``lib.studio_api.<fn_name>`` when available, filtering accepted kwargs."""
    fn = getattr(api, fn_name, None)
    if not callable(fn):
        return False, None
    sig = inspect.signature(fn)
    accepts_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
    filtered = kwargs if accepts_varkw else {k: v for k, v in kwargs.items() if k in sig.parameters}
    return True, fn(**filtered)


def _to_snake(name: str) -> str:
    s1 = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def _resolve_workbench_tool(tool_name: str):
    from tools.tool_registry import registry

    registry.ensure_discovered()
    direct = registry.get(tool_name)
    if direct is not None:
        return direct

    candidates = list(_WORKBENCH_ALIASES.get(tool_name, ()))
    snake = _to_snake(tool_name)
    if snake not in candidates:
        candidates.append(snake)
    for cand in candidates:
        found = registry.get(cand)
        if found is not None:
            return found

    target_lower = tool_name.lower()
    for tool in registry._tools.values():
        if tool.__class__.__name__.lower() == target_lower:
            return tool
    return None


@mcp.tool(annotations=RO)
def list_capabilities(families_only: bool = False) -> dict[str, Any]:
    """Tool families with status, and every pipeline (read-only)."""
    return api.list_capabilities(families_only)


@mcp.tool(annotations=RO)
def doctor_report(include_unavailable: bool = True) -> dict[str, Any]:
    """Runtime, binary, provider, and workbench tool readiness report (read-only)."""
    handled, res = _call_api_if_present("doctor_report", include_unavailable=include_unavailable)
    if handled:
        return res

    from lib.pipeline_loader import list_pipelines as _list_pipelines
    from tools.tool_registry import registry

    discovery_error: Optional[str] = None
    try:
        registry.ensure_discovered()
        tier_summary = registry.tier_summary()
        tool_count = len(registry.list_all())
    except Exception as exc:
        discovery_error = f"{type(exc).__name__}: {exc}"
        tier_summary = {}
        tool_count = len(registry.list_all())

    binaries = {
        name: shutil.which(name) is not None
        for name in (
            "ffmpeg",
            "ffprobe",
            "blender",
            "node",
            "npm",
            "npx",
            "weasyprint",
            "playwright",
            "gs",
            "pdftoppm",
            "ollama",
        )
    }
    workbench_status: dict[str, Any] = {}
    for wb_name in WORKBENCH_TOOLS:
        tool = None
        if discovery_error is None:
            tool = _resolve_workbench_tool(wb_name)
        else:
            candidates = list(_WORKBENCH_ALIASES.get(wb_name, ()))
            snake = _to_snake(wb_name)
            if snake not in candidates:
                candidates.append(snake)
            for cand in [wb_name, *candidates]:
                tool = registry.get(cand)
                if tool is not None:
                    break
        if tool is None:
            if include_unavailable:
                workbench_status[wb_name] = {"registered": False, "status": "unavailable"}
            continue
        st = tool.get_status().value
        if include_unavailable or st == "available":
            workbench_status[wb_name] = {
                "registered": True,
                "registry_name": tool.name,
                "status": st,
                "provider": tool.provider,
            }

    report: dict[str, Any] = {
        "studio": "monebod",
        "python": sys.version.split()[0],
        "repo_root": str(REPO),
        "pipelines_count": len(_list_pipelines()),
        "tool_count": tool_count,
        "tier_summary": tier_summary,
        "binaries": binaries,
        "workbench_tools": workbench_status,
        "env_configured": {
            key: bool(os.environ.get(key))
            for key in ("PEXELS_API_KEY", "PIXABAY_API_KEY", "GEMINI_API_KEY")
        },
        "video_generation_policy": "Runway MCP connector only, after human election",
    }
    if discovery_error is not None:
        report["discovery_error"] = discovery_error
    return report


@mcp.tool(annotations=RO)
def list_pipelines() -> dict[str, Any]:
    """List every available Monebod production pipeline and its ordered stages (read-only)."""
    handled, res = _call_api_if_present("list_pipelines")
    if handled:   # the studio answers with a plain list; this tool promises a dict
        return {"count": len(res), "pipelines": res} if isinstance(res, list) else res

    from lib.pipeline_loader import list_pipelines as _list_pipelines
    from lib.pipeline_loader import load_pipeline_readonly

    items: list[dict[str, Any]] = []
    for name in _list_pipelines():
        try:
            manifest = load_pipeline_readonly(name)
            items.append({
                "name": name,
                "description": manifest.get("description", ""),
                "stages": [s["name"] for s in manifest.get("stages", []) if isinstance(s, dict) and "name" in s],
            })
        except Exception as exc:
            items.append({"name": name, "error": str(exc), "stages": []})
    return {"count": len(items), "pipelines": items}


@mcp.tool()
def init_project(project_id: str, pipeline: str, title: str) -> dict[str, Any]:
    """Create projects/<project_id> for a pipeline and log the pipeline choice."""
    return api.init_project(project_id, pipeline, title, actor=ACTOR)


@mcp.tool()
def run_stage(
    project_id: str,
    stage: str,
    tool: Optional[str] = None,
    inputs: Optional[dict[str, Any]] = None,
    artifacts: Optional[dict[str, Any]] = None,
    status: str = "completed",
    reason: str = "",
    election_id: Optional[str] = None,
    human_approved: bool = False,
) -> dict[str, Any]:
    """Run one stage step: execute one of the stage's tools and/or write its checkpoint artifacts.
    A tool with a cost needs election_id."""
    return api.run_stage(
        project_id,
        stage,
        tool=tool,
        inputs=inputs,
        artifacts=artifacts,
        status=status,
        reason=reason,
        actor=ACTOR,
        election_id=election_id,
        human_approved=human_approved,
    )


@mcp.tool()
def approve_stage(project_id: str, stage: str, reason: str = "") -> dict[str, Any]:
    """Record the HUMAN's approval for a stage checkpoint and mark it completed."""
    handled, res = _call_api_if_present("approve_stage", project_id=project_id, stage=stage, reason=reason, actor="human")
    if handled:
        return res

    from lib.checkpoint import read_checkpoint, write_checkpoint

    pd = api.project_dir(project_id)
    marker = json.loads((pd / "project.json").read_text(encoding="utf-8"))
    pipeline = marker["pipeline_type"]
    cp = read_checkpoint(api.projects_dir(), project_id, stage)
    if cp is None:
        raise api.StudioError(f"no checkpoint for project {project_id!r} stage {stage!r}; run the stage first")

    approval_reason = reason.strip() or f"human approved stage {stage}"
    review = dict(cp.get("review") or {})
    review.update({"status": "approved", "reason": approval_reason})
    path = write_checkpoint(
        api.projects_dir(),
        project_id,
        stage,
        "completed",
        cp.get("artifacts", {}),
        pipeline_type=pipeline,
        style_playbook=cp.get("style_playbook"),
        checkpoint_policy=cp.get("checkpoint_policy", "guided"),
        human_approval_required=True,
        human_approved=True,
        review=review,
        cost_snapshot=cp.get("cost_snapshot"),
        metadata=cp.get("metadata"),
    )
    entry = decision_log.record(
        pd,
        stage=stage,
        category="stage_run",
        subject=f"approve {stage}",
        options=[{"option_id": "approve", "label": "approve stage", "score": 1, "reason": approval_reason}],
        selected="approve",
        reason=approval_reason,
        actor="human",
        user_approved=True,
    )
    return {
        "project_id": project_id,
        "stage": stage,
        "status": "completed",
        "human_approved": True,
        "checkpoint": str(path),
        "decision": entry,
    }


@mcp.tool()
def request_stage_revision(project_id: str, stage: str, feedback: str) -> dict[str, Any]:
    """Send a stage back for revision with human feedback, marking its checkpoint in_progress."""
    handled, res = _call_api_if_present(
        "request_stage_revision", project_id=project_id, stage=stage, feedback=feedback, actor="human"
    )
    if handled:
        return res

    from lib.checkpoint import read_checkpoint, write_checkpoint

    note = feedback.strip()
    if not note:
        raise api.StudioError("feedback must be non-empty when requesting a stage revision")
    pd = api.project_dir(project_id)
    marker = json.loads((pd / "project.json").read_text(encoding="utf-8"))
    pipeline = marker["pipeline_type"]
    cp = read_checkpoint(api.projects_dir(), project_id, stage)
    path = write_checkpoint(
        api.projects_dir(),
        project_id,
        stage,
        "in_progress",
        cp.get("artifacts", {}) if cp else {},
        pipeline_type=pipeline,
        style_playbook=cp.get("style_playbook") if cp else None,
        checkpoint_policy=cp.get("checkpoint_policy", "guided") if cp else "guided",
        human_approval_required=bool(cp.get("human_approval_required")) if cp else False,
        human_approved=False,
        review={"status": "revision_requested", "feedback": note},
        cost_snapshot=cp.get("cost_snapshot") if cp else None,
        metadata=cp.get("metadata") if cp else None,
    )
    entry = decision_log.record(
        pd,
        stage=stage,
        category="stage_run",
        subject=f"revision {stage}",
        options=[{"option_id": "revise", "label": "request stage revision", "score": 1, "reason": note}],
        selected="revise",
        reason=note,
        actor="human",
        user_approved=False,
    )
    return {
        "project_id": project_id,
        "stage": stage,
        "status": "in_progress",
        "human_approved": False,
        "feedback": note,
        "checkpoint": str(path),
        "decision": entry,
    }


@mcp.tool(annotations=RO)
def get_project_status(project_id: str) -> dict[str, Any]:
    """Stages done, next stage, gate results (read-only)."""
    return api.get_project_status(project_id)


@mcp.tool(annotations=RO)
def list_assets(project_id: str) -> dict[str, Any]:
    """Every image in the project with its provenance (read-only)."""
    return api.list_assets(project_id)


@mcp.tool(annotations=RO)
def get_decision_log(project_id: str) -> dict[str, Any]:
    """The project's decision log (read-only)."""
    return api.get_decision_log(project_id)


@mcp.tool()
def prepare_runway_call(
    project_id: str,
    stage: str,
    prompt: str,
    model: str = "gen4_image",
    count: int = 1,
    ratio: str = "1080:1350",
    resolution: str = "1080p",
) -> dict[str, Any]:
    """Quote a Runway generation (credits and dollars) and lint the prompt. Spends nothing.
    Show `ask_human` to the human; only after a yes call record_election, then the Runway MCP."""
    return api.prepare_runway_call(
        project_id,
        stage=stage,
        prompt=prompt,
        model=model,
        count=count,
        ratio=ratio,
        resolution=resolution,
    )


@mcp.tool()
def prepare_flow_call(
    project_id: str,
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
    """Quote a Google Flow generation (Nano Banana 3 enforced for images) and lint the prompt. Spends nothing.
    Show `ask_human` to the human; only after a yes call record_election, then google-flow MCP / google_flow_*."""
    return api.prepare_flow_call(
        project_id,
        stage=stage,
        prompt=prompt,
        operation=operation,
        model=model,
        count=count,
        aspect=aspect,
        duration=duration,
        resolution=resolution,
        reference_images=reference_images,
        character_ids=character_ids,
        flow_project=flow_project,
        thinking_level=thinking_level,
    )


@mcp.tool()
def prepare_dual_generation_plan(
    project_id: str,
    stage: str,
    assets: list[dict[str, Any]],
) -> dict[str, Any]:
    """Quote a dual-provider plan across BOTH Google Flow (Nano Banana 3 / Omni 1.2 Flash / Veo Lite) AND Runway MCP."""
    return api.prepare_dual_generation_plan(project_id, stage=stage, assets=assets)


@mcp.tool(annotations=RO)
def check_dual_provider_coverage(project_id: str) -> dict[str, Any]:
    """Check whether a project's paid elections cover BOTH Google Flow and Runway MCP (read-only)."""
    return api.check_dual_provider_coverage(project_id)


@mcp.tool()
def record_election(
    project_id: str,
    stage: str,
    subject: str,
    reason: str,
    model: str = "gen4_image",
    count: int = 1,
    resolution: str = "1080p",
    quote_id: Optional[str] = None,
    provider: Optional[str] = None,
    operation: str = "t2i",
) -> dict[str, Any]:
    """Record the HUMAN's explicit yes to a paid call; returns the election_id. Never call it on your own."""
    return api.record_election(
        project_id,
        stage=stage,
        subject=subject,
        model=model,
        count=count,
        resolution=resolution,
        reason=reason,
        actor="human",
        quote_id=quote_id,
        provider=provider,
        operation=operation,
    )


@mcp.tool()
def search_free_images(project_id: str, query: str, source: str = "pexels", count: int = 5) -> dict[str, Any]:
    """Search and download from Pexels or Pixabay (free)."""
    return api.search_free_images(project_id, query, source, count)


@mcp.tool()
def run_face_gate(image: str, mode: str = "auto", face_profile: Optional[str] = None,
                  reference_image: Optional[str] = None, expected_eyes: Optional[int] = None,
                  characters: int = 1) -> dict[str, Any]:
    """Check one image that may show a person (mode: auto, photo, cartoon). Local vision model.

    For a drawn cast pass face_profile (two_eyes, dot_eyes, one_eye, many_eyes, faceless, masked), and when you have
    them the model sheet as reference_image and expected_eyes (the total the frame should show)."""
    return api.run_face_gate(image, mode, face_profile, reference_image, expected_eyes, characters)


@mcp.tool()
def face_gate_project(project_id: str, images: Optional[list[str]] = None, mode: str = "auto",
                      face_profile: Optional[str] = None, reference_image: Optional[str] = None,
                      expected_eyes: Optional[int] = None, characters: int = 1) -> dict[str, Any]:
    """Run the face gate across all project images (or a specified list). Drawn casts: see run_face_gate."""
    return api.face_gate_project(project_id, images=images, mode=mode, face_profile=face_profile,
                                 reference_image=reference_image, expected_eyes=expected_eyes, characters=characters)


@mcp.tool()
def export_pdf(
    project_id: str,
    issue: dict[str, Any],
    name: str = "issue",
    outputs: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Lay out and render an issue JSON: print PDF (bleed, crop marks), screen PDF, page PNGs, proofs."""
    return api.export_pdf(project_id, issue, name, outputs)


@mcp.tool()
def qa_anti_ai_tells(
    project_id: str,
    pdf: Optional[str] = None,
    offline: bool = False,
    vision: bool = True,
) -> dict[str, Any]:
    """The anti-AI-tells gate (AP-1..AP-7) on the latest screen PDF; writes qa/anti_ai_tells.md."""
    return api.qa_anti_ai_tells(project_id, pdf, vision=vision, offline=offline)


@mcp.tool(annotations=RO)
def brand_lint(project_id: str) -> dict[str, Any]:
    """Run brand_lint across the project directory to catch protected names and marks (read-only)."""
    return api.brand_lint(project_id)


@mcp.tool(annotations=RO)
def house_layout(project_id_or_house: str) -> dict[str, Any]:
    """Read the Maison editorial grid preset (tokens, masthead, trim, bleed) for a house or project (read-only)."""
    return api.house_layout(project_id_or_house)


@mcp.tool(annotations=RO)
def maison_list_houses() -> list[dict[str, Any]]:
    """Every house file in maison/houses (read-only)."""
    return api.maison_list_houses()


@mcp.tool()
def maison_new_house(
    house_id: str,
    name: str,
    brand_owner: str = "invented",
    languages: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Start a house file (brand_owner: self, client or invented) and brand_lint it."""
    return api.maison_new_house(house_id, name, brand_owner=brand_owner, languages=languages)


@mcp.tool()
def maison_new_issue(project_id: str, house: str, theme: str, title: Optional[str] = None) -> dict[str, Any]:
    """Start a maison-issue project."""
    return api.maison_new("issue", project_id, house, theme, title, actor=ACTOR)


@mcp.tool()
def maison_new_series(project_id: str, house: str, theme: str, title: Optional[str] = None) -> dict[str, Any]:
    """Start a maison-drawing-series project."""
    return api.maison_new("series", project_id, house, theme, title, actor=ACTOR)


@mcp.tool()
def maison_new_campaign(project_id: str, house: str, theme: str, title: Optional[str] = None) -> dict[str, Any]:
    """Start a maison-campaign project."""
    return api.maison_new("campaign", project_id, house, theme, title, actor=ACTOR)


@mcp.tool()
def maison_run_stage(
    project_id: str,
    stage: str,
    tool: Optional[str] = None,
    inputs: Optional[dict[str, Any]] = None,
    artifacts: Optional[dict[str, Any]] = None,
    status: str = "completed",
    reason: str = "",
    election_id: Optional[str] = None,
    human_approved: bool = False,
) -> dict[str, Any]:
    """run_stage for a Maison project."""
    return api.maison_run_stage(
        project_id,
        stage,
        tool=tool,
        inputs=inputs,
        artifacts=artifacts,
        status=status,
        reason=reason,
        actor=ACTOR,
        election_id=election_id,
        human_approved=human_approved,
    )


@mcp.tool()
def maison_critique(
    project_id: str,
    claude_scores: Optional[dict[str, Any]] = None,
    offline: bool = False,
) -> dict[str, Any]:
    """The Maison critique gate: your rubric scores plus the local models'; lower wins; <4 is sent back."""
    return api.maison_critique(project_id, claude_scores=claude_scores, offline=offline)


@mcp.tool()
def approve_critique(
    project_id: str,
    criterion: str,
    reason: str,
    critic: str = "local",
    pdf: Optional[str] = None,
) -> dict[str, Any]:
    """Record the HUMAN's approval over one critic's low score, for the exact PDF last critiqued.
    Never call it on your own: pass the human's own words as reason. Then re-run maison_critique."""
    return api.approve_critique(
        project_id,
        criterion=criterion,
        critic=critic,
        reason=reason,
        pdf=pdf,
        actor="human",
    )


@mcp.tool()
def maison_quality_gate(project_id: str) -> dict[str, Any]:
    """Assemble qa/quality_gate.json from anti-AI-tells, face gate, provenance, brand_lint and the critique."""
    return api.quality_gate(project_id)


@mcp.tool()
def maison_export(project_id: str) -> dict[str, Any]:
    """Final print + screen PDFs, PNGs and paper proof; refuses unless quality_gate passes."""
    return api.maison_export(project_id)


@mcp.tool()
def run_workbench_tool(
    tool_name: str,
    inputs: Optional[dict[str, Any]] = None,
    project_id: Optional[str] = None,
    election_id: Optional[str] = None,
) -> dict[str, Any]:
    """Execute a Monebod studio workbench tool: SpriteHop, LiveSurfaceText, ImageTo2DRpg, Parallax,
    Relight, Thumbgen, BlenderFilm, ThreeJS, Babylon, GlbOptimizer, MotionCanvas, FfmpegMastering,
    DspSynth, PodcastMaster, BiomechanicsGrader, H3StrategyMap, WebScaffold, MobileScaffold,
    CarouselSlicer, or ExportBundle (also accepts snake_case registry names)."""
    handled, res = _call_api_if_present(
        "run_workbench_tool",
        tool_name=tool_name,
        inputs=inputs,
        project_id=project_id,
        election_id=election_id,
        actor=ACTOR,
    )
    if handled:
        return res

    tool = _resolve_workbench_tool(tool_name)
    if tool is None:
        from tools.tool_registry import registry

        raise api.StudioError(
            f"workbench tool {tool_name!r} is not registered; "
            f"supported workbench names: {list(WORKBENCH_TOOLS)}; "
            f"registered tools: {sorted(registry.list_all())}"
        )

    payload = dict(inputs or {})
    pd: Optional[Path] = None
    if project_id:
        pd = api.project_dir(project_id)
        props = (tool.input_schema or {}).get("properties") or {}
        if "project_dir" in props and "project_dir" not in payload:
            payload["project_dir"] = str(pd)

    cost = float(tool.estimate_cost(payload) or 0.0)
    if cost > 0:
        if pd is None:
            raise api.StudioError(f"paid workbench tool {tool.name!r} requires project_id and election_id")
        election.require(pd, election_id)

    result = tool.execute(payload)
    if pd is not None:
        decision_log.record(
            pd,
            stage="workbench",
            category="stage_run",
            subject=f"workbench: {tool.name}",
            options=[{
                "option_id": tool.name,
                "label": tool.name,
                "score": 1,
                "reason": f"estimated cost {cost:.2f} USD",
            }],
            selected=tool.name,
            reason=f"run workbench tool {tool_name}",
            actor=ACTOR,
            election_id=election_id,
        )

    return {
        "tool": tool.name,
        "requested": tool_name,
        "success": result.success,
        "data": result.data,
        "artifacts": result.artifacts,
        "error": result.error,
        "cost_usd": result.cost_usd,
    }


# ---------------------------------------------------------------- film company (campaign-film pipeline)
@mcp.tool(annotations=RO)
def film_company_roster(stage: Optional[str] = None, department: Optional[str] = None,
                        include_card: bool = False) -> dict[str, Any]:
    """The film company's divisions and departments; with department=<id> and include_card=true, that
    department's full role card (the instructions to work as it). stage filters to who acts in that stage."""
    return api.film_company_roster(stage=stage, department=department, include_card=include_card)


@mcp.tool(annotations=RO)
def film_templates() -> dict[str, Any]:
    """A worked production_bible and atomic shot_specs to copy and fill (read-only)."""
    return api.film_templates()


@mcp.tool(annotations=RO)
def film_resolve_shots(project_id: str) -> dict[str, Any]:
    """Every shot with every atomic field filled (shot > scene > location > bible > studio default), with
    provenance, the fields the studio defaulted, and the atomic gaps still open. Read-only."""
    return api.film_resolve_shots(project_id)


@mcp.tool()
def film_compile_shots(project_id: str, shot_ids: Optional[list[str]] = None,
                       aspect: Optional[str] = None) -> dict[str, Any]:
    """Compile the shot sheet into word-for-word Google Flow and Runway requests (keyframe, video, alternates,
    warnings). Spends nothing; saves artifacts/compiled_shots.json. Quote a shot with film_quote_shot."""
    return api.film_compile_shots(project_id, shot_ids=shot_ids, aspect=aspect)


@mcp.tool()
def film_quote_shot(project_id: str, shot_id: str, use_alternates: bool = False) -> dict[str, Any]:
    """Quote every paid request one shot needs. Spends nothing. Show ask_human; only after a yes call
    record_election, then the google-flow MCP / Runway MCP with the connector_call it returns."""
    return api.film_quote_shot(project_id, shot_id, use_alternates=use_alternates)


@mcp.tool()
def film_continuity_check(project_id: str) -> dict[str, Any]:
    """The script supervisor: 180-degree line, screen direction, wardrobe, light direction and colour,
    jump cuts, unknown cast/props/locations and reference limits. Saves continuity_report."""
    return api.film_continuity_check(project_id)


@mcp.tool()
def film_production_office(project_id: str, include_alternates: bool = False) -> dict[str, Any]:
    """Budget in Flow and Runway credits, shoot days, call sheets and the elections still owed.
    Spends nothing. Saves production_office."""
    return api.film_production_office(project_id, include_alternates=include_alternates)


@mcp.tool()
def film_deliverables_plan(project_id: str, render: bool = False,
                           master_path: Optional[str] = None) -> dict[str, Any]:
    """Masters, 6/15/30/60 s cutdowns and platform versions with shots, trims, reframes, safe areas,
    captions and ffmpeg lines; render=true cuts them from master_path. Saves deliverables_plan."""
    return api.film_deliverables_plan(project_id, render=render, master_path=master_path)


@mcp.tool()
def film_qc(file: str, project_id: Optional[str] = None,
            spec: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Broadcast-style technical QC of a render: spec, loudness, true peak, black, freeze, silence and
    photosensitive flashes. Saves qc_report when project_id is given."""
    return api.film_qc(file, project_id=project_id, spec=spec)


@mcp.tool()
def film_animatic(project_id: str, audio_path: Optional[str] = None, aspect: Optional[str] = None,
                  plan_only: bool = False) -> dict[str, Any]:
    """The storyboard played back at the cut's real timing (free, FFmpeg). Each shot holds for its own
    duration, its frame from assets/storyboard/ moved the way the camera moves, or a slate card if not drawn
    yet; a band names shot, size, lens, move, running time and the next cut. Writes renders/animatic.mp4
    (an earlier one moves to components/). audio_path lays a scratch read or temp track under it."""
    return api.film_animatic(project_id, audio_path=audio_path, aspect=aspect, plan_only=plan_only)


# ---------------------------------------------------------------- cartoon shows
@mcp.tool(annotations=RO)
def cartoon_style_packs() -> dict[str, Any]:
    """Every cartoon style pack: title, lane, face profile, and the settings no tool reads yet."""
    return api.cartoon_style_packs()


@mcp.tool()
def cartoon_style_resolve(pack: str, overrides: Optional[list[dict[str, Any]]] = None,
                          project_id: Optional[str] = None) -> dict[str, Any]:
    """The style a show works from: the pack with the show's overrides, a version and a sha256. Each override is
    {key (dotted), value, who, at, why} and may change a pack value, never add one. project_id saves it as style_pack."""
    return api.cartoon_style_resolve(pack, overrides=overrides, project_id=project_id)


@mcp.tool()
def cartoon_style_import(note: str, decisions: Optional[str] = None, output_path: Optional[str] = None) -> dict[str, Any]:
    """Turn a short-form style note (YAML path) into a strict pack. decisions: YAML path of {key: {value, why}} for what
    the note leaves open. Lists every value it interpreted; refuses with the open questions when any remain."""
    return api.cartoon_style_import(note, decisions=decisions, output_path=output_path)


@mcp.tool()
def cartoon_style_gate(images: list[str], pack: str, model_sheet: Optional[list[str]] = None,
                       measured_only: bool = False, output_path: Optional[str] = None) -> dict[str, Any]:
    """Do these frames belong to the show? Measures size, palette, colours, line and gradient, then asks the local vision
    model about line, shapes and the cast's model sheets (give only the characters in the shot). Free. Each failure names the rule, the number and the limit."""
    return api.cartoon_style_gate(images, pack, model_sheet=model_sheet, measured_only=measured_only,
                                  output_path=output_path)


@mcp.tool(annotations=RO)
def cartoon_series_list() -> dict[str, Any]:
    """Every cartoon show on this machine."""
    return api.cartoon_series_list()


@mcp.tool(annotations=RO)
def cartoon_series_status(series_id: str) -> dict[str, Any]:
    """Start here in a new session: who is in the show, what happened last, which rigs, plates, props, sounds and music
    exist, the season, the pinned style and the next stage. Read from disk."""
    return api.cartoon_series_status(series_id)


@mcp.tool()
def cartoon_series_create(series_id: str, title: str) -> dict[str, Any]:
    """Create a show: a cartoon-series project in projects/<series_id>/ with an empty library and ledger."""
    return api.cartoon_series_create(series_id, title)


@mcp.tool()
def cartoon_series_save(series_id: str, name: str, data: dict[str, Any]) -> dict[str, Any]:
    """Save the show's series_bible, voice_cast or season_plan. Refuses one that names a character, place, asset, fact,
    pack version or voice sample the show does not have. A season_plan also returns the planned reuse per episode."""
    return api.cartoon_series_save(series_id, name, data)


@mcp.tool()
def cartoon_series_library(series_id: str, operation: str, item: Optional[dict[str, Any]] = None,
                           query: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """The show's reusable parts. operation: add (item: id, kind rig|plate|prop|sound|music, source, licence, states,
    head_angles), find (query: id, kind, state, head_angle, episode, text, retired), get (item: id, episode to record
    the use), retire (item: id, why), stats, verify. The same file added twice is one item; nothing is removed."""
    return api.cartoon_series_library(series_id, operation, item=item, query=query)


@mcp.tool()
def cartoon_series_add_facts(series_id: str, facts: list[dict[str, Any]]) -> dict[str, Any]:
    """Append what happened to the show's ledger. Each fact: {episode, kind, subject, fact, scene, evidence, supersedes}.
    Correct a fact with a new one that supersedes it. Facts stay proposed until the episode's compose is approved."""
    return api.cartoon_series_add_facts(series_id, facts)


@mcp.tool(annotations=RO)
def cartoon_series_facts(series_id: str, before: Optional[str] = None) -> dict[str, Any]:
    """The whole ledger; or, with before (s01e03), only the canon facts that hold when that episode opens."""
    return api.cartoon_series_facts(series_id, before=before)


@mcp.tool()
def cartoon_series_make_canon(series_id: str, episode: str) -> dict[str, Any]:
    """Make an approved episode's proposed facts canon (approve_stage already does this on compose). s00e00 is the state
    before the show starts and needs the show's season_plan stage approved. Refuses when that approval is missing."""
    return api.cartoon_series_make_canon(series_id, episode)


@mcp.tool()
def cartoon_series_link_episode(series_id: str, project_id: str, episode: str,
                                move_reason: Optional[str] = None) -> dict[str, Any]:
    """Tie a project to a show as one episode and pin the pack, bible and voice cast it starts with. A linked episode
    keeps its versions; move_reason (the owner's reason) moves it to the show's current ones."""
    return api.cartoon_series_link_episode(series_id, project_id, episode, move_reason=move_reason)


@mcp.tool(annotations=RO)
def cartoon_series_episode_inputs(project_id: str) -> dict[str, Any]:
    """What an episode works from: its pinned pack, bible and voice cast, the canon facts before it, and which of the
    three the show has changed since."""
    return api.cartoon_series_episode_inputs(project_id)


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
