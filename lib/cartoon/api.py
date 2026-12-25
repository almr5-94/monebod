"""Cartoon entry points shared by the ``monebod`` CLI, the MCP server and the Studio (via lib.studio_api).

Nothing here spends credits: packs and shows are files, and the gate runs on this machine.
"""

from __future__ import annotations

from typing import Any, Optional


def _run(name: str, inputs: dict[str, Any]) -> dict[str, Any]:
    from lib import studio_api as api

    tool = api._registry().get(name)
    if tool is None:
        raise api.StudioError(f"the {name} tool is not registered")
    r = tool.execute({k: v for k, v in inputs.items() if v is not None})
    if not r.success:
        raise api.StudioError(r.error or f"{name} failed")
    return r.data


def cartoon_style_packs() -> dict[str, Any]:
    """Every style pack: title, lane, face profile, and the settings no tool reads yet."""
    return _run("style_pack_loader", {"mode": "list"})


def cartoon_style_resolve(pack: Any, *, overrides: Optional[list[dict[str, Any]]] = None,
                          project_id: Optional[str] = None) -> dict[str, Any]:
    """The pack a show works from, with its overrides, version and sha256; saved as style_pack with a project_id."""
    data = _run("style_pack_loader", {"pack": pack, "overrides": overrides})
    if project_id:
        from lib import studio_api as api

        data["saved_to"] = api.save_artifact(project_id, "style_pack", data["pack"], actor="claude")["path"]
    return data


def cartoon_style_import(note: Any, *, decisions: Any = None, output_path: Optional[str] = None) -> dict[str, Any]:
    """Turn a short-form style note into a strict pack; lists every value it interpreted."""
    return _run("style_pack_loader", {"mode": "import", "pack": note, "decisions": decisions, "output_path": output_path})


def cartoon_style_gate(images: list[str], pack: Any, *, model_sheet: Any = None, cast_ids: Optional[list[str]] = None,
                       measured_only: bool = False, output_path: Optional[str] = None) -> dict[str, Any]:
    """Do these frames belong to the show? Each failure names its rule, the number and the limit."""
    return _run("style_gate", {"images": images, "pack": pack, "model_sheet": model_sheet, "cast_ids": cast_ids,
                               "measured_only": measured_only, "output_path": output_path})


# ---------------------------------------------------------------- shows

def _show(name: str, *args: Any, **kwargs: Any) -> Any:
    """Call lib.cartoon.series (or its ledger), turning a refusal into the studio's own."""
    from lib import studio_api as api
    from lib.cartoon import ledger, series

    try:
        return getattr(series, name)(*args, **kwargs)
    except (series.SeriesError, ledger.LedgerError) as exc:
        raise api.StudioError(str(exc)) from exc


def cartoon_series_create(series_id: str, title: str, *, actor: str = "claude") -> dict[str, Any]:
    """A new show: a cartoon-series project with an empty library and ledger."""
    return _show("create", series_id, title, actor=actor)


def cartoon_series_list() -> dict[str, Any]:
    """Every show on this machine."""
    return {"shows": _show("shows")}


def cartoon_series_status(series_id: str) -> dict[str, Any]:
    """Who is in the show, what happened last, which parts exist, the season, and the next stage."""
    return _show("status", series_id)


def cartoon_series_save(series_id: str, name: str, data: dict[str, Any], *, actor: str = "claude") -> dict[str, Any]:
    """Save the show's series_bible, voice_cast or season_plan after checking it against the rest of the show."""
    return _show("save", series_id, name, data, actor=actor)


def cartoon_series_library(series_id: str, operation: str, *, item: Optional[dict[str, Any]] = None,
                           query: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """The show's reusable parts: add, find, get, retire, stats, verify."""
    return _run("series_library", {"series_id": series_id, "operation": operation, "item": item, "query": query})


def cartoon_series_add_facts(series_id: str, facts: list[dict[str, Any]]) -> dict[str, Any]:
    """Append what happened. Facts stay proposed until their episode's compose stage is approved."""
    from lib.cartoon import ledger

    return {"added": _show("with_ledger", series_id, ledger.add, facts)}


def cartoon_series_facts(series_id: str, *, before: Optional[str] = None) -> dict[str, Any]:
    """The whole ledger, or with ``before`` the canon facts that hold when that episode opens."""
    from lib.cartoon import ledger

    if before:
        facts = _show("with_ledger", series_id, ledger.state_before, before)
        return {"series_id": series_id, "before": before, "count": len(facts), "facts": facts}
    return _show("with_ledger", series_id, ledger.artifact, series_id)


def cartoon_series_make_canon(series_id: str, episode: str) -> dict[str, Any]:
    """Turn an approved episode's proposed facts into canon. approve_stage does this by itself on compose."""
    return {"episode": episode, "made_canon": _show("make_canon", series_id, episode)}


def cartoon_series_link_episode(series_id: str, project_id: str, episode: str, *, move_reason: Optional[str] = None,
                                actor: str = "claude") -> dict[str, Any]:
    """Tie a project to a show as one episode and pin the pack, bible and voice cast it starts with."""
    return _show("link_episode", series_id, project_id, episode, move_reason=move_reason, actor=actor)


def cartoon_series_episode_inputs(project_id: str) -> dict[str, Any]:
    """An episode's pinned pack, bible and voice cast, the story so far, and what the show has changed since."""
    return _show("episode_inputs", project_id)
