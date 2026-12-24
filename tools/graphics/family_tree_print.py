"""Painted family tree wall prints: a family's own list -> checked print PDFs.

The engine of the ``family-tree`` pipeline. It wraps the vendored
``.agents/skills/family-tree-print`` skill, which reads the list, paints the
tree (trunk, boughs, leaves, border) and compares every name in the finished
picture with the list. Local and free: no picture service is called and the
family's names never leave the machine.

* ``read`` -- read the list; returns what it holds, the doubts to settle, the
  letter height at each sheet size, and the multiple-choice questions to ask.
* ``make`` -- paint one sheet each for the men, the women of the family and
  everyone, as a draft or for print, and check them.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolStability,
    ToolStatus,
    ToolTier,
)
from tools.graphics.page_render import ARABIC_INDIC_DIGITS, find_chromium, pdf_report

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / ".agents" / "skills" / "family-tree-print"
SCRIPT = SKILL / "scripts" / "family_tree.py"
SHEETS = ("men", "women", "everyone")


class FamilyTreePrint(BaseTool):
    name = "family_tree_print"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "layout_render"
    provider = "local"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC

    dependencies = ["python:numpy", "python:PIL", "cmd:node"]
    install_instructions = (
        "Needs Node 18+, a headless Chromium (`npx playwright install chromium`, or OM_CHROMIUM), and the Python "
        "packages numpy and Pillow. Excel lists also need openpyxl. All are in requirements.txt."
    )
    agent_skills = ["family-tree-print"]

    capabilities = ["read_family_list", "paint_family_tree", "check_names_against_list", "render_print_pdf"]
    supports = {
        "inputs": ["csv", "tsv", "xlsx", "ged", "json", "txt"],
        "sheets": list(SHEETS),
        "formats": ["pdf", "svg", "png"],
        "rtl": True,
        "cost": "free (local)",
    }
    best_for = [
        "a family tree for the wall, from a family's own list",
        "large prints with hundreds of names in Arabic or English, each one checked",
    ]
    not_good_for = [
        "organisation charts and interactive or star-map lineage charts",
        "trees with fewer than 8 people",
    ]
    resource_profile = ResourceProfile(cpu_cores=4, ram_mb=4096, vram_mb=0, disk_mb=500)
    idempotency_key_fields = ["operation", "file", "project_dir", "family", "who", "size", "title", "draft"]
    side_effects = ["writes records/ and renders/ under the project; earlier prints move to components/"]
    user_visible_verification = [
        "Open every preview picture and look for touching names and bare patches",
        "data.checks.pass is true: everyone on the list is drawn once, with the right name and generation",
    ]

    input_schema = {
        "type": "object",
        "required": ["operation", "project_dir"],
        "properties": {
            "operation": {"type": "string", "enum": ["read", "make"]},
            "project_dir": {"type": "string", "description": "projects/<id>; records/ and renders/ are written inside it"},
            "file": {"type": "string", "description": "read: the family's list"},
            "columns": {"type": "object", "description": 'read: role -> column name, e.g. {"father": "Parent no."}'},
            "sheet": {"type": "string", "description": "read: name of the Excel sheet"},
            "unify_spelling": {"type": "boolean", "default": False, "description": "read: one spelling per name, the most common"},
            "family": {"type": "string", "description": "make: family name for the titles"},
            "who": {"type": "array", "items": {"type": "string", "enum": list(SHEETS)}, "default": ["men"]},
            "size": {
                "type": "object",
                "description": 'make: sheet (or "all") -> recommended, smaller, larger, or centimetres as "150x110"',
            },
            "title": {"type": "object", "description": "make: sheet -> title, instead of the one built from the family name"},
            "colour": {"type": "string", "enum": ["living", "branch", "generation", "sex", "kin"]},
            "theme": {"type": "string", "default": "manuscript"},
            "font": {
                "type": "string",
                "enum": ["amiri"],
                "default": "amiri",
                "description": "Lettering, from print-studio/fonts/FONTS.yaml",
            },
            "art": {"type": "string", "description": "make: JSON file naming painted border, paper or bark pieces of the project's own"},
            "draft": {"type": "boolean", "default": False, "description": "make: coarse painting, final layout, in about a minute"},
            "detail": {"type": "number", "description": "make: painted dots per unit; a draft uses 1.5, less is coarser and quicker"},
            "timeout_seconds": {"type": "integer", "default": 3600},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "facts": {"type": "object"},
            "report": {"type": "object"},
            "print_render": {"type": "object"},
            "checks": {"type": "object"},
        },
    }

    def get_status(self) -> ToolStatus:
        try:
            self.check_dependencies()
        except Exception:
            return ToolStatus.UNAVAILABLE
        return ToolStatus.AVAILABLE if SCRIPT.exists() and shutil.which("node") and find_chromium() else ToolStatus.UNAVAILABLE

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        if inputs.get("operation") == "read":
            return 5.0
        sheets = len(inputs.get("who") or ["men"])
        return (75.0 if inputs.get("draft") else 400.0) * ((sheets + 1) // 2)

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def _run(self, args: list[str], timeout: int) -> subprocess.CompletedProcess:
        env = {**os.environ, "CHROME": find_chromium() or ""}
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=timeout, env=env)

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        project = Path(inputs.get("project_dir") or "")
        if not inputs.get("project_dir"):
            return ToolResult(success=False, error="project_dir is required (projects/<id>)")
        operation = inputs.get("operation")
        if operation not in ("read", "make"):
            return ToolResult(success=False, error=f"Unknown operation {operation!r}; use read or make")
        try:
            result = (self._read if operation == "read" else self._make)(project.resolve(), inputs)
        except subprocess.TimeoutExpired as exc:
            return ToolResult(success=False, error=f"Stopped after {exc.timeout:.0f}s; draft first, or raise timeout_seconds")
        result.duration_seconds = round(time.time() - start, 2)
        return result

    def _read(self, project: Path, inputs: dict[str, Any]) -> ToolResult:
        source = Path(inputs.get("file") or "")
        if not source.is_file():
            return ToolResult(success=False, error=f"The family's list was not found: {inputs.get('file')!r}")
        records = project / "records"
        args = ["read", str(source.resolve()), str(records)]
        if inputs.get("sheet"):
            args += ["--sheet", str(inputs["sheet"])]
        if inputs.get("unify_spelling"):
            args.append("--unify")
        if inputs.get("columns"):
            args += ["--map", *(f"{role}={column}" for role, column in inputs["columns"].items())]
        proc = self._run(args, int(inputs.get("timeout_seconds") or 3600))
        if proc.returncode:
            return ToolResult(success=False, error=(proc.stderr or proc.stdout).strip()[-900:])
        facts = json.loads((records / "facts.json").read_text(encoding="utf-8"))
        return ToolResult(
            success=True,
            data={"facts": facts, "summary": proc.stdout.strip()},
            artifacts=[str(records / "family.json"), str(records / "facts.json")],
        )

    def _make(self, project: Path, inputs: dict[str, Any]) -> ToolResult:
        records = project / "records"
        if not (records / "facts.json").is_file():
            return ToolResult(success=False, error="Read the family's list first (operation: read)")
        draft = bool(inputs.get("draft"))
        out = project / "renders" / "drafts" if draft else project / "renders"
        who = inputs.get("who") or ["men"]
        args = ["make", str(records), "--who", ",".join(who), "--out", str(out), "--font", inputs.get("font") or "amiri"]
        for key in ("family", "colour", "theme", "art", "detail"):
            if inputs.get(key):
                args += [f"--{key}", str(inputs[key])]
        for key in ("size", "title"):
            if inputs.get(key):
                args += [f"--{key}", *(str(v) if k == "all" else f"{k}={v}" for k, v in inputs[key].items())]
        if draft:
            args.append("--draft")
        began = time.time()
        proc = self._run(args, int(inputs.get("timeout_seconds") or 3600))
        report_file = out / "report.json"
        if not report_file.is_file() or report_file.stat().st_mtime < began - 1:
            return ToolResult(success=False, error=(proc.stderr or proc.stdout).strip()[-900:])
        report = json.loads(report_file.read_text(encoding="utf-8"))
        outputs, sources, artifacts, problems = [], [], [], []
        for sheet in report["sheets"]:
            wrong = self._problems(sheet)
            problems += [f"{sheet['sheet']}: {p}" for p in wrong]
            files = sheet.get("files") or {}
            if not files:
                continue
            artifacts += files.values()
            rel = {k: os.path.relpath(v, project) for k, v in files.items()}
            sources.append(rel["svg"])
            common = {"frame_id": sheet["sheet"], "checks_pass": not wrong, "problems": wrong}
            mm = [round(10 * c, 1) for c in sheet["cm"]]
            outputs.append({"path": rel["pdf"], "format": "pdf", "pages": 1, "page_size_mm": mm, "page_previews": [rel["preview"]], **common})
            outputs.append({"path": rel["preview"], "format": "png", **common})
        data: dict[str, Any] = {"report": report, "checks": {"pass": not problems, "problems": problems}}
        if outputs:
            data["print_render"] = {"version": "1.0", "source_html": sources, "outputs": outputs, "renderer": self.name}
        return ToolResult(success=not problems, data=data, artifacts=artifacts, error="; ".join(problems) or None)

    @staticmethod
    def _problems(sheet: dict[str, Any]) -> list[str]:
        """What must be fixed before a print shop sees this sheet."""
        if sheet.get("error"):
            return [sheet["error"]]
        found = [f"{k}: {', '.join(map(str, v[:8]))}" for k, v in sheet["check"].items() if isinstance(v, list) and v]
        if not sheet["check"]["pass"] and not found:
            found.append("no names were found in the picture")
        if ARABIC_INDIC_DIGITS.search(Path(sheet["files"]["svg"]).read_text(encoding="utf-8")):
            found.append("digits that are not 0-9 in the text")
        pdf = pdf_report(Path(sheet["files"]["pdf"]))
        if pdf["pages"] != 1:
            found.append(f"the PDF has {pdf['pages']} pages, expected 1")
        want = [10 * c for c in sheet["cm"]]
        if any(abs(a - b) > 1.5 for a, b in zip(pdf["page_sizes_mm"][0], want)):
            found.append(f"the page is {pdf['page_sizes_mm'][0]} mm, expected {want}")
        if pdf["fonts_not_embedded"]:
            found.append("fonts not embedded: " + ", ".join(pdf["fonts_not_embedded"]))
        return found
