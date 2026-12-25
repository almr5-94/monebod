"""Where a cartoon show lives, and how an episode reads it.

``projects/<show>/`` is an ordinary project of type ``cartoon-series``: ``artifacts/`` (style pack, bible, voice cast,
season plan), ``library/`` and ``ledger/``. An episode is a project of its own. Linking it writes ``show``, ``episode``
and ``pins`` into its ``project.json`` and copies the pack, bible and voice cast it starts with into its ``show/``
folder, so a later change to the show cannot reach it until someone moves it.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Optional

from lib.cartoon import ledger, library, style
from schemas.artifacts import load_schema, validate_artifact

PIPELINE = "cartoon-series"
SHOW_ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
PINNED = ("style_pack", "series_bible", "voice_cast")
SAVED = ("series_bible", "voice_cast", "season_plan")
APPROVAL_STAGE = {PIPELINE: "season_plan"}  # facts of any other project wait for its compose stage


class SeriesError(ValueError):
    """The show store refuses; the message names the thing to fix."""


def _api():
    from lib import studio_api

    return studio_api


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _marker(project_id: str) -> dict[str, Any]:
    return _json(_api().project_dir(project_id) / "project.json")


def show_dir(series_id: str) -> Path:
    pd = _api().project_dir(series_id)
    kind = _json(pd / "project.json").get("pipeline_type")
    if kind != PIPELINE:
        raise SeriesError(f"{series_id} is a {kind} project, not a show")
    return pd


def create(series_id: str, title: str, *, actor: str = "claude") -> dict[str, Any]:
    if not SHOW_ID.fullmatch(series_id):
        raise SeriesError(f"Show id {series_id!r}: use lowercase letters and digits joined by -")
    if (_api().projects_dir() / series_id).exists():
        raise SeriesError(f"projects/{series_id} already exists")
    out = _api().init_project(series_id, PIPELINE, title, actor=actor)
    pd = Path(out["project_dir"])
    for folder in library.FOLDERS.values():
        (pd / "library" / folder).mkdir(parents=True)
    (pd / "ledger").mkdir()
    return out


def _projects() -> list[tuple[str, dict[str, Any]]]:
    out = []
    for p in sorted(_api().projects_dir().glob("*/project.json")):
        try:
            out.append((p.parent.name, _json(p)))
        except (OSError, json.JSONDecodeError):
            continue  # another project's broken marker is not this show's problem
    return out


def shows() -> list[dict[str, Any]]:
    return [{"series_id": pid, "title": m.get("title")} for pid, m in _projects() if m.get("pipeline_type") == PIPELINE]


def episodes(series_id: str) -> dict[str, str]:
    """{episode code: project id} for every project linked to the show, in story order."""
    linked = {m["episode"]: pid for pid, m in _projects() if m.get("show") == series_id}
    return dict(sorted(linked.items(), key=lambda kv: ledger.order(kv[0])))


# ---------------------------------------------------------------- the show's own documents

def _read(series_id: str, name: str) -> Optional[dict[str, Any]]:
    p = show_dir(series_id) / "artifacts" / f"{name}.json"
    return _json(p) if p.exists() else None


def _need(series_id: str, name: str) -> dict[str, Any]:
    data = _read(series_id, name)
    if data is None:
        raise SeriesError(f"{series_id} has no {name} yet")
    return data


def _once(ids: list[Any], what: str) -> None:
    twice = [str(i) for i, n in Counter(ids).items() if n > 1]
    if twice:
        raise SeriesError(f"{what} listed twice: {', '.join(twice)}")


def _known(used: list[str], known: set[str], where: str, what: str) -> None:
    missing = sorted(set(used) - known)
    if missing:
        raise SeriesError(f"{where}: {', '.join(missing)} is not {what}")


def _check_bible(series_id: str, data: dict[str, Any]) -> None:
    for block in ("cast", "places", "props", "gags"):
        _once([x["id"] for x in data.get(block, [])], f"{block} id")
    faces = set(load_schema("style_pack")["properties"]["eyes"]["properties"]["profile"]["enum"])
    for c in data["cast"]:
        _known([c["face_profile"]], faces, c["id"], f"a face profile ({', '.join(sorted(faces))})")
    _known([p["owner"] for p in data.get("props", []) if p.get("owner")], {c["id"] for c in data["cast"]},
           "Prop owner", "in the cast")
    pack = _need(series_id, "style_pack")
    if (data["style_pack"]["id"], data["style_pack"]["sha"]) != (pack["id"], style.pack_sha256(pack)):
        raise SeriesError(f"The bible must name the show's saved pack: id {pack['id']}, sha {style.pack_sha256(pack)}")


def _check_voices(series_id: str, data: dict[str, Any]) -> None:
    bible = _need(series_id, "series_bible")
    _once([(v["cast_id"], v["language"]) for v in data["voices"]], "Voice")
    for v in data["voices"]:
        _known([v["cast_id"]], {c["id"] for c in bible["cast"]}, "Voice", "in the cast")
        _known([v["language"]], set(bible["audience"]["languages"]), f"Voice of {v['cast_id']}", "a language of the show")
        if v["origin"] == "consented_clone" and not v.get("consent_ref"):
            raise SeriesError(f"The voice of {v['cast_id']} is a clone with no consent_ref")
        if not (show_dir(series_id) / v["sample"]).is_file():
            raise SeriesError(f"The voice of {v['cast_id']} has no sample at {v['sample']}")


def _check_season(series_id: str, data: dict[str, Any]) -> None:
    bible = _need(series_id, "series_bible")
    codes = [e["code"] for e in data["episodes"]]
    _once(codes, "Episode")
    if any(ledger.order(c)[0] != data["season"] for c in codes):
        raise SeriesError(f"Every episode code must start with s{data['season']:02d}")
    if codes != sorted(codes, key=ledger.order):
        raise SeriesError("List the episodes in story order")
    pd = show_dir(series_id)
    have = {i["id"] for i in library.load(pd)["items"]}
    facts = {f["id"] for f in ledger.facts(pd)}
    for e in data["episodes"]:
        _known(e["cast_ids"], {c["id"] for c in bible["cast"]}, e["code"], "in the cast")
        _known(e["place_ids"], {p["id"] for p in bible["places"]}, e["code"], "a place of the show")
        _known(e["assets_reused"], have, e["code"], "in the library or made for an earlier episode")
        _known(e.get("needs_facts", []), facts, e["code"], "a fact in the ledger")
        have |= set(e["assets_new"])


CHECKS = {"series_bible": _check_bible, "voice_cast": _check_voices, "season_plan": _check_season}


def check(series_id: str, name: str, data: dict[str, Any]) -> None:
    """Refuse a document whose shape is wrong, or that names something the show does not have."""
    try:
        validate_artifact(name, data)
    except Exception as exc:
        raise SeriesError(f"{name}: {getattr(exc, 'message', exc)}") from exc
    if name in CHECKS:
        if data["series_id"] != series_id:
            raise SeriesError(f"This {name} belongs to {data['series_id']}, not {series_id}")
        CHECKS[name](series_id, data)


def planned_reuse(series_id: str, plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Per episode, the share of its assets that already exist. The pack's target counts from episode 2."""
    target = _need(series_id, "style_pack")["reuse_target"]
    out = []
    for e in plan["episodes"]:
        total = len(e["assets_new"]) + len(e["assets_reused"])
        share = round(len(e["assets_reused"]) / total, 3) if total else 1.0
        out.append({"episode": e["code"], "new": len(e["assets_new"]), "reused": len(e["assets_reused"]),
                    "reuse_share": share, "target": target,
                    "meets_target": None if ledger.order(e["code"])[1] == 1 else share >= target})
    return out


def save(series_id: str, name: str, data: dict[str, Any], *, actor: str = "claude") -> dict[str, Any]:
    if name not in SAVED:
        raise SeriesError(f"{name} is not one of {', '.join(SAVED)}")
    check(series_id, name, data)
    out = _api().save_artifact(series_id, name, data, stage="voice_casting" if name == "voice_cast" else name, actor=actor)
    out["sha256"] = style.pack_sha256(data)
    if name == "season_plan":
        out["planned_reuse"] = planned_reuse(series_id, data)
    return out


# ---------------------------------------------------------------- an episode and its show

def _pins_now(series_id: str) -> dict[str, dict[str, Any]]:
    docs = {name: _need(series_id, name) for name in PINNED}
    for name, data in docs.items():
        check(series_id, name, data)
    return docs


def link_episode(series_id: str, project_id: str, code: str, *, move_reason: Optional[str] = None,
                 actor: str = "claude") -> dict[str, Any]:
    """Tie a project to the show as episode ``code`` and pin the pack, bible and voice cast as they are now.

    Linking again changes nothing unless ``move_reason`` says why the episode should take the show's current versions.
    """
    show_dir(series_id)
    if ledger.order(code)[1] == 0:
        raise SeriesError(f"{code} is not an episode")
    pd = _api().project_dir(project_id)
    marker = _marker(project_id)
    if marker.get("pipeline_type") == PIPELINE:
        raise SeriesError(f"{project_id} is a show, not an episode")
    if marker.get("show") and (marker["show"], marker["episode"]) != (series_id, code):
        raise SeriesError(f"{project_id} is already {marker['show']} {marker['episode']}")
    if episodes(series_id).get(code, project_id) != project_id:
        raise SeriesError(f"{code} is already {episodes(series_id)[code]}")
    if marker.get("pins") and not str(move_reason or "").strip():
        return {"project_id": project_id, "show": series_id, "episode": code, "pins": marker["pins"], "moved": False}
    docs = _pins_now(series_id)
    pins = {name: style.pack_sha256(data) for name, data in docs.items()}
    (pd / "show").mkdir(exist_ok=True)
    for name, data in docs.items():
        _pinned_path(pd, name, pins[name]).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    moved = bool(marker.get("pins")) and marker["pins"] != pins
    marker.update({"show": series_id, "episode": code, "pins": pins})
    (pd / "project.json").write_text(json.dumps(marker, indent=2, ensure_ascii=False), encoding="utf-8")
    from lib import decision_log

    decision_log.record(pd, stage="init", category="stage_run", subject=f"pin {series_id} for {code}",
                        options=[{"option_id": "current", "label": "the show as it is now", "score": 1,
                                  "reason": move_reason or "the episode starts here"}],
                        selected="current", reason=move_reason or "an episode keeps the show it started with", actor=actor)
    return {"project_id": project_id, "show": series_id, "episode": code, "pins": pins, "moved": moved}


def _pinned_path(pd: Path, name: str, sha: str) -> Path:
    return pd / "show" / f"{name}.{sha[:12]}.json"


def episode_inputs(project_id: str) -> dict[str, Any]:
    """What an episode works from: its pinned documents, the story so far, and what the show has changed since."""
    marker = _marker(project_id)
    if not marker.get("show"):
        raise SeriesError(f"{project_id} is not linked to a show")
    pd = _api().project_dir(project_id)
    docs = {}
    for name, sha in marker["pins"].items():
        p = _pinned_path(pd, name, sha)
        docs[name] = _json(p) if p.exists() else None
        if docs[name] is None or style.pack_sha256(docs[name]) != sha:
            raise SeriesError(f"The pinned {name} of {project_id} is missing or was edited: {p}")
    now = {name: _read(marker["show"], name) for name in PINNED}
    return {"show": marker["show"], "episode": marker["episode"], "pins": marker["pins"], **docs,
            "facts": ledger.state_before(show_dir(marker["show"]), marker["episode"]),
            "show_has_newer": [n for n in PINNED if now[n] is None or style.pack_sha256(now[n]) != marker["pins"][n]]}


# ---------------------------------------------------------------- the story so far

def with_ledger(series_id: str, operation: Callable[..., Any], *args: Any) -> Any:
    return operation(show_dir(series_id), *args)


def _approved(project_id: str, stage: str) -> bool:
    p = _api().project_dir(project_id) / f"checkpoint_{stage}.json"
    cp = _json(p) if p.exists() else {}
    return cp.get("status") == "completed" and cp.get("human_approved") is True


def make_canon(series_id: str, code: str) -> list[dict[str, Any]]:
    """The episode's proposed facts become canon, once its compose stage has been approved by a person."""
    pd = show_dir(series_id)
    if code == ledger.BEFORE_THE_SHOW:
        project, stage = series_id, APPROVAL_STAGE[PIPELINE]
    else:
        project, stage = episodes(series_id).get(code), "compose"
        if project is None:
            raise SeriesError(f"No project is linked to {series_id} as {code}")
    if not _approved(project, stage):
        raise SeriesError(f"The {stage} stage of {project} is not approved, so its facts stay proposed")
    return ledger.make_canon(pd, code)


def on_stage_approved(project_id: str, stage: str) -> list[dict[str, Any]]:
    """Called after any stage is approved; does nothing for a project that is neither a show nor an episode of one."""
    marker = _marker(project_id)
    if marker.get("pipeline_type") == PIPELINE:
        return make_canon(project_id, ledger.BEFORE_THE_SHOW) if stage == APPROVAL_STAGE[PIPELINE] else []
    if marker.get("show") and stage == "compose":
        return make_canon(marker["show"], marker["episode"])
    return []


def status(series_id: str) -> dict[str, Any]:
    """Everything a new session needs to know about the show, read from disk."""
    pd = show_dir(series_id)
    bible, plan, voices = (_read(series_id, n) for n in ("series_bible", "season_plan", "voice_cast"))
    pack = _read(series_id, "style_pack")
    facts = ledger.facts(pd)
    linked = episodes(series_id)
    canon = [f for f in facts if f["status"] == "canon" and f["episode"] != ledger.BEFORE_THE_SHOW]
    last = max((f["episode"] for f in canon), key=ledger.order, default=None)
    parts = [i for i in library.load(pd)["items"] if "retired" not in i]
    speaking = {v["cast_id"] for v in (voices or {}).get("voices", [])}
    stages = _api().get_project_status(series_id)
    return {
        "series_id": series_id, "title": stages["title"], "next_stage": stages["next_stage"],
        "logline": (bible or {}).get("logline"), "engine": (bible or {}).get("engine"),
        "style_pack": pack and {"id": pack["id"], "sha256": style.pack_sha256(pack)},
        "render_runtime": (bible or {}).get("format", {}).get("render_runtime"),
        "cast": [{"id": c["id"], "name": c["name"], "role": c["role"], "want": c["want"], "flaw": c["flaw"],
                  "has_voice": c["id"] in speaking} for c in (bible or {}).get("cast", [])],
        "last_episode": last and {"episode": last, "facts": [f for f in canon if f["episode"] == last]},
        "facts_waiting_for_approval": [f for f in facts if f["status"] == "proposed"],
        "facts": dict(Counter(f["status"] for f in facts)),
        "library": {kind: [{"id": i["id"], "version": i["version"], "states": i["states"], "head_angles": i["head_angles"]}
                           for i in parts if i["kind"] == kind] for kind in library.FOLDERS},
        "season": plan and {"season": plan["season"], "episodes": [
            {"code": e["code"], "title": e["title"], "state": e["state"], "project_id": linked.get(e["code"])}
            for e in plan["episodes"]]},
        "linked_episodes": linked,
    }
