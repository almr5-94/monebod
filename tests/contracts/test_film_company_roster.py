"""Contracts for the film company roster (skills/studio/roster.yaml).

The roster is the single source of truth for Monebod's departments. An agent reads it,
finds its department, then loads the card it names. These checks keep the roster and the
cards in step: every department has a card, every card has the sections an agent relies
on (in the order it expects them), every stage name is a real campaign-film stage, every
hand-off points at a department that exists, and no card carries Arabic-Indic digits.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
ROSTER_PATH = REPO / "skills" / "studio" / "roster.yaml"

STAGES = [
    "brief", "development", "bible", "script", "storyboard", "production_office", "shoot",
    "dailies", "edit", "sound", "compose", "deliverables", "qc", "publish",
]

REQUIRED_HEADINGS = [
    "## Who you are",
    "## What you own",
    "## When you are called",
    "## Inputs you read",
    "## How you work",
    "## Atomic checklist",
    "## Craft standards",
    "## Tools",
    "## Quality bar",
    "## Hand-off",
    "## Never",
]

# Arabic-Indic (U+0660-0669) and Extended Arabic-Indic (U+06F0-06F9) digits.
NON_LATIN_DIGITS = re.compile("[\u0660-\u0669\u06F0-\u06F9]")


def _roster() -> dict:
    return yaml.safe_load(ROSTER_PATH.read_text(encoding="utf-8"))


ROSTER = _roster()
DEPARTMENTS = ROSTER["departments"]
DEPT_IDS = [d["id"] for d in DEPARTMENTS]


def test_roster_version_and_shape():
    assert ROSTER["version"] == "1.0"
    assert isinstance(ROSTER["divisions"], list)
    assert isinstance(DEPARTMENTS, list)


def test_thirty_one_unique_departments():
    assert len(DEPT_IDS) == 31
    assert len(set(DEPT_IDS)) == 31, "department ids must be unique"


def test_six_divisions_and_every_department_has_one():
    division_ids = [d["id"] for d in ROSTER["divisions"]]
    assert len(division_ids) == 6
    assert len(set(division_ids)) == 6
    for dept in DEPARTMENTS:
        assert dept["division"] in division_ids, f"{dept['id']}: unknown division {dept['division']}"


def test_every_division_has_a_department():
    used = {d["division"] for d in DEPARTMENTS}
    for division in ROSTER["divisions"]:
        assert division["id"] in used, f"division {division['id']} has no department"


@pytest.mark.parametrize("dept", DEPARTMENTS, ids=DEPT_IDS)
def test_department_fields_present(dept):
    for key in ("id", "name", "division", "card", "stages", "owns", "reviews", "tools", "hands_off_to"):
        assert key in dept, f"{dept.get('id')}: missing {key}"
    for key in ("stages", "owns", "reviews", "tools", "hands_off_to"):
        assert isinstance(dept[key], list), f"{dept['id']}: {key} must be a list"
    assert dept["stages"], f"{dept['id']}: no stages"
    assert dept["owns"], f"{dept['id']}: owns nothing"
    assert dept["tools"], f"{dept['id']}: no tools"


@pytest.mark.parametrize("dept", DEPARTMENTS, ids=DEPT_IDS)
def test_stages_are_campaign_film_stages(dept):
    for stage in dept["stages"]:
        assert stage in STAGES, f"{dept['id']}: unknown stage {stage}"


@pytest.mark.parametrize("dept", DEPARTMENTS, ids=DEPT_IDS)
def test_hand_offs_point_at_real_departments(dept):
    for target in dept["hands_off_to"]:
        assert target in DEPT_IDS, f"{dept['id']}: hands off to unknown department {target}"
        assert target != dept["id"], f"{dept['id']}: hands off to itself"


def test_every_stage_has_a_department():
    covered = {stage for dept in DEPARTMENTS for stage in dept["stages"]}
    missing = [s for s in STAGES if s not in covered]
    assert not missing, f"stages with no department: {missing}"


@pytest.mark.parametrize("dept", DEPARTMENTS, ids=DEPT_IDS)
def test_card_exists_and_has_headings_in_order(dept):
    card = REPO / dept["card"]
    assert card.is_file(), f"{dept['id']}: card {dept['card']} does not exist"
    assert card.name == f"{dept['id']}.md", f"{dept['id']}: card file name must match the id"
    text = card.read_text(encoding="utf-8")
    lines = text.splitlines()
    assert lines and lines[0].strip() == f"# {dept['name']}", (
        f"{dept['id']}: first line must be '# {dept['name']}'"
    )
    heading_lines = [ln.strip() for ln in lines if ln.startswith("## ")]
    positions = []
    for heading in REQUIRED_HEADINGS:
        assert heading in heading_lines, f"{dept['id']}: missing heading {heading!r}"
        positions.append(heading_lines.index(heading))
    assert positions == sorted(positions), f"{dept['id']}: headings out of order"


@pytest.mark.parametrize("dept", DEPARTMENTS, ids=DEPT_IDS)
def test_card_has_checklist_and_depth(dept):
    text = (REPO / dept["card"]).read_text(encoding="utf-8")
    checklist = text.split("## Atomic checklist", 1)[1].split("## Craft standards", 1)[0]
    assert "- [ ]" in checklist, f"{dept['id']}: atomic checklist has no checkbox items"
    line_count = len(text.splitlines())
    assert 120 <= line_count <= 260, f"{dept['id']}: card is {line_count} lines (target 120-260)"


@pytest.mark.parametrize("dept", DEPARTMENTS, ids=DEPT_IDS)
def test_card_has_only_latin_digits(dept):
    text = (REPO / dept["card"]).read_text(encoding="utf-8")
    bad = NON_LATIN_DIGITS.findall(text)
    assert not bad, f"{dept['id']}: Arabic-Indic digits found: {bad[:5]}"


def test_studio_readme_and_roster_digits():
    for path in (ROSTER_PATH, REPO / "skills" / "studio" / "README.md"):
        assert path.is_file(), f"{path} missing"
        assert not NON_LATIN_DIGITS.search(path.read_text(encoding="utf-8")), f"{path}: Arabic-Indic digits"
