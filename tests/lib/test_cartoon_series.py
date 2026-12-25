"""The show store, on a pretend show: a tea kiosk that opens only at night."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from lib import studio_api as api
from lib.cartoon import ledger
from lib.cartoon.series import CHECKS, PINNED
from tools.tool_registry import registry

SHOW = "night-kiosk"
ROOT = Path(__file__).resolve().parents[2]


def _bible(sha):
    person = {"role": "lead", "want": "to close on time", "flaw": "answers every knock", "speech": "short sentences",
              "face_profile": "two_eyes"}
    return {
        "version": "1.0", "series_id": SHOW, "title": "Night Kiosk", "logline": "A tea kiosk serves whoever is still awake.",
        "engine": "Each night someone orders a thing the kiosk has never sold.",
        "audience": {"age": "10+", "languages": ["en"]},
        "format": {"minutes": 5, "episodes_per_season": 3, "aspect": "16:9", "render_runtime": "hyperframes"},
        "style_pack": {"id": "adult-paper-topical", "sha": sha}, "continuity": "light",
        "rules": {"always": ["The kettle is on"], "never": ["Daylight"]},
        "cast": [{**person, "id": "mina", "name": "Mina", "silhouette": "round coat", "design_ref": "library/rigs/mina/v1"},
                 {**person, "id": "tuck", "name": "Tuck", "silhouette": "tall hat", "design_ref": "library/rigs/tuck/v1"}],
        "places": [{"id": "counter", "name": "The counter", "purpose": "every order happens here"}],
    }


def _voices(*cast, **extra):
    return {"version": "1.0", "series_id": SHOW, "voices": [
        {"cast_id": c, "language": "en", "tool": "piper_tts", "voice_id": "v", "direction": "dry",
         "sample": f"library/voices/{c}/en-sample.wav", "origin": "stock", "election_id": "d-009", **extra} for c in cast]}


def _season(**first):
    def ep(n, new, reused):
        return {"code": f"s01e0{n}", "title": f"Night {n}", "premise": "Someone wants soup.", "a_story": "Mina says yes",
                "place_ids": ["counter"], "cast_ids": ["mina", "tuck"], "assets_new": new, "assets_reused": reused,
                "minutes": 5, "state": "idea"}

    return {"version": "1.0", "series_id": SHOW, "season": 1,
            "episodes": [{**ep(1, ["ladle"], ["mina", "tuck"]), **first}, ep(2, ["bell"], ["mina", "tuck", "ladle"]),
                         ep(3, [], ["mina", "ladle", "bell"])]}


@pytest.fixture
def projects(tmp_path, monkeypatch):
    monkeypatch.setenv("MONEBOD_PROJECTS_DIR", str(tmp_path / "projects"))
    return tmp_path / "projects"


@pytest.fixture
def show(projects, tmp_path):
    """The show with a pack, a bible, two rigs, voices and a season."""
    api.cartoon_series_create(SHOW, "Night Kiosk")
    sha = api.cartoon_style_resolve("adult-paper-topical", project_id=SHOW)["sha256"]
    api.cartoon_series_save(SHOW, "series_bible", _bible(sha))
    for c in ("mina", "tuck"):
        rig = tmp_path / f"{c}-parts"
        rig.mkdir()
        (rig / "head.svg").write_text(f"<svg id='{c}'/>")
        (rig / "body.svg").write_text("<svg/>")
        api.cartoon_series_library(SHOW, "add", item={"id": c, "kind": "rig", "source": str(rig), "licence": "own work",
                                                      "head_angles": ["front", "side"]})
        sample = projects / SHOW / "library" / "voices" / c / "en-sample.wav"
        sample.parent.mkdir(parents=True)
        sample.write_bytes(b"RIFF" + c.encode())
    api.cartoon_series_save(SHOW, "voice_cast", _voices("mina", "tuck"))
    api.cartoon_series_save(SHOW, "season_plan", _season())
    return projects / SHOW


def _add(show_id, tmp_path, name, content, **item):
    p = tmp_path / f"{name}.svg"
    p.write_text(content)
    return api.cartoon_series_library(show_id, "add", item={"id": name, "kind": "prop", "source": str(p),
                                                            "licence": "own work", **item})


def _fact(episode, subject, text, **extra):
    return {"episode": episode, "kind": "prop", "subject": subject, "fact": text, **extra}


def _episode(code="s01e01"):
    pid = f"{SHOW}-{code}"
    api.init_project(pid, "framework-smoke", code)  # any pipeline: cartoon-episode comes later
    api.cartoon_series_link_episode(SHOW, pid, code)
    return pid


def _approve(projects, pid, stage, approved=True):
    (projects / pid / f"checkpoint_{stage}.json").write_text(json.dumps({"status": "completed", "human_approved": approved}))


# ---------------------------------------------------------------- the library

def test_thirty_items_with_five_duplicates_are_25(projects, tmp_path):
    api.cartoon_series_create(SHOW, "Night Kiosk")
    results = [_add(SHOW, tmp_path, f"prop-{n:02d}", f"<svg>{n % 25}</svg>", states=["wet"] if n == 7 else ["dry"])
               for n in range(30)]
    assert [r["id"] for r in results[25:]] == [f"prop-{n:02d}" for n in range(5)]
    assert all(r["already_here"] for r in results[25:])
    start = time.perf_counter()
    found = api.cartoon_series_library(SHOW, "find", query={"kind": "prop", "state": "wet"})
    assert time.perf_counter() - start < 1
    assert [i["id"] for i in found["items"]] == ["prop-07"]
    assert api.cartoon_series_library(SHOW, "stats")["ids"] == 25


def test_a_new_file_is_a_new_version_and_the_old_one_stays(show, tmp_path):
    first = _add(SHOW, tmp_path, "ladle", "one")
    second = _add(SHOW, tmp_path, "ladle", "two")
    assert (first["version"], second["version"]) == (1, 2)
    assert Path(first["absolute_path"]).read_text() == "one"
    get = lambda **k: api.cartoon_series_library(SHOW, "get", item={"id": "ladle", **k})["version"]  # noqa: E731
    assert (get(), get(version=1)) == (2, 1)
    api.cartoon_series_library(SHOW, "retire", item={"id": "ladle", "version": 2, "why": "too shiny"})
    assert get() == 1
    retired = api.cartoon_series_library(SHOW, "find", query={"id": "ladle", "retired": True})["items"]
    assert retired[0]["retired"]["why"] == "too shiny" and Path(retired[0]["absolute_path"]).exists()


def test_library_refusals(show, tmp_path):
    for item, words in [({"licence": " "}, "Licence is empty"), ({"id": "../out"}, "Item id"), ({"kind": "video"}, "Kind"),
                        ({"id": "mina"}, "already a rig"), ({"colour": "red"}, "not an item key")]:
        with pytest.raises(api.StudioError, match=words):
            _add(SHOW, tmp_path, "x", "<svg/>x", **item)


def test_a_changed_file_is_refused_and_named(show):
    assert api.cartoon_series_library(SHOW, "verify") == {"passed": True, "checked": 2, "missing": [], "changed": []}
    (show / "library/rigs/mina/v1/head.svg").write_text("edited")
    assert api.cartoon_series_library(SHOW, "verify")["changed"] == ["library/rigs/mina/v1"]
    with pytest.raises(api.StudioError, match="File changed since it was registered: library/rigs/mina/v1"):
        api.cartoon_series_library(SHOW, "get", item={"id": "mina"})


def test_reuse_is_measured_from_recorded_use(show, tmp_path):
    _add(SHOW, tmp_path, "bell", "ding")
    for iid, code in [("mina", "s01e01"), ("mina", "s01e02"), ("bell", "s01e02")]:
        api.cartoon_series_library(SHOW, "get", item={"id": iid, "episode": code})
    assert api.cartoon_series_library(SHOW, "stats")["episodes"] == {
        "s01e01": {"used": 1, "reused": 0, "reuse_share": 0.0}, "s01e02": {"used": 2, "reused": 1, "reuse_share": 0.5}}


# ---------------------------------------------------------------- the ledger

def test_state_before_episode_3(show):
    facts = [_fact("s01e01", f"thing-{n}", "is on the shelf") for n in range(5)]
    facts += [_fact("s01e02", f"thing-{n}", "is on the shelf") for n in range(5, 10)]
    facts += [_fact("s01e02", "thing-0", "is broken", supersedes="f0001"),
              _fact("s01e02", "thing-5", "is lost", supersedes="f0006")]
    api.cartoon_series_add_facts(SHOW, facts)
    api.cartoon_series_add_facts(SHOW, [_fact("s01e03", "thing-1", "is sold", supersedes="f0002")])
    assert api.cartoon_series_facts(SHOW, before="s01e03")["count"] == 0  # nothing is approved yet
    for code in ("s01e01", "s01e02", "s01e03"):
        ledger.make_canon(show, code)
    state = api.cartoon_series_facts(SHOW, before="s01e03")["facts"]
    assert [f["id"] for f in state] == ["f0002", "f0003", "f0004", "f0005", "f0007", "f0008", "f0009", "f0010", "f0011",
                                        "f0012"]
    assert len(api.cartoon_series_facts(SHOW, before="s01e02")["facts"]) == 5
    whole = {f["id"]: f["status"] for f in api.cartoon_series_facts(SHOW)["facts"]}
    assert [i for i, s in whole.items() if s == "superseded"] == ["f0001", "f0002", "f0006"]


def test_ledger_only_grows(show):
    api.cartoon_series_add_facts(SHOW, [_fact("s01e01", "kettle", "whistles")])
    before = ledger.path(show).read_text()
    api.cartoon_series_add_facts(SHOW, [_fact("s01e01", "kettle", "hums", supersedes="f0001")])
    ledger.make_canon(show, "s01e01")
    assert ledger.path(show).read_text().startswith(before)


def test_a_proposed_correction_does_not_hide_canon(show):
    api.cartoon_series_add_facts(SHOW, [_fact("s01e01", "kettle", "whistles")])
    ledger.make_canon(show, "s01e01")
    api.cartoon_series_add_facts(SHOW, [_fact("s01e02", "kettle", "cracked", supersedes="f0001")])
    assert [f["fact"] for f in api.cartoon_series_facts(SHOW, before="s01e03")["facts"]] == ["whistles"]
    assert [f["status"] for f in api.cartoon_series_facts(SHOW)["facts"]] == ["canon", "proposed"]


def test_ledger_refusals_write_nothing(show):
    good = _fact("s01e02", "kettle", "whistles")
    api.cartoon_series_add_facts(SHOW, [good])
    before = ledger.path(show).read_text()
    for bad, words in [({"supersedes": "f0099"}, "no fact f0099"), ({"subject": "cup", "supersedes": "f0001"}, "is about"),
                       ({"episode": "s01e01", "supersedes": "f0001"}, "happens in s01e02"), ({"episode": "3"}, "s01e03"),
                       ({"kind": "mood"}, "mood"), ({"status": "canon"}, "Leave out id and status")]:
        with pytest.raises(api.StudioError, match=words):
            api.cartoon_series_add_facts(SHOW, [good, {**good, **bad}])
    assert ledger.path(show).read_text() == before


def test_facts_become_canon_only_through_an_approved_compose(show, projects):
    pid = _episode()
    api.cartoon_series_add_facts(SHOW, [_fact("s01e01", "kettle", "whistles")])
    _approve(projects, pid, "compose", approved=False)
    with pytest.raises(api.StudioError, match="not approved"):
        api.cartoon_series_make_canon(SHOW, "s01e01")
    _approve(projects, pid, "compose")
    assert [f["status"] for f in api.cartoon_series_make_canon(SHOW, "s01e01")["made_canon"]] == ["canon"]


def test_approve_stage_makes_the_facts_canon(projects, monkeypatch):
    """The real gate: approving compose on a linked episode is enough. Other projects see no change."""
    from lib import checkpoint
    from lib.cartoon import series

    monkeypatch.setattr(checkpoint, "_enforce_stage_prerequisites", lambda *a, **k: None)
    api.cartoon_series_create(SHOW, "Night Kiosk")
    api.cartoon_series_add_facts(SHOW, [_fact("s01e01", "kettle", "whistles"), _fact("s00e00", "kiosk", "is rented")])
    for pid in ("linked", "other"):
        api.init_project(pid, "character-animation", pid)
    marker = projects / "linked" / "project.json"
    marker.write_text(json.dumps({**json.loads(marker.read_text()), "show": SHOW, "episode": "s01e01"}))
    report = {"render_report": {"version": "1.0", "outputs": []}}
    monkeypatch.setattr(checkpoint, "_validate_artifacts_for_stage", lambda *a, **k: None)
    assert "facts_made_canon" not in api.approve_stage("other", "compose", artifacts=report)
    assert api.approve_stage("linked", "script", artifacts={})["facts_made_canon"] == []
    assert api.approve_stage("linked", "compose", artifacts=report)["facts_made_canon"] == ["f0001"]
    assert api.approve_stage(SHOW, "season_plan", artifacts={})["facts_made_canon"] == ["f0002"]
    monkeypatch.setattr(series, "make_canon", lambda *a: (_ for _ in ()).throw(series.SeriesError("gone")))
    out = api.approve_stage("linked", "compose", artifacts=report)
    assert out["human_approved"] and out["ledger_problem"] == "gone"


# ---------------------------------------------------------------- the show's documents

def test_documents_must_agree_with_the_show(show):
    sha = json.loads((show / "artifacts/series_bible.json").read_text())["style_pack"]["sha"]
    bible = _bible(sha)
    twice = copy.deepcopy(bible)
    twice["cast"][1]["id"] = "mina"
    face = copy.deepcopy(bible)
    face["cast"][0]["face_profile"] = "smiley"
    clone = _voices("mina", origin="consented_clone")
    late = _season()
    late["episodes"].reverse()
    for name, data, words in [
        ("series_bible", twice, "listed twice: mina"), ("series_bible", face, "smiley is not a face profile"),
        ("series_bible", _bible("ab12"), sha), ("series_bible", {**bible, "series_id": "other"}, "belongs to other"),
        ("series_bible", {**bible, "mood": "x"}, "mood"),
        ("voice_cast", clone, "no consent_ref"), ("voice_cast", _voices("ghost"), "ghost is not in the cast"),
        ("voice_cast", _voices("mina", sample="library/none.wav"), "no sample"),
        ("voice_cast", _voices("mina", language="ar"), "ar is not a language"),
        ("season_plan", _season(assets_reused=["bell"]), "s01e01: bell is not in the library"),
        ("season_plan", _season(needs_facts=["f0100"]), "f0100 is not a fact"),
        ("season_plan", _season(place_ids=["moon"]), "moon is not a place"), ("season_plan", late, "story order"),
        ("season_plan", _season(code="s02e01"), "start with s01"), ("style_pack", {}, "not one of"),
    ]:
        with pytest.raises(api.StudioError, match=words):
            api.cartoon_series_save(SHOW, name, data)
    assert set(CHECKS) == {"series_bible", "voice_cast", "season_plan"}


def test_planned_reuse_is_reported_against_the_pack(show):
    rows = api.cartoon_series_save(SHOW, "season_plan", _season())["planned_reuse"]
    target = json.loads((show / "artifacts/style_pack.json").read_text())["reuse_target"]
    assert [(r["reuse_share"], r["meets_target"]) for r in rows] == [
        (0.667, None), (0.75, 0.75 >= target), (1.0, True)]


def test_create_never_touches_an_existing_project(projects):
    api.init_project("a-film", "character-animation", "A film")
    with pytest.raises(api.StudioError, match="already exists"):
        api.cartoon_series_create("a-film", "x")
    with pytest.raises(api.StudioError, match="not a show"):
        api.cartoon_series_status("a-film")
    with pytest.raises(api.StudioError, match="Show id"):
        api.cartoon_series_create("../x", "x")


# ---------------------------------------------------------------- episodes

def test_a_changed_bible_leaves_a_pinned_episode_alone(show):
    pid = _episode()
    before = api.cartoon_series_episode_inputs(pid)
    bible = {**before["series_bible"], "logline": "The kiosk moves to the harbour."}
    api.cartoon_series_save(SHOW, "series_bible", bible)
    assert not api.cartoon_series_link_episode(SHOW, pid, "s01e01")["moved"]
    after = api.cartoon_series_episode_inputs(pid)
    assert after.pop("show_has_newer") == ["series_bible"] and before.pop("show_has_newer") == []
    assert after == before
    assert api.cartoon_series_link_episode(SHOW, pid, "s01e01", move_reason="owner wants the harbour")["moved"]
    moved = api.cartoon_series_episode_inputs(pid)
    assert moved["series_bible"] == bible and moved["show_has_newer"] == []
    assert len(list((show.parent / pid / "show").iterdir())) == len(PINNED) + 1  # the first bible is still there


def test_a_tampered_pin_is_refused(show, projects):
    pid = _episode()
    p = next((projects / pid / "show").glob("series_bible.*"))
    p.write_text(p.read_text().replace("tea kiosk", "coffee kiosk"))
    with pytest.raises(api.StudioError, match="missing or was edited"):
        api.cartoon_series_episode_inputs(pid)


def test_one_project_per_episode_and_one_show_per_project(show):
    pid = _episode()
    api.init_project("second", "framework-smoke", "x")
    with pytest.raises(api.StudioError, match=f"s01e01 is already {pid}"):
        api.cartoon_series_link_episode(SHOW, "second", "s01e01")
    with pytest.raises(api.StudioError, match="is already night-kiosk s01e01"):
        api.cartoon_series_link_episode(SHOW, pid, "s01e02")


# ---------------------------------------------------------------- a fresh session

def test_a_new_process_knows_the_show_from_disk(show, projects):
    pid = _episode()
    api.cartoon_series_add_facts(SHOW, [_fact("s01e01", "kettle", "has a crack"), _fact("s01e02", "bell", "rings twice")])
    _approve(projects, pid, "compose")
    api.cartoon_series_make_canon(SHOW, "s01e01")
    run = subprocess.run([sys.executable, "-m", "cli.monebod", "cartoon", "show", "status", SHOW], cwd=ROOT,
                         capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout.splitlines()[-1])
    assert [(c["name"], c["has_voice"]) for c in out["cast"]] == [("Mina", True), ("Tuck", True)]
    assert out["last_episode"]["episode"] == "s01e01"
    assert [f["fact"] for f in out["last_episode"]["facts"]] == ["has a crack"]
    assert [f["fact"] for f in out["facts_waiting_for_approval"]] == ["rings twice"]
    assert [r["id"] for r in out["library"]["rig"]] == ["mina", "tuck"]
    assert out["season"]["episodes"][0]["project_id"] == pid


def test_mcp_and_cli_expose_the_same_store(show):
    import asyncio

    from typer.testing import CliRunner

    from cli.monebod import app
    from mcp_server.monebod_mcp import mcp

    names = {t.name for t in asyncio.run(mcp.list_tools())}
    wanted = {n for n in dir(api) if n.startswith("cartoon_series_")}
    assert len(wanted) == 10 and wanted <= names
    bad = CliRunner().invoke(app, ["cartoon", "show", "facts", SHOW, "--before", "3"])
    assert bad.exit_code == 2
    registry.ensure_discovered()
    assert registry.get("series_library") is not None
