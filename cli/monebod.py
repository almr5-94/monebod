"""monebod -- the Monebod studio from a terminal.

Every command calls ``lib/studio_api.py``, the same functions the MCP server and
Monebod Studio (``backlot``) expose, so a stage run here and one run from Claude
produce the same files and decision-log entries (``actor`` is "human" here).
Paid actions show their cost and ask before anything is recorded.

    monebod doctor --json
    monebod list-pipelines --json
    monebod new my-issue --pipeline editorial-magazine --title "Winter"
    monebod status my-issue
    monebod plan my-issue
    monebod source my-issue --from met --query "lantern"
    monebod crop my-issue --inputs crop.json
    monebod compose my-issue --inputs collage.json
    monebod generate my-issue --stage assets --prompt "..."
    monebod layout my-issue issue.json
    monebod qa my-issue
    monebod export my-issue
    monebod studio [project-id]
    monebod maison house new my-house --name "My House" --owner self
    monebod sprites character.png --view platformer --action Jump
    monebod relight scene.png --offline
    monebod blender-film --preset badger_stationmaster
    monebod biomechanics lift.mp4
    monebod h3-map --offline-sample
    monebod web scaffold ./my-site --framework vite_react
    monebod mobile scaffold ./my-app --framework flutter
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Optional

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import typer  # noqa: E402

from lib import studio_api as api  # noqa: E402

ACTOR = "human"
app = typer.Typer(
    name="monebod",
    help="Monebod omnimedia studio: video, 3D, web, mobile, print, Maison issues, and AI production.",
    no_args_is_help=True,
    add_completion=False,
)

maison = typer.Typer(
    help="Maison: house files, issues, drawing series, campaigns, critique, export.",
    no_args_is_help=True,
)
app.add_typer(maison, name="maison")
house_app = typer.Typer(no_args_is_help=True, help="House files.")
issue_app = typer.Typer(no_args_is_help=True, help="Maison issues.")
series_app = typer.Typer(no_args_is_help=True, help="Maison drawing series.")
campaign_app = typer.Typer(no_args_is_help=True, help="Maison campaigns.")
maison.add_typer(house_app, name="house")
maison.add_typer(issue_app, name="issue")
maison.add_typer(series_app, name="series")
maison.add_typer(campaign_app, name="campaign")

web_app = typer.Typer(no_args_is_help=True, help="Website builder shortcuts (scaffold, design, qa, deploy).")
mobile_app = typer.Typer(no_args_is_help=True, help="Mobile app builder shortcuts (scaffold, assets, qa, export).")
app.add_typer(web_app, name="web")
app.add_typer(mobile_app, name="mobile")
film_app = typer.Typer(no_args_is_help=True, help="Film company: roster, shots, office, continuity, deliverables, QC.")
app.add_typer(film_app, name="film")
cartoon_app = typer.Typer(no_args_is_help=True, help="Cartoon shows: style packs, the style gate and the show store.")
app.add_typer(cartoon_app, name="cartoon")
show_app = typer.Typer(no_args_is_help=True, help="A show: its cast, library, ledger and episodes.")
cartoon_app.add_typer(show_app, name="show")


def _out(data: Any) -> None:
    typer.echo(json.dumps(data, ensure_ascii=False, default=str))


def _json_arg(value: Optional[str]) -> Optional[dict[str, Any]]:
    if not value:
        return None
    p = Path(value)
    return json.loads(p.read_text(encoding="utf-8") if p.exists() else value)


def _guard(fn, *a, **k):
    try:
        return fn(*a, **k)
    except (api.StudioError, PermissionError, ValueError) as e:
        typer.secho(f"refused: {e}", fg=typer.colors.RED, err=True)
        raise typer.Exit(2)


def _run_workbench(
    tool_name: str,
    inputs: dict[str, Any],
    *,
    project_id: Optional[str] = None,
    election_id: Optional[str] = None,
) -> None:
    res = _guard(
        api.run_workbench_tool,
        tool_name,
        inputs,
        actor=ACTOR,
        project_id=project_id,
        election_id=election_id,
    )
    _out(res)
    if not res.get("success", True):
        raise typer.Exit(1)


@app.command()
def capabilities(
    families_only: bool = typer.Option(False, "--new", "--families-only", help="Only the editorial art families."),
) -> None:
    """Tool families, their status, and the pipelines."""
    _out(api.list_capabilities(families_only))


@app.command()
def doctor(
    json_output: bool = typer.Option(False, "--json", help="Print the full doctor report as JSON."),
) -> None:
    """Probe local runtimes, GPU CUDA capability, and ToolRegistry readiness."""
    doctor_fn = getattr(api, "doctor_report", None)
    if callable(doctor_fn):
        report = doctor_fn()
    else:
        from tools.tool_registry import registry

        registry.ensure_discovered()
        count = len(registry.list_all())
        report = {"ok": True, "tools": count}

    if json_output:
        _out(report)
        return

    ok = report.get("ok", False)
    tool_count = report.get("tool_registry_count", report.get("tools") if isinstance(report.get("tools"), int) else 0)
    typer.echo(f"Monebod doctor: ok={ok} · tools={tool_count}")
    for check in report.get("checks", []):
        mark = "OK" if check.get("ok") else check.get("status", "off").upper()
        typer.echo(f"  [{mark}] {check.get('name')}: {check.get('version')} — {check.get('detail')}")


@app.command("list-pipelines")
def list_pipelines_cmd(
    category: Optional[str] = typer.Option(None, "--category", "-c", help="Filter by pipeline category."),
    json_output: bool = typer.Option(False, "--json", help="Print pipelines as JSON."),
) -> None:
    """List every available Monebod production pipeline and its stages."""
    list_fn = getattr(api, "list_pipelines", None)
    if callable(list_fn):
        items = list_fn(category)
    else:
        from lib.pipeline_loader import list_pipelines as _list_pipeline_names, load_pipeline_readonly

        items = []
        for name in sorted(_list_pipeline_names()):
            manifest = load_pipeline_readonly(name)
            cat = manifest.get("category", "custom") if isinstance(manifest, dict) else "custom"
            if category and cat != category:
                continue
            stages = [
                s["name"]
                for s in (manifest.get("stages") or [])
                if isinstance(s, dict) and s.get("name")
            ]
            items.append({
                "id": name,
                "name": manifest.get("name", name),
                "category": cat,
                "description": manifest.get("description", ""),
                "stages": stages,
                "stage_count": len(stages),
            })

    if json_output:
        _out(items)
        return

    for item in items:
        typer.echo(
            f"{item['id']} [{item.get('category', 'custom')}] "
            f"({item.get('stage_count', len(item.get('stages', [])))} stages) — {item.get('description', '')}"
        )


@app.command()
def new(
    project_id: str,
    pipeline: str = typer.Option(..., "--pipeline", "-p"),
    title: str = typer.Option(..., "--title", "-t"),
) -> None:
    """Create a project."""
    _out(_guard(api.init_project, project_id, pipeline, title, actor=ACTOR))


@app.command()
def status(project_id: str) -> None:
    """Stages done, next stage, gate results."""
    _out(_guard(api.get_project_status, project_id))


@app.command()
def plan(project_id: str) -> None:
    """Ask the local planner model what to do next; its reasoning is printed, nothing is run."""
    from lib import local_models as lm
    from lib.pipeline_loader import get_stage_review_focus, load_pipeline

    st = _guard(api.get_project_status, project_id)
    nxt = st["next_stage"]
    if not nxt:
        typer.echo("Every stage is complete.")
        return
    focus = get_stage_review_focus(load_pipeline(st["pipeline"]), nxt)
    typer.echo(f"Next stage: {nxt}\nWhat it must achieve: " + "; ".join(focus))
    try:
        info = lm.detect()
        ans = lm.chat(
            f"Project status: {json.dumps(st)}\nNext stage: {nxt}\nIts goals: {focus}\n"
            "Propose the 3 concrete next actions for this stage, each with one line of reasoning. "
            "Free sources first; any paid generation needs the human's election.",
            system="You are a careful production planner. Be brief and concrete.",
            max_tokens=500,
            temperature=0.2,
        )
        typer.echo(f"\nLocal planner ({info.get('planner')} on {info.get('runtime')}):\n{ans.strip()}")
    except Exception as e:  # noqa: BLE001 -- the plan is advice; a missing model is not an error
        typer.echo(f"\n(local planner unavailable: {e})")


@app.command()
def stage(
    project_id: str,
    stage_name: str = typer.Argument(..., metavar="STAGE"),
    tool: Optional[str] = typer.Option(None, help="one of the stage's tools"),
    inputs: Optional[str] = typer.Option(None, help="tool inputs: a JSON file or JSON text"),
    artifacts: Optional[str] = typer.Option(None, help="stage artifacts: a JSON file or JSON text"),
    status_: str = typer.Option("completed", "--status"),
    reason: str = "",
    election_id: Optional[str] = None,
    approved: bool = typer.Option(False, "--approved"),
) -> None:
    """Run one stage step (the same call as the MCP run_stage)."""
    _out(_guard(
        api.run_stage,
        project_id,
        stage_name,
        tool=tool,
        inputs=_json_arg(inputs),
        artifacts=_json_arg(artifacts),
        status=status_,
        reason=reason,
        actor=ACTOR,
        election_id=election_id,
        human_approved=approved,
    ))


MUSEUMS = {"met": "met_art", "cleveland": "cleveland_art", "rijks": "rijks_art", "aic": "aic_art"}


@app.command()
def source(
    project_id: str,
    query: str = typer.Option(..., "--query", "-q"),
    from_: str = typer.Option("met", "--from", help="met, cleveland, rijks, aic, pexels, pixabay"),
    stage_name: str = typer.Option("assets", "--stage"),
    count: int = 5,
) -> None:
    """Find free images (CC0 museums, Pexels, Pixabay)."""
    if from_ in ("pexels", "pixabay"):
        _out(_guard(api.search_free_images, project_id, query, from_, count))
    else:
        if from_ not in MUSEUMS:
            typer.secho(f"refused: unknown source {from_!r} (choose met, cleveland, rijks, aic, pexels, pixabay)", fg=typer.colors.RED, err=True)
            raise typer.Exit(2)
        _out(_guard(
            api.run_stage,
            project_id,
            stage_name,
            tool=MUSEUMS[from_],
            inputs={"query": query, "limit": count},
            reason=f"source '{query}' from {from_}",
            actor=ACTOR,
        ))


@app.command()
def crop(
    project_id: str,
    inputs: str = typer.Option(..., help="image_crop inputs (JSON file or text)"),
    stage_name: str = typer.Option("fragments", "--stage"),
) -> None:
    """Smart crop, batch, montage or mask (image_crop)."""
    _out(_guard(api.run_stage, project_id, stage_name, tool="image_crop", inputs=_json_arg(inputs), actor=ACTOR))


@app.command()
def compose(
    project_id: str,
    inputs: str = typer.Option(..., help="collage inputs (JSON file or text)"),
    stage_name: str = typer.Option("collage", "--stage"),
) -> None:
    """Build a collage (grid, joiner, cutpaste, moodboard, overlay, mosaic)."""
    _out(_guard(api.run_stage, project_id, stage_name, tool="collage", inputs=_json_arg(inputs), actor=ACTOR))


@app.command()
def generate(
    project_id: str,
    prompt: str = typer.Option(...),
    stage_name: str = typer.Option("assets", "--stage"),
    provider: str = typer.Option("runway", "--provider", help="Provider: 'runway' or 'flow'"),
    operation: str = typer.Option("t2i", "--operation", help="Flow operation: t2i, i2i, layers, svg, t2v, i2v, r2v"),
    model: str = typer.Option("", "--model", help="Model (defaults to gen4_image for runway, nano3 for flow images)"),
    count: int = 1,
    ratio: str = "1080:1350",
    resolution: str = "1080p",
    aspect: str = "16:9",
    duration: int = 0,
    yes: bool = typer.Option(False, "--yes", help="elect without the prompt (you are the human)"),
) -> None:
    """Quote a Runway or Google Flow generation, ask, and record the election."""
    prov = provider.strip().lower()
    if prov in ("flow", "google_flow"):
        resolved_model = model or ("omni-1.2-flash" if operation in ("t2v", "i2v", "r2v", "video_edit", "extend") else "nano3")
        q = _guard(
            api.prepare_flow_call,
            project_id,
            stage=stage_name,
            prompt=prompt,
            operation=operation,
            model=resolved_model,
            count=count,
            aspect=aspect,
            duration=duration,
            resolution=resolution if operation in ("t2v", "i2v", "r2v", "video_edit") else "720p",
        )
        typer.echo(
            f"{q['ask_human']}\n  provider google_flow · model {q['quote']['model']} · op {q['quote']['operation']} "
            f"· {count} item(s) · {q['quote']['credits']} credits · prices from {q['quote']['source']}"
        )
        if not (yes or typer.confirm("Elect this Google Flow call?", default=False)):
            typer.echo("Not elected. Nothing was spent or recorded.")
            raise typer.Exit(0)
        d = _guard(
            api.record_election,
            project_id,
            stage=stage_name,
            subject=f"Google Flow {q['quote']['model']} ({q['quote']['operation']}) x{count}",
            model=q["quote"]["model"],
            count=count,
            resolution=q["quote"].get("resolution", "720p"),
            reason="elected by the human at the monebod prompt",
            actor=ACTOR,
            quote_id=q["quote_id"],
            provider="google_flow",
            operation=q["quote"]["operation"],
        )
        typer.echo(f"Elected: {d['election_id']}. Make the call with google-flow MCP / google_flow_*:")
        _out(q["connector_call"])
        return

    resolved_model = model or "gen4_image"
    q = _guard(
        api.prepare_runway_call,
        project_id,
        stage=stage_name,
        prompt=prompt,
        model=resolved_model,
        count=count,
        ratio=ratio,
        resolution=resolution,
    )
    typer.echo(
        f"{q['ask_human']}\n  model {resolved_model} · {count} image(s) · {q['quote']['credits']} credits "
        f"(~${q['quote']['usd']}) · prices from {q['quote']['source']}"
    )
    if not (yes or typer.confirm("Elect this paid call?", default=False)):
        typer.echo("Not elected. Nothing was spent or recorded.")
        raise typer.Exit(0)
    d = _guard(
        api.record_election,
        project_id,
        stage=stage_name,
        subject=f"Runway {resolved_model} x{count}",
        model=resolved_model,
        count=count,
        resolution=resolution,
        reason="elected by the human at the monebod prompt",
        actor=ACTOR,
    )
    typer.echo(f"Elected: {d['election_id']}. Make the call in Claude with the Runway MCP connector:")
    _out(q["connector_call"])


@app.command()
def layout(
    project_id: str,
    issue: str = typer.Argument(..., help="issue JSON file"),
    name: str = "issue",
    grid: bool = typer.Option(False, "--grid", help="draw the column and baseline grid"),
) -> None:
    """Lay out and render: print PDF (bleed, crop marks), screen PDF, page PNGs."""
    data = _json_arg(issue)
    if grid and isinstance(data, dict):
        data["show_grid"] = True
    _out(_guard(api.export_pdf, project_id, data, name))


@app.command()
def qa(
    project_id: str,
    pdf: Optional[str] = None,
    offline: bool = False,
    no_vision: bool = typer.Option(False, "--no-vision"),
) -> None:
    """The anti-AI-tells gate (AP-1..AP-7); writes qa/anti_ai_tells.md."""
    r = _guard(api.qa_anti_ai_tells, project_id, pdf, vision=not no_vision, offline=offline)
    _out(r)
    raise typer.Exit(0 if r["pass"] else 1)


@app.command()
def export(project_id: str, issue: Optional[str] = None) -> None:
    """Final files. Maison projects need a passing quality gate first."""
    st = _guard(api.get_project_status, project_id)
    if st["pipeline"].startswith("maison-"):
        _out(_guard(api.maison_export, project_id, issue))
    else:
        _out(_guard(
            api.export_pdf,
            project_id,
            issue or str(api._latest_issue(api.project_dir(project_id))),
            "issue",
            ["print_pdf", "screen_pdf", "pngs", "proofs"],
        ))


@app.command()
def studio(
    project_id: Optional[str] = typer.Argument(None, help="Optional project ID to open in Monebod Studio."),
    serve: bool = typer.Option(False, "--serve", help="Run the Monebod Studio server in the foreground."),
    port: Optional[int] = typer.Option(None, "--port", help="Override server port."),
) -> None:
    """Launch Monebod Studio (Backlot live storyboard)."""
    from backlot import __main__ as backlot_cli

    if port is not None:
        os.environ["MONEBOD_PORT"] = str(port)
    if serve:
        raise typer.Exit(backlot_cli.cmd_serve(port or backlot_cli._port()))
    raise typer.Exit(backlot_cli.cmd_open(project_id))


# ---- Maison subcommands ----


@house_app.command("new")
def house_new(
    house_id: str,
    name: str = typer.Option(...),
    owner: str = typer.Option("invented", "--owner"),
    lang: list[str] = typer.Option(["en"], "--lang"),
) -> None:
    """Start a house file (owner: self, client, invented)."""
    _out(_guard(api.maison_new_house, house_id, name, brand_owner=owner, languages=lang))


@house_app.command("list")
def house_list() -> None:
    """List Maison house files."""
    _out(api.maison_list_houses())


def _maison_new(kind: str):
    def cmd(
        project_id: str,
        house: str = typer.Option(...),
        theme: str = typer.Option(...),
        title: Optional[str] = None,
    ) -> None:
        _out(_guard(api.maison_new, kind, project_id, house, theme, title, actor=ACTOR))

    cmd.__doc__ = f"Start a Maison {kind} project."
    return cmd


issue_app.command("new")(_maison_new("issue"))
series_app.command("new")(_maison_new("series"))
campaign_app.command("new")(_maison_new("campaign"))


@maison.command("stage")
def maison_stage(
    project_id: str,
    stage_name: str = typer.Argument(..., metavar="STAGE"),
    tool: Optional[str] = None,
    inputs: Optional[str] = None,
    artifacts: Optional[str] = None,
    reason: str = "",
    election_id: Optional[str] = None,
    approved: bool = typer.Option(False, "--approved"),
) -> None:
    """Run one Maison stage step."""
    _out(_guard(
        api.maison_run_stage,
        project_id,
        stage_name,
        tool=tool,
        inputs=_json_arg(inputs),
        artifacts=_json_arg(artifacts),
        reason=reason,
        actor=ACTOR,
        election_id=election_id,
        human_approved=approved,
    ))


@maison.command("critique")
def maison_critique(
    project_id: str,
    claude_scores: Optional[str] = typer.Option(None, "--claude-scores"),
    offline: bool = False,
) -> None:
    """The Maison critique gate; the scores table is written to qa/maison_critique.md."""
    r = _guard(api.maison_critique, project_id, claude_scores=claude_scores, offline=offline)
    typer.echo(Path(r["report"]).read_text(encoding="utf-8"))
    raise typer.Exit(0 if r["pass"] else 1)


@maison.command("approve-critique")
def maison_approve_critique(
    project_id: str,
    criterion: str = typer.Option(...),
    reason: str = typer.Option(..., help="your own reason, in your words"),
    critic: str = typer.Option("local"),
    pdf: Optional[str] = None,
) -> None:
    """Approve one critic's low score for the exact PDF last critiqued (you are the human)."""
    _out(_guard(
        api.approve_critique,
        project_id,
        criterion=criterion,
        critic=critic,
        reason=reason,
        pdf=pdf,
        actor=ACTOR,
    ))


@maison.command("gate")
def maison_gate(project_id: str) -> None:
    """Assemble qa/quality_gate.json."""
    r = _guard(api.quality_gate, project_id)
    _out(r)
    raise typer.Exit(0 if r["pass"] else 1)


@maison.command("export")
def maison_export_cmd(project_id: str) -> None:
    """Final files; refused unless the quality gate passes."""
    _out(_guard(api.maison_export, project_id))


# ---- Workbench shortcuts ----


@app.command()
def sprites(
    reference_image: Optional[str] = typer.Argument(None, help="Character reference image (or RPG scene with --rpg)."),
    project_id: Optional[str] = typer.Option(None, "--project", "-p", help="Optional project ID."),
    view: str = typer.Option("platformer", "--view", help="platformer, isometric, or top-down."),
    action: str = typer.Option("Jump", "--action", help="Sprite action pose label."),
    output_dir: Optional[str] = typer.Option(None, "--output-dir", "-o"),
    offline: bool = typer.Option(False, "--offline", help="Use deterministic offline fallback."),
    rpg: bool = typer.Option(False, "--rpg", help="Run image_to_2d_rpg instead of sprite_sheet_builder."),
    inputs: Optional[str] = typer.Option(None, "--inputs", help="JSON file or JSON text."),
    election_id: Optional[str] = typer.Option(None, "--election-id"),
) -> None:
    """Generate RGBA game sprite sheets (sprite_sheet_builder) or 2D RPG kits (--rpg)."""
    payload = _json_arg(inputs) or {}
    if rpg:
        if reference_image and "source_image" not in payload:
            payload["source_image"] = reference_image
        if output_dir and "output_dir" not in payload:
            payload["output_dir"] = output_dir
        if offline and "offline_fallback" not in payload:
            payload["offline_fallback"] = True
        _run_workbench("image_to_2d_rpg", payload, project_id=project_id, election_id=election_id)
        return

    if reference_image and "reference_image" not in payload:
        payload["reference_image"] = reference_image
    payload.setdefault("view", view)
    payload.setdefault("action", action)
    if output_dir and "output_dir" not in payload:
        payload["output_dir"] = output_dir
    if offline and "offline_fallback" not in payload:
        payload["offline_fallback"] = True
    _run_workbench("sprite_sheet_builder", payload, project_id=project_id, election_id=election_id)


@app.command()
def relight(
    input_path: Optional[str] = typer.Argument(None, help="Input scene image."),
    project_id: Optional[str] = typer.Option(None, "--project", "-p"),
    output_dir: Optional[str] = typer.Option(None, "--output-dir", "-o"),
    export_mp4: bool = typer.Option(False, "--mp4", help="Export sweep MP4."),
    offline: bool = typer.Option(False, "--offline", help="Force local G-buffer estimation."),
    inputs: Optional[str] = typer.Option(None, "--inputs", help="JSON file or JSON text."),
    election_id: Optional[str] = typer.Option(None, "--election-id"),
) -> None:
    """Run dynamic G-buffer / Three.js relighting (dynamic_relight_engine)."""
    payload = _json_arg(inputs) or {}
    if input_path and "input_path" not in payload:
        payload["input_path"] = input_path
    if output_dir and "output_dir" not in payload:
        payload["output_dir"] = output_dir
    if export_mp4 and "export_mp4" not in payload:
        payload["export_mp4"] = True
    if offline and "offline_fallback" not in payload:
        payload["offline_fallback"] = True
    _run_workbench("dynamic_relight_engine", payload, project_id=project_id, election_id=election_id)


@app.command("blender-film")
def blender_film(
    project_id: Optional[str] = typer.Option(None, "--project", "-p"),
    preset: str = typer.Option("badger_stationmaster", "--preset", help="badger_stationmaster or lighthouse."),
    operation: Optional[str] = typer.Option(None, "--operation", help="Optional blender_mcp_bridge operation."),
    output_dir: Optional[str] = typer.Option(None, "--output-dir", "-o"),
    frames_dir: Optional[str] = typer.Option(None, "--frames-dir"),
    start_frame: Optional[int] = typer.Option(None, "--start-frame"),
    end_frame: Optional[int] = typer.Option(None, "--end-frame"),
    fps: Optional[int] = typer.Option(None, "--fps"),
    samples: Optional[int] = typer.Option(None, "--samples"),
    assemble_mp4: Optional[bool] = typer.Option(None, "--assemble-mp4/--no-assemble-mp4"),
    inputs: Optional[str] = typer.Option(None, "--inputs", help="JSON file or JSON text."),
    election_id: Optional[str] = typer.Option(None, "--election-id"),
) -> None:
    """Run procedural Blender film rendering (or blender_mcp_bridge when --operation is set)."""
    payload = _json_arg(inputs) or {}
    if operation:
        payload.setdefault("operation", operation)
        if output_dir and "output_dir" not in payload:
            payload["output_dir"] = output_dir
        if start_frame is not None and "start_frame" not in payload:
            payload["start_frame"] = start_frame
        if end_frame is not None and "end_frame" not in payload:
            payload["end_frame"] = end_frame
        if fps is not None and "fps" not in payload:
            payload["fps"] = fps
        if assemble_mp4 is not None and "assemble_mp4" not in payload:
            payload["assemble_mp4"] = assemble_mp4
        _run_workbench("blender_mcp_bridge", payload, project_id=project_id, election_id=election_id)
        return

    payload.setdefault("preset", preset)
    if output_dir and "output_dir" not in payload:
        payload["output_dir"] = output_dir
    if frames_dir and "frames_dir" not in payload:
        payload["frames_dir"] = frames_dir
    if start_frame is not None and "start_frame" not in payload:
        payload["start_frame"] = start_frame
    if end_frame is not None and "end_frame" not in payload:
        payload["end_frame"] = end_frame
    if fps is not None and "fps" not in payload:
        payload["fps"] = fps
    if samples is not None and "samples" not in payload:
        payload["samples"] = samples
    if assemble_mp4 is not None and "assemble_mp4" not in payload:
        payload["assemble_mp4"] = assemble_mp4
    _run_workbench("blender_procedural_film", payload, project_id=project_id, election_id=election_id)


@app.command()
def biomechanics(
    input_path: Optional[str] = typer.Argument(None, help="Input gym video path (for grade_video)."),
    project_id: Optional[str] = typer.Option(None, "--project", "-p"),
    operation: str = typer.Option("grade_video", "--operation", help="grade_video, grade_telemetry, or doctor."),
    output_path: Optional[str] = typer.Option(None, "--output", "-o", help="Output annotated MP4 path."),
    json_output_path: Optional[str] = typer.Option(None, "--json-out", help="Output telemetry JSON path."),
    fps: Optional[float] = typer.Option(None, "--fps"),
    inputs: Optional[str] = typer.Option(None, "--inputs", help="JSON file or JSON text."),
    election_id: Optional[str] = typer.Option(None, "--election-id"),
) -> None:
    """Grade lifting biomechanics from video or telemetry (biomechanics_grader)."""
    payload = _json_arg(inputs) or {}
    payload.setdefault("operation", operation)
    if input_path and "input_path" not in payload:
        payload["input_path"] = input_path
    if output_path and "output_path" not in payload:
        payload["output_path"] = output_path
    if json_output_path and "json_output_path" not in payload:
        payload["json_output_path"] = json_output_path
    if fps is not None and "fps" not in payload:
        payload["fps"] = fps
    _run_workbench("biomechanics_grader", payload, project_id=project_id, election_id=election_id)


@app.command("h3-map")
def h3_map(
    project_id: Optional[str] = typer.Option(None, "--project", "-p"),
    operation: str = typer.Option("build", "--operation", help="build, classify, or gdal_commands."),
    title: Optional[str] = typer.Option(None, "--title", "-t"),
    output_dir: Optional[str] = typer.Option(None, "--output-dir", "-o"),
    h3_resolution: Optional[int] = typer.Option(None, "--res", help="H3 resolution."),
    offline_sample: bool = typer.Option(True, "--offline-sample/--no-offline-sample"),
    inputs: Optional[str] = typer.Option(None, "--inputs", help="JSON file or JSON text."),
    election_id: Optional[str] = typer.Option(None, "--election-id"),
) -> None:
    """Build H3 geospatial strategy maps and MapLibre bundles (h3_strategy_map)."""
    payload = _json_arg(inputs) or {}
    payload.setdefault("operation", operation)
    payload.setdefault("offline_sample", offline_sample)
    if title and "title" not in payload:
        payload["title"] = title
    if output_dir and "output_dir" not in payload:
        payload["output_dir"] = output_dir
    if h3_resolution is not None and "h3_resolution" not in payload:
        payload["h3_resolution"] = h3_resolution
    _run_workbench("h3_strategy_map", payload, project_id=project_id, election_id=election_id)


@web_app.command("scaffold")
def web_scaffold_cmd(
    target_dir: str = typer.Argument(..., help="Target directory for the web app."),
    project_id: Optional[str] = typer.Option(None, "--project", "-p"),
    name: Optional[str] = typer.Option(None, "--name"),
    framework: str = typer.Option("vite_react", "--framework", help="vite_react, nextjs, astro, or pwa."),
    rtl: bool = typer.Option(False, "--rtl", help="Enable RTL with Latin digits (ar-KW-u-nu-latn)."),
    locale: Optional[str] = typer.Option(None, "--locale"),
    house: Optional[str] = typer.Option(None, "--house"),
    inputs: Optional[str] = typer.Option(None, "--inputs", help="JSON file or JSON text."),
    election_id: Optional[str] = typer.Option(None, "--election-id"),
) -> None:
    """Scaffold a static/PWA web app (web_scaffold)."""
    payload = _json_arg(inputs) or {}
    payload.setdefault("project_dir", target_dir)
    payload.setdefault("framework", framework)
    if name and "name" not in payload:
        payload["name"] = name
    if rtl:
        payload.setdefault("rtl", True)
    if locale and "locale" not in payload:
        payload["locale"] = locale
    if house and "house" not in payload:
        payload["house"] = house
    _run_workbench("web_scaffold", payload, project_id=project_id, election_id=election_id)


@web_app.command("design")
def web_design_cmd(
    target_dir: str = typer.Argument(..., help="Target web app directory."),
    project_id: Optional[str] = typer.Option(None, "--project", "-p"),
    style: Optional[str] = typer.Option(None, "--style"),
    house: Optional[str] = typer.Option(None, "--house"),
    rtl: bool = typer.Option(False, "--rtl"),
    inputs: Optional[str] = typer.Option(None, "--inputs", help="JSON file or JSON text."),
    election_id: Optional[str] = typer.Option(None, "--election-id"),
) -> None:
    """Apply Monebod design tokens to a web app (web_design_bridge)."""
    payload = _json_arg(inputs) or {}
    payload.setdefault("project_dir", target_dir)
    if style and "style" not in payload:
        payload["style"] = style
    if house and "house" not in payload:
        payload["house"] = house
    if rtl:
        payload.setdefault("rtl", True)
    _run_workbench("web_design_bridge", payload, project_id=project_id, election_id=election_id)


@web_app.command("qa")
def web_qa_cmd(
    target_dir: str = typer.Argument(..., help="Target web app directory."),
    project_id: Optional[str] = typer.Option(None, "--project", "-p"),
    framework: Optional[str] = typer.Option(None, "--framework"),
    build: bool = typer.Option(True, "--build/--no-build"),
    run_playwright: bool = typer.Option(True, "--playwright/--no-playwright"),
    inputs: Optional[str] = typer.Option(None, "--inputs", help="JSON file or JSON text."),
    election_id: Optional[str] = typer.Option(None, "--election-id"),
) -> None:
    """Run web QA gate: Latin digits, RTL, zero Vercel, Playwright (web_qa_gate)."""
    payload = _json_arg(inputs) or {}
    payload.setdefault("project_dir", target_dir)
    payload.setdefault("build", build)
    payload.setdefault("run_playwright", run_playwright)
    if framework and "framework" not in payload:
        payload["framework"] = framework
    _run_workbench("web_qa_gate", payload, project_id=project_id, election_id=election_id)


@web_app.command("deploy")
def web_deploy_cmd(
    target_dir: str = typer.Argument(..., help="Target web app directory."),
    project_id: Optional[str] = typer.Option(None, "--project", "-p"),
    export_dir: Optional[str] = typer.Option(None, "--export-dir", "-o"),
    site_name: Optional[str] = typer.Option(None, "--site-name"),
    inputs: Optional[str] = typer.Option(None, "--inputs", help="JSON file or JSON text."),
    election_id: Optional[str] = typer.Option(None, "--election-id"),
) -> None:
    """Package static web deploy bundle (web_package_deploy, zero Vercel)."""
    payload = _json_arg(inputs) or {}
    payload.setdefault("project_dir", target_dir)
    if export_dir and "export_dir" not in payload:
        payload["export_dir"] = export_dir
    if site_name and "site_name" not in payload:
        payload["site_name"] = site_name
    _run_workbench("web_package_deploy", payload, project_id=project_id, election_id=election_id)


@mobile_app.command("scaffold")
def mobile_scaffold_cmd(
    target_dir: str = typer.Argument(..., help="Target directory for the mobile app."),
    project_id: Optional[str] = typer.Option(None, "--project", "-p"),
    framework: str = typer.Option("flutter", "--framework", help="flutter or expo."),
    app_name: Optional[str] = typer.Option(None, "--name"),
    rtl: bool = typer.Option(False, "--rtl", help="Enable RTL with Latin digits (ar-KW-u-nu-latn)."),
    locale: Optional[str] = typer.Option(None, "--locale"),
    offline: bool = typer.Option(False, "--offline"),
    inputs: Optional[str] = typer.Option(None, "--inputs", help="JSON file or JSON text."),
    election_id: Optional[str] = typer.Option(None, "--election-id"),
) -> None:
    """Scaffold a Flutter or Expo mobile app (mobile_scaffold)."""
    payload = _json_arg(inputs) or {}
    payload.setdefault("project_dir", target_dir)
    payload.setdefault("framework", framework)
    if app_name and "app_name" not in payload:
        payload["app_name"] = app_name
    if rtl:
        payload.setdefault("rtl", True)
    if locale and "locale" not in payload:
        payload["locale"] = locale
    if offline:
        payload.setdefault("offline", True)
    _run_workbench("mobile_scaffold", payload, project_id=project_id, election_id=election_id)


@mobile_app.command("assets")
def mobile_assets_cmd(
    target_dir: str = typer.Argument(..., help="Target mobile app directory."),
    project_id: Optional[str] = typer.Option(None, "--project", "-p"),
    source_icon: Optional[str] = typer.Option(None, "--icon"),
    app_name: Optional[str] = typer.Option(None, "--name"),
    inputs: Optional[str] = typer.Option(None, "--inputs", help="JSON file or JSON text."),
    election_id: Optional[str] = typer.Option(None, "--election-id"),
) -> None:
    """Generate mobile icons & splash assets (mobile_asset_kit)."""
    payload = _json_arg(inputs) or {}
    payload.setdefault("project_dir", target_dir)
    if source_icon and "source_icon" not in payload:
        payload["source_icon"] = source_icon
    if app_name and "app_name" not in payload:
        payload["app_name"] = app_name
    _run_workbench("mobile_asset_kit", payload, project_id=project_id, election_id=election_id)


@mobile_app.command("qa")
def mobile_qa_cmd(
    target_dir: str = typer.Argument(..., help="Target mobile app directory."),
    project_id: Optional[str] = typer.Option(None, "--project", "-p"),
    framework: Optional[str] = typer.Option(None, "--framework"),
    run_analyze: bool = typer.Option(True, "--analyze/--no-analyze"),
    run_test: bool = typer.Option(False, "--test/--no-test"),
    inputs: Optional[str] = typer.Option(None, "--inputs", help="JSON file or JSON text."),
    election_id: Optional[str] = typer.Option(None, "--election-id"),
) -> None:
    """Run mobile QA gate: analyze, Latin digits, iOS team ID, zero Vercel (mobile_qa_gate)."""
    payload = _json_arg(inputs) or {}
    payload.setdefault("project_dir", target_dir)
    payload.setdefault("run_analyze", run_analyze)
    payload.setdefault("run_test", run_test)
    if framework and "framework" not in payload:
        payload["framework"] = framework
    _run_workbench("mobile_qa_gate", payload, project_id=project_id, election_id=election_id)


@mobile_app.command("export")
def mobile_export_cmd(
    target_dir: str = typer.Argument(..., help="Target mobile app directory."),
    project_id: Optional[str] = typer.Option(None, "--project", "-p"),
    export_dir: Optional[str] = typer.Option(None, "--export-dir", "-o"),
    build_apk: bool = typer.Option(False, "--apk"),
    build_aab: bool = typer.Option(False, "--aab"),
    inputs: Optional[str] = typer.Option(None, "--inputs", help="JSON file or JSON text."),
    election_id: Optional[str] = typer.Option(None, "--election-id"),
) -> None:
    """Export mobile release package & manifests (mobile_package_export)."""
    payload = _json_arg(inputs) or {}
    payload.setdefault("project_dir", target_dir)
    if export_dir and "export_dir" not in payload:
        payload["export_dir"] = export_dir
    if build_apk:
        payload.setdefault("build_apk", True)
    if build_aab:
        payload.setdefault("build_aab", True)
    _run_workbench("mobile_package_export", payload, project_id=project_id, election_id=election_id)


@app.command()
def version() -> None:
    """Print the Monebod version and package name as JSON."""
    _out({"name": "monebod", "version": "0.2.0", "studio": "Monebod Studio"})


# ---------------------------------------------------------------- cartoon shows
@cartoon_app.command("packs")
def cartoon_packs() -> None:
    """Every style pack."""
    _out(_guard(api.cartoon_style_packs))


@cartoon_app.command("resolve")
def cartoon_resolve(pack: str, overrides: Optional[str] = typer.Option(None, "--overrides", help="JSON list, or a path to one"),
                    project_id: Optional[str] = typer.Option(None, "--project")) -> None:
    """One pack with a show's overrides, its version and sha256."""
    _out(_guard(api.cartoon_style_resolve, pack, overrides=_json_arg(overrides), project_id=project_id))


@cartoon_app.command("import")
def cartoon_import(note: str, decisions: Optional[str] = typer.Option(None, "--decisions"),
                   out: Optional[str] = typer.Option(None, "--out")) -> None:
    """Turn a short-form style note into a strict pack and list what was interpreted."""
    _out(_guard(api.cartoon_style_import, note, decisions=decisions, output_path=out))


@cartoon_app.command("gate")
def cartoon_gate(pack: str, images: list[str], sheet: Optional[list[str]] = typer.Option(None, "--sheet"),
                 measured_only: bool = typer.Option(False, "--measured-only"),
                 out: Optional[str] = typer.Option(None, "--out")) -> None:
    """Check frames against a pack; exit code 1 when any frame does not pass."""
    res = _guard(api.cartoon_style_gate, images, pack, model_sheet=sheet or None, measured_only=measured_only, output_path=out)
    _out(res)
    if not res["passed"]:
        raise typer.Exit(1)


@show_app.command("list")
def show_list() -> None:
    """Every show on this machine."""
    _out(_guard(api.cartoon_series_list))


@show_app.command("new")
def show_new(series_id: str, title: str = typer.Option(..., "--title")) -> None:
    """Create a show."""
    _out(_guard(api.cartoon_series_create, series_id, title, actor="human"))


@show_app.command("status")
def show_status(series_id: str) -> None:
    """Who is in it, what happened last, which parts exist, and what comes next."""
    _out(_guard(api.cartoon_series_status, series_id))


@show_app.command("save")
def show_save(series_id: str, name: str, data: str) -> None:
    """Save series_bible, voice_cast or season_plan (JSON, or a path to it)."""
    _out(_guard(api.cartoon_series_save, series_id, name, _json_arg(data), actor="human"))


@show_app.command("library")
def show_library(series_id: str, operation: str = typer.Argument(..., help="add, find, get, retire, stats or verify"),
                 item: Optional[str] = typer.Option(None, "--item", help="JSON, or a path to it"),
                 query: Optional[str] = typer.Option(None, "--query", help="JSON, or a path to it")) -> None:
    """The show's reusable parts; verify exits 1 when a file is missing or changed."""
    res = _guard(api.cartoon_series_library, series_id, operation, item=_json_arg(item), query=_json_arg(query))
    _out(res)
    if operation == "verify" and not res["passed"]:
        raise typer.Exit(1)


@show_app.command("facts")
def show_facts(series_id: str, before: Optional[str] = typer.Option(None, "--before", help="e.g. s01e03"),
               add: Optional[str] = typer.Option(None, "--add", help="JSON list of facts, or a path to it")) -> None:
    """The ledger, the state of the world before an episode, or new facts to append."""
    _out(_guard(api.cartoon_series_add_facts, series_id, _json_arg(add)) if add
         else _guard(api.cartoon_series_facts, series_id, before=before))


@show_app.command("canon")
def show_canon(series_id: str, episode: str) -> None:
    """Make an approved episode's facts canon."""
    _out(_guard(api.cartoon_series_make_canon, series_id, episode))


@show_app.command("link")
def show_link(series_id: str, project_id: str, episode: str,
              move_reason: Optional[str] = typer.Option(None, "--move-reason")) -> None:
    """Tie a project to the show as an episode and pin what it starts with."""
    _out(_guard(api.cartoon_series_link_episode, series_id, project_id, episode, move_reason=move_reason, actor="human"))


@show_app.command("inputs")
def show_inputs(project_id: str) -> None:
    """What a linked episode works from."""
    _out(_guard(api.cartoon_series_episode_inputs, project_id))


# ---------------------------------------------------------------- film company
@film_app.command("roster")
def film_roster(stage: Optional[str] = typer.Option(None, "--stage"),
                department: Optional[str] = typer.Option(None, "--department", "-d"),
                card: bool = typer.Option(False, "--card", help="Print the department's full role card")) -> None:
    """Divisions and departments; one department with --department, its role card with --card."""
    res = _guard(api.film_company_roster, stage=stage, department=department, include_card=card)
    if card and department:
        typer.echo(res["department"].get("card_text", ""))
        return
    _out(res)


@film_app.command("templates")
def film_templates_cmd() -> None:
    """A worked production bible and shot sheet to copy."""
    _out(api.film_templates())


@film_app.command("resolve")
def film_resolve(project_id: str) -> None:
    """Every shot with every atomic field filled, plus gaps and studio defaults."""
    _out(_guard(api.film_resolve_shots, project_id))


@film_app.command("compile")
def film_compile(project_id: str, shot: Optional[list[str]] = typer.Option(None, "--shot"),
                 aspect: Optional[str] = typer.Option(None, "--aspect")) -> None:
    """Word-for-word Flow and Runway requests per shot (spends nothing)."""
    _out(_guard(api.film_compile_shots, project_id, shot_ids=shot or None, aspect=aspect))


@film_app.command("quote")
def film_quote(project_id: str, shot_id: str, alternates: bool = typer.Option(False, "--alternates")) -> None:
    """Quote every paid request one shot needs (spends nothing)."""
    _out(_guard(api.film_quote_shot, project_id, shot_id, use_alternates=alternates))


@film_app.command("continuity")
def film_continuity(project_id: str) -> None:
    """The script supervisor's continuity report."""
    res = _guard(api.film_continuity_check, project_id)
    _out(res)
    if not res.get("passed"):
        raise typer.Exit(1)


@film_app.command("office")
def film_office(project_id: str, alternates: bool = typer.Option(False, "--alternates")) -> None:
    """Budget, shoot days, call sheets and elections owed (spends nothing)."""
    _out(_guard(api.film_production_office, project_id, include_alternates=alternates))


@film_app.command("deliverables")
def film_deliverables(project_id: str, render: bool = typer.Option(False, "--render"),
                      master: Optional[str] = typer.Option(None, "--master")) -> None:
    """Masters, cutdowns and platform versions; --render cuts them from --master."""
    _out(_guard(api.film_deliverables_plan, project_id, render=render, master_path=master))


@film_app.command("qc")
def film_qc_cmd(file: str, project_id: Optional[str] = typer.Option(None, "--project"),
                spec: Optional[str] = typer.Option(None, "--spec", help="JSON text or a path")) -> None:
    """Technical QC of a rendered file."""
    res = _guard(api.film_qc, file, project_id=project_id, spec=_json_arg(spec))
    _out(res)
    if not res.get("passed"):
        raise typer.Exit(1)


@film_app.command("animatic")
def film_animatic_cmd(project_id: str,
                      audio: Optional[str] = typer.Option(None, "--audio", help="scratch read or temp track"),
                      aspect: Optional[str] = typer.Option(None, "--aspect", help="e.g. 16:9 or 9:16"),
                      plan_only: bool = typer.Option(False, "--plan-only", help="timing plan, no render")) -> None:
    """The storyboard played back at the cut's timing (free): renders/animatic.mp4."""
    _out(_guard(api.film_animatic, project_id, audio_path=audio, aspect=aspect, plan_only=plan_only))

def main() -> None:
    app()


if __name__ == "__main__":
    main()
