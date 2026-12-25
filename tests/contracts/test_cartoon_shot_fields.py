"""Cartoon shots on the film company's shot sheet: new fields work, and film sheets keep today's behaviour."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
import pytest

from lib import local_models as lm
from lib.face_gate import run_face_gate
from lib.film_company import vocab
from lib.film_company.compiler import ALWAYS_AVOID, FACE_CONSTRAINT, compile_sheet
from lib.film_company.continuity import check_continuity
from lib.film_company.office import plan_office
from lib.film_company.shots import resolve_shots
from schemas.artifacts import load_schema, validate_artifact

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "fixtures" / "film_company"
FACES = ROOT / "fixtures" / "face_profiles"

ANIMATION = {
    "lane": "PUPPET", "lane_reason": "two people talking at a counter", "step": {"body": 2, "mouth": 2},
    "plates": [{"plate_id": "plate-counter-day", "layer": "far"}],
    "characters": [{"cast_id": "dana", "head_angle": "front", "mouth_line": "l012",
                    "poses": [{"at_f": 1, "pose": "arms_folded", "ease": "hold"}]}],
    "holds": [{"from_f": 1, "to_f": 40, "why": "Dana refuses to answer"}], "accent_f": 41,
}
PACK = {"id": "flat-paper", "canvas": {"width": 1920, "height": 1080, "fps": 12}, "step": {"body": 3, "mouth": 2},
        "eyes": {"profile": "dot_eyes"}, "prompt": {"look": "cut paper", "avoid": ["gradients"]}}


@pytest.fixture
def bible():
    return json.loads((FIX / "bible.json").read_text(encoding="utf-8"))


@pytest.fixture
def sheet():
    return json.loads((FIX / "shot_specs.json").read_text(encoding="utf-8"))


def _people_shot(bible, sheet):
    return next(c["shot_id"] for c in compile_sheet(bible, sheet)["shots"] if c["face_gate"])


def _cartoon(sheet, route, **animation):
    shot = copy.deepcopy(next(s for s in sheet["shots"] if (s.get("blocking") or {}).get("characters")))
    shot.update(id="c1", order=1, beat="cold_open", animation={**ANIMATION, **animation})
    shot["generation"] = {"route": route}
    return {**sheet, "shots": [shot]}


def test_schema_lists_match_the_engine_and_old_values_stay():
    shot = load_schema("shot_specs")["properties"]["shots"]["items"]["properties"]
    assert set(shot["generation"]["properties"]["route"]["enum"]) == set(vocab.ROUTES)
    assert set(vocab.CARTOON_BEATS) < set(shot["beat"]["enum"])
    assert {"hook", "problem", "product", "cta", "brand_outro"} < set(shot["beat"]["enum"])


def test_animation_block_validates_and_refuses_an_unknown_lane(sheet):
    validate_artifact("shot_specs", _cartoon(sheet, "puppet_rig"))
    with pytest.raises(jsonschema.ValidationError):
        validate_artifact("shot_specs", _cartoon(sheet, "puppet_rig", lane="MARIONETTE"))


def test_a_misspelt_route_fails_by_name(bible, sheet):
    with pytest.raises(ValueError, match="pupet_rig.*puppet_rig"):
        compile_sheet(bible, _cartoon(sheet, "pupet_rig"))


@pytest.mark.parametrize("route", ["puppet_rig", "toon_3d", "stop_motion", "rotoscope"])
def test_in_house_cartoon_routes_cost_nothing(bible, sheet, route):
    [request] = compile_sheet(bible, _cartoon(sheet, route))["shots"][0]["requests"]
    assert (request["provider"], request["purpose"], request["free"]) == ("in_house", route, True)


def test_drawn_shots_are_directed_by_drawings_not_lenses(bible, sheet):
    specs = _cartoon(sheet, "puppet_rig")
    del specs["shots"][0]["animation"]["step"]
    shot = resolve_shots(bible, specs)["shots"][0]
    gaps = shot["_report"]["atomic_gaps"]
    assert {"animation.step.body", "animation.step.mouth"} <= set(gaps)
    assert not {"camera.lens_mm", "camera.aperture_f", "camera.shutter_angle", "lighting.key.color_temp_k"} & set(gaps)


def test_the_style_pack_sits_between_studio_default_and_bible(bible, sheet):
    bible["look"].pop("fps", None)
    specs = _cartoon(sheet, "puppet_rig", step={"mouth": 1})
    for scene in specs["scenes"]:
        (scene.get("defaults") or {}).get("camera", {}).pop("fps", None)
    specs["shots"][0].get("camera", {}).pop("fps", None)
    shot = resolve_shots(bible, specs, PACK)["shots"][0]
    source = shot["_report"]["provenance"]
    assert (shot["animation"]["step"]["body"], source["animation.step.body"]) == (3, "style_pack")
    assert (shot["animation"]["step"]["mouth"], source["animation.step.mouth"]) == (1, "shot")
    assert (shot["camera"]["fps"], source["camera.fps"]) == (12, "style_pack")
    bible["look"]["fps"] = 24
    assert resolve_shots(bible, specs, PACK)["shots"][0]["camera"]["fps"] == 24


def test_face_and_avoid_wording_come_from_the_style(bible, sheet):
    sid = _people_shot(bible, sheet)
    film = compile_sheet(bible, sheet, shot_ids=[sid])["shots"][0]
    assert FACE_CONSTRAINT in film["prompts"]["keyframe"].replace("Every face", "every face")
    assert set(ALWAYS_AVOID) <= set(film["blocks"]["avoid"])

    drawn = compile_sheet(bible, sheet, shot_ids=[sid], style_pack=PACK)["shots"][0]
    words = drawn["prompts"]["keyframe"]
    assert "two plain dot eyes" in words and "gradients" in words
    assert "natural eyes" not in words and "plastic-looking skin" not in words
    assert {"on-screen text or captions", "watermarks"} <= set(drawn["blocks"]["avoid"])

    for member in bible["cast"]:
        member["face_profile"] = "one_eye"
    assert "one single eye" in compile_sheet(bible, sheet, shot_ids=[sid], style_pack=PACK)["shots"][0]["prompts"]["keyframe"]


def test_office_prices_key_drawings_and_stepped_video(bible, sheet):
    office = plan_office(bible, _cartoon(sheet, "drawn_keys", lane="DRAWN", key_drawings=4))
    assert sum(line["item"].startswith("key drawing") for line in office["budget"]["lines"]) == 4

    stepped = plan_office(bible, _cartoon(sheet, "generated_stepped", lane="GENERATED"))
    film = plan_office(bible, _cartoon(sheet, "flow_keyframe_then_i2v"))
    assert stepped["budget"]["totals"]["flow_credits"] == film["budget"]["totals"]["flow_credits"] > 0
    warnings = compile_sheet(bible, _cartoon(sheet, "generated_stepped"))["shots"][0]["warnings"]
    assert any("holds 2 frames" in w for w in warnings)


def test_ad_shape_notes_are_for_campaign_films_only(bible, sheet):
    film = copy.deepcopy(sheet)
    for shot in film["shots"]:
        shot.update(beat="montage", priority="support")
    rules = {f["rule"] for f in check_continuity(bible, film)["findings"]}
    assert {"hook_first", "end_card_last"} <= rules
    film["shots"][0]["beat"] = "establishing"
    rules = {f["rule"] for f in check_continuity(bible, film)["findings"]}
    assert not {"hook_first", "end_card_last"} & rules


# ---- the face gate, by profile
def _ask(answers):
    return lambda image, question: next(a for key, a in answers.items() if key in question)


def test_profile_gate_refuses_what_it_cannot_judge(tmp_path):
    with pytest.raises(ValueError, match="unknown face_profile"):
        run_face_gate(tmp_path / "x.png", face_profile="cat", ask=_ask({}))
    with pytest.raises(ValueError, match="needs expected_eyes"):
        run_face_gate(tmp_path / "x.png", face_profile="many_eyes", ask=_ask({}))


def test_profile_gate_runs_even_when_the_model_sees_no_person(tmp_path):
    answers = {"Count the eyes": "1", "Count the mouths": "1", "smeared": "No."}
    result = run_face_gate(tmp_path / "x.png", face_profile="dot_eyes", ask=_ask(answers))
    assert result["failed"] == ["eye_count"]


def test_two_characters_are_counted_together(tmp_path):
    result = run_face_gate(tmp_path / "x.png", face_profile="dot_eyes", characters=2,
                           ask=_ask({"adding every character": "4", "smeared": "No."}))
    assert result["pass"] and result["checks"]["eye_count"]["expected"] == 4


def _vision_ready():
    try:
        return bool(lm.detect().get("vision"))
    except Exception:
        return False


@pytest.mark.skipif(not _vision_ready(), reason="no local vision model is running")
@pytest.mark.parametrize("picture", sorted(p.stem for p in FACES.glob("*.png")))
def test_drawn_faces_are_judged_by_their_own_design(picture):
    profile = picture.split("_good")[0].split("_broken")[0]
    sheet = FACES / f"{profile}_good_1.png" if picture.endswith("broken") else FACES / f"{picture}.png"
    result = run_face_gate(FACES / f"{picture}.png", face_profile=profile, reference_image=sheet)
    assert result["pass"] is ("good" in picture), result["checks"]
