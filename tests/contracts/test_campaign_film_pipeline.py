"""Contracts for the campaign-film pipeline (one brief in, a complete campaign out).

The manifest is only useful if an agent following it can actually run it: the
stage order must be the declared one, every director skill must exist, every
artifact a stage produces must be a known contract, and the storyboard director
must teach every atomic shot field the shot_specs schema defines.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from lib.checkpoint import get_pipeline_stages
from lib.pipeline_loader import load_pipeline
from schemas.artifacts import ARTIFACT_NAMES

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILLS_ROOT = REPO_ROOT / "skills"
MANIFEST_PATH = REPO_ROOT / "pipeline_defs" / "campaign-film.yaml"
SKILL_DIR = SKILLS_ROOT / "pipelines" / "campaign-film"
SHOT_SPECS_SCHEMA = REPO_ROOT / "schemas" / "artifacts" / "shot_specs.schema.json"

PIPELINE = "campaign-film"

EXPECTED_STAGES = [
    "brief",
    "development",
    "bible",
    "script",
    "storyboard",
    "production_office",
    "shoot",
    "dailies",
    "edit",
    "sound",
    "compose",
    "deliverables",
    "qc",
    "publish",
]

EXPECTED_PRODUCES = {
    "brief": {"brief", "research_brief"},
    "development": {"proposal_packet"},
    "bible": {"production_bible"},
    "script": {"script"},
    "storyboard": {"shot_specs"},
    "production_office": {"production_office"},
    "shoot": {"asset_manifest"},
    "dailies": {"continuity_report"},
    "edit": {"edit_decisions"},
    "sound": {"mix_report"},
    "compose": {"render_report"},
    "deliverables": {"deliverables_plan"},
    "qc": {"qc_report"},
    "publish": {"publish_log"},
}

MUST_GATE = {
    "development",
    "bible",
    "storyboard",
    "production_office",
    "edit",
    "compose",
    "qc",
    "publish",
}

# Arabic-Indic and Extended Arabic-Indic digits, written as escapes so this file
# itself stays free of them.
NON_LATIN_DIGITS = re.compile("[\u0660-\u0669\u06f0-\u06f9]")


@pytest.fixture(scope="module")
def manifest() -> dict:
    return load_pipeline(PIPELINE)


def _stage_skill_file(stage_name: str) -> Path:
    return SKILL_DIR / f"{stage_name.replace('_', '-')}-director.md"


def test_manifest_loads_with_the_expected_identity(manifest: dict) -> None:
    assert manifest["name"] == PIPELINE
    assert manifest["category"] == "cinematic"
    assert manifest["stability"] == "beta"
    assert manifest["orchestration"]["mode"] == "executive-producer"
    assert manifest["orchestration"]["skill"] == "pipelines/campaign-film/executive-producer"
    assert manifest["orchestration"]["max_revisions_per_stage"] == 3


def test_stages_are_the_fourteen_in_order(manifest: dict) -> None:
    declared = [stage["name"] for stage in manifest["stages"]]
    assert declared == EXPECTED_STAGES
    assert get_pipeline_stages(PIPELINE) == EXPECTED_STAGES


def test_each_stage_produces_its_contract(manifest: dict) -> None:
    for stage in manifest["stages"]:
        produced = set(stage.get("produces") or [])
        assert EXPECTED_PRODUCES[stage["name"]] <= produced, stage["name"]


def test_every_produced_artifact_is_a_known_contract(manifest: dict) -> None:
    for stage in manifest["stages"]:
        for artifact in stage.get("produces") or []:
            assert artifact in ARTIFACT_NAMES, f"{stage['name']} produces unknown artifact {artifact!r}"


def test_required_inputs_come_from_an_earlier_stage(manifest: dict) -> None:
    produced_so_far: set[str] = set()
    for stage in manifest["stages"]:
        for artifact in stage.get("required_artifacts_in") or []:
            assert artifact in produced_so_far, (
                f"{stage['name']} requires {artifact!r} before any earlier stage produces it"
            )
        produced_so_far.update(stage.get("produces") or [])


def test_every_stage_skill_resolves_to_its_director(manifest: dict) -> None:
    for stage in manifest["stages"]:
        skill = stage["skill"]
        assert (SKILLS_ROOT / f"{skill}.md").is_file(), f"missing skill file for {skill!r}"
        assert SKILLS_ROOT / f"{skill}.md" == _stage_skill_file(stage["name"])


def test_every_required_skill_resolves(manifest: dict) -> None:
    required = manifest["required_skills"]
    assert manifest["orchestration"]["skill"] in required
    for stage in manifest["stages"]:
        assert stage["skill"] in required, f"{stage['skill']} is not in required_skills"
    for skill in required:
        assert (SKILLS_ROOT / f"{skill}.md").is_file(), f"required skill {skill!r} does not exist"


def test_owner_gates_are_on(manifest: dict) -> None:
    gated = {s["name"] for s in manifest["stages"] if s.get("human_approval_default")}
    assert MUST_GATE <= gated, f"missing gates: {sorted(MUST_GATE - gated)}"


def test_gated_directors_end_the_turn(manifest: dict) -> None:
    for stage in manifest["stages"]:
        if not stage.get("human_approval_default"):
            continue
        body = _stage_skill_file(stage["name"]).read_text(encoding="utf-8")
        assert "END YOUR TURN" in body, f"{stage['name']} director does not end the turn at its gate"


def test_storyboard_director_teaches_every_shot_field() -> None:
    schema = json.loads(SHOT_SPECS_SCHEMA.read_text(encoding="utf-8"))
    shot_fields = list(schema["properties"]["shots"]["items"]["properties"])
    assert shot_fields, "shot_specs schema defines no shot fields"
    body = (SKILL_DIR / "storyboard-director.md").read_text(encoding="utf-8")
    missing = [name for name in shot_fields if f"`{name}`" not in body]
    assert not missing, f"storyboard-director.md does not mention shot fields: {missing}"


def test_storyboard_director_names_the_film_tools() -> None:
    body = (SKILL_DIR / "storyboard-director.md").read_text(encoding="utf-8")
    for name in ("film_resolve_shots", "film_compile_shots", "nano3"):
        assert name in body, f"storyboard-director.md does not name {name}"


def test_shoot_director_keeps_media_and_provenance() -> None:
    body = (SKILL_DIR / "shoot-director.md").read_text(encoding="utf-8")
    for phrase in ("components/", "run_face_gate", "@Character", "omni-1.2-flash", "election_id", "seed"):
        assert phrase in body, f"shoot-director.md does not cover {phrase!r}"


def _pipeline_files() -> list[Path]:
    return [MANIFEST_PATH, Path(__file__), *sorted(SKILL_DIR.glob("*.md"))]


@pytest.mark.parametrize("path", _pipeline_files(), ids=lambda p: p.name)
def test_no_arabic_indic_digits(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    hit = NON_LATIN_DIGITS.search(text)
    assert hit is None, f"{path.name} contains a non-Latin digit at offset {hit.start()}"
