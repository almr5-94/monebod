"""Tests for the deliverables_planner publisher tool.

Uses the film-company fixtures (a 22.5 s, six-shot campaign film with a 16:9
and a 9:16 master, cutdowns 6/15/30 and four platforms) to check the craft
rules: hook first, end card last, durations on target, reframes on the subject,
captions burned in only where they belong, Latin-digit filenames, registry
discovery, and a real render of the 6-second vertical cutdown.
"""

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from schemas.artifacts import load_schema, validate_artifact
from tools.publishers.deliverables_planner import (
    DeliverablesPlanner,
    conform_cues,
    focus_point,
    format_srt,
    parse_srt,
    reframe_crop,
)
from tools.tool_registry import ToolRegistry

FIXTURES = PROJECT_ROOT / "tests" / "fixtures" / "film_company"
SHOTS = FIXTURES / "shot_specs.json"
BIBLE = FIXTURES / "bible.json"
FILM_S = 22.5  # sum of the fixture shot durations


def _run(**extra):
    inputs = {"shot_specs": str(SHOTS), "bible": str(BIBLE), "project": "lantern"}
    inputs.update(extra)
    result = DeliverablesPlanner().execute(inputs)
    assert result.success, result.error
    return result


@pytest.fixture(scope="module")
def plan():
    return _run().data["plan"]


def _moving(plan):
    return [d for d in plan["deliverables"] if d["kind"] != "still"]


def _shorter_than_film(plan):
    return [d for d in _moving(plan) if d["target_duration_s"] < FILM_S - 0.25]


def test_schema_is_draft_2020_12_and_plan_validates(plan):
    schema = load_schema("deliverables_plan")
    jsonschema.Draft202012Validator.check_schema(schema)
    assert schema["$id"] == "monebod/artifacts/deliverables_plan"
    assert set(schema["required"]) == {"version", "deliverables"}
    validate_artifact("deliverables_plan", plan)
    kinds = {d["kind"] for d in plan["deliverables"]}
    assert kinds == {"master", "cutdown", "platform_version", "still"}


def test_every_cutdown_opens_on_hook_and_closes_on_end_card(plan):
    cutdowns = _shorter_than_film(plan)
    assert len(cutdowns) >= 10
    for d in _moving(plan):
        ids = [s["shot_id"] for s in d["shots"]]
        assert ids[0] == "s01", d["id"]
        assert ids[-1] == "s06", d["id"]
    for d in cutdowns:
        ids = [s["shot_id"] for s in d["shots"]]
        assert ids[-2] == "s04", f"{d['id']}: product shot must sit right before the end card"


def test_durations_land_on_target_and_longer_cutdowns_are_skipped(plan):
    for d in _moving(plan):
        assert abs(d["actual_duration_s"] - d["target_duration_s"]) <= 0.25, d["id"]
        for shot in d["shots"]:
            assert shot["duration_s"] >= 1.0, (d["id"], shot["shot_id"])
            assert shot["out_s"] <= FILM_S + 1e-6
    cutdown_targets = {d["target_duration_s"] for d in plan["deliverables"] if d["kind"] == "cutdown"}
    assert cutdown_targets == {6.0, 15.0}
    skipped = [s for s in plan["skipped"] if s.get("target_duration_s") == 30.0]
    assert skipped and "padding" in skipped[0]["reason"]
    assert any("30 s cutdown skipped" in n for n in plan["notes"])


def test_six_second_bumper_is_hook_product_end_card(plan):
    bumpers = [d for d in _moving(plan) if d["target_duration_s"] == 6.0]
    assert bumpers
    for d in bumpers:
        assert [s["shot_id"] for s in d["shots"]] == ["s01", "s04", "s06"]
        assert [s["role"] for s in d["shots"]] == ["hook", "product", "end_card"]
        assert d["shots"][0]["trim"] == "head" and d["shots"][-1]["trim"] == "tail"


def test_vertical_reframe_follows_right_third_subject(plan):
    d = next(d for d in plan["deliverables"] if d["id"] == "master_generic_9x16_23s")
    s05 = next(s for s in d["shots"] if s["shot_id"] == "s05")  # composition: "right third"
    crop = s05["crop"]
    assert crop["h"] == 1.0
    assert abs(crop["w"] - (9 / 16) / (16 / 9)) < 1e-4
    assert abs(crop["x"] + crop["w"] / 2 - 0.67) < 0.01
    assert 0.0 <= crop["x"] and crop["x"] + crop["w"] <= 1.0
    # A subject at the frame edge is clamped inside, never pushed out of frame.
    fx, fy, _ = focus_point("x=0.98 y=0.5")
    edge = reframe_crop(16 / 9, 9 / 16, fx, fy)
    assert edge["x"] + edge["w"] <= 1.0 and abs(edge["x"] + edge["w"] - 1.0) < 1e-6
    assert focus_point("lower right third")[:2] == (0.6667, 0.6667)
    assert focus_point("left third")[:2] == (0.3333, 0.5)


def test_captions_burn_in_on_vertical_versions_only(plan):
    vertical = [d for d in plan["deliverables"] if d["kind"] == "platform_version" and d["aspect_ratio"] == "9:16"]
    assert vertical
    for d in vertical:
        assert d["captions"]["burn_in"] is True
        assert d["captions"]["languages"] == ["en", "ar"]
        assert len(d["captions"]["burned_files"]) == 2
        assert len(d["ffmpeg"]) == 3  # clean encode + one burn-in per language
        assert "subtitles=" in d["ffmpeg"][1]
    for d in plan["deliverables"]:
        if d["kind"] in ("master", "cutdown"):
            assert d["captions"]["burn_in"] is False
            assert len(d["captions"]["sidecar_files"]) == 2
            assert not any("subtitles=" in c for c in d["ffmpeg"])
    youtube = [d for d in plan["deliverables"] if d["platform"] == "youtube"]
    assert youtube and all(d["captions"]["burn_in"] is False for d in youtube)


def test_filenames_use_latin_digits_only(plan):
    arabic = _run(project="حملة ٢٠٢٦").data["plan"]
    assert arabic["project"] == "2026"
    for p in (plan, arabic):
        for d in p["deliverables"]:
            name = d["filename"]
            assert name.isascii(), name
            assert all(ch in "0123456789" for ch in name if ch.isdigit()), name
            assert not any(ch in name for ch in "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹")
    names = [d["filename"] for d in plan["deliverables"]]
    assert len(names) == len(set(names))
    assert "lantern_cutdown_generic_9x16_6s_v001.mp4" in names
    assert "lantern_master_generic_16x9_23s_v001.mov" in names  # ProRes needs a .mov container


def test_registry_finds_deliverables_planner():
    reg = ToolRegistry()
    reg.discover("tools.publishers")
    tool = reg.get("deliverables_planner")
    assert tool is not None
    info = tool.get_info()
    assert info["capability"] == "publishing"
    assert info["provider"] == "monebod"
    assert info["agent_skills"] == ["ffmpeg"]
    assert info["resource_profile"]["network_required"] is False
    assert tool.estimate_cost({}) == 0.0
    assert any(t.name == "deliverables_planner" for t in reg.get_by_capability("publishing"))


def test_edit_decisions_define_the_master_timeline():
    edit = {
        "version": "1.0",
        "render_runtime": "ffmpeg",
        "cuts": [
            {"id": "c1", "source": "renders/shots/s01.mp4", "in_seconds": 0.0, "out_seconds": 3.5},
            {"id": "s03", "source": "renders/shots/take2.mp4", "in_seconds": 0.5, "out_seconds": 5.0},
            {"id": "c4", "source": "renders/shots/s04_v2.mp4", "in_seconds": 0.0, "out_seconds": 3.0},
            {"id": "c5", "source": "renders/shots/s05.mp4", "in_seconds": 0.0, "out_seconds": 4.5},
            {"id": "c6", "source": "renders/shots/s06.mp4", "in_seconds": 0.0, "out_seconds": 3.0},
        ],
    }
    p = _run(edit_decisions=edit).data["plan"]
    src = p["source_master"]
    assert src["timeline_source"] == "edit_decisions"
    assert [t["shot_id"] for t in src["timeline"]] == ["s01", "s03", "s04", "s05", "s06"]
    assert src["duration_s"] == 18.5
    assert src["timeline"][1] == {"shot_id": "s03", "in_s": 3.5, "out_s": 8.0}
    assert any("s02 is not in the edit" in n for n in p["notes"])
    master = next(d for d in p["deliverables"] if d["id"] == "master_generic_16x9_19s")
    assert "s02" not in [s["shot_id"] for s in master["shots"]]


def test_unknown_platform_is_skipped_and_platform_safe_areas_apply():
    bible = json.loads(BIBLE.read_text(encoding="utf-8"))
    bible = copy.deepcopy(bible)
    bible["deliverables"]["platforms"] = ["tiktok", "myspace"]
    p = _run(bible=bible).data["plan"]
    assert any(s.get("platform") == "myspace" for s in p["skipped"])
    assert any("myspace" in n for n in p["notes"])
    tiktok = [d for d in p["deliverables"] if d["platform"] == "tiktok"]
    assert tiktok
    for d in tiktok:
        assert d["safe_area"] == {"top": 0.10, "bottom": 0.22, "left": 0.05, "right": 0.12}
    assert set(p["platform_specs_used"]) == {"tiktok"}


def test_conform_cues_retimes_captions_to_the_cut():
    srt = "1\n00:00:00,500 --> 00:00:03,000\nHome at dawn\n\n2\n00:00:12,500 --> 00:00:14,000\nFirst light\n"
    cues = parse_srt(srt)
    assert cues == [(0.5, 3.0, "Home at dawn"), (12.5, 14.0, "First light")]
    # A cut that plays master 0-2.4 s, then 12.1-13.9 s.
    conformed = conform_cues(cues, [(0.0, 2.4), (12.1, 13.9)])
    assert conformed == [(0.5, 2.4, "Home at dawn"), (2.8, 4.2, "First light")]
    assert "00:00:02,800 --> 00:00:04,200" in format_srt(conformed)


def _ffprobe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height:format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    stream = data["streams"][0]
    return {"width": stream["width"], "height": stream["height"], "duration": float(data["format"]["duration"])}


def _has_subtitles_filter() -> bool:
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return any(line.split()[1:2] == ["subtitles"] for line in out.splitlines() if line.strip())


@pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                    reason="ffmpeg/ffprobe not installed")
def test_render_six_second_vertical_cutdown(tmp_path):
    master = tmp_path / "master.mp4"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=24:duration={FILM_S}",
         "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={FILM_S}",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
         str(master)],
        check=True,
    )
    srt = tmp_path / "en.srt"
    srt.write_text("1\n00:00:00,200 --> 00:00:02,000\nHome at dawn\n\n"
                   "2\n00:00:21,000 --> 00:00:22,400\nFind your first light\n", encoding="utf-8")
    out_dir = tmp_path / "deliverables"
    plan_path = tmp_path / "plan.json"
    ids = ["cutdown_generic_9x16_6s", "platform_version_instagram_reel_9x16_6s"]
    result = _run(master_path=str(master), render=True, render_ids=ids, output_dir=str(out_dir),
                  output_path=str(plan_path), captions={"en": str(srt)}, encode_preset="ultrafast")
    plan = result.data["plan"]
    assert plan["source_master"]["probed"] is True and plan["source_master"]["has_audio"] is True
    validate_artifact("deliverables_plan", json.loads(plan_path.read_text(encoding="utf-8")))

    cut = next(d for d in plan["deliverables"] if d["id"] == ids[0])
    assert cut["render"]["status"] == "rendered"
    probe = _ffprobe(out_dir / cut["filename"])
    assert (probe["width"], probe["height"]) == (1080, 1920)
    assert abs(probe["duration"] - 6.0) < 0.1

    reel = next(d for d in plan["deliverables"] if d["id"] == ids[1])
    assert (out_dir / reel["filename"]).is_file()
    conformed = Path(reel["captions"]["srt_sources"][0])
    assert conformed.is_file()
    cues = parse_srt(conformed.read_text(encoding="utf-8"))
    assert cues[0][2] == "Home at dawn" and cues[-1][2] == "Find your first light"
    assert cues[-1][1] <= 6.0 + 1e-6  # end-card caption re-timed into the 6 s cut
    if _has_subtitles_filter():
        burned_en = Path(reel["captions"]["burned_files"][0])
        assert burned_en.is_file() and burned_en.name.endswith("_en.mp4")
        assert str(burned_en) in reel["render"]["outputs"]
    # No Arabic SRT was supplied, so that burn-in waits instead of failing.
    assert reel["render"]["status"] == "partial"
    assert any("captions pending" in n for n in reel["render"]["notes"])

    # Rendering again never overwrites: the earlier take moves into components/.
    again = _run(master_path=str(master), render=True, render_ids=[ids[0]], output_dir=str(out_dir),
                 encode_preset="ultrafast").data["plan"]
    redo = next(d for d in again["deliverables"] if d["id"] == ids[0])
    assert redo["render"]["status"] == "rendered"
    archived = list((out_dir / "components").glob("lantern_cutdown_generic_9x16_6s_v001.*.mp4"))
    assert len(archived) == 1
    assert (out_dir / cut["filename"]).is_file()


def _episode(*beats: str) -> list[dict]:
    return [{"shot": {"id": f"s{i}", "beat": b, "priority": "support"}, "start_f": i * 96, "frames": 96}
            for i, b in enumerate(beats)]


def test_an_episode_cutdown_opens_on_the_cold_open_and_closes_on_the_tag():
    from tools.publishers.deliverables_planner import select_cutdown

    cut = select_cutdown(_episode("establishing", "cold_open", "title", "want", "climax", "tag", "resolution"), 15, 24)
    assert (cut[0]["seg"]["shot"]["beat"], cut[-1]["seg"]["shot"]["beat"]) == ("cold_open", "tag")
    cut = select_cutdown(_episode("cold_open", "title", "want", "climax", "resolution"), 15, 24)
    assert cut[-1]["seg"]["shot"]["beat"] == "title"


def test_an_episode_without_an_opening_or_ending_says_so():
    from tools.publishers.deliverables_planner import _Skip, select_cutdown

    with pytest.raises(_Skip, match="cold_open or hook"):
        select_cutdown(_episode("establishing", "want", "climax", "tag"), 6, 24)
    with pytest.raises(_Skip, match="tag or title"):
        select_cutdown(_episode("cold_open", "want", "climax", "resolution"), 6, 24)
