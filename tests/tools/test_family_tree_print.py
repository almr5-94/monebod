"""family_tree_print: a family's list in, checked wall prints out.

The names below are invented by the skill's own sample maker. Painting needs
Node and a headless Chromium and is skipped on machines without them.
"""

from __future__ import annotations

import csv
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from schemas.artifacts import validate_artifact
from tools.graphics.family_tree_print import SCRIPT, SKILL, FamilyTreePrint
from tools.graphics.page_render import find_chromium
from tools.tool_registry import registry

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="no Node on this machine")
needs_painting = pytest.mark.skipif(
    shutil.which("node") is None or find_chromium() is None, reason="painting needs Node and a headless Chromium"
)


def _list(tmp: Path, n: int = 24, lang: str = "ar") -> Path:
    out = tmp / "family.csv"
    subprocess.run([sys.executable, str(SKILL / "scripts/sample_family.py"), str(n), str(out), "--lang", lang, "--seed", "7"], check=True)
    return out


def _run(**inputs):
    return FamilyTreePrint().execute(inputs)


def _check(project: Path, svg: Path, who: str) -> dict:
    proc = subprocess.run([sys.executable, str(SCRIPT), "check", str(project / "records/family.json"), str(svg), who], capture_output=True, text=True)
    return json.loads(proc.stdout) | {"exit": proc.returncode}


def test_the_registry_offers_the_tool():
    registry.discover()
    tool = registry.get("family_tree_print")
    assert tool is not None and tool.estimate_cost({"operation": "make"}) == 0


@needs_node
def test_reading_a_list_says_what_it_holds_and_what_to_ask(tmp_path):
    source = _list(tmp_path)
    rows = list(csv.DictReader(source.open(encoding="utf-8")))
    r = _run(operation="read", project_dir=str(tmp_path / "p"), file=str(source))
    assert r.success, r.error
    facts = r.data["facts"]
    assert facts["men"] == sum(x["الجنس"] == "ذكر" for x in rows)
    assert facts["startCount"] == 1 and facts["language"] == "ar"
    assert {"who", "size", "title"} <= {q["id"] for q in facts["questions"]}
    assert all(2 <= len(q["options"]) <= 4 for q in facts["questions"])


@needs_node
def test_a_name_spelled_two_ways_is_reported_and_unified_only_on_request(tmp_path):
    source = tmp_path / "f.csv"
    names = ["سالم", "أحمد", "احمد", "أحمد", "خالد", "بدر", "ناصر", "علي", "فهد"]
    source.write_text("id,name,father,sex\n" + "".join(f"{i},{n},{'' if i == 0 else 0 if i < 5 else 1},M\n" for i, n in enumerate(names)), encoding="utf-8")
    asked = _run(operation="read", project_dir=str(tmp_path / "p"), file=str(source)).data["facts"]
    assert [[v["name"] for v in g] for g in asked["spellings"]] == [["أحمد", "احمد"]] and not asked["unified"]
    done = _run(operation="read", project_dir=str(tmp_path / "p"), file=str(source), unify_spelling=True).data["facts"]
    assert [(c["was"], c["now"]) for c in done["unified"]] == [("احمد", "أحمد")]


def test_refusals_say_why(tmp_path):
    assert "not found" in _run(operation="read", project_dir=str(tmp_path), file="nowhere.csv").error
    assert "Read the family's list first" in _run(operation="make", project_dir=str(tmp_path)).error


@pytest.fixture(scope="module")
def painted(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("tree")
    source, project = _list(tmp, 26), tmp / "p"
    rows = source.read_text(encoding="utf-8").splitlines()
    # one mother written under two husbands: she must stand beside each of them
    cells = [r.split(",") for r in rows]
    fathers = list(dict.fromkeys(c[2] for c in cells[1:] if c[2]))
    wife = next(c[3] for c in cells if c[2] == fathers[1])
    for c in cells:
        if c[2] == fathers[2]:
            c[3] = wife
    source.write_text("\n".join(",".join(c) for c in cells) + "\n", encoding="utf-8")
    assert _run(operation="read", project_dir=str(project), file=str(source)).success
    return project, _run(operation="make", project_dir=str(project), family="المثال", who=["men", "everyone"], size={"all": "60x44"}, draft=True, detail=0.6)


@needs_painting
def test_the_prints_are_painted_checked_and_ready_to_record(painted):
    project, r = painted
    assert r.success, r.error
    assert r.data["checks"] == {"pass": True, "problems": []}
    validate_artifact("print_render", r.data["print_render"])
    pdfs = [o for o in r.data["print_render"]["outputs"] if o["format"] == "pdf"]
    assert [o["frame_id"] for o in pdfs] == ["men", "everyone"]
    assert all(o["page_size_mm"] == [600, 440] and (project / o["path"]).stat().st_size > 50_000 for o in pdfs)
    everyone = r.data["report"]["sheets"][1]
    assert everyone["check"]["namedAgainBesideHusband"] >= 1


@needs_painting
def test_the_name_check_catches_a_spoiled_picture(painted, tmp_path):
    project, r = painted
    svg = Path(r.data["report"]["sheets"][0]["files"]["svg"]).read_text(encoding="utf-8")
    name = re.findall(r'<text transform[^>]*data-id="[^"]*"[^>]*>[^<]*</text>', svg)[3]
    spoiled = {
        "missing": svg.replace(name, ""),
        "drawnTwice": svg.replace(name, name * 2),
        "wrongName": svg.replace(name, re.sub(">[^<]*<", ">زيدون<", name)),
        "wrongGeneration": svg.replace(name, re.sub(r'data-gen="\d+"', 'data-gen="9"', name)),
    }
    for fault, text in spoiled.items():
        f = tmp_path / f"{fault}.svg"
        f.write_text(text, encoding="utf-8")
        found = _check(project, f, "men")
        assert found["exit"] == 1 and found[fault], fault


@needs_painting
def test_a_second_print_keeps_the_first(painted):
    project, r = painted
    again = _run(operation="make", project_dir=str(project), family="المثال", who=["men"], size={"men": "60x44"}, draft=True, detail=0.6)
    assert again.success, again.error
    kept = list((project / "renders/drafts/components").rglob("*.pdf"))
    assert [k.name for k in kept] == [Path(r.data["report"]["sheets"][0]["files"]["pdf"]).name]


def test_family_records_needs_an_answer_to_every_doubt():
    import jsonschema

    good = {
        "version": "1.0", "source_file": "in/family.csv", "family_file": "records/family.json", "people": 24, "generations": 4,
        "sheets": {"men": 13}, "doubts": [{"what": "Two spellings of one name", "answer": "Use the first"}],
    }
    validate_artifact("family_records", good)
    with pytest.raises(jsonschema.ValidationError):
        validate_artifact("family_records", {**good, "doubts": [{"what": "Two spellings of one name"}]})
