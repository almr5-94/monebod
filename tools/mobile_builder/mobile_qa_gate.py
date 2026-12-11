"""Mobile QA gate tool: runs Flutter analyze/test/build checks and policy verification.

Supports:
- ``flutter analyze`` (default enabled for Flutter projects)
- ``flutter test`` (optional)
- ``flutter build web`` (when ``build_web=True``)
- ``flutter build apk`` (when ``build_apk=True``)
- Latin-digits-only compliance check (no literal Arabic-Indic/Persian digits)
- Xcode ``DEVELOPMENT_TEAM`` presence check in ``project.pbxproj``
- Zero-Vercel check
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any, Optional

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)
from tools.mobile_builder.mobile_scaffold import (
    ARABIC_INDIC_DIGITS_RE,
    build_flutter_env,
    detect_framework,
    extract_development_team,
    find_flutter_bin,
    run_tool_subprocess,
)

_SOURCE_EXTENSIONS = {".dart", ".ts", ".tsx", ".js", ".jsx", ".json", ".yaml", ".yml", ".html"}
_IGNORED_DIRS = {".dart_tool", ".git", "build", "node_modules", "Pods", ".gradle", "DerivedData"}


def _scan_arabic_indic_digits(project_dir: Path) -> list[dict[str, Any]]:
    """Return any literal Arabic-Indic / Persian digit occurrences in app source files."""
    violations: list[dict[str, Any]] = []
    for path in sorted(project_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in _SOURCE_EXTENSIONS:
            continue
        rel = path.relative_to(project_dir)
        if any(part in _IGNORED_DIRS for part in rel.parts):
            continue
        # Unit tests that exercise toLatinDigits('١٢٣') intentionally pass test strings.
        if rel.parts and rel.parts[0] in ("test", "__tests__"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if "toLatinDigits(" in line:
                continue
            if ARABIC_INDIC_DIGITS_RE.search(line):
                violations.append(
                    {"file": str(rel), "line": lineno, "snippet": line.strip()[:120]}
                )
    return violations


def _check_no_vercel(project_dir: Path) -> list[str]:
    """Ensure zero Vercel configuration files or package dependencies exist."""
    findings: list[str] = []
    for candidate in ("vercel.json", ".vercel"):
        if (project_dir / candidate).exists():
            findings.append(candidate)
    pkg_json = project_dir / "package.json"
    if pkg_json.is_file():
        text = pkg_json.read_text(encoding="utf-8", errors="replace")
        if "@vercel/" in text or '"vercel"' in text:
            findings.append("package.json:vercel")
    return findings


class MobileQaGate(BaseTool):
    name = "mobile_qa_gate"
    version = "0.1.0"
    tier = ToolTier.ANALYZE
    capability = "mobile_builder"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies: list[str] = []
    install_instructions = (
        "Requires Flutter SDK on PATH or FLUTTER_BIN (~/flutter/bin/flutter or Homebrew) for Flutter analyze/build checks."
    )

    capabilities = [
        "flutter_analyze",
        "flutter_build_web",
        "flutter_build_apk",
        "flutter_test",
        "latin_digit_audit",
        "ios_team_id_audit",
    ]
    supports = {
        "frameworks": ["flutter", "expo"],
        "flutter_analyze": True,
        "flutter_build_web": True,
        "flutter_build_apk": True,
        "latin_digits_only": True,
    }
    best_for = [
        "Running flutter analyze, flutter build web, and flutter build apk verification gates",
        "Auditing iOS DEVELOPMENT_TEAM, ar-KW-u-nu-latn Latin digits, and zero-Vercel compliance",
    ]
    not_good_for = [
        "iOS IPA compilation on Linux (requires macOS Xcode; use mobile_package_export)",
    ]

    input_schema = {
        "type": "object",
        "required": ["project_dir"],
        "properties": {
            "project_dir": {"type": "string"},
            "framework": {"type": "string", "enum": ["flutter", "expo"]},
            "run_analyze": {"type": "boolean", "default": True},
            "run_test": {"type": "boolean", "default": False},
            "build_web": {"type": "boolean", "default": False},
            "build_apk": {"type": "boolean", "default": False},
            "apk_mode": {"type": "string", "enum": ["release", "debug"], "default": "release"},
            "check_latin_digits": {"type": "boolean", "default": True},
            "check_ios_team_id": {"type": "boolean", "default": True},
            "check_no_vercel": {"type": "boolean", "default": True},
            "flutter_bin": {"type": "string"},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "passed": {"type": "boolean"},
            "framework": {"type": "string"},
            "analyze_passed": {"type": "boolean"},
            "test_passed": {"type": "boolean"},
            "web_build_passed": {"type": "boolean"},
            "apk_build_passed": {"type": "boolean"},
            "web_dir": {"type": "string"},
            "apk_path": {"type": "string"},
            "latin_digits_ok": {"type": "boolean"},
            "ios_team_id": {"type": "string"},
            "checks": {"type": "object"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=2048, vram_mb=0, disk_mb=500, network_required=False
    )
    side_effects = ["may produce Flutter web/apk build artifacts under project_dir/build"]
    user_visible_verification = [
        "Inspect checks summary and verify built web/apk outputs when requested",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        raw_dir = inputs.get("project_dir")
        if not raw_dir:
            return ToolResult(success=False, error="project_dir is required")

        project_dir = Path(str(raw_dir)).expanduser().resolve()
        if not project_dir.is_dir():
            return ToolResult(success=False, error=f"project_dir not found: {project_dir}")

        framework = str(inputs.get("framework") or detect_framework(project_dir)).strip().lower()
        run_analyze = bool(inputs.get("run_analyze", True))
        run_test = bool(inputs.get("run_test", False))
        build_web = bool(inputs.get("build_web", False))
        build_apk = bool(inputs.get("build_apk", False))
        apk_mode = str(inputs.get("apk_mode", "release")).strip().lower()
        check_latin_digits = bool(inputs.get("check_latin_digits", True))
        check_ios_team_id = bool(inputs.get("check_ios_team_id", True))
        check_no_vercel = bool(inputs.get("check_no_vercel", True))

        checks: dict[str, dict[str, Any]] = {}
        artifacts: list[str] = []
        failures: list[str] = []

        # 1. Latin digits compliance
        arabic_violations: list[dict[str, Any]] = []
        latin_digits_ok = True
        if check_latin_digits:
            arabic_violations = _scan_arabic_indic_digits(project_dir)
            latin_digits_ok = len(arabic_violations) == 0
            checks["latin_digits"] = {
                "passed": latin_digits_ok,
                "violations": arabic_violations,
            }
            if not latin_digits_ok:
                failures.append(f"Found {len(arabic_violations)} Arabic-Indic digit occurrences")

        # 2. Zero Vercel compliance
        if check_no_vercel:
            vercel_hits = _check_no_vercel(project_dir)
            no_vercel_ok = len(vercel_hits) == 0
            checks["no_vercel"] = {"passed": no_vercel_ok, "findings": vercel_hits}
            if not no_vercel_ok:
                failures.append(f"Vercel references found: {vercel_hits}")

        analyze_passed: Optional[bool] = None
        test_passed: Optional[bool] = None
        web_build_passed: Optional[bool] = None
        apk_build_passed: Optional[bool] = None
        web_dir: Optional[str] = None
        apk_path: Optional[str] = None
        ios_team_id: Optional[str] = None

        if framework == "flutter":
            flutter_path = find_flutter_bin(inputs.get("flutter_bin"))
            flutter_env = build_flutter_env(flutter_path)

            if check_ios_team_id and (project_dir / "ios").is_dir():
                pbxproj = project_dir / "ios" / "Runner.xcodeproj" / "project.pbxproj"
                ios_team_id = extract_development_team(pbxproj)
                team_ok = bool(ios_team_id)
                checks["ios_team_id"] = {"passed": team_ok, "team_id": ios_team_id}
                if not team_ok:
                    failures.append("Missing DEVELOPMENT_TEAM in ios/Runner.xcodeproj/project.pbxproj")

            needs_flutter = run_analyze or run_test or build_web or build_apk
            if needs_flutter and flutter_path is None:
                failures.append("Flutter binary not found")
                checks["flutter_cli"] = {"passed": False, "detail": "flutter binary not found"}
            elif flutter_path is not None:
                if run_analyze:
                    t0 = time.monotonic()
                    proc = run_tool_subprocess(
                        [str(flutter_path), "analyze"],
                        cwd=project_dir,
                        env=flutter_env,
                        timeout=240,
                    )
                    analyze_passed = proc.returncode == 0
                    output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
                    checks["flutter_analyze"] = {
                        "passed": analyze_passed,
                        "output": output,
                        "duration_seconds": round(time.monotonic() - t0, 3),
                    }
                    if not analyze_passed:
                        failures.append("flutter analyze failed")

                if run_test:
                    t0 = time.monotonic()
                    proc = run_tool_subprocess(
                        [str(flutter_path), "test"],
                        cwd=project_dir,
                        env=flutter_env,
                        timeout=300,
                    )
                    test_passed = proc.returncode == 0
                    output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
                    checks["flutter_test"] = {
                        "passed": test_passed,
                        "output": output,
                        "duration_seconds": round(time.monotonic() - t0, 3),
                    }
                    if not test_passed:
                        failures.append("flutter test failed")

                if build_web:
                    t0 = time.monotonic()
                    proc = run_tool_subprocess(
                        [str(flutter_path), "build", "web"],
                        cwd=project_dir,
                        env=flutter_env,
                        timeout=360,
                    )
                    web_build_passed = proc.returncode == 0
                    candidate_web = project_dir / "build" / "web"
                    if web_build_passed and candidate_web.is_dir():
                        web_dir = str(candidate_web)
                        artifacts.append(web_dir)
                    output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
                    checks["flutter_build_web"] = {
                        "passed": web_build_passed,
                        "web_dir": web_dir,
                        "output": output,
                        "duration_seconds": round(time.monotonic() - t0, 3),
                    }
                    if not web_build_passed:
                        failures.append("flutter build web failed")

                if build_apk:
                    t0 = time.monotonic()
                    apk_cmd = [str(flutter_path), "build", "apk"]
                    if apk_mode == "debug":
                        apk_cmd.append("--debug")
                    proc = run_tool_subprocess(
                        apk_cmd,
                        cwd=project_dir,
                        env=flutter_env,
                        timeout=600,
                    )
                    apk_build_passed = proc.returncode == 0
                    apk_candidates = sorted(
                        (project_dir / "build" / "app" / "outputs").rglob("*.apk")
                    ) if (project_dir / "build" / "app" / "outputs").exists() else []
                    if apk_candidates:
                        apk_path = str(apk_candidates[0])
                        artifacts.extend(str(p) for p in apk_candidates)
                    output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
                    checks["flutter_build_apk"] = {
                        "passed": apk_build_passed,
                        "apk_path": apk_path,
                        "output": output,
                        "duration_seconds": round(time.monotonic() - t0, 3),
                    }
                    if not apk_build_passed:
                        failures.append("flutter build apk failed")
        else:
            # Expo QA verification
            app_json_path = project_dir / "app.json"
            if not app_json_path.is_file():
                checks["expo_app_json"] = {"passed": False, "detail": "app.json missing"}
                failures.append("Expo app.json missing")
            else:
                try:
                    parsed = json.loads(app_json_path.read_text(encoding="utf-8"))
                    extra = (parsed.get("expo") or {}).get("extra") or {}
                    locale_ok = extra.get("locale") == "ar-KW-u-nu-latn"
                    checks["expo_app_json"] = {"passed": locale_ok, "locale": extra.get("locale")}
                    if not locale_ok:
                        failures.append("Expo app.json extra.locale is not 'ar-KW-u-nu-latn'")
                except Exception as exc:
                    checks["expo_app_json"] = {"passed": False, "detail": str(exc)}
                    failures.append(f"Invalid app.json: {exc}")

            if run_analyze:
                tsc = shutil.which("tsc")
                if tsc and (project_dir / "node_modules").is_dir():
                    proc = run_tool_subprocess([tsc, "--noEmit"], cwd=project_dir, timeout=180)
                    analyze_passed = proc.returncode == 0
                    checks["expo_typecheck"] = {
                        "passed": analyze_passed,
                        "output": ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip(),
                    }
                    if not analyze_passed:
                        failures.append("TypeScript typecheck failed")
                else:
                    has_ts = (project_dir / "tsconfig.json").is_file() and (project_dir / "App.tsx").is_file()
                    analyze_passed = has_ts
                    checks["expo_structure"] = {
                        "passed": has_ts,
                        "detail": "tsconfig.json and App.tsx present (node_modules not installed for tsc)",
                    }
                    if not has_ts:
                        failures.append("Missing tsconfig.json or App.tsx")

        passed = len(failures) == 0
        return ToolResult(
            success=passed,
            error="; ".join(failures) if failures else None,
            data={
                "passed": passed,
                "framework": framework,
                "project_dir": str(project_dir),
                "analyze_passed": analyze_passed,
                "test_passed": test_passed,
                "web_build_passed": web_build_passed,
                "apk_build_passed": apk_build_passed,
                "web_dir": web_dir,
                "apk_path": apk_path,
                "latin_digits_ok": latin_digits_ok,
                "arabic_indic_violations": arabic_violations,
                "ios_team_id": ios_team_id,
                "checks": checks,
            },
            artifacts=artifacts,
            duration_seconds=round(time.monotonic() - started, 3),
        )
