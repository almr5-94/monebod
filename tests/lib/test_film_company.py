"""The film company engine: shot inheritance, the shot compiler, the script supervisor and the production office."""
from __future__ import annotations

import asyncio
import copy
import json
import re
from pathlib import Path

import pytest

from lib.film_company import check_continuity, compile_sheet, plan_office, resolve_shots, vocab
from schemas.artifacts import load_schema, validate_artifact

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "film_company"
ARABIC_INDIC = re.compile("[\u0660-\u0669\u06f0-\u06f9]")


@pytest.fixture()
def bible():
    return json.loads((FIX / "bible.json").read_text(encoding="utf-8"))


@pytest.fixture()
def sheet():
    return json.loads((FIX / "shot_specs.json").read_text(encoding="utf-8"))


def _shot(resolved, sid):
    return next(s for s in resolved["shots"] if s["id"] == sid)


def test_every_schema_choice_has_words_for_the_models():
    shot = load_schema("shot_specs")["properties"]["shots"]["items"]["properties"]
    pairs = [
        (shot["camera"]["properties"]["shot_size"], vocab.SHOT_SIZE),
        (shot["camera"]["properties"]["angle"], vocab.ANGLE),
        (shot["camera"]["properties"]["height"], vocab.HEIGHT),
        (shot["camera"]["properties"]["movement"]["properties"]["type"], vocab.MOVE),
        (shot["camera"]["properties"]["movement"]["properties"]["speed"], vocab.SPEED),
        (shot["camera"]["properties"]["depth_of_field"], vocab.DOF),
        (shot["composition"]["properties"]["rule"], vocab.COMPOSITION),
        (shot["composition"]["properties"]["screen_direction"], vocab.SCREEN_DIR),
        (shot["lighting"]["properties"]["setup"], vocab.LIGHT_SETUP),
        (shot["lighting"]["properties"]["key"]["properties"]["direction"], vocab.KEY_DIR),
        (shot["lighting"]["properties"]["key"]["properties"]["quality"], vocab.QUALITY),
        (shot["atmosphere"]["properties"]["time_of_day"], vocab.TOD),
        (shot["atmosphere"]["properties"]["weather"], vocab.WEATHER),
        (shot["atmosphere"]["properties"]["haze"], vocab.HAZE),
    ]
    for prop, table in pairs:
        assert set(prop["enum"]) <= set(table), set(prop["enum"]) - set(table)


def test_unset_fields_inherit_from_scene_location_and_bible(bible, sheet):
    r = resolve_shots(bible, sheet)
    s01, s02, s05, s06 = (_shot(r, x) for x in ("s01", "s02", "s05", "s06"))
    assert s01["blocking"]["characters"][0]["wardrobe_set"] == "scrubs"            # scene wardrobe
    assert s01["_report"]["provenance"]["blocking.maryam.wardrobe_set"] == "scene"
    assert s05["blocking"]["characters"][0]["wardrobe_set"] == "home"              # the shot wins
    assert s02["lighting"]["key"]["direction"] == "left"                           # stairwell light baseline
    assert s02["_report"]["provenance"]["lighting.key.direction"] == "location"
    assert s02["camera"]["lens_mm"] == 100 and s01["camera"]["shutter_angle"] == 180
    assert s01["camera"]["depth_of_field"] == "medium"                            # derived from f/4
    assert s01["grade"]["lut"] == "luts/first_light.cube"                          # the bible's look
    assert s06["qc"]["face_gate"] is False and s01["qc"]["face_gate"] is True
    assert "@Maryam" in s01["_refs"]["characters"] and "assets/cast/maryam_front.png" in s01["_refs"]["images"]
    assert 0 < r["summary"]["directed_share"] <= 1
    assert r["summary"]["total_duration_s"] == 22.5
    assert "blocking.maryam.eyeline" in s05["_report"]["atomic_gaps"]
    assert "camera.height" in s03_defaults(r)


def s03_defaults(r):
    return _shot(r, "s03")["_report"]["defaulted"]


def test_compiler_builds_exact_flow_and_runway_requests(bible, sheet):
    c = {s["shot_id"]: s for s in compile_sheet(bible, sheet)["shots"]}
    key, video = c["s01"]["requests"]
    assert key["args"]["operation"] == "i2i" and key["args"]["model"] == "nano3" and key["args"]["duration"] == 0
    assert video["args"]["operation"] == "i2v" and video["args"]["model"] == "omni-1.2-flash"
    assert video["args"]["duration"] == 4 and video["needs"] == "keyframe" and video["args"]["character_ids"] == ["@Maryam"]
    assert c["s03"]["requests"][0]["args"]["operation"] == "r2v"
    assert len(c["s03"]["requests"][0]["args"]["reference_images"]) <= vocab.FLOW_MAX_R2V_REFS
    runway = c["s04"]["requests"][1]
    assert runway["provider"] == "runway_mcp" and runway["args"]["model"] == "gen4_turbo" and runway["args"]["seconds"] == 5
    assert runway["args"]["ratio"] == "1280:720"
    assert [r["purpose"] for r in c["s06"]["requests"]] == ["still"]
    assert c["s01"]["alternates"][0]["provider"] == "runway_mcp"
    kp = c["s03"]["prompts"]["keyframe"]
    for words in ("50mm normal lens", "f/2", "key light from frame right", "3800K", "3:1 key-to-fill", "rule of thirds",
                  "navy scrubs", "Kodak Vision3 250D", "brass kettle"):
        assert words in kp, words
    assert "two natural eyes" in kp and "two natural eyes" not in c["s06"]["prompts"]["keyframe"]
    assert "no on-screen text" in kp and "no music" in c["s03"]["prompts"]["video"]
    assert "dollies in so slowly it is barely felt" in c["s03"]["prompts"]["video"]


def test_compiler_is_deterministic_and_latin_digits_only(bible, sheet):
    a = compile_sheet(bible, sheet)
    b = compile_sheet(copy.deepcopy(bible), copy.deepcopy(sheet))
    assert a == b
    assert not ARABIC_INDIC.search(json.dumps(a, ensure_ascii=False))


def test_video_aspect_and_duration_limits_are_respected(bible, sheet):
    vertical = {s["shot_id"]: s for s in compile_sheet(bible, sheet, aspect="9:16")["shots"]}
    assert vertical["s01"]["requests"][1]["args"]["aspect"] == "9:16"
    feed = {s["shot_id"]: s for s in compile_sheet(bible, sheet, aspect="4:5")["shots"]}
    assert feed["s01"]["requests"][1]["args"]["aspect"] == "9:16"
    assert any("crop" in w for w in feed["s01"]["warnings"])
    long = copy.deepcopy(sheet)
    long["shots"][0]["duration_s"] = 20
    s01 = compile_sheet(bible, long)["shots"][0]
    assert s01["requests"][1]["args"]["duration"] == 15 and any("extend" in w for w in s01["warnings"])


def test_script_supervisor_finds_the_real_continuity_errors(bible, sheet):
    rep = check_continuity(bible, sheet)
    validate_artifact("continuity_report", rep)
    rules = sorted((x["severity"], x["rule"]) for x in rep["findings"])
    assert rules == [("note", "cutdown_length"), ("warning", "screen_direction"), ("warning", "wardrobe_continuity")]
    assert rep["passed"] is True

    noted = copy.deepcopy(sheet)
    noted["shots"][4]["continuity"] = {"notes": "time cut: she has changed and turns to the window"}
    assert [x["rule"] for x in check_continuity(bible, noted)["findings"]] == ["cutdown_length"]


def test_script_supervisor_blocks_what_cannot_be_shot(bible, sheet):
    bad = copy.deepcopy(sheet)
    bad["shots"][0]["blocking"]["characters"][0]["cast_id"] = "stranger"
    bad["shots"][1]["composition"]["axis_side"] = "B"
    bad["shots"][2]["generation"]["references"] = [f"assets/ref_{i}.png" for i in range(9)]
    rep = check_continuity(bible, bad)
    found = {(x["severity"], x["rule"]) for x in rep["findings"]}
    assert ("blocker", "known_cast") in found and ("warning", "axis_180") in found
    assert ("blocker", "reference_limit") in found and rep["passed"] is False

    jump = copy.deepcopy(sheet)
    jump["shots"][1].update({"camera": dict(jump["shots"][0]["camera"]), "edit": {"transition_in": "cut"}})
    assert "jump_cut" in {x["rule"] for x in check_continuity(bible, jump)["findings"]}


def test_production_office_prices_schedules_and_lists_elections(bible, sheet):
    office = plan_office(bible, sheet)
    validate_artifact("production_office", office)
    t = office["budget"]["totals"]
    assert (t["flow_credits"], t["runway_credits"]) == (80.0, 25.0)
    assert sum(1 for x in office["budget"]["lines"] if x["item"].startswith("storyboard frame") and x["free"]) == 6
    assert office["budget"]["within_ceiling"] is True
    assert [d["shots"] for d in office["schedule"]["days"]] == [["s01", "s02"], ["s03", "s04"], ["s05"], ["s06"]]
    assert office["call_sheets"][0]["cast"][0]["references"][0] == "@Maryam"
    caps = [e["capability"] for e in office["elections_needed"]]
    assert {"image generation (keyframes and stills)", "video generation", "voice", "music"} <= set(caps)
    assert "dual provider coverage" not in caps

    tight = copy.deepcopy(bible)
    tight["production"]["budget_flow_credits"] = 50
    assert plan_office(tight, sheet)["budget"]["within_ceiling"] is False


def test_film_tools_are_registered_and_run():
    from tools.tool_registry import registry

    registry.discover()
    for name in ("film_shot_compiler", "continuity_check", "production_office"):
        tool = registry.get(name)
        assert tool is not None, name
        res = tool.execute({"bible": str(FIX / "bible.json"), "shot_specs": str(FIX / "shot_specs.json")})
        assert res.success, res.error


@pytest.fixture()
def project(tmp_path, monkeypatch, bible, sheet):
    from lib import studio_api as api

    root = tmp_path / "projects"
    root.mkdir()
    monkeypatch.setenv("OPENMONTAGE_PROJECTS_DIR", str(root))
    api.init_project("first-light", "cinematic", "First Light")
    api.save_artifact("first-light", "production_bible", bible, stage="bible")
    api.save_artifact("first-light", "shot_specs", sheet, stage="storyboard")
    return api


def test_api_reads_the_project_and_quotes_one_shot(project):
    api = project
    office = api.film_production_office("first-light")
    assert Path(office["saved_to"]).name == "production_office.json"
    q = api.film_quote_shot("first-light", "s01")
    purposes = [x["purpose"] for x in q["quotes"]]
    assert purposes == ["keyframe", "video"]
    assert q["quotes"][0]["quote"]["credits"] == 0 and q["quotes"][1]["quote"]["credits"] == 20
    assert q["quotes"][1]["needs_first"] and q["quotes"][1]["status"] == "awaiting_election"
    rq = api.film_quote_shot("first-light", "s04")
    assert rq["quotes"][1]["quote"]["provider"] == "runway_mcp"
    assert api.film_continuity_check("first-light")["passed"] is True
    assert api.film_compile_shots("first-light")["saved_to"].endswith("compiled_shots.json")


def test_api_plans_the_deliverables_inside_the_project(project):
    api = project
    plan = api.film_deliverables_plan("first-light")
    saved = Path(plan["saved_to"])
    assert saved.name == "deliverables_plan.json"
    stored = json.loads(saved.read_text(encoding="utf-8"))
    validate_artifact("deliverables_plan", stored.get("data", stored))
    assert plan["counts"]["master"] >= 1 and plan["counts"]["cutdown"] >= 1
    assert [x["target_duration_s"] for x in plan["skipped"]] == [30.0]
    assert plan["rendered"] == []


def test_animatic_holds_every_shot_for_its_duration(tmp_path, bible, sheet):
    import shutil
    import subprocess

    from lib.film_company.animatic import canvas, plan_animatic
    from tools.tool_registry import registry

    frames = tmp_path / "storyboard"
    frames.mkdir()
    (frames / "s03_v1.png").write_bytes(b"not used")  # older version loses to v2
    plan = plan_animatic(bible, sheet, frames_dir=str(frames))
    assert [s["shot_id"] for s in plan["segments"]] == ["s01", "s02", "s03", "s04", "s05", "s06"]
    assert plan["total_duration_s"] == 22.5 and (plan["width"], plan["height"]) == (1280, 720)
    assert canvas("9:16") == (720, 1280)
    s03 = next(s for s in plan["segments"] if s["shot_id"] == "s03")
    assert s03["motion"]["type"] == "dolly_in" and s03["motion"]["zoom"][1] > s03["motion"]["zoom"][0]
    assert all(not s["frame"] and s["card"] for s in plan["segments"] if s["shot_id"] != "s03")
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    png = frames / "s03_v2.png"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360",
                    "-frames:v", "1", str(png)], check=True)
    registry.discover()
    tool = registry.get("animatic")
    out = tmp_path / "renders" / "animatic.mp4"
    args = {"bible": bible, "shot_specs": sheet, "frames_dir": str(frames), "output_path": str(out), "long_side": 320}
    first = tool.execute(args)
    assert first.success, first.error
    assert next(s for s in first.data["segments"] if s["shot_id"] == "s03")["frame"] == str(png.resolve())
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                         capture_output=True, text=True, check=True).stdout
    assert abs(float(dur) - 22.5) < 0.1
    again = tool.execute(args)
    assert again.success and again.data["previous_kept_at"].endswith("components/animatic_v001.mp4")
    assert Path(again.data["previous_kept_at"]).is_file() and out.is_file()


def test_mcp_exposes_the_film_company():
    from mcp_server import monebod_mcp as m

    names = {t.name for t in asyncio.run(m.mcp.list_tools())}
    assert {"film_company_roster", "film_templates", "film_resolve_shots", "film_compile_shots", "film_quote_shot",
            "film_continuity_check", "film_production_office", "film_deliverables_plan", "film_qc",
            "film_animatic"} <= names
    tpl = m.film_templates()
    validate_artifact("production_bible", tpl["production_bible"])
    validate_artifact("shot_specs", tpl["shot_specs"])
