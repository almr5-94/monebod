"""HTTP routes behind the Studio's Film Company desk (/api/film/*).

Every route runs against the film company fixtures in a temporary projects folder. GET routes must only read;
quoting must spend nothing; QC must refuse files outside the project; the built Studio bundle must carry the desk.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backlot import server as server_mod
from lib import studio_api as api
from lib.film_company import roster as roster_mod

REPO_ROOT = Path(__file__).resolve().parents[2]
FIX = REPO_ROOT / "tests" / "fixtures" / "film_company"
PID = "first-light"


@pytest.fixture()
def projects_root(tmp_path, monkeypatch):
    root = tmp_path / "projects"
    root.mkdir()
    monkeypatch.setenv("OPENMONTAGE_PROJECTS_DIR", str(root))
    monkeypatch.setattr(server_mod, "_summary_cache", {})
    monkeypatch.setattr(server_mod, "_summary_cache_root", None)
    return root


@pytest.fixture()
def client(projects_root, monkeypatch):
    async def no_watch():
        return None

    monkeypatch.setattr(server_mod, "_watch_projects", no_watch)
    with TestClient(server_mod.create_app()) as c:
        yield c


@pytest.fixture()
def film_project(projects_root):
    api.init_project(PID, "cinematic", "First Light")
    api.save_artifact(PID, "production_bible", json.loads((FIX / "bible.json").read_text(encoding="utf-8")), stage="bible")
    api.save_artifact(PID, "shot_specs", json.loads((FIX / "shot_specs.json").read_text(encoding="utf-8")), stage="storyboard")
    return projects_root / PID


@pytest.fixture()
def small_roster(tmp_path, monkeypatch):
    """A two-division, three-department roster with one role card, so the test owns its data."""
    repo = tmp_path / "repo"
    (repo / "skills" / "studio" / "departments").mkdir(parents=True)
    (repo / "skills" / "studio" / "departments" / "director.md").write_text(
        "# Director\n\nOwns the **shot list**.\n\n- [ ] every shot has a beat\n", encoding="utf-8"
    )
    roster_file = repo / "skills" / "studio" / "roster.yaml"
    roster_file.write_text(
        "version: '1.0'\n"
        "divisions:\n"
        "  - {id: development, name: Development}\n"
        "  - {id: production, name: Production}\n"
        "departments:\n"
        "  - {id: producer, name: Producer, division: development, stages: [brief, production_office],"
        " card: skills/studio/departments/producer.md}\n"
        "  - {id: director, name: Director, division: production, stages: [storyboard, shoot],"
        " card: skills/studio/departments/director.md, owns: [shot_specs]}\n"
        "  - {id: gaffer, name: Gaffer, division: production, stages: [shoot],"
        " card: skills/studio/departments/gaffer.md}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(roster_mod, "REPO_ROOT", repo)
    monkeypatch.setattr(roster_mod, "ROSTER", roster_file)
    return roster_file


def _artifact_names(project_dir: Path) -> set[str]:
    return {p.name for p in (project_dir / "artifacts").glob("*.json")}


# ---------------------------------------------------------------- the company


def test_roster_lists_divisions_departments_and_filters_by_stage(client, small_roster):
    r = client.get("/api/film/roster")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["installed"] is True
    assert [d["id"] for d in body["divisions"]] == ["development", "production"]
    assert body["count"] == 3

    shoot = client.get("/api/film/roster", params={"stage": "shoot"}).json()
    assert {d["id"] for d in shoot["departments"]} == {"director", "gaffer"}


def test_roster_department_returns_its_role_card(client, small_roster):
    r = client.get("/api/film/roster/director")
    assert r.status_code == 200, r.text
    dept = r.json()["department"]
    assert dept["name"] == "Director"
    assert "Owns the **shot list**." in dept["card_text"]

    missing = client.get("/api/film/roster/nobody")
    assert missing.status_code == 404
    assert "no department 'nobody'" in missing.json()["detail"]

    no_card = client.get("/api/film/roster/gaffer")
    assert no_card.status_code == 404


def test_roster_not_installed_is_a_calm_state_not_an_error(client, tmp_path, monkeypatch):
    monkeypatch.setattr(roster_mod, "ROSTER", tmp_path / "missing" / "roster.yaml")
    r = client.get("/api/film/roster")
    assert r.status_code == 200
    body = r.json()
    assert body["installed"] is False and body["departments"] == []
    assert "roster is missing" in body["reason"]


def test_templates_are_the_worked_example(client):
    r = client.get("/api/film/templates")
    assert r.status_code == 200
    assert {"production_bible", "shot_specs"} <= set(r.json())


# ---------------------------------------------------------------- reading the film


def test_bible_resolve_compile_continuity_office_only_read(client, film_project):
    before = _artifact_names(film_project)

    bible = client.get(f"/api/film/{PID}/bible").json()
    assert bible["bible"]["title"] == "Lantern Tea - First Light"
    assert bible["has_shot_specs"] is True
    assert bible["files"]["assets/cast/maryam_front.png"] is None  # referenced, not on disk yet

    resolved = client.get(f"/api/film/{PID}/resolve").json()
    assert [s["id"] for s in resolved["shots"]] == ["s01", "s02", "s03", "s04", "s05", "s06"]
    s01 = resolved["shots"][0]
    assert s01["_report"]["provenance"]["camera.shot_size"] == "shot"
    assert set(s01["_report"]["provenance"].values()) <= {"shot", "scene", "location", "bible", "studio_default", "derived"}
    assert resolved["summary"]["atomic_gaps"]["s04"] == ["blocking.maryam.intensity"]
    assert resolved["keyframes"] == {}

    compiled = client.get(f"/api/film/{PID}/compile").json()
    c01 = compiled["shots"][0]
    assert c01["prompts"]["keyframe"] and c01["prompts"]["video"]
    assert [r["purpose"] for r in c01["requests"]] == ["keyframe", "video"]
    assert c01["alternates"][0]["provider"] == "runway_mcp"
    only = client.get(f"/api/film/{PID}/compile", params={"shot_ids": "s04"}).json()
    assert [s["shot_id"] for s in only["shots"]] == ["s04"]

    cont = client.get(f"/api/film/{PID}/continuity").json()
    assert cont["passed"] is True
    assert any(f["rule"] == "wardrobe_continuity" and f["shots"] == ["s04", "s05"] for f in cont["findings"])

    office = client.get(f"/api/film/{PID}/office").json()
    assert office["budget"]["within_ceiling"] is True
    assert office["budget"]["ceiling"] == {"flow_credits": 300, "runway_credits": 100, "usd": 5}
    assert office["schedule"]["days"] and office["call_sheets"] and office["elections_needed"]
    with_alts = client.get(f"/api/film/{PID}/office", params={"include_alternates": "true"}).json()
    assert with_alts["budget"]["totals"]["runway_credits"] > office["budget"]["totals"]["runway_credits"]

    assert _artifact_names(film_project) == before  # opening the desk never writes artifacts


def test_resolve_links_a_keyframe_that_is_on_disk(client, film_project):
    frame = film_project / "assets" / "keyframes" / "s02.png"
    frame.parent.mkdir(parents=True)
    frame.write_bytes(b"\x89PNG\r\n\x1a\n")
    body = client.get(f"/api/film/{PID}/resolve").json()
    assert body["keyframes"]["s02"].startswith(f"/preview/{PID}/assets/keyframes/s02.png")
    assert client.get(body["keyframes"]["s02"]).status_code == 200


def test_resolve_links_the_newest_storyboard_frame(client, film_project):
    board = film_project / "assets" / "storyboard"
    board.mkdir(parents=True)
    for name in ("s03_v1.png", "s03_v2.png", "s030_v9.png"):
        (board / name).write_bytes(b"\x89PNG\r\n\x1a\n")
    body = client.get(f"/api/film/{PID}/resolve").json()
    assert set(body["storyboard"]) == {"s03"}
    assert body["storyboard"]["s03"].startswith(f"/preview/{PID}/assets/storyboard/s03_v2.png")
    assert client.get(body["storyboard"]["s03"]).status_code == 200


def test_deliverables_plans_without_saving(client, film_project):
    r = client.get(f"/api/film/{PID}/deliverables")
    assert r.status_code == 200, r.text
    plan = r.json()
    assert plan["source"] == "planned"
    assert plan["deliverables"] and plan["counts"]["master"] >= 1
    assert "deliverables_plan.json" not in _artifact_names(film_project)


def test_deliverables_fall_back_to_the_saved_plan(client, film_project, monkeypatch):
    saved = {"version": "1.0", "deliverables": [{"id": "master_16x9", "platform": "generic", "aspect_ratio": "16:9"}]}
    (film_project / "artifacts" / "deliverables_plan.json").write_text(json.dumps(saved), encoding="utf-8")

    def refuse(*_a, **_k):
        raise api.StudioError("the deliverables_planner tool is not registered")

    monkeypatch.setattr(api, "film_deliverables_plan", refuse)
    body = client.get(f"/api/film/{PID}/deliverables").json()
    assert body["source"] == "saved" and body["deliverables"][0]["id"] == "master_16x9"
    assert "not registered" in body["planner_note"]


def test_missing_bible_gives_the_reason_not_a_500(client, projects_root):
    api.init_project("no-bible", "cinematic", "No Bible")
    for path in ("bible", "resolve", "compile", "continuity", "office", "deliverables", "animatic"):
        r = client.get(f"/api/film/no-bible/{path}")
        assert r.status_code == 400, (path, r.status_code, r.text)
        assert "no production_bible yet" in r.json()["detail"], path
    q = client.post("/api/film/no-bible/quote/s01", json={})
    assert q.status_code == 400 and "production_bible" in q.json()["detail"]

    unknown = client.get("/api/film/nobody-here/resolve")
    assert unknown.status_code == 404
    assert "unknown project" in unknown.json()["detail"]


# ---------------------------------------------------------------- quoting spends nothing


def test_quote_returns_quotes_and_the_question_for_the_human(client, film_project):
    r = client.post(f"/api/film/{PID}/quote/s01", json={})
    assert r.status_code == 200, r.text
    body = r.json()
    keyframe, video = body["quotes"]
    assert keyframe["purpose"] == "keyframe" and keyframe["quote"]["credits"] == 0
    assert video["purpose"] == "video" and video["quote"]["credits"] == 20
    assert video["status"] == "awaiting_election" and video["needs_first"]
    assert body["ask_human"].count("?") == 2

    no_body = client.post(f"/api/film/{PID}/quote/s01")
    assert no_body.status_code == 200

    alts = client.post(f"/api/film/{PID}/quote/s01", json={"use_alternates": True}).json()
    assert [q["quote"]["provider"] for q in alts["quotes"]] == ["runway_mcp"]

    bad = client.post(f"/api/film/{PID}/quote/s99", json={})
    assert bad.status_code == 400 and "no shot 's99'" in bad.json()["detail"]


# ---------------------------------------------------------------- QC and the animatic


def test_qc_refuses_files_outside_the_project(client, film_project, projects_root, tmp_path):
    outside = tmp_path / "elsewhere.mp4"
    outside.write_bytes(b"not a video")
    api.init_project("other", "cinematic", "Other")
    for raw in (str(outside), "../other/project.json", "/etc/hostname"):
        r = client.post(f"/api/film/{PID}/qc", json={"file": raw})
        assert r.status_code == 403, (raw, r.text)
        assert "inside this project's folder" in r.json()["detail"]

    missing = client.post(f"/api/film/{PID}/qc", json={"file": "renders/none.mp4"})
    assert missing.status_code == 404
    empty = client.post(f"/api/film/{PID}/qc", json={"file": "  "})
    assert empty.status_code == 400

    latest = client.get(f"/api/film/{PID}/qc").json()
    assert latest["report"] is None and latest["renders"] == []


def test_animatic_renders_is_served_and_qc_checks_it(client, film_project):
    plan = client.get(f"/api/film/{PID}/animatic").json()
    assert plan["total_duration_s"] == 22.5 and len(plan["segments"]) == 6
    assert plan["video"] is None

    r = client.post(f"/api/film/{PID}/animatic", json={})
    assert r.status_code == 200, r.text
    video = r.json()["video"]
    assert video["rel_path"] == "renders/animatic.mp4"
    served = client.get(video["url"])
    assert served.status_code == 200 and served.headers["content-type"] == "video/mp4"
    assert client.get(f"/api/film/{PID}/animatic").json()["video"]["rel_path"] == "renders/animatic.mp4"

    qc = client.post(f"/api/film/{PID}/qc", json={"file": "renders/animatic.mp4"})
    assert qc.status_code == 200, qc.text
    report = qc.json()
    assert report["checks"] and isinstance(report["passed"], bool)
    latest = client.get(f"/api/film/{PID}/qc").json()
    assert latest["report"]["checks"] and "renders/animatic.mp4" in latest["renders"]


def test_animatic_refuses_an_audio_track_outside_the_project(client, film_project, tmp_path):
    track = tmp_path / "scratch.wav"
    track.write_bytes(b"RIFF")
    r = client.post(f"/api/film/{PID}/animatic", json={"audio_path": str(track)})
    assert r.status_code == 403


# ---------------------------------------------------------------- the built Studio carries the desk


def test_built_studio_bundle_contains_the_film_company_desk():
    index = (REPO_ROOT / "backlot" / "ui" / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r'<script[^>]+src="/ui/(assets/index-[^"]+\.js)"', index)
    assert scripts, "index.html does not reference the main bundle"
    bundle = (REPO_ROOT / "backlot" / "ui" / scripts[0]).read_text(encoding="utf-8")
    assert "Film Company" in bundle
    assert "/api/film/" in bundle
