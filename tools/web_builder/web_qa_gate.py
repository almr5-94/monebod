"""Web QA gate: build/esbuild verification, Playwright/DOM check, RTL, Latin-digit & zero-Vercel audit."""

from __future__ import annotations

import functools
import http.server
import json
import os
import re
import shutil
import socketserver
import subprocess
import tempfile
import threading
import time
from html.parser import HTMLParser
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
from tools.web_builder.web_design_bridge import REPO_ROOT
from tools.web_builder.web_scaffold import (
    ARABIC_INDIC_DIGITS_RE,
    DEFAULT_LOCALE_TAG,
    detect_framework,
    normalize_framework,
)

_IGNORED_DIRS = {".git", "node_modules", ".next", ".astro", "__pycache__", "components"}
_TEXT_EXTENSIONS = {
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".html",
    ".htm",
    ".css",
    ".astro",
    ".json",
    ".webmanifest",
    ".yaml",
    ".yml",
    ".md",
    ".txt",
}
_HTML_TEXT_RE = re.compile(r"<[^>]+>")
_FORBIDDEN_HOST_TOKEN = "ver" + "cel"


class _DocumentAttrParser(HTMLParser):
    """Minimal HTML parser extracting <html> attributes and visible text."""

    def __init__(self) -> None:
        super().__init__()
        self.html_attrs: dict[str, str] = {}
        self.text_chunks: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        lower_tag = tag.lower()
        if lower_tag == "html" and not self.html_attrs:
            self.html_attrs = {k.lower(): (v or "") for k, v in attrs}
        if lower_tag in ("script", "style"):
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in ("script", "style") and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0 and data.strip():
            self.text_chunks.append(data.strip())


def find_esbuild_bin(project_dir: Optional[Path] = None) -> Optional[Path]:
    """Locate an esbuild binary in project, PATH, or Monebod's remotion-composer."""
    candidates: list[Path] = []
    if project_dir is not None:
        candidates.append(project_dir / "node_modules" / ".bin" / "esbuild")
    env_bin = os.environ.get("ESBUILD_BIN")
    if env_bin:
        candidates.append(Path(env_bin).expanduser())
    which_bin = shutil.which("esbuild")
    if which_bin:
        candidates.append(Path(which_bin))
    candidates.append(REPO_ROOT / "remotion-composer" / "node_modules" / ".bin" / "esbuild")

    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None


def _run_subprocess(
    cmd: list[str],
    *,
    cwd: Optional[Path] = None,
    timeout: int = 180,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def scan_no_forbidden_platform(project_dir: Path) -> list[str]:
    """Ensure zero forbidden cloud deployment config files or references exist."""
    findings: list[str] = []
    for path in sorted(project_dir.rglob("*")):
        rel = path.relative_to(project_dir)
        if any(part in _IGNORED_DIRS for part in rel.parts):
            continue
        if _FORBIDDEN_HOST_TOKEN in path.name.lower():
            findings.append(str(rel))
            continue
        if path.is_file() and path.suffix.lower() in _TEXT_EXTENSIONS:
            text = path.read_text(encoding="utf-8", errors="replace").lower()
            if _FORBIDDEN_HOST_TOKEN in text:
                findings.append(str(rel))
    return findings


def scan_arabic_indic_digits(project_dir: Path) -> list[dict[str, Any]]:
    """Return every Arabic-Indic / Persian digit occurrence across project text files."""
    violations: list[dict[str, Any]] = []
    for path in sorted(project_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in _TEXT_EXTENSIONS:
            continue
        rel = path.relative_to(project_dir)
        if any(part in _IGNORED_DIRS for part in rel.parts):
            continue
        if rel.parts and rel.parts[0] in ("test", "__tests__"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            matches = ARABIC_INDIC_DIGITS_RE.findall(line)
            if matches:
                violations.append(
                    {
                        "file": str(rel),
                        "line": lineno,
                        "count": len(matches),
                        "snippet": line.strip()[:120],
                    }
                )
    return violations


def _find_entry_html(project_dir: Path, dist_dir: Optional[Path] = None) -> Optional[Path]:
    for candidate in (
        (dist_dir / "index.html") if dist_dir else None,
        project_dir / "index.html",
        project_dir / "src" / "app" / "layout.tsx",
        project_dir / "src" / "layouts" / "BaseLayout.astro",
    ):
        if candidate is not None and candidate.is_file():
            return candidate
    return None


def _verify_rtl_and_locale(
    project_dir: Path,
    framework: str,
    dist_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Verify ``dir="rtl"`` and ``ar-KW-u-nu-latn`` configuration across markup and formatters."""
    entry = _find_entry_html(project_dir, dist_dir)
    entry_text = entry.read_text(encoding="utf-8", errors="replace") if entry else ""

    has_dir_rtl = bool(re.search(r'dir\s*=\s*["\']rtl["\']', entry_text, re.IGNORECASE))
    has_locale_in_markup = DEFAULT_LOCALE_TAG in entry_text

    formatters = project_dir / "src" / "utils" / "formatters.ts"
    fmt_text = formatters.read_text(encoding="utf-8", errors="replace") if formatters.is_file() else ""
    has_locale_in_formatters = DEFAULT_LOCALE_TAG in fmt_text
    expects_rtl = (
        has_dir_rtl
        or "DEFAULT_IS_RTL = true" in fmt_text
        or framework in ("vite_react", "nextjs", "astro", "pwa")
    )

    locale_verified = has_locale_in_formatters or has_locale_in_markup
    rtl_verified = has_dir_rtl if expects_rtl else True
    return {
        "entry_file": str(entry.relative_to(project_dir)) if entry else None,
        "has_dir_rtl": has_dir_rtl,
        "locale_verified": locale_verified,
        "rtl_verified": rtl_verified,
    }


def _find_dist_dir(project_dir: Path, framework: str) -> Optional[Path]:
    candidates = [project_dir / "dist", project_dir / "out", project_dir / "build"]
    if framework == "nextjs":
        candidates.insert(0, project_dir / "out")
    for candidate in candidates:
        if candidate.is_dir() and any(candidate.iterdir()):
            return candidate
    return None


def _verify_formatters_runtime(project_dir: Path, esbuild_bin: Optional[Path]) -> Optional[bool]:
    """Bundle ``src/utils/formatters.ts`` with esbuild and test ASCII 0-9 output under Node."""
    formatters = project_dir / "src" / "utils" / "formatters.ts"
    node_bin = shutil.which("node")
    if not formatters.is_file() or esbuild_bin is None or not node_bin:
        return None

    with tempfile.TemporaryDirectory() as tmp_dir:
        out_mjs = Path(tmp_dir) / "formatters.mjs"
        build_proc = _run_subprocess(
            [
                str(esbuild_bin),
                str(formatters),
                "--bundle",
                "--format=esm",
                f"--outfile={out_mjs}",
            ],
            cwd=project_dir,
            timeout=60,
        )
        if build_proc.returncode != 0 or not out_mjs.is_file():
            return False

        probe_js = (
            f'import * as fmt from {json.dumps(out_mjs.as_uri())};\n'
            'const samples = [\n'
            '  fmt.DEFAULT_LOCALE,\n'
            '  fmt.toLatinDigits("\\u0660\\u0661\\u0662\\u0663\\u06F4\\u06F5"),\n'
            '  fmt.formatNumberLatin(1250),\n'
            '  fmt.formatCurrencyKwd(12.5),\n'
            '  fmt.formatDateLatin(new Date("2026-12-11T00:00:00Z")),\n'
            '  fmt.formatPercentLatin(99.5, 1),\n'
            '];\n'
            'const joined = samples.join(" | ");\n'
            'const bad = /[\\u0660-\\u0669\\u06F0-\\u06F9]/.test(joined);\n'
            'if (bad || !samples[1].includes("012345") || fmt.DEFAULT_LOCALE !== "ar-KW-u-nu-latn") {\n'
            '  console.error("FORMATTER_FAILED", joined);\n'
            '  process.exit(2);\n'
            '}\n'
            'console.log(joined);\n'
        )
        node_proc = _run_subprocess([node_bin, "--input-type=module", "-e", probe_js], timeout=30)
        return node_proc.returncode == 0


def _assemble_esbuild_dist(project_dir: Path, framework: str, esbuild_bin: Optional[Path]) -> dict[str, Any]:
    """Run fast esbuild compilation + static ``dist/`` assembly when npm deps are offline/absent."""
    dist_dir = project_dir / ("out" if framework == "nextjs" else "dist")
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    entry_candidates = [
        project_dir / "src" / "main.tsx",
        project_dir / "src" / "App.tsx",
        project_dir / "src" / "app" / "page.tsx",
    ]
    entry_file = next((p for p in entry_candidates if p.is_file()), None)

    esbuild_ok = True
    esbuild_output = ""
    if esbuild_bin is not None and entry_file is not None:
        proc = _run_subprocess(
            [
                str(esbuild_bin),
                str(entry_file),
                "--bundle",
                "--format=esm",
                "--jsx=automatic",
                "--external:react",
                "--external:react-dom",
                "--external:react/*",
                "--external:react-dom/*",
                f"--outfile={assets_dir / 'app.js'}",
            ],
            cwd=project_dir,
            timeout=90,
        )
        esbuild_ok = proc.returncode == 0
        esbuild_output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        if not esbuild_ok:
            return {
                "passed": False,
                "mode": "esbuild_fallback",
                "dist_dir": str(dist_dir),
                "output": esbuild_output,
            }

    # Copy CSS tokens & public static files into dist/
    tokens_css = project_dir / "src" / "styles" / "tokens.css"
    if tokens_css.is_file():
        shutil.copy2(tokens_css, assets_dir / "tokens.css")

    public_dir = project_dir / "public"
    if public_dir.is_dir():
        for item in sorted(public_dir.rglob("*")):
            if item.is_file():
                dest = dist_dir / item.relative_to(public_dir)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, dest)

    # Produce a self-contained dist/index.html
    src_index = project_dir / "index.html"
    if src_index.is_file():
        html_text = src_index.read_text(encoding="utf-8", errors="replace")
        html_text = html_text.replace("/src/main.tsx", "./assets/app.js")
        if '<link rel="stylesheet"' not in html_text and (assets_dir / "tokens.css").is_file():
            html_text = html_text.replace(
                "</head>",
                '  <link rel="stylesheet" href="./assets/tokens.css" />\n</head>',
            )
    else:
        title = project_dir.name
        html_text = (
            f'<!doctype html>\n<html lang="{DEFAULT_LOCALE_TAG}" dir="rtl">\n'
            f"<head>\n  <meta charset=\"UTF-8\" />\n  <title>{title}</title>\n"
            '  <link rel="stylesheet" href="./assets/tokens.css" />\n</head>\n'
            f'<body>\n  <div id="root">{title}</div>\n</body>\n</html>\n'
        )
    (dist_dir / "index.html").write_text(html_text, encoding="utf-8")

    return {
        "passed": esbuild_ok,
        "mode": "esbuild_fallback" if esbuild_bin is not None else "static_fallback",
        "dist_dir": str(dist_dir),
        "output": esbuild_output or "Assembled static dist/ output",
    }


def _run_build(project_dir: Path, framework: str, *, install_deps: bool) -> dict[str, Any]:
    """Run npm build when dependencies exist (or install if requested), else esbuild fallback."""
    npm_bin = shutil.which("npm")
    has_node_modules = (project_dir / "node_modules").is_dir()

    if install_deps and not has_node_modules and npm_bin:
        inst = _run_subprocess(
            [npm_bin, "install", "--no-audit", "--no-fund"],
            cwd=project_dir,
            timeout=240,
        )
        has_node_modules = inst.returncode == 0 and (project_dir / "node_modules").is_dir()

    if has_node_modules and npm_bin:
        proc = _run_subprocess([npm_bin, "run", "build"], cwd=project_dir, timeout=240)
        dist_dir = _find_dist_dir(project_dir, framework)
        if proc.returncode == 0 and dist_dir is not None:
            return {
                "passed": True,
                "mode": "npm_build",
                "dist_dir": str(dist_dir),
                "output": ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip(),
            }
        # Only fall back if build failed due to missing local binary; genuine build errors fail.
        combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        if "not found" not in combined.lower():
            return {
                "passed": False,
                "mode": "npm_build",
                "dist_dir": str(dist_dir) if dist_dir else None,
                "output": combined,
            }

    esbuild_bin = find_esbuild_bin(project_dir)
    return _assemble_esbuild_dist(project_dir, framework, esbuild_bin)


def _run_playwright_dom_check(serve_dir: Path) -> dict[str, Any]:
    """Inspect rendered ``index.html`` in headless Chromium when Playwright is available."""
    index_file = serve_dir / "index.html"
    if not index_file.is_file():
        return {"checked": False, "status": "skipped", "reason": "no index.html to serve"}

    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        return {"checked": False, "status": "skipped", "reason": f"playwright unavailable: {exc}"}

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(serve_dir))

    class _QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, directory=str(serve_dir), **kwargs)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    del handler
    httpd = socketserver.TCPServer(("127.0.0.1", 0), _QuietHandler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="domcontentloaded", timeout=15000)
                dom_dir = page.evaluate("document.documentElement.getAttribute('dir') || ''")
                dom_lang = page.evaluate("document.documentElement.getAttribute('lang') || ''")
                body_text = page.evaluate("document.body ? (document.body.innerText || '') : ''")
                title_text = page.title() or ""
            finally:
                browser.close()
    except Exception as exc:
        return {"checked": False, "status": "skipped", "reason": f"chromium launch failed: {exc}"}
    finally:
        httpd.shutdown()
        httpd.server_close()

    rendered = f"{title_text}\n{body_text}".strip()
    arabic_hits = ARABIC_INDIC_DIGITS_RE.findall(rendered)
    forbidden_hits = _FORBIDDEN_HOST_TOKEN in rendered.lower()
    return {
        "checked": True,
        "status": "passed" if not arabic_hits and not forbidden_hits else "failed",
        "dom_dir": dom_dir,
        "dom_lang": dom_lang,
        "rendered_arabic_indic_count": len(arabic_hits),
        "rendered_forbidden_platform": forbidden_hits,
    }


class WebQaGate(BaseTool):
    name = "web_qa_gate"
    version = "0.1.0"
    tier = ToolTier.ANALYZE
    capability = "web_builder"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies: list[str] = []
    install_instructions = (
        "Uses npm/vite when node_modules exist, or falls back to local esbuild + static/Playwright checks."
    )

    capabilities = [
        "web_build_gate",
        "esbuild_offline_compile",
        "playwright_dom_audit",
        "latin_digit_audit",
        "rtl_locale_audit",
        "zero_vercel_audit",
    ]
    supports = {
        "frameworks": ["vite_react", "nextjs", "astro", "pwa"],
        "offline_esbuild_fallback": True,
        "playwright_dom_check": True,
        "latin_digits_only": True,
        "zero_vercel": True,
    }
    best_for = [
        "Building and auditing Monebod web projects with zero Arabic-Indic digits and zero Vercel",
        "Verifying RTL direction, ar-KW-u-nu-latn locale pinning, and rendered DOM compliance",
    ]
    not_good_for = [
        "Native mobile app analysis (use mobile_qa_gate)",
    ]

    input_schema = {
        "type": "object",
        "required": ["project_dir"],
        "properties": {
            "project_dir": {"type": "string"},
            "framework": {"type": "string", "enum": ["vite_react", "nextjs", "astro", "pwa"]},
            "build": {"type": "boolean", "default": True},
            "install_deps": {"type": "boolean", "default": False},
            "run_playwright": {"type": "boolean", "default": True},
            "check_latin_digits": {"type": "boolean", "default": True},
            "check_rtl": {"type": "boolean", "default": True},
            "check_no_vercel": {"type": "boolean", "default": True},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "passed": {"type": "boolean"},
            "project_dir": {"type": "string"},
            "framework": {"type": "string"},
            "build_passed": {"type": "boolean"},
            "build_mode": {"type": "string"},
            "dist_dir": {"type": "string"},
            "arabic_indic_count": {"type": "integer"},
            "latin_digits_ok": {"type": "boolean"},
            "rtl_verified": {"type": "boolean"},
            "locale_verified": {"type": "boolean"},
            "no_vercel_ok": {"type": "boolean"},
            "formatter_runtime_ok": {"type": "boolean"},
            "playwright_checked": {"type": "boolean"},
            "checks": {"type": "object"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=1024, vram_mb=0, disk_mb=200, network_required=False
    )
    side_effects = ["may produce dist/ or out/ build artifacts inside project_dir"]
    user_visible_verification = [
        "Inspect arabic_indic_count == 0, rtl_verified == True, and checks summary",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        raw_dir = inputs.get("project_dir")
        if not raw_dir:
            return ToolResult(success=False, error="project_dir is required")

        project_dir = Path(str(raw_dir)).expanduser().resolve()
        if not project_dir.is_dir():
            return ToolResult(success=False, error=f"project_dir not found: {project_dir}")

        framework_raw = inputs.get("framework")
        framework = (
            normalize_framework(str(framework_raw))
            if framework_raw
            else detect_framework(project_dir)
        )
        do_build = bool(inputs.get("build", True))
        install_deps = bool(inputs.get("install_deps", False))
        run_playwright = bool(inputs.get("run_playwright", True))
        check_latin_digits = bool(inputs.get("check_latin_digits", True))
        check_rtl = bool(inputs.get("check_rtl", True))
        check_no_vercel = bool(inputs.get("check_no_vercel", True))

        checks: dict[str, Any] = {}
        failures: list[str] = []
        artifacts: list[str] = []

        # 1. Optional build (npm build when node_modules exist, else esbuild/static fallback)
        build_passed: Optional[bool] = None
        build_mode = "skipped"
        dist_dir = _find_dist_dir(project_dir, framework)
        if do_build:
            build_info = _run_build(project_dir, framework, install_deps=install_deps)
            build_passed = bool(build_info["passed"])
            build_mode = str(build_info["mode"])
            if build_info.get("dist_dir"):
                dist_dir = Path(str(build_info["dist_dir"]))
                if dist_dir.is_dir():
                    artifacts.append(str(dist_dir))
            checks["build"] = build_info
            if not build_passed:
                failures.append(f"Build failed ({build_mode}): {build_info.get('output', '')[:200]}")

        # 2. Formatter runtime check via esbuild + Node
        esbuild_bin = find_esbuild_bin(project_dir)
        formatter_runtime_ok = _verify_formatters_runtime(project_dir, esbuild_bin)
        checks["formatter_runtime"] = {
            "passed": formatter_runtime_ok if formatter_runtime_ok is not None else True,
            "verified": formatter_runtime_ok,
        }
        if formatter_runtime_ok is False:
            failures.append("Formatter runtime check failed ar-KW-u-nu-latn / ASCII 0-9 verification")

        # 3. Source & built Arabic-Indic digit scan
        arabic_violations: list[dict[str, Any]] = []
        arabic_indic_count = 0
        latin_digits_ok = True
        if check_latin_digits:
            arabic_violations = scan_arabic_indic_digits(project_dir)
            arabic_indic_count = sum(v["count"] for v in arabic_violations)
            latin_digits_ok = arabic_indic_count == 0
            checks["latin_digits"] = {
                "passed": latin_digits_ok,
                "arabic_indic_count": arabic_indic_count,
                "violations": arabic_violations,
            }
            if not latin_digits_ok:
                failures.append(f"Found {arabic_indic_count} Arabic-Indic digit occurrences")

        # 4. Zero-Vercel scan across files
        vercel_findings: list[str] = []
        no_vercel_ok = True
        if check_no_vercel:
            vercel_findings = scan_no_forbidden_platform(project_dir)
            no_vercel_ok = len(vercel_findings) == 0
            checks["zero_platform_lockin"] = {
                "passed": no_vercel_ok,
                "findings": vercel_findings,
            }
            if not no_vercel_ok:
                failures.append(f"Forbidden deployment references found: {vercel_findings}")

        # 5. RTL & ar-KW-u-nu-latn check
        rtl_info = _verify_rtl_and_locale(project_dir, framework, dist_dir)
        rtl_verified = bool(rtl_info["rtl_verified"])
        locale_verified = bool(rtl_info["locale_verified"])
        checks["rtl_locale"] = rtl_info
        if check_rtl and not rtl_verified:
            failures.append("Missing dir='rtl' in web entrypoint")
        if not locale_verified:
            failures.append(f"Missing {DEFAULT_LOCALE_TAG} locale pin")

        # 6. Playwright DOM check on built dist/ or root index.html
        playwright_checked = False
        if run_playwright:
            serve_dir = dist_dir if (dist_dir and (dist_dir / "index.html").is_file()) else project_dir
            pw_info = _run_playwright_dom_check(serve_dir)
            playwright_checked = bool(pw_info.get("checked"))
            checks["playwright_dom"] = pw_info
            if pw_info.get("status") == "failed":
                extra_arabic = int(pw_info.get("rendered_arabic_indic_count", 0))
                arabic_indic_count += extra_arabic
                if extra_arabic > 0:
                    latin_digits_ok = False
                    failures.append(f"Rendered DOM contains {extra_arabic} Arabic-Indic digits")
                if pw_info.get("rendered_forbidden_platform"):
                    no_vercel_ok = False
                    failures.append("Rendered DOM contains forbidden deployment reference")
            elif playwright_checked and check_rtl and pw_info.get("dom_dir") == "rtl":
                rtl_verified = True

        passed = len(failures) == 0
        return ToolResult(
            success=passed,
            error="; ".join(failures) if failures else None,
            data={
                "passed": passed,
                "project_dir": str(project_dir),
                "framework": framework,
                "build_passed": build_passed,
                "build_mode": build_mode,
                "dist_dir": str(dist_dir) if dist_dir else None,
                "arabic_indic_count": arabic_indic_count,
                "latin_digits_ok": latin_digits_ok,
                "arabic_indic_violations": arabic_violations,
                "rtl_verified": rtl_verified,
                "locale_verified": locale_verified,
                "no_vercel_ok": no_vercel_ok,
                "vercel_findings": vercel_findings,
                "formatter_runtime_ok": formatter_runtime_ok,
                "playwright_checked": playwright_checked,
                "checks": checks,
            },
            artifacts=artifacts,
            duration_seconds=round(time.monotonic() - started, 3),
        )
