"""Style packs: the strict schema, the short-form import, and a show's overrides."""

import copy
from pathlib import Path

import pytest
import yaml

from lib.cartoon import style
from tools.cartoon.style_pack_loader import StylePackLoader

NOTES = Path(__file__).resolve().parents[1] / "fixtures" / "style_packs"
IDS = ["adult-mixed-grotesque", "adult-paper-topical", "four_panel_pop_v1"]
OVERRIDE = {"key": "shot_seconds.max", "value": 9, "who": "owner", "at": "2026-12-25", "why": "shorter scenes"}


def _note(pid):
    return yaml.safe_load((NOTES / f"{pid}.note.yaml").read_text(encoding="utf-8"))


def _decisions(pid):
    return yaml.safe_load((NOTES / f"{pid}.decisions.yaml").read_text(encoding="utf-8"))


def _run(**inputs):
    return StylePackLoader().execute(inputs)


@pytest.fixture
def pack():
    return style.load_pack("adult-paper-topical")


@pytest.mark.parametrize("pid", IDS)
def test_pack_is_valid_and_matches_its_note(pid):
    r = _run(mode="import", pack=str(NOTES / f"{pid}.note.yaml"), decisions=str(NOTES / f"{pid}.decisions.yaml"))
    assert r.success, r.error
    assert r.data["pack"] == style.load_pack(pid)


def test_import_reports_what_it_read_into_the_note():
    r = style.import_short_form(_note("four_panel_pop_v1"), _decisions("four_panel_pop_v1"))
    read = {x["key"]: x for x in r["interpreted"]}
    assert read["step.mouth"]["note"] == "threes" and read["step.mouth"]["value"] == 3
    assert read["canvas.fps"]["how"].startswith("decided: ")


def test_import_refuses_until_every_question_is_answered():
    r = _run(mode="import", pack=_note("four_panel_pop_v1"))
    assert not r.success
    for key in ("palette_rule.colors", "canvas.fps", "step.body", "loudness.true_peak_db"):
        assert key in r.error


def test_settings_without_a_home_keep_their_name_and_are_listed_as_unread():
    r = style.import_short_form(_note("adult-paper-topical"), _decisions("adult-paper-topical"))
    assert r["pack"]["extras"]["new_art_cap"] == {"characters": 3, "plates": 2, "props": 6}
    assert "new_art_cap" in r["unread_extras"] and "gate" not in r["unread_extras"]
    assert "line" in r["unread_extras"]  # words only
    assert "line" not in style.unread_extras(style.load_pack("adult-mixed-grotesque"))  # a px range the gate reads


@pytest.mark.parametrize("word,profile", [("off", "faceless"), ("cartoon", "two_eyes"), ("dot_eye", "dot_eyes"),
                                          ("off_when_masked", "masked"), ("photo", "natural")])
def test_face_words_become_a_profile(word, profile):
    note, dec = _note("four_panel_pop_v1"), _decisions("four_panel_pop_v1")
    note["qc_profile"]["face_gate"] = word
    p = style.import_short_form(note, dec)["pack"]
    assert p["eyes"]["profile"] == p["qc_profile"]["face_gate"] == profile


def test_an_exemption_word_needs_its_list():
    note = _note("four_panel_pop_v1")
    note["qc_profile"]["face_gate"] = "portrait_only"
    with pytest.raises(style.PackError, match="extras.face_exempt"):
        style.import_short_form(note, _decisions("four_panel_pop_v1"))


def test_unquoted_off_is_explained():
    note = _note("four_panel_pop_v1")
    note["qc_profile"]["face_gate"] = yaml.safe_load("off")
    r = _run(mode="import", pack=note, decisions=_decisions("four_panel_pop_v1"))
    assert not r.success and "quotation marks" in r.error


def _drop(p):
    del p["mouth_set"]


def _lane(p):
    p["lane"] = "CLAYMATION"


def _freeze(p):
    p["qc_profile"]["freeze_ok_s"] = p["hold_max_s"] - 1


def _face(p):
    p["qc_profile"]["face_gate"] = "two_eyes"


def _unknown(p):
    p["shot_seconds"]["median"] = 3


@pytest.mark.parametrize("breakage,says", [
    (_drop, "mouth_set is missing"), (_lane, "lane"), (_freeze, "freeze_ok_s must be at least hold_max_s"),
    (_face, "face_gate must equal eyes.profile"), (_unknown, "shot_seconds.median is not a pack key")])
def test_a_broken_pack_is_refused_by_key(pack, breakage, says):
    breakage(pack)
    r = _run(pack=pack)
    assert not r.success and says in r.error


def test_same_pack_and_overrides_give_the_same_sha256(pack):
    a = _run(pack="adult-paper-topical", overrides=[OVERRIDE]).data
    b = _run(pack=copy.deepcopy(pack), overrides=[dict(reversed(OVERRIDE.items()))]).data
    assert a["sha256"] == b["sha256"] != a["base_sha256"]
    assert a["version"] == f"adult-paper-topical@{a['sha256'][:12]}"


def test_an_override_changes_the_value_and_is_recorded():
    d = _run(pack="adult-paper-topical", overrides=[OVERRIDE]).data
    assert d["pack"]["shot_seconds"]["max"] == 9
    assert d["pack"]["changelog"][-1] == {"at": "2026-12-25", "key": "shot_seconds.max", "old": "12", "new": "9",
                                          "why": "owner: shorter scenes"}
    assert style.load_pack("adult-paper-topical")["shot_seconds"]["max"] == 12


@pytest.mark.parametrize("change,says", [
    ({"key": "sparkle"}, "sparkle is not a pack key"), ({"key": "extras.sparkle"}, "extras.sparkle is not a pack key"),
    ({"key": "id", "value": "other"}, "id is not a pack key"), ({"who": ""}, "who is missing"),
    ({"key": "hold_max_s", "value": 30}, "freeze_ok_s must be at least hold_max_s")])
def test_a_bad_override_is_refused(change, says):
    r = _run(pack="adult-paper-topical", overrides=[{**OVERRIDE, **change}])
    assert not r.success and says in r.error


def test_saving_moves_the_earlier_file_to_components(tmp_path):
    out = tmp_path / "style_pack.json"
    for _ in range(2):
        assert _run(pack="adult-paper-topical", output_path=str(out)).artifacts == [str(out)]
    assert len(list((tmp_path / "components").iterdir())) == 1


def test_the_doors_reach_the_loader():
    from lib import studio_api
    from mcp_server import monebod_mcp

    assert [p["id"] for p in studio_api.cartoon_style_packs()["packs"]] == style.list_ids()
    assert monebod_mcp.cartoon_style_resolve("adult-paper-topical")["pack_id"] == "adult-paper-topical"
    with pytest.raises(studio_api.StudioError, match="No style pack"):
        studio_api.cartoon_style_resolve("nothing-here")


def test_a_resolved_pack_drives_the_shot_compiler():
    import json

    from lib.film_company.shots import resolve_shots

    fix = Path(__file__).resolve().parents[1] / "fixtures" / "film_company"
    if not fix.exists():
        fix = next(p.parent for p in fix.parent.rglob("shot_specs.json"))
    bible, specs = (json.loads((fix / f"{n}.json").read_text(encoding="utf-8")) for n in ("bible", "shot_specs"))
    pack = style.resolve("adult-paper-topical", [{**OVERRIDE, "key": "canvas.fps", "value": 12}])["pack"]
    bible.get("look", {}).pop("fps", None)
    assert resolve_shots(bible, specs, pack)["shots"]
