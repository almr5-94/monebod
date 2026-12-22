"""Co-Studio HTTP API routes mounted onto the Backlot FastAPI app.

Every stateful production operation delegates to ``lib/studio_api.py``,
``lib/election.py``, ``lib/decision_log.py``, and ``tools/tool_registry.py`` so
HTTP, ``om`` CLI, and MCP server calls share one source of truth and produce
schema-valid ``decision_log.json`` entries.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal, Optional
from urllib.parse import quote, unquote

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from backlot.state import ARTIFACT_FILES, load_board_state
from lib import decision_log, election, events as events_lib, local_models, studio_api as api
from lib.pipeline_loader import get_stage_review_focus, list_pipelines, load_pipeline_readonly

ActorType = Literal["claude", "human", "local_model"]

_DOCTOR_LOCK = threading.Lock()
_DOCTOR_CACHE: Optional[dict[str, Any]] = None
_QUOTES_LOCK = threading.Lock()


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------


class CreateProjectRequest(BaseModel):
    project_id: str
    pipeline: Optional[str] = None
    pipeline_type: Optional[str] = None
    title: Optional[str] = None
    actor: ActorType = "human"
    house: Optional[str] = None
    theme: Optional[str] = None
    kind: Optional[Literal["issue", "series", "campaign"]] = None
    style_playbook: Optional[str] = None
    extra: Optional[dict[str, Any]] = None


class RunStageRequest(BaseModel):
    stage: str
    tool: Optional[str] = None
    inputs: Optional[dict[str, Any]] = None
    artifacts: Optional[dict[str, Any]] = None
    status: Literal["completed", "failed", "awaiting_human", "in_progress"] = "completed"
    reason: str = ""
    actor: ActorType = "human"
    election_id: Optional[str] = None
    human_approved: bool = False
    async_mode: bool = Field(default=False, alias="async")

    model_config = {"populate_by_name": True}


class ApproveRequest(BaseModel):
    stage: Optional[str] = None
    reason: str = ""
    actor: ActorType = "human"
    artifacts: Optional[dict[str, Any]] = None
    election_id: Optional[str] = None
    criterion: Optional[str] = None
    critic: Literal["claude", "local"] = "local"
    pdf: Optional[str] = None


class ReviseRequest(BaseModel):
    stage: Optional[str] = None
    reason: str = ""
    feedback: Optional[str] = None
    notes: Optional[str] = None
    status: Literal["in_progress", "awaiting_human"] = "in_progress"
    actor: ActorType = "human"
    artifacts: Optional[dict[str, Any]] = None


class RunwayQuoteRequest(BaseModel):
    stage: str = "assets"
    prompt: str
    model: str = "gen4_image"
    count: int = Field(default=1, ge=1)
    ratio: str = "1080:1350"
    resolution: str = "1080p"
    seconds: Optional[float] = None
    reference_images: Optional[list[str]] = None
    subject: Optional[str] = None


class RunwayElectRequest(BaseModel):
    quote_id: Optional[str] = None
    reason: Optional[str] = None
    actor: ActorType = "human"
    subject: Optional[str] = None


class FlowQuoteRequest(BaseModel):
    stage: str = "assets"
    prompt: str
    operation: str = "t2i"
    model: str = "nano3"
    count: int = Field(default=1, ge=1)
    aspect: str = "16:9"
    duration: int = 0
    resolution: str = "720p"
    reference_images: Optional[list[str]] = None
    character_ids: Optional[list[str]] = None
    flow_project: Optional[str] = None
    thinking_level: Optional[str] = None
    subject: Optional[str] = None


class CopilotRequest(BaseModel):
    message: Optional[str] = None
    prompt: Optional[str] = None
    stage: Optional[str] = None
    mode: Literal["auto", "claude", "local", "deterministic"] = "auto"


class FilmQuoteRequest(BaseModel):
    use_alternates: bool = False


class FilmQcRequest(BaseModel):
    file: str
    spec: Optional[dict[str, Any]] = None


class FilmAnimaticRequest(BaseModel):
    audio_path: Optional[str] = None
    aspect: Optional[str] = None
    plan_only: bool = False


# ---------------------------------------------------------------------------
# In-process Job Manager + SSE event fan-out
# ---------------------------------------------------------------------------


class JobManager:
    """Thread-safe tracker for synchronous and background stage/tool jobs."""

    def __init__(self, max_jobs: int = 200) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []
        self._subscribers: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}
        self._max_jobs = max_jobs

    def create_job(
        self,
        *,
        kind: str,
        project_id: Optional[str] = None,
        stage: Optional[str] = None,
        tool: Optional[str] = None,
        status: str = "queued",
    ) -> dict[str, Any]:
        now = _utc_iso()
        job_id = f"job-{uuid.uuid4().hex[:10]}"
        initial_event = {"type": "status", "job_id": job_id, "status": status, "ts": now}
        job: dict[str, Any] = {
            "job_id": job_id,
            "kind": kind,
            "project_id": project_id,
            "stage": stage,
            "tool": tool,
            "status": status,
            "progress": 0.0 if status in ("queued", "running") else 1.0,
            "result": None,
            "error": None,
            "created_at": now,
            "updated_at": now,
            "events": [initial_event],
        }
        with self._lock:
            self._jobs[job_id] = job
            self._order.append(job_id)
            while len(self._order) > self._max_jobs:
                oldest = self._order.pop(0)
                self._jobs.pop(oldest, None)
                self._subscribers.pop(oldest, None)
            return dict(job)

    def update_job(
        self,
        job_id: str,
        *,
        status: Optional[str] = None,
        progress: Optional[float] = None,
        result: Optional[dict[str, Any]] = None,
        error: Optional[str] = None,
        event: Optional[dict[str, Any]] = None,
    ) -> Optional[dict[str, Any]]:
        now = _utc_iso()
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if status is not None:
                job["status"] = status
            if progress is not None:
                job["progress"] = progress
            if result is not None:
                job["result"] = result
            if error is not None:
                job["error"] = error
            job["updated_at"] = now

            ev = dict(event or {"type": "status", "status": job["status"]})
            ev.setdefault("job_id", job_id)
            ev.setdefault("status", job["status"])
            ev.setdefault("ts", now)
            if error is not None:
                ev.setdefault("error", error)
            job["events"].append(ev)
            subs = list(self._subscribers.get(job_id, []))
            snapshot = dict(job)

        for loop, q in subs:
            try:
                loop.call_soon_threadsafe(q.put_nowait, ev)
            except RuntimeError:
                pass
        return snapshot

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job is not None else None

    def list_jobs(
        self,
        *,
        project_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(self._jobs[jid]) for jid in reversed(self._order) if jid in self._jobs]
        if project_id:
            items = [j for j in items if j.get("project_id") == project_id]
        if status:
            items = [j for j in items if j.get("status") == status]
        return items[: max(1, limit)]

    def subscribe(self, job_id: str) -> tuple[list[dict[str, Any]], str, asyncio.Queue]:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue(maxsize=128)
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            history = list(job["events"])
            status = job["status"]
            if status not in ("completed", "failed"):
                self._subscribers.setdefault(job_id, []).append((loop, q))
        return history, status, q

    def unsubscribe(self, job_id: str, q: asyncio.Queue) -> None:
        with self._lock:
            subs = self._subscribers.get(job_id)
            if not subs:
                return
            self._subscribers[job_id] = [(lp, sq) for (lp, sq) in subs if sq is not q]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, default=str)}\n\n"


def _registry():
    from tools.tool_registry import registry

    registry.ensure_discovered()
    return registry


def _raise_http_for_error(exc: Exception) -> None:
    if isinstance(exc, HTTPException):
        raise exc
    if isinstance(exc, PermissionError):
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if isinstance(exc, FileNotFoundError):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, api.StudioError):
        msg = str(exc).lower()
        code = 404 if ("no project" in msg or "unknown project" in msg) else 400
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise exc


def _validate_project_id(project_id: str, *, status_code: int = 400) -> str:
    if (
        not project_id
        or any(ch in project_id for ch in "/\\:")
        or ".." in project_id
        or project_id in (".", "..")
    ):
        raise HTTPException(status_code=status_code, detail="invalid project id")
    return project_id


def _load_quotes(pd: Path) -> dict[str, dict[str, Any]]:
    qp = pd / ".runway_quotes.json"
    if not qp.exists():
        return {}
    try:
        data = json.loads(qp.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_quotes(pd: Path, quotes: dict[str, dict[str, Any]]) -> None:
    qp = pd / ".runway_quotes.json"
    tmp = pd / ".runway_quotes.json.tmp"
    tmp.write_text(json.dumps(quotes, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, qp)


def _read_checkpoint_artifacts(pd: Path, stage: str) -> dict[str, Any]:
    cp = pd / f"checkpoint_{stage}.json"
    if not cp.is_file():
        return {}
    try:
        data = json.loads(cp.read_text(encoding="utf-8"))
        arts = data.get("artifacts")
        return dict(arts) if isinstance(arts, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _invoke_claude_p(prompt: str, timeout: int = 30) -> str:
    """Invoke subscription-first ``claude -p`` with ANTHROPIC_API_KEY stripped."""
    claude_bin = shutil.which("claude")
    if not claude_bin:
        raise FileNotFoundError("claude CLI not installed")
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    proc = subprocess.run(
        [claude_bin, "-p", prompt, "--output-format", "text"],
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(proc.stderr.strip() or f"claude exited with {proc.returncode}")
    return proc.stdout.strip()


def _doctor_probe(*, refresh: bool = False) -> dict[str, Any]:
    global _DOCTOR_CACHE
    with _DOCTOR_LOCK:
        if _DOCTOR_CACHE is not None and not refresh:
            return dict(_DOCTOR_CACHE)

    reg = _registry()
    try:
        menu_summary = reg.provider_menu_summary()
    except Exception as exc:  # noqa: BLE001
        menu_summary = {"composition_runtimes": {}, "capabilities": [], "setup_offers": [], "runtime_warnings": [str(exc)]}
    try:
        tiers = reg.tier_summary()
    except Exception:  # noqa: BLE001
        tiers = {}
    try:
        local_info = local_models.detect()
    except Exception as exc:  # noqa: BLE001
        local_info = {"runtime": None, "error": str(exc)}
    try:
        live_report = api.doctor_report()
    except Exception:  # noqa: BLE001
        live_report = {}

    from tools.google_credentials import has_google_credentials
    has_gemini_key = has_google_credentials()

    snapshot = {
        "has_gemini_key": has_gemini_key,
        "nanobanana_model": "gemini-nano-banana-3",
        "checked_at": live_report.get("checked_at"),
        "tool_registry_count": live_report.get("tool_registry_count"),
        "tools": live_report.get("tools", {}),
        "checks": live_report.get("checks", []),
        "summary": live_report.get("summary", {}),
        "composition_runtimes": menu_summary.get("composition_runtimes", {}),
        "capabilities_summary": menu_summary.get("capabilities", []),
        "setup_offers": menu_summary.get("setup_offers", []),
        "runtime_warnings": menu_summary.get("runtime_warnings", []),
        "tool_tiers": tiers,
        "local_models": local_info,
    }
    with _DOCTOR_LOCK:
        _DOCTOR_CACHE = snapshot
    return dict(snapshot)


# ---------------------------------------------------------------------------
# Router factory
# ---------------------------------------------------------------------------


def create_api_router(
    *,
    projects_dir_fn: Optional[Callable[[], Path]] = None,
    hub: Any = None,
    invalidate_summary: Optional[Callable[[str], None]] = None,
    job_manager: Optional[JobManager] = None,
) -> APIRouter:
    """Build the FastAPI router for all Co-Studio routes."""
    router = APIRouter()
    jobs = job_manager or JobManager()

    def _pdir() -> Path:
        return projects_dir_fn() if projects_dir_fn is not None else api.projects_dir()

    def _require_project_dir(project_id: str, *, invalid_status: int = 400) -> Path:
        _validate_project_id(project_id, status_code=invalid_status)
        root = _pdir()
        pd = root / project_id
        try:
            pd.resolve().relative_to(root.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="project path escapes projects root") from exc
        if not pd.is_dir():
            raise HTTPException(status_code=404, detail=f"unknown project: {project_id}")
        return pd

    def _notify(project_id: Optional[str]) -> None:
        if not project_id:
            return
        if invalidate_summary is not None:
            invalidate_summary(project_id)
        if hub is not None:
            hub.publish(project_id)

    # ---- Doctor / Pipelines / Capabilities --------------------------------

    @router.get("/api/doctor")
    async def doctor(refresh: bool = False) -> dict[str, Any]:
        pdir = _pdir()
        probe = await asyncio.to_thread(_doctor_probe, refresh=refresh)
        return {
            "ok": True,
            "projects_dir": str(pdir),
            "projects_dir_exists": pdir.is_dir(),
            "binaries": {
                "ffmpeg": bool(shutil.which("ffmpeg")),
                "node": bool(shutil.which("node")),
                "npx": bool(shutil.which("npx")),
                "claude": bool(shutil.which("claude")),
            },
            **probe,
            "policies": {
                "video_generation": "Runway MCP connector only (election required)",
                "copilot_auth": "subscription-first claude -p (no ANTHROPIC_API_KEY)",
                "media_deletion": "archive to components/",
                "numerals": "latin 0-9 (ar-KW-u-nu-latn)",
            },
        }

    @router.get("/api/pipelines")
    async def pipelines() -> dict[str, Any]:
        def _load_all() -> list[dict[str, Any]]:
            samples_manifest: dict[str, Any] = {}
            manifest_path = Path(__file__).resolve().parent / "samples" / "manifest.json"
            if manifest_path.is_file():
                try:
                    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        samples_manifest = raw
                except (OSError, json.JSONDecodeError):
                    samples_manifest = {}

            out = []
            for name in sorted(list_pipelines()):
                m = load_pipeline_readonly(name)
                item: dict[str, Any] = {
                    "name": name,
                    "version": m.get("version"),
                    "description": m.get("description"),
                    "category": m.get("category"),
                    "stability": m.get("stability"),
                    "default_checkpoint_policy": m.get("default_checkpoint_policy"),
                    "stages": [
                        {
                            "name": s["name"],
                            "description": s.get("description", ""),
                            "gated": bool(s.get("human_approval_default", False)),
                            "tools_available": list(s.get("tools_available") or []),
                            "preferred_tools": list(s.get("preferred_tools") or []),
                            "produces": list(s.get("produces") or []),
                        }
                        for s in m.get("stages", [])
                    ],
                }
                if name in samples_manifest:
                    item["sample"] = samples_manifest[name]
                out.append(item)
            return out

        items = await asyncio.to_thread(_load_all)
        return {"pipelines": items, "count": len(items)}

    @router.get("/api/capabilities")
    async def capabilities(families_only: bool = False) -> dict[str, Any]:
        return await asyncio.to_thread(api.list_capabilities, families_only)

    # ---- Projects / Stages / Approvals / Revisions / Artifacts ------------

    @router.post("/api/projects", status_code=201)
    async def create_project(body: CreateProjectRequest) -> dict[str, Any]:
        _validate_project_id(body.project_id, status_code=400)
        pipeline = body.pipeline or body.pipeline_type
        if not pipeline:
            raise HTTPException(status_code=400, detail="pipeline is required")
        title = body.title or body.project_id
        extra = dict(body.extra or {})
        if body.style_playbook:
            extra["style_playbook"] = body.style_playbook
        try:
            if body.house and body.theme and (body.kind or pipeline.startswith("maison-")):
                kind = body.kind or {
                    "maison-issue": "issue",
                    "maison-drawing-series": "series",
                    "maison-campaign": "campaign",
                }.get(pipeline, "issue")
                res = await asyncio.to_thread(
                    api.maison_new, kind, body.project_id, body.house, body.theme, title, body.actor
                )
            else:
                res = await asyncio.to_thread(
                    api.init_project, body.project_id, pipeline, title, actor=body.actor, extra=extra or None
                )
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)
        _notify(body.project_id)
        return res

    @router.post("/api/project/{project_id}/stage")
    async def run_project_stage(project_id: str, body: RunStageRequest) -> Any:
        pd = _require_project_dir(project_id)

        # Enforce Runway election upfront (returns 403 on ElectionRequired/PermissionError)
        # even when a caller tests un-elected runway_video on any valid stage.
        if body.tool == "runway_video":
            try:
                marker = api._marker(project_id)
                api._stage_def(marker["pipeline_type"], body.stage)
                election.require(pd, body.election_id)
            except Exception as exc:  # noqa: BLE001
                _raise_http_for_error(exc)

        job = jobs.create_job(
            kind="stage",
            project_id=project_id,
            stage=body.stage,
            tool=body.tool,
            status="running",
        )

        def _exec_stage() -> dict[str, Any]:
            return api.run_stage(
                project_id,
                body.stage,
                tool=body.tool,
                inputs=body.inputs,
                artifacts=body.artifacts,
                status=body.status,
                reason=body.reason,
                actor=body.actor,
                election_id=body.election_id,
                human_approved=body.human_approved,
            )

        if body.async_mode:
            async def _bg() -> None:
                try:
                    res = await asyncio.to_thread(_exec_stage)
                    jobs.update_job(job["job_id"], status="completed", progress=1.0, result=res)
                    _notify(project_id)
                except Exception as exc:  # noqa: BLE001
                    jobs.update_job(job["job_id"], status="failed", error=str(exc))

            asyncio.create_task(_bg())
            return JSONResponse(
                status_code=202,
                content={"ok": True, "job_id": job["job_id"], "status": "running", "project_id": project_id},
            )

        try:
            res = await asyncio.to_thread(_exec_stage)
        except Exception as exc:  # noqa: BLE001
            jobs.update_job(job["job_id"], status="failed", error=str(exc))
            _raise_http_for_error(exc)

        jobs.update_job(job["job_id"], status="completed", progress=1.0, result=res)
        _notify(project_id)
        return {**res, "job_id": job["job_id"]}

    @router.post("/api/project/{project_id}/approve")
    async def approve_stage(project_id: str, body: ApproveRequest) -> dict[str, Any]:
        pd = _require_project_dir(project_id)
        try:
            if body.criterion:
                res = await asyncio.to_thread(
                    api.approve_critique,
                    project_id,
                    criterion=body.criterion,
                    critic=body.critic,
                    reason=body.reason or "approved by human",
                    pdf=body.pdf,
                    actor=body.actor,
                )
                _notify(project_id)
                return {"ok": True, **res}

            stage = body.stage
            if not stage:
                board = await asyncio.to_thread(load_board_state, pd)
                waiting = next((s["name"] for s in board["stages"] if s["status"] == "awaiting_human"), None)
                stage = waiting or (await asyncio.to_thread(api.get_project_status, project_id)).get("next_stage")
            if not stage:
                raise HTTPException(status_code=400, detail="no pending or awaiting_human stage to approve")

            marker = await asyncio.to_thread(api._marker, project_id)
            stage = api._stage_def(marker["pipeline_type"], stage)["name"]
            merged_artifacts = _read_checkpoint_artifacts(pd, stage)
            if body.artifacts:
                merged_artifacts.update(body.artifacts)

            res = await asyncio.to_thread(
                api.run_stage,
                project_id,
                stage,
                artifacts=merged_artifacts,
                status="completed",
                reason=body.reason or f"approved {stage}",
                actor=body.actor,
                election_id=body.election_id,
                human_approved=True,
            )
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)

        _notify(project_id)
        return {"ok": True, **res}

    @router.post("/api/project/{project_id}/revise")
    async def revise_stage(project_id: str, body: ReviseRequest) -> dict[str, Any]:
        pd = _require_project_dir(project_id)
        try:
            stage = body.stage
            if not stage:
                board = await asyncio.to_thread(load_board_state, pd)
                active = next(
                    (s["name"] for s in board["stages"] if s["status"] in ("awaiting_human", "in_progress")),
                    None,
                )
                if not active:
                    completed = [s["name"] for s in board["stages"] if s["status"] == "completed"]
                    active = completed[-1] if completed else None
                stage = active
            if not stage:
                raise HTTPException(status_code=400, detail="stage is required for revision")

            marker = await asyncio.to_thread(api._marker, project_id)
            stage = api._stage_def(marker["pipeline_type"], stage)["name"]
            feedback = (body.reason or body.feedback or body.notes or f"revision requested for {stage}").strip()
            merged_artifacts = _read_checkpoint_artifacts(pd, stage)
            if body.artifacts:
                merged_artifacts.update(body.artifacts)

            res = await asyncio.to_thread(
                api.run_stage,
                project_id,
                stage,
                artifacts=merged_artifacts,
                status=body.status,
                reason=feedback,
                actor=body.actor,
                human_approved=False,
            )
            events_lib.emit_event(
                pd,
                {"type": "revision_requested", "stage": stage, "reason": feedback, "actor": body.actor},
            )
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)

        _notify(project_id)
        return {"ok": True, "feedback": feedback, **res}

    @router.put("/api/project/{project_id}/artifact/{name}")
    async def put_artifact(project_id: str, name: str, request: Request) -> dict[str, Any]:
        pd = _require_project_dir(project_id)
        if ".." in name or "/" in name or "\\" in name or ":" in name:
            raise HTTPException(status_code=403, detail="invalid artifact name")
        if not name or name.startswith("."):
            raise HTTPException(status_code=400, detail="invalid artifact name")
        if name in ("decision_log", "decision_log.json"):
            raise HTTPException(status_code=400, detail="decision_log.json is append-only")

        raw_bytes = await request.body()
        content_type = (request.headers.get("content-type") or "").lower()
        parsed_json: Any = None
        is_json = False
        if "json" in content_type or not content_type:
            try:
                parsed_json = json.loads(raw_bytes.decode("utf-8")) if raw_bytes else {}
                is_json = True
            except (UnicodeDecodeError, json.JSONDecodeError):
                if "json" in content_type:
                    raise HTTPException(status_code=400, detail="invalid JSON payload")

        if name in ARTIFACT_FILES:
            filename = ARTIFACT_FILES[name]
        elif "." in name:
            filename = name
        else:
            filename = f"{name}.json" if is_json else f"{name}.txt"

        art_dir = pd / "artifacts"
        art_dir.mkdir(parents=True, exist_ok=True)
        target = (art_dir / filename).resolve()
        try:
            target.relative_to(art_dir.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="artifact path escapes project") from exc

        if is_json:
            text_out = json.dumps(parsed_json, indent=2, ensure_ascii=False)
            target.write_text(text_out, encoding="utf-8")
        else:
            target.write_bytes(raw_bytes)

        _notify(project_id)
        return {
            "ok": True,
            "project_id": project_id,
            "artifact": name,
            "path": str(target.relative_to(pd)),
        }

    # ---- Runway Quote -> Elect (Rule Zero) --------------------------------

    @router.post("/api/project/{project_id}/runway/quote")
    async def runway_quote(project_id: str, body: RunwayQuoteRequest) -> dict[str, Any]:
        pd = _require_project_dir(project_id)
        try:
            from maison.critique.brand_lint import scan_text

            marker = api._marker(project_id)
            api._stage_def(marker["pipeline_type"], body.stage)
            hits = [h for h in scan_text(body.prompt, "prompt", set()) if h["severity"] == "block"]
            if hits:
                raise api.StudioError(
                    "the prompt names a protected brand or artist: " + ", ".join(h["term"] for h in hits)
                )
            seconds = body.seconds
            if seconds is None and body.model in ("gen4_turbo", "gen4_aleph"):
                seconds = 5.0
            if body.model in ("gen4_turbo", "gen4_aleph") and (seconds or 0) <= 0:
                raise ValueError("seconds must be > 0 for video models")
            q = election.quote_runway(
                model=body.model,
                count=body.count,
                resolution=body.resolution,
                seconds=seconds or 0,
            )
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)

        quote_id = f"q-{uuid.uuid4().hex[:12]}"
        subject = body.subject or f"Runway {body.model} x{body.count}"
        connector_call = {
            "server": "Runway MCP",
            "model": body.model,
            "prompt": body.prompt,
            "ratio": body.ratio,
            "count": body.count,
            "resolution": body.resolution,
            "seconds": seconds,
            "reference_images": body.reference_images or [],
        }
        record = {
            "quote_id": quote_id,
            "project_id": project_id,
            "stage": body.stage,
            "subject": subject,
            "quote": q,
            "connector_call": connector_call,
            "created_at": _utc_iso(),
            "elected": False,
        }
        with _QUOTES_LOCK:
            quotes = _load_quotes(pd)
            quotes[quote_id] = record
            _save_quotes(pd, quotes)

        return {
            "quote_id": quote_id,
            "project_id": project_id,
            "stage": body.stage,
            "quote": q,
            "status": "awaiting_election",
            "connector_call": connector_call,
            "after_generation": [
                "save into assets/generated/ with provenance kind 'generated'",
                "run_face_gate on every image that shows a person",
            ],
            "ask_human": (
                f"Generate {body.count} asset(s) with {body.model} on Runway for "
                f"{q['credits']} credits (about ${q['usd']})?"
            ),
        }

    @router.post("/api/project/{project_id}/runway/elect")
    async def runway_elect(project_id: str, body: RunwayElectRequest) -> dict[str, Any]:
        pd = _require_project_dir(project_id)
        qid = (body.quote_id or "").strip()
        if not qid:
            raise HTTPException(status_code=400, detail="quote_id is required")

        with _QUOTES_LOCK:
            quotes = _load_quotes(pd)
            qrec = quotes.get(qid)
            if not qrec or qrec.get("project_id") != project_id:
                raise HTTPException(status_code=403, detail=f"invalid or unknown quote_id: {qid}")
            if qrec.get("elected"):
                raise HTTPException(status_code=400, detail=f"quote_id already elected: {qid}")

            reason = (body.reason or "").strip() or "elected by human in Co-Studio"
            try:
                decision = election.record_election(
                    pd,
                    stage=qrec["stage"],
                    subject=body.subject or qrec["subject"],
                    quote=qrec["quote"],
                    reason=reason,
                    actor=body.actor,
                )
            except Exception as exc:  # noqa: BLE001
                _raise_http_for_error(exc)

            qrec["elected"] = True
            qrec["election_id"] = decision["election_id"]
            quotes[qid] = qrec
            _save_quotes(pd, quotes)

        _notify(project_id)
        return {
            **decision,
            "quote_id": qid,
            "connector_call": qrec.get("connector_call"),
        }

    # ---- Google Flow Quote -> Elect (Rule Zero) ----------------------------

    @router.post("/api/project/{project_id}/flow/quote")
    async def flow_quote(project_id: str, body: FlowQuoteRequest) -> dict[str, Any]:
        pd = _require_project_dir(project_id)
        try:
            marker = api._marker(project_id)
            api._stage_def(marker["pipeline_type"], body.stage)
            prepared = api.prepare_flow_call(
                project_id,
                stage=body.stage,
                prompt=body.prompt,
                operation=body.operation,
                model=body.model,
                count=body.count,
                aspect=body.aspect,
                duration=body.duration,
                resolution=body.resolution,
                reference_images=body.reference_images,
                character_ids=body.character_ids,
                flow_project=body.flow_project,
                thinking_level=body.thinking_level,
            )
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)

        qid = prepared["quote_id"]
        subject = body.subject or f"Google Flow {prepared['quote']['model']} ({prepared['quote']['operation']}) x{body.count}"
        record = {
            "quote_id": qid,
            "provider": "google_flow",
            "project_id": project_id,
            "stage": body.stage,
            "operation": prepared["quote"]["operation"],
            "model": prepared["quote"]["model"],
            "count": body.count,
            "resolution": body.resolution,
            "subject": subject,
            "quote": prepared["quote"],
            "connector_call": prepared["connector_call"],
            "created_at": _utc_iso(),
            "elected": False,
        }
        with _QUOTES_LOCK:
            quotes = _load_quotes(pd)
            quotes[qid] = record
            _save_quotes(pd, quotes)

        return {
            **prepared,
            "project_id": project_id,
            "stage": body.stage,
        }

    @router.post("/api/project/{project_id}/flow/elect")
    async def flow_elect(project_id: str, body: RunwayElectRequest) -> dict[str, Any]:
        pd = _require_project_dir(project_id)
        qid = (body.quote_id or "").strip()
        if not qid:
            raise HTTPException(status_code=400, detail="quote_id is required")

        with _QUOTES_LOCK:
            quotes = _load_quotes(pd)
            qrec = quotes.get(qid)
            if not qrec or qrec.get("project_id") != project_id:
                raise HTTPException(status_code=403, detail=f"invalid or unknown quote_id: {qid}")
            if qrec.get("elected"):
                raise HTTPException(status_code=400, detail=f"quote_id already elected: {qid}")

            reason = (body.reason or "").strip() or "elected by human in Co-Studio"
            try:
                decision = election.record_election(
                    pd,
                    stage=qrec["stage"],
                    subject=body.subject or qrec["subject"],
                    quote=qrec["quote"],
                    reason=reason,
                    actor=body.actor,
                )
            except Exception as exc:  # noqa: BLE001
                _raise_http_for_error(exc)

            qrec["elected"] = True
            qrec["election_id"] = decision["election_id"]
            quotes[qid] = qrec
            _save_quotes(pd, quotes)

        _notify(project_id)
        return {
            **decision,
            "quote_id": qid,
            "connector_call": qrec.get("connector_call"),
        }

    # ---- Copilot (subscription-first claude -p, never ANTHROPIC_API_KEY) ---

    @router.post("/api/project/{project_id}/copilot")
    async def copilot(project_id: str, body: CopilotRequest) -> dict[str, Any]:
        _require_project_dir(project_id)
        user_msg = (body.message or body.prompt or "").strip()
        if not user_msg:
            raise HTTPException(status_code=400, detail="message is required")

        try:
            st = await asyncio.to_thread(api.get_project_status, project_id)
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)

        target_stage = body.stage or st.get("next_stage")
        focus: list[str] = []
        if target_stage:
            try:
                manifest = load_pipeline_readonly(st["pipeline"])
                focus = get_stage_review_focus(manifest, target_stage)
            except Exception:  # noqa: BLE001
                focus = []

        prompt_text = (
            f"Project: {project_id} (pipeline={st['pipeline']}, next_stage={target_stage})\n"
            f"Stage goals: {focus}\n"
            f"Status: {json.dumps(st)}\n"
            f"Policy: Runway MCP only after human election; free sources first; archive to components/.\n"
            f"User question: {user_msg}"
        )

        provider = "deterministic"
        reply = ""

        # Subscription-first claude -p (never ANTHROPIC_API_KEY).
        # Skip live CLI invocation under pytest auto mode to respect the offline test guard.
        in_test = bool(os.environ.get("PYTEST_CURRENT_TEST"))
        if body.mode == "claude" or (body.mode == "auto" and not in_test and shutil.which("claude")):
            try:
                reply = await asyncio.to_thread(_invoke_claude_p, prompt_text)
                provider = "claude-cli"
            except Exception:  # noqa: BLE001
                reply = ""

        if not reply and body.mode in ("auto", "local"):
            try:
                info = await asyncio.to_thread(local_models.detect)
                if info.get("runtime") and info.get("planner"):
                    reply = await asyncio.to_thread(
                        local_models.chat,
                        prompt_text,
                        "You are the Monebod Co-Studio production copilot. Be concise and grounded.",
                    )
                    provider = f"local:{info['runtime']}:{info['planner']}"
            except Exception:  # noqa: BLE001
                reply = ""

        if not reply:
            focus_txt = "; ".join(focus) if focus else "all declared stages are complete"
            reply = (
                f"Project '{project_id}' ({st['pipeline']}): "
                + (
                    f"next stage is '{target_stage}' ({focus_txt}). "
                    if target_stage
                    else "all stages are completed. "
                )
                + f"Completed {len(st.get('stage_status', {}))}/{len(st.get('stages', []))} stages; "
                f"{st.get('decisions', 0)} decision(s) logged."
            )

        return {
            "ok": True,
            "project_id": project_id,
            "provider": provider,
            "reply": reply,
            "next_stage": target_stage,
            "stage_focus": focus,
        }

    # ---- Workbench & Jobs -------------------------------------------------

    def _ensure_workbench_project(project_id: Optional[str]) -> Optional[Path]:
        if not project_id:
            return None
        _validate_project_id(str(project_id))
        root = _pdir()
        pd = (root / str(project_id)).resolve()
        try:
            pd.relative_to(root.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="project path escapes projects root") from exc
        if not pd.is_dir():
            pd.mkdir(parents=True, exist_ok=True)
        return pd

    def _resolve_studio_input_path(raw_val: str, pd: Optional[Path]) -> str:
        s = raw_val.strip()
        samples_root = (Path(__file__).resolve().parent / "samples").resolve()
        if s.startswith("/samples/"):
            rel = s[len("/samples/"):].split("?", 1)[0]
            cand = (samples_root / rel).resolve()
            try:
                cand.relative_to(samples_root)
                return str(cand)
            except ValueError:
                return s
        if s.startswith("/preview/"):
            rest = s[len("/preview/"):].split("?", 1)[0]
            if "/" in rest:
                pid_seg, rel_seg = rest.split("/", 1)
                _validate_project_id(pid_seg, status_code=403)
                proj_root = (_pdir() / pid_seg).resolve()
                cand = (proj_root / unquote(rel_seg)).resolve()
                try:
                    cand.relative_to(proj_root)
                    return str(cand)
                except ValueError:
                    return s
        if pd is not None and not Path(s).is_absolute():
            rel_cand = (pd / s).resolve()
            if rel_cand.exists():
                return str(rel_cand)
        return s

    def _path_to_browser_url(raw_path: str, pd: Optional[Path], project_id: Optional[str]) -> Optional[str]:
        p = Path(raw_path).resolve()
        if not p.exists():
            return None
        samples_root = (Path(__file__).resolve().parent / "samples").resolve()
        try:
            rel_s = p.relative_to(samples_root).as_posix()
            return f"/samples/{rel_s}"
        except ValueError:
            pass
        if pd is not None and project_id:
            try:
                rel_p = p.relative_to(pd.resolve()).as_posix()
                mtime = int(p.stat().st_mtime)
                return f"/preview/{project_id}/{rel_p}?t={mtime}"
            except ValueError:
                pass
        return None

    @router.post("/api/workbench-upload")
    async def upload_workbench_asset(request: Request) -> dict[str, Any]:
        import base64 as _b64
        import re as _re
        import time as _time

        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="JSON object body required")
        project_id = str(payload.get("project_id") or "workbench-sandbox").strip()
        pd = _ensure_workbench_project(project_id)
        assert pd is not None

        filename = Path(str(payload.get("filename") or "upload.png")).name
        safe_name = _re.sub(r"[^a-zA-Z0-9._-]+", "_", filename) or "upload.png"
        data_url = str(payload.get("data_url") or "")
        if not data_url:
            raise HTTPException(status_code=400, detail="data_url is required")
        if "," in data_url and data_url.startswith("data:"):
            data_url = data_url.split(",", 1)[1]
        try:
            raw_bytes = _b64.b64decode(data_url)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"invalid base64 data_url: {exc}") from exc

        upload_dir = pd / "workbench" / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        dest = upload_dir / safe_name
        if dest.exists():
            comp = pd / "components"
            comp.mkdir(parents=True, exist_ok=True)
            dest.rename(comp / f"{dest.stem}.{int(_time.time())}{dest.suffix}")
        dest.write_bytes(raw_bytes)
        rel = dest.relative_to(pd).as_posix()
        return {
            "ok": True,
            "project_id": project_id,
            "path": str(dest),
            "rel_path": rel,
            "preview_url": f"/preview/{project_id}/{rel}?t={int(_time.time() * 1000)}",
            "bytes": len(raw_bytes),
        }

    @router.post("/api/workbench/{tool_name}")
    async def run_workbench_tool(tool_name: str, request: Request) -> Any:
        reg = _registry()
        tool = reg.get(tool_name)
        if tool is None:
            raise HTTPException(status_code=404, detail=f"unknown tool: {tool_name}")

        try:
            payload = await request.json()
        except Exception:  # noqa: BLE001
            payload = {}
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="JSON object body required")

        project_id = payload.get("project_id")
        election_id = payload.get("election_id")
        human_elected = bool(payload.get("human_elected", False))
        async_mode = bool(payload.get("async") or payload.get("async_mode"))

        if isinstance(payload.get("inputs"), dict):
            inputs = dict(payload["inputs"])
        else:
            inputs = {
                k: v
                for k, v in payload.items()
                if k not in ("project_id", "election_id", "human_elected", "async", "async_mode", "actor")
            }

        pd = _ensure_workbench_project(str(project_id)) if project_id else None
        if pd is not None:
            schema_props = tool.input_schema.get("properties") or {}
            if "project_dir" in schema_props and "project_dir" not in inputs:
                inputs["project_dir"] = str(pd)
            # Translate any web /samples/ or /preview/ path references cleanly
            for key in ("input_path", "image_path", "base_image_path", "mask_path", "reference_image", "reference_image_path", "style_ref", "layout_sketch", "source_image", "blend_path"):
                if isinstance(inputs.get(key), str) and inputs[key].strip():
                    inputs[key] = _resolve_studio_input_path(inputs[key], pd)
            # Provide clean per-project output targets when omitted so studio calls never dump into cwd
            wb_out = pd / "workbench" / tool_name
            wb_out.mkdir(parents=True, exist_ok=True)
            import time as _time
            ts_tag = int(_time.time() * 1000)
            if "output_dir" in schema_props and not inputs.get("output_dir"):
                inputs["output_dir"] = str(wb_out / f"run_{ts_tag}")
            if "output_path" in schema_props and not inputs.get("output_path"):
                ext = ".html" if tool_name == "threejs_world" else (".png" if tool_name in ("nanobanana_core", "live_surface_text", "blender_world", "visual_qa_gate") else ".json")
                if tool_name == "ffmpeg_mastering" or tool_name == "cv_tracked_overlay":
                    ext = ".mp4"
                inputs["output_path"] = str(wb_out / f"{tool_name}_{ts_tag}{ext}")

        cost = float(tool.estimate_cost(inputs) or 0.0)
        is_gated_connector_tool = tool_name in ("runway_video", "google_flow_image", "google_flow_video")
        if is_gated_connector_tool or cost > 0:
            if pd is None:
                raise HTTPException(
                    status_code=403,
                    detail="paid tools require project_id and an approved election_id",
                )
            if not is_gated_connector_tool and human_elected and not election_id:
                model_name = str(inputs.get("model") or "gemini-nano-banana-3")
                rec = election.record_election(
                    pd,
                    stage="workbench",
                    subject=tool_name,
                    quote={
                        "provider": "gemini_nb3",
                        "model": model_name,
                        "count": 1,
                        "credits": cost,
                        "usd": cost,
                    },
                    actor="human",
                    reason=f"Studio UI interactive trigger for {tool_name}",
                )
                election_id = rec["election_id"]
            try:
                election.require(pd, election_id)
            except Exception as exc:  # noqa: BLE001
                _raise_http_for_error(exc)

        job = jobs.create_job(
            kind="workbench",
            project_id=str(project_id) if project_id else None,
            tool=tool_name,
            status="running",
        )

        def _exec_tool() -> dict[str, Any]:
            r = tool.execute(inputs)
            url_map: dict[str, str] = {}
            artifact_urls: list[str] = []
            for art in r.artifacts or []:
                u = _path_to_browser_url(str(art), pd, str(project_id) if project_id else None)
                if u:
                    artifact_urls.append(u)
                    url_map[str(art)] = u
            if isinstance(r.data, dict):
                for dk, dv in r.data.items():
                    if isinstance(dv, str) and ("path" in dk or dk in ("sheet_path", "atlas_path", "output_path", "mp4_path", "html_path")):
                        u = _path_to_browser_url(dv, pd, str(project_id) if project_id else None)
                        if u:
                            url_map[dk] = u
                            if u not in artifact_urls:
                                artifact_urls.append(u)
                    elif isinstance(dv, dict):
                        for sk, sv in dv.items():
                            if isinstance(sv, str):
                                u = _path_to_browser_url(sv, pd, str(project_id) if project_id else None)
                                if u:
                                    url_map[f"{dk}.{sk}"] = u
                                    if u not in artifact_urls:
                                        artifact_urls.append(u)
                    elif isinstance(dv, list):
                        for idx_v, item_v in enumerate(dv):
                            p_cand = item_v.get("path") if isinstance(item_v, dict) else (item_v if isinstance(item_v, str) else None)
                            if isinstance(p_cand, str):
                                u = _path_to_browser_url(p_cand, pd, str(project_id) if project_id else None)
                                if u and u not in artifact_urls:
                                    artifact_urls.append(u)
                                if u and isinstance(item_v, dict):
                                    item_v["url"] = u
            return {
                "ok": bool(r.success),
                "tool": tool_name,
                "success": bool(r.success),
                "data": r.data,
                "artifacts": r.artifacts,
                "artifact_urls": artifact_urls,
                "url_map": url_map,
                "primary_url": url_map.get("output_path") or (artifact_urls[0] if artifact_urls else None),
                "error": r.error,
                "cost_usd": r.cost_usd,
                "duration_seconds": r.duration_seconds,
                "model": r.model,
            }

        if async_mode:
            async def _bg_tool() -> None:
                try:
                    res = await asyncio.to_thread(_exec_tool)
                    status = "completed" if res["success"] else "failed"
                    jobs.update_job(job["job_id"], status=status, progress=1.0, result=res, error=res["error"])
                    _notify(str(project_id) if project_id else None)
                except Exception as exc:  # noqa: BLE001
                    jobs.update_job(job["job_id"], status="failed", error=str(exc))

            asyncio.create_task(_bg_tool())
            return JSONResponse(
                status_code=202,
                content={"ok": True, "job_id": job["job_id"], "status": "running", "tool": tool_name},
            )

        try:
            res = await asyncio.to_thread(_exec_tool)
        except Exception as exc:  # noqa: BLE001
            jobs.update_job(job["job_id"], status="failed", error=str(exc))
            _raise_http_for_error(exc)

        status = "completed" if res["success"] else "failed"
        jobs.update_job(job["job_id"], status=status, progress=1.0, result=res, error=res["error"])
        _notify(str(project_id) if project_id else None)
        return {**res, "job_id": job["job_id"]}

    @router.get("/api/jobs")
    async def list_jobs(
        project_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        items = jobs.list_jobs(project_id=project_id, status=status, limit=limit)
        return {"jobs": items, "count": len(items)}

    @router.get("/api/jobs/{job_id}/stream")
    async def stream_job(job_id: str, request: Request) -> StreamingResponse:
        try:
            history, initial_status, q = jobs.subscribe(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"unknown job: {job_id}") from exc

        async def event_stream():
            try:
                for ev in history:
                    yield _sse(ev)
                if initial_status in ("completed", "failed"):
                    yield _sse({"type": "done", "job_id": job_id, "status": initial_status})
                    return
                while True:
                    if await request.is_disconnected():
                        return
                    try:
                        ev = await asyncio.wait_for(q.get(), timeout=15)
                    except asyncio.TimeoutError:
                        yield _sse({"type": "heartbeat", "job_id": job_id})
                        continue
                    yield _sse(ev)
                    if ev.get("status") in ("completed", "failed"):
                        yield _sse({"type": "done", "job_id": job_id, "status": ev["status"]})
                        return
            finally:
                jobs.unsubscribe(job_id, q)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # ---- Film Company (campaign-film) -------------------------------------
    # Every route delegates to lib/studio_api.py (implemented in lib/film_company/api.py).
    # GET routes only read: they compute with save=False so opening the desk never writes artifacts.
    # Quoting spends nothing; paid generation still goes through the election routes above.

    _FILM_RENDER_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".mxf"}
    _FILM_KEYFRAME_EXT = (".png", ".jpg", ".jpeg", ".webp")

    def _film_file_url(pd: Path, project_id: str, raw: Any) -> Optional[str]:
        """A /preview URL for a project file the sheet points at, or None when it is not on disk yet."""
        s = str(raw or "").strip()
        if not s or s.startswith(("@", "<")):
            return None
        cand = Path(s) if Path(s).is_absolute() else pd / s
        try:
            return _path_to_browser_url(str(cand), pd, project_id)
        except OSError:
            return None

    def _film_project_file(pd: Path, raw_value: str, *, what: str) -> Path:
        """Resolve a path the desk sent (relative, absolute or /preview/...) to a file inside this project."""
        raw = (raw_value or "").strip()
        if not raw:
            raise HTTPException(status_code=400, detail=f"give the {what} (a path inside the project)")
        if raw.startswith("/preview/"):
            raw = _resolve_studio_input_path(raw, pd)
        target = (Path(raw) if Path(raw).is_absolute() else pd / raw).resolve()
        try:
            target.relative_to(pd.resolve())
        except ValueError as exc:
            raise HTTPException(
                status_code=403, detail=f"the {what} must be a file inside this project's folder"
            ) from exc
        if not target.is_file():
            raise HTTPException(status_code=404, detail=f"no such file in the project: {raw_value}")
        return target

    def _film_media(pd: Path, project_id: str, path: Any) -> Optional[dict[str, Any]]:
        """The /media URL (range-capable, like every other project render) for a file inside the project."""
        if not path:
            return None
        p = Path(str(path)).resolve()
        try:
            rel = p.relative_to(pd.resolve()).as_posix()
        except ValueError:
            return None
        if not p.is_file():
            return None
        mtime = int(p.stat().st_mtime)
        return {
            "rel_path": rel,
            "url": f"/media/{quote(project_id, safe='')}/{quote(rel)}?t={mtime}",
            "bytes": p.stat().st_size,
            "modified": mtime,
        }

    def _film_saved(pd: Path, name: str) -> Optional[dict[str, Any]]:
        p = pd / "artifacts" / f"{name}.json"
        if not p.is_file():
            return None
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    @router.get("/api/film/roster")
    async def film_roster(stage: Optional[str] = None) -> dict[str, Any]:
        try:
            data = await asyncio.to_thread(api.film_company_roster, stage=stage)
        except FileNotFoundError as exc:
            # The roster file is installed separately; the desk shows a calm "not installed yet" state.
            return {"installed": False, "divisions": [], "departments": [], "count": 0, "stage": stage,
                    "reason": str(exc)}
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)
        return {**data, "installed": True}

    @router.get("/api/film/roster/{dept_id}")
    async def film_roster_department(dept_id: str) -> dict[str, Any]:
        if not dept_id or any(ch in dept_id for ch in "/\\:") or ".." in dept_id:
            raise HTTPException(status_code=400, detail="invalid department id")
        try:
            return await asyncio.to_thread(api.film_company_roster, department=dept_id, include_card=True)
        except ValueError as exc:
            if str(exc).startswith("no department"):
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            _raise_http_for_error(exc)
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)

    @router.get("/api/film/templates")
    async def film_templates() -> dict[str, Any]:
        try:
            return await asyncio.to_thread(api.film_templates)
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)

    @router.get("/api/film/{project_id}/bible")
    async def film_bible(project_id: str) -> dict[str, Any]:
        pd = _require_project_dir(project_id)
        bible = _film_saved(pd, "production_bible")
        if bible is None:
            raise HTTPException(
                status_code=400,
                detail=f"{project_id} has no production_bible yet (bible stage); see film_templates",
            )
        refs: list[Any] = []
        for group in ("cast", "locations", "props"):
            for item in bible.get(group) or []:
                if isinstance(item, dict):
                    refs.extend(item.get("reference_images") or [])
        files = {str(r): _film_file_url(pd, project_id, r) for r in refs}
        return {
            "project_id": project_id,
            "bible": bible,
            "has_shot_specs": (pd / "artifacts" / "shot_specs.json").is_file(),
            "files": files,
        }

    @router.get("/api/film/{project_id}/resolve")
    async def film_resolve(project_id: str) -> dict[str, Any]:
        pd = _require_project_dir(project_id)
        try:
            data = await asyncio.to_thread(api.film_resolve_shots, project_id)
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)
        from lib.film_company.animatic import find_frame

        files: dict[str, Optional[str]] = {}
        keyframes: dict[str, str] = {}
        storyboard: dict[str, str] = {}
        board_dir = pd / "assets" / "storyboard"
        for shot in data.get("shots") or []:
            # The newest storyboard frame (<shot_id>_v<n>.png), the same one the animatic uses.
            frame = find_frame({"id": str(shot.get("id") or "")}, {}, board_dir) if shot.get("id") else None
            frame_url = _film_file_url(pd, project_id, frame) if frame else None
            if frame_url:
                storyboard[str(shot["id"])] = frame_url
            for ref in (shot.get("_refs") or {}).get("images") or []:
                files.setdefault(str(ref), _film_file_url(pd, project_id, ref))
            sid = str(shot.get("id") or "")
            candidates = [(shot.get("generation") or {}).get("keyframe")]
            candidates += [f"assets/keyframes/{sid}{ext}" for ext in _FILM_KEYFRAME_EXT] if sid else []
            for cand in candidates:
                url = _film_file_url(pd, project_id, cand)
                if url:
                    keyframes[sid] = url
                    break
        return {**data, "files": files, "keyframes": keyframes, "storyboard": storyboard}

    @router.get("/api/film/{project_id}/compile")
    async def film_compile(
        project_id: str,
        aspect: Optional[str] = None,
        shot_ids: Optional[list[str]] = Query(default=None),
    ) -> dict[str, Any]:
        _require_project_dir(project_id)
        try:
            return await asyncio.to_thread(
                api.film_compile_shots, project_id, shot_ids=shot_ids or None, aspect=aspect, save=False
            )
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)

    @router.get("/api/film/{project_id}/continuity")
    async def film_continuity(project_id: str) -> dict[str, Any]:
        _require_project_dir(project_id)
        try:
            return await asyncio.to_thread(api.film_continuity_check, project_id, save=False)
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)

    @router.get("/api/film/{project_id}/office")
    async def film_office(project_id: str, include_alternates: bool = False) -> dict[str, Any]:
        _require_project_dir(project_id)
        try:
            return await asyncio.to_thread(
                api.film_production_office, project_id, include_alternates=include_alternates, save=False
            )
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)

    @router.get("/api/film/{project_id}/deliverables")
    async def film_deliverables(project_id: str) -> dict[str, Any]:
        pd = _require_project_dir(project_id)
        try:
            plan = await asyncio.to_thread(api.film_deliverables_plan, project_id, render=False, save=False)
        except Exception as exc:  # noqa: BLE001
            saved = _film_saved(pd, "deliverables_plan")
            if isinstance(exc, api.StudioError) and saved is not None:
                return {**saved, "source": "saved", "planner_note": str(exc)}
            _raise_http_for_error(exc)
        return {**plan, "source": "planned"}

    @router.post("/api/film/{project_id}/quote/{shot_id}")
    async def film_quote(project_id: str, shot_id: str, body: Optional[FilmQuoteRequest] = None) -> dict[str, Any]:
        _require_project_dir(project_id)
        use_alternates = bool(body.use_alternates) if body is not None else False
        try:
            return await asyncio.to_thread(api.film_quote_shot, project_id, shot_id, use_alternates=use_alternates)
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)

    @router.get("/api/film/{project_id}/qc")
    async def film_qc_latest(project_id: str) -> dict[str, Any]:
        pd = _require_project_dir(project_id)

        def _renders() -> list[str]:
            out: list[str] = []
            for sub in ("renders", "assets"):
                base = pd / sub
                if not base.is_dir():
                    continue
                for p in sorted(base.rglob("*")):
                    if "components" in p.relative_to(pd).parts:
                        continue
                    if p.is_file() and p.suffix.lower() in _FILM_RENDER_EXT:
                        out.append(p.relative_to(pd).as_posix())
                    if len(out) >= 100:
                        return out
            return out

        renders = await asyncio.to_thread(_renders)
        return {"project_id": project_id, "report": _film_saved(pd, "qc_report"), "renders": renders}

    @router.post("/api/film/{project_id}/qc")
    async def film_qc_run(project_id: str, body: FilmQcRequest) -> dict[str, Any]:
        pd = _require_project_dir(project_id)
        target = _film_project_file(pd, body.file, what="file to check")
        try:
            report = await asyncio.to_thread(api.film_qc, str(target), project_id=project_id, spec=body.spec)
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)
        _notify(project_id)
        return report

    @router.get("/api/film/{project_id}/animatic")
    async def film_animatic_latest(project_id: str) -> dict[str, Any]:
        """The timing plan (no render) plus the last rendered animatic, if there is one."""
        pd = _require_project_dir(project_id)
        try:
            plan = await asyncio.to_thread(api.film_animatic, project_id, plan_only=True)
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)
        return {**plan, "video": _film_media(pd, project_id, pd / "renders" / "animatic.mp4")}

    @router.post("/api/film/{project_id}/animatic")
    async def film_animatic_render(project_id: str, body: Optional[FilmAnimaticRequest] = None) -> dict[str, Any]:
        """Render renders/animatic.mp4 (free, FFmpeg); an earlier one moves to components/."""
        pd = _require_project_dir(project_id)
        req = body or FilmAnimaticRequest()
        audio = str(_film_project_file(pd, req.audio_path, what="audio track")) if req.audio_path else None
        try:
            data = await asyncio.to_thread(
                api.film_animatic, project_id, audio_path=audio, aspect=req.aspect, plan_only=req.plan_only
            )
        except Exception as exc:  # noqa: BLE001
            _raise_http_for_error(exc)
        if not req.plan_only:
            _notify(project_id)
        return {**data, "video": _film_media(pd, project_id, data.get("path"))}

    # ---- Secure Preview Route ---------------------------------------------

    @router.get("/preview/{project_id}")
    async def preview_empty_root(project_id: str) -> None:
        _validate_project_id(project_id, status_code=403)
        raise HTTPException(status_code=400, detail="empty file_path")

    @router.get("/preview/{project_id}/{file_path:path}")
    async def preview_file(project_id: str, file_path: str, request: Request) -> FileResponse:
        # 1. Reject traversal/separator characters in project_id
        _validate_project_id(project_id, status_code=403)

        # 2. Reject ".." in raw URL/path and backslash/encoded-slash traversal attempts
        raw_path = request.scope.get("raw_path", b"").decode("utf-8", errors="ignore")
        decoded_raw = unquote(raw_path)
        raw_after_prefix = raw_path[len("/preview/"):] if raw_path.startswith("/preview/") else ""
        raw_project_seg = raw_after_prefix.split("/", 1)[0]
        if (
            "%2f" in raw_project_seg.lower()
            or "%5c" in raw_project_seg.lower()
            or ".." in raw_path
            or ".." in decoded_raw
            or ".." in request.url.path
            or ".." in file_path
            or "\\" in file_path
            or "%5c" in raw_path.lower()
        ):
            raise HTTPException(status_code=403, detail="path traversal rejected")

        # 3. Reject empty file_path
        if not file_path or not file_path.strip("/"):
            raise HTTPException(status_code=400, detail="empty file_path")

        # 4. Verify project_dir exists and stays within projects root
        root = _pdir()
        project_dir = root / project_id
        if not project_dir.is_dir():
            raise HTTPException(status_code=404, detail=f"unknown project: {project_id}")

        try:
            project_dir_resolved = project_dir.resolve()
            project_dir_resolved.relative_to(root.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="project escapes projects root") from exc

        # 5. Resolve target and reject any symlink or path escape
        target = (project_dir / file_path).resolve()
        try:
            target.relative_to(project_dir_resolved)
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="path escapes project") from exc

        if not target.is_file():
            raise HTTPException(status_code=404, detail="preview file not found")
        return FileResponse(target)

    return router


router = create_api_router()
