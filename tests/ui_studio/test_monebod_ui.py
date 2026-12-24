"""End-to-end Playwright + live FastAPI uvicorn tests for Backlot Studio UI."""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402


REPO_ROOT = Path(__file__).resolve().parents[2]
ARABIC_INDIC_DIGIT_RE = re.compile(r"[\u0660-\u0669\u06f0-\u06f9]")

EXPECTED_WORKBENCHES = [
    ("command-hub", "Every Workbench. Every Deterministic Pipeline."),
    ("co-production", "Co-Production Board"),
    ("nanobanana-lab", "NANO BANANA 3 WORKBENCH"),
    ("3d-relight", "Interactive Cook-Torrance G-Buffer Relighting"),
    ("print-qa", "Magazine Spread Flipbook"),
    ("app-simulator", "Multi-Device Preview Frame"),
    ("film-company", "Film Company"),
]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _is_loopback_url(url: str) -> bool:
    if url.startswith(("data:", "blob:", "about:")):
        return True
    return (
        url.startswith("http://127.0.0.1:")
        or url.startswith("http://localhost:")
        or url.startswith("http://[::1]:")
    )


@pytest.fixture(scope="module")
def studio_server(tmp_path_factory: pytest.TempPathFactory):
    projects_dir = tmp_path_factory.mktemp("ui_studio_projects")
    port = _free_port()
    env = dict(os.environ)
    env["OPENMONTAGE_PROJECTS_DIR"] = str(projects_dir)

    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backlot.server:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 25.0
    while time.time() < deadline:
        if server.poll() is not None:
            stdout, stderr = server.communicate(timeout=2)
            raise RuntimeError(
                f"uvicorn exited prematurely ({server.returncode}):\n{stdout}\n{stderr}"
            )
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=1) as resp:
                if resp.status == 200:
                    break
        except Exception:
            time.sleep(0.2)
    else:
        server.terminate()
        raise RuntimeError(f"Timed out waiting for uvicorn at {base_url}/api/health")

    try:
        yield base_url, projects_dir
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()


def _attach_observers(page):
    console_errors: list[str] = []
    page_errors: list[str] = []
    external_requests: list[str] = []

    def on_console(msg):
        if msg.type == "error":
            console_errors.append(msg.text)

    def on_pageerror(exc):
        page_errors.append(str(exc))

    def on_request(req):
        url = req.url
        if not _is_loopback_url(url):
            external_requests.append(url)

    page.on("console", on_console)
    page.on("pageerror", on_pageerror)
    page.on("request", on_request)
    return console_errors, page_errors, external_requests


def test_all_workbenches_fonts_and_latin_digits(studio_server):
    base_url, _projects_dir = studio_server

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        console_errors, page_errors, external_requests = _attach_observers(page)

        try:
            page.goto(base_url + "/", wait_until="domcontentloaded")
            page.wait_for_selector('button[data-workbench="command-hub"]', timeout=15000)
            page.wait_for_timeout(400)

            # Verify local document.fonts loaded and zero external CDN font requests.
            font_report = page.evaluate(
                """async () => {
                    await document.fonts.ready;
                    const faces = Array.from(document.fonts).map((f) => ({
                        family: f.family,
                        status: f.status,
                    }));
                    return {
                        total: faces.length,
                        loaded: faces.filter((f) => f.status === "loaded"),
                    };
                }"""
            )
            assert font_report["total"] > 0, f"Expected @font-face entries, got {font_report}"
            assert len(font_report["loaded"]) > 0, (
                f"Expected local document.fonts to load, got {font_report}"
            )

            # Verify every data-workbench button exists and renders real view content.
            buttons = page.locator("nav[aria-label='Studio Workbenches'] button[data-workbench]")
            assert buttons.count() == len(EXPECTED_WORKBENCHES)

            for workbench_id, expected_marker in EXPECTED_WORKBENCHES:
                btn = page.locator(f'button[data-workbench="{workbench_id}"]')
                btn.click()
                page.wait_for_timeout(350)

                assert btn.get_attribute("aria-pressed") == "true", (
                    f"{workbench_id} did not activate"
                )
                main_text = page.locator("main").inner_text()
                assert expected_marker in main_text, (
                    f"Expected {expected_marker!r} in {workbench_id} main view, got: {main_text[:300]!r}"
                )
                assert not ARABIC_INDIC_DIGIT_RE.search(main_text), (
                    f"Found Arabic-Indic digits in {workbench_id} (EN)"
                )

                if workbench_id == "3d-relight":
                    assert page.locator("main canvas").count() >= 1, (
                        "Expected WebGL canvas in 3d-relight view"
                    )

            # Switch to Arabic RTL (ar-KW-u-nu-latn) and verify zero Arabic-Indic digits across every view.
            locale_btn = page.locator('button[title*="Arabic"]')
            locale_btn.click()
            page.wait_for_timeout(200)

            assert page.evaluate("document.documentElement.dir") == "rtl"
            assert page.evaluate("document.documentElement.lang") == "ar-KW"

            for workbench_id, _ in EXPECTED_WORKBENCHES:
                btn = page.locator(f'button[data-workbench="{workbench_id}"]')
                btn.click()
                page.wait_for_timeout(300)
                body_text = page.locator("body").inner_text()
                matches = ARABIC_INDIC_DIGIT_RE.findall(body_text)
                assert not matches, (
                    f"Found Arabic-Indic digits {matches!r} in {workbench_id} (AR RTL)"
                )

            assert not external_requests, f"External requests detected: {external_requests}"
            assert not console_errors, f"Console errors detected: {console_errors}"
            assert not page_errors, f"Page errors detected: {page_errors}"
        finally:
            context.close()
            browser.close()


def test_interactive_project_creation_persists_to_disk(studio_server):
    base_url, projects_dir = studio_server

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        console_errors, page_errors, external_requests = _attach_observers(page)

        try:
            page.goto(base_url + "/", wait_until="domcontentloaded")
            page.wait_for_selector('button[data-workbench="command-hub"]', timeout=15000)

            # Open the New Production launcher modal from Command Hub.
            page.get_by_role("button", name="New Production", exact=True).click()
            dialog = page.get_by_role("dialog", name="Launch New Production")
            dialog.wait_for(state="visible", timeout=5000)

            project_title = "Autumn Maison Film"
            project_slug = "autumn-maison-ui-test"

            dialog.get_by_placeholder("e.g. Autumn Maison Film").fill(project_title)
            dialog.get_by_placeholder("autumn-maison-film").fill(project_slug)
            dialog.get_by_role("button", name="Create & Open Stage").click()

            # Wait until Co-Production workbench opens with the newly created project.
            coprod_btn = page.locator('button[data-workbench="co-production"]')
            page.wait_for_function(
                """() => {
                    const btn = document.querySelector('button[data-workbench="co-production"]');
                    return btn && btn.getAttribute('aria-pressed') === 'true';
                }""",
                timeout=10000,
            )
            assert coprod_btn.get_attribute("aria-pressed") == "true"

            page.wait_for_function(
                """(title) => document.querySelector('main')?.innerText.includes(title)""",
                arg=project_title,
                timeout=10000,
            )

            # Verify project persisted to disk under OPENMONTAGE_PROJECTS_DIR.
            project_dir = projects_dir / project_slug
            project_json_path = project_dir / "project.json"
            decision_log_path = project_dir / "decision_log.json"
            assert project_dir.is_dir(), f"Missing project dir on disk: {project_dir}"
            assert project_json_path.is_file(), f"Missing {project_json_path}"
            assert decision_log_path.is_file(), f"Missing {decision_log_path}"

            project_meta = json.loads(project_json_path.read_text(encoding="utf-8"))
            assert project_meta["project_id"] == project_slug
            assert project_meta["title"] == project_title

            # Reload root and confirm the persisted project appears in Command Hub.
            page.goto(base_url + "/", wait_until="domcontentloaded")
            page.wait_for_function(
                """(slug) => document.querySelector('main')?.innerText.includes(slug)""",
                arg=project_slug,
                timeout=10000,
            )

            assert not external_requests, f"External requests detected: {external_requests}"
            assert not console_errors, f"Console errors detected: {console_errors}"
            assert not page_errors, f"Page errors detected: {page_errors}"
        finally:
            context.close()
            browser.close()


def test_family_tree_can_be_requested_from_the_launcher(studio_server):
    base_url, projects_dir = studio_server
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        try:
            page.goto(base_url + "/", wait_until="domcontentloaded")
            page.get_by_placeholder(re.compile("^Search pipelines")).fill("family tree")
            card = page.locator("article, div").filter(has=page.get_by_text("Family Tree Wall Print", exact=True)).last
            card.wait_for(state="visible", timeout=10000)
            page.get_by_role("button", name=re.compile("^Launch$")).first.click()
            dialog = page.get_by_role("dialog", name="Launch New Production")
            dialog.get_by_placeholder("e.g. Autumn Maison Film").fill("Family tree for the majlis")
            dialog.get_by_placeholder("autumn-maison-film").fill("family-tree-ui-test")
            dialog.get_by_role("button", name="Create & Open Stage").click()
            meta = projects_dir / "family-tree-ui-test" / "project.json"
            for _ in range(50):
                if meta.is_file():
                    break
                page.wait_for_timeout(200)
            assert json.loads(meta.read_text(encoding="utf-8"))["pipeline_type"] == "family-tree"
        finally:
            browser.close()


def test_film_overview_is_the_simple_first_view(studio_server, monkeypatch):
    """Opening the Film Company on a film shows the plain-words overview first."""
    base_url, projects_dir = studio_server
    monkeypatch.setenv("OPENMONTAGE_PROJECTS_DIR", str(projects_dir))
    from lib import studio_api as api

    fix = REPO_ROOT / "tests" / "fixtures" / "film_company"
    pid = "overview-film"
    api.init_project(pid, "campaign-film", "First Light")
    api.save_artifact(pid, "production_bible", json.loads((fix / "bible.json").read_text(encoding="utf-8")), stage="bible")
    api.save_artifact(pid, "shot_specs", json.loads((fix / "shot_specs.json").read_text(encoding="utf-8")), stage="storyboard")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        console_errors, page_errors, external_requests = _attach_observers(page)
        try:
            page.goto(f"{base_url}/p/{pid}?workbench=film-company", wait_until="domcontentloaded")
            page.wait_for_selector("[data-film-overview]", timeout=20000)
            assert page.locator('button[data-film-tab="overview"]').get_attribute("aria-selected") == "true"
            page.wait_for_selector("text=Within budget", timeout=20000)
            view = page.locator("[data-film-overview]")
            text = view.inner_text()
            assert "Lantern Tea - First Light" in text
            assert "22.5 seconds" in text and "6 shots" in text and "wide screen" in text
            assert "Yes, all consistent" in text
            assert "Start here" in text  # no animatic yet, so the next step is making it
            assert "Waiting on you" in text.title() or "WAITING ON YOU" in text
            assert "Choose who draws the pictures" in text
            assert "Wide · still camera" in text
            assert view.locator("ol > li").count() == 6
            assert not ARABIC_INDIC_DIGIT_RE.search(text)

            tip = page.locator("[data-film-hint]")
            page.locator("[data-film-make-animatic]").hover()
            tip.wait_for(state="visible", timeout=3000)
            assert "no credits are used" in tip.inner_text()
            page.locator('button[data-film-tab="office"]').hover()
            page.wait_for_function(
                "() => (document.querySelector('[data-film-hint]')?.textContent || '').includes('Budget line by line')",
                timeout=3000,
            )
            page.mouse.move(5, 5)
            tip.wait_for(state="detached", timeout=3000)

            page.locator('[data-film-shot="s03"]').focus()  # keyboard focus shows the same help
            tip.wait_for(state="visible", timeout=3000)
            assert "Shot 3" in tip.inner_text() and "Click to see every detail" in tip.inner_text()
            page.keyboard.press("Escape")
            tip.wait_for(state="detached", timeout=3000)

            # The deliverables planner's first call loads the tool registry: about 7 s on a quiet machine, far longer under load.
            page.wait_for_selector("text=full-length masters", timeout=90000)

            page.locator('[data-film-shot="s03"]').click()
            page.wait_for_selector('button[data-film-tab="shots"][aria-selected="true"]', timeout=5000)
            page.wait_for_selector('[data-shot-id="s03"]', timeout=20000)
            page.locator('button[data-film-tab="overview"]').click()
            page.wait_for_selector("[data-film-overview]", timeout=20000)

            page.locator('button[title*="Arabic"]').click()
            page.wait_for_timeout(400)
            ar_text = page.locator("[data-film-overview]").inner_text()
            assert "ثانية" in ar_text
            assert not ARABIC_INDIC_DIGIT_RE.search(ar_text), "Arabic-Indic digits in the Arabic overview"
            page.locator('[data-film-shot="s02"]').hover()
            tip.wait_for(state="visible", timeout=3000)
            ar_tip = tip.inner_text()
            assert "اللقطة" in ar_tip
            assert not ARABIC_INDIC_DIGIT_RE.search(ar_tip), "Arabic-Indic digits in the Arabic hover help"

            assert not external_requests, f"External requests detected: {external_requests}"
            assert not console_errors, f"Console errors detected: {console_errors}"
            assert not page_errors, f"Page errors detected: {page_errors}"
        finally:
            context.close()
            browser.close()
