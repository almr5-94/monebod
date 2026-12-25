"""Contracts for the cartoon-series pipeline: what an agent reads there must be runnable and true."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from lib.checkpoint import get_pipeline_stages
from lib.pipeline_loader import load_pipeline
from schemas.artifacts import ARTIFACT_NAMES

ROOT = Path(__file__).resolve().parents[2]
PIPELINE = "cartoon-series"
SKILL_DIR = ROOT / "skills" / "pipelines" / PIPELINE
STAGES = {
    "brief": {"brief"},
    "style_pack": {"style_pack", "decision_log"},
    "series_bible": {"series_bible"},
    "cast_design": {"character_design"},
    "rig_library": {"rig_plan", "pose_library", "asset_manifest"},
    "voice_casting": {"voice_cast", "decision_log"},
    "season_plan": {"season_plan", "continuity_ledger"},
    "pilot_test": {"render_report", "qc_report"},
    "publish": {"publish_log"},
}
UNGATED = {"brief", "rig_library"}
NON_LATIN_DIGITS = re.compile("[\u0660-\u0669\u06f0-\u06f9]")


@pytest.fixture(scope="module")
def stages() -> list[dict]:
    return load_pipeline(PIPELINE)["stages"]


def _director(stage: dict) -> str:
    return (ROOT / "skills" / f"{stage['skill']}.md").read_text(encoding="utf-8")


def test_stage_order_and_artifacts(stages):
    assert {s["name"]: set(s["produces"]) for s in stages} == STAGES
    assert [s["name"] for s in stages] == list(STAGES) == get_pipeline_stages(PIPELINE)
    assert set().union(*STAGES.values()) <= set(ARTIFACT_NAMES)


def test_required_inputs_come_from_an_earlier_stage(stages):
    made: set[str] = set()
    for s in stages:
        assert set(s.get("required_artifacts_in") or []) <= made, s["name"]
        made |= set(s["produces"])


def test_skills_exist_and_each_stage_has_its_own_director(stages):
    manifest = load_pipeline(PIPELINE)
    for skill in [manifest["orchestration"]["skill"], *manifest["required_skills"]]:
        assert (ROOT / "skills" / f"{skill}.md").is_file(), skill
    for s in stages:
        assert s["skill"] == f"pipelines/{PIPELINE}/{s['name'].replace('_', '-')}-director"
        assert s["skill"] in manifest["required_skills"]


def test_gates_are_on_and_gated_directors_end_the_turn(stages):
    assert {s["name"] for s in stages if not s["human_approval_default"]} == UNGATED
    for s in stages:
        assert ("END YOUR TURN" in _director(s)) == (s["name"] not in UNGATED), s["name"]


def test_directors_say_exactly_which_tools_are_not_built_yet(stages):
    """The manifest names tools later packages add. An agent must be told, and told again once they exist."""
    from tools.tool_registry import registry

    registry.ensure_discovered()
    for s in stages:
        listed = set(s.get("tools_available") or []) | set(s.get("required_tools") or [])
        missing = {t for t in listed if registry.get(t) is None}
        section = re.search(r"## Not built yet\n(.*?)(?=\n## |\Z)", _director(s), re.S)
        bullets = [line for line in section[1].splitlines() if line.startswith("- ")] if section else []
        told = {t for line in bullets for t in re.findall(r"`(\w+)`", line)}
        assert told == missing, s["name"]


@pytest.mark.parametrize("path", [ROOT / "pipeline_defs" / f"{PIPELINE}.yaml", *sorted(SKILL_DIR.glob("*.md"))],
                         ids=lambda p: p.name)
def test_latin_digits(path):
    assert not NON_LATIN_DIGITS.search(path.read_text(encoding="utf-8"))
