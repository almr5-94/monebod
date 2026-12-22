"""Film company entry points shared by the ``monebod`` CLI, the MCP server and the Studio (via lib.studio_api).

Every function reads the project's own artifacts by default (``projects/<id>/artifacts/production_bible.json``
and ``shot_specs.json``) and saves what it makes through ``save_artifact`` (schema-checked, prior version moved
to ``components/``). Nothing here spends credits: ``film_quote_shot`` only quotes, the human elects.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from lib.film_company import roster
from lib.film_company.compiler import compile_sheet
from lib.film_company.continuity import check_continuity
from lib.film_company.office import office_summary, plan_office
from lib.film_company.shots import load_json, resolve_shots

TEMPLATES = Path(__file__).resolve().parent / "templates"
PLACEHOLDER = "<keyframe"


def _api():
    from lib import studio_api

    return studio_api


def _inputs(project_id: Optional[str], bible: Any, shot_specs: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    if bible is None or shot_specs is None:
        if not project_id:
            raise _api().StudioError("give a project_id, or both bible and shot_specs")
        art = _api().project_dir(project_id) / "artifacts"
        if bible is None:
            p = art / "production_bible.json"
            if not p.exists():
                raise _api().StudioError(f"{project_id} has no production_bible yet (bible stage); see film_templates")
            bible = p
        if shot_specs is None:
            p = art / "shot_specs.json"
            if not p.exists():
                raise _api().StudioError(f"{project_id} has no shot_specs yet (storyboard stage); see film_templates")
            shot_specs = p
    return load_json(bible), load_json(shot_specs)


def film_company_roster(stage: Optional[str] = None, department: Optional[str] = None,
                        include_card: bool = False) -> dict[str, Any]:
    """The company: divisions and departments (optionally one department with its full role card)."""
    if department:
        return {"department": roster.department(department, include_card=include_card)}
    data = roster.load_roster()
    depts = roster.departments(stage=stage)
    return {"divisions": data.get("divisions", []), "departments": depts, "count": len(depts), "stage": stage}


def film_templates() -> dict[str, Any]:
    """A worked example of a production bible and an atomic shot sheet, to copy and fill."""
    return {"production_bible": json.loads((TEMPLATES / "bible.example.json").read_text(encoding="utf-8")),
            "shot_specs": json.loads((TEMPLATES / "shot_specs.example.json").read_text(encoding="utf-8"))}


def film_resolve_shots(project_id: Optional[str] = None, *, bible: Any = None, shot_specs: Any = None) -> dict[str, Any]:
    """Every shot with every atomic field filled from shot > scene > location > bible > studio default."""
    b, s = _inputs(project_id, bible, shot_specs)
    return resolve_shots(b, s)


def film_compile_shots(project_id: Optional[str] = None, *, shot_ids: Optional[list[str]] = None,
                       aspect: Optional[str] = None, bible: Any = None, shot_specs: Any = None,
                       save: bool = True) -> dict[str, Any]:
    """Word-for-word Google Flow and Runway requests per shot. Spends nothing."""
    b, s = _inputs(project_id, bible, shot_specs)
    data = compile_sheet(b, s, aspect=aspect, shot_ids=shot_ids)
    if save and project_id:
        out = _api().save_artifact(project_id, "compiled_shots", data, stage="storyboard", validate=False, actor="claude")
        data["saved_to"] = out["path"]
    return data


def film_continuity_check(project_id: Optional[str] = None, *, bible: Any = None, shot_specs: Any = None,
                          save: bool = True) -> dict[str, Any]:
    """The script supervisor's report across the sheet."""
    b, s = _inputs(project_id, bible, shot_specs)
    report = check_continuity(b, s)
    if save and project_id:
        report["saved_to"] = _api().save_artifact(project_id, "continuity_report", report, stage="dailies", actor="claude")["path"]
    return report


def film_production_office(project_id: Optional[str] = None, *, include_alternates: bool = False, bible: Any = None,
                           shot_specs: Any = None, save: bool = True) -> dict[str, Any]:
    """Budget, shoot days, call sheets and the elections still owed."""
    b, s = _inputs(project_id, bible, shot_specs)
    office = plan_office(b, s, include_alternates=include_alternates)
    office["metadata"]["summary"] = office_summary(office)
    if save and project_id:
        office["saved_to"] = _api().save_artifact(project_id, "production_office", office, stage="production_office",
                                                  actor="claude")["path"]
    return office


def film_quote_shot(project_id: str, shot_id: str, *, use_alternates: bool = False, aspect: Optional[str] = None) -> dict[str, Any]:
    """Quote every request one shot needs (Flow and/or Runway) so the human can elect them. Spends nothing."""
    api = _api()
    data = film_compile_shots(project_id, shot_ids=[shot_id], aspect=aspect, save=False)
    if not data["shots"]:
        raise api.StudioError(f"no shot {shot_id!r} on the sheet")
    shot = data["shots"][0]
    quotes = []
    for req in shot["alternates"] if use_alternates else shot["requests"]:
        args = dict(req["args"])
        waiting = [r for r in args.get("reference_images") or [] if str(r).startswith(PLACEHOLDER)]
        args["reference_images"] = [r for r in args.get("reference_images") or [] if not str(r).startswith(PLACEHOLDER)]
        if req["prepare"] == "prepare_flow_call":
            q = api.prepare_flow_call(project_id, **args)
        elif req["prepare"] == "prepare_runway_call":
            q = api.prepare_runway_call(project_id, **args)
        else:
            quotes.append({"purpose": req["purpose"], "free": True, "how": req.get("prepare"), "args": args})
            continue
        q["purpose"] = req["purpose"]
        if waiting:
            q["needs_first"] = "the keyframe: generate and approve it, then pass its path as the start frame"
        quotes.append(q)
    return {"shot_id": shot_id, "route": shot["route"], "warnings": shot["warnings"], "quotes": quotes,
            "ask_human": "; ".join(q["ask_human"] for q in quotes if q.get("ask_human")) or "Nothing to pay for in this shot."}


def film_deliverables_plan(project_id: Optional[str] = None, *, render: bool = False, master_path: Optional[str] = None,
                           bible: Any = None, shot_specs: Any = None, save: bool = True) -> dict[str, Any]:
    """Masters, cutdowns and platform versions with shots, trims, reframes, safe areas and ffmpeg lines."""
    api = _api()
    b, s = _inputs(project_id, bible, shot_specs)
    tool = api._registry().get("deliverables_planner")
    if tool is None:
        raise api.StudioError("the deliverables_planner tool is not registered")
    inputs: dict[str, Any] = {"bible": b, "shot_specs": s, "project": project_id or "campaign", "render": render}
    if project_id:
        edit = api.project_dir(project_id) / "artifacts" / "edit_decisions.json"
        if edit.exists():
            inputs["edit_decisions"] = json.loads(edit.read_text(encoding="utf-8"))
        # Rendered versions stay inside the project workspace, never in the cwd.
        inputs["output_dir"] = str(api.project_dir(project_id) / "deliverables")
    if master_path:
        inputs["master_path"] = master_path
    r = tool.execute(inputs)
    if not r.success:
        raise api.StudioError(r.error or "deliverables planning failed")
    plan = r.data["plan"]
    out = {**plan, "counts": r.data.get("counts", {}), "rendered": r.data.get("rendered", [])}
    if save and project_id:
        out["saved_to"] = api.save_artifact(project_id, "deliverables_plan", plan, stage="deliverables", actor="claude")["path"]
    return out


def film_qc(file: str, *, project_id: Optional[str] = None, spec: Optional[dict[str, Any]] = None,
            save: bool = True) -> dict[str, Any]:
    """Broadcast-style technical QC of a rendered file: spec, loudness, true peak, black, freeze, flashes."""
    api = _api()
    tool = api._registry().get("film_qc")
    if tool is None:
        raise api.StudioError("the film_qc tool is not registered")
    inputs: dict[str, Any] = {"input_path": file}
    if spec:
        inputs["spec"] = spec
    r = tool.execute(inputs)
    if not r.success:
        raise api.StudioError(r.error or "QC could not read the file")
    report = r.data
    if save and project_id:
        report["saved_to"] = api.save_artifact(project_id, "qc_report", report, stage="qc", actor="claude")["path"]
    return report


def film_animatic(project_id: Optional[str] = None, *, audio_path: Optional[str] = None, aspect: Optional[str] = None,
                  frames_dir: Optional[str] = None, output_path: Optional[str] = None, plan_only: bool = False,
                  bible: Any = None, shot_specs: Any = None) -> dict[str, Any]:
    """The storyboard played back at the cut's timing (free, FFmpeg): frames where drawn, slate cards where not."""
    api = _api()
    b, s = _inputs(project_id, bible, shot_specs)
    tool = api._registry().get("animatic")
    if tool is None:
        raise api.StudioError("the animatic tool is not registered")
    if project_id:
        pdir = api.project_dir(project_id)
        frames_dir = frames_dir or str(pdir / "assets" / "storyboard")
        output_path = output_path or str(pdir / "renders" / "animatic.mp4")
    if not output_path and not plan_only:
        raise api.StudioError("give a project_id or an output_path for the animatic")
    inputs: dict[str, Any] = {"bible": b, "shot_specs": s, "output_path": output_path or "", "plan_only": plan_only}
    for k, v in (("audio_path", audio_path), ("aspect", aspect), ("frames_dir", frames_dir)):
        if v:
            inputs[k] = v
    r = tool.execute(inputs)
    if not r.success:
        raise api.StudioError(r.error or "the animatic failed")
    return r.data
