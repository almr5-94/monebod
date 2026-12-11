"""Tests for the Monebod Co-Studio FastAPI server & API routes.

Covers:
- Preserved Backlot GET routes + dynamic projects_dir() resolution
- HTTP / CLI / MCP parity + decision_log.json schema validation
- Runway quote -> elect flow & un-elected Runway 403 enforcement
- Copilot subscription-first claude -p (never ANTHROPIC_API_KEY)
- Workbench tool execution, /api/jobs, and /api/jobs/{job_id}/stream SSE
- /preview/{project_id}/{file_path:path} traversal, empty path, and symlink escape 403
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backlot import server as server_mod
from cli.om import app as cli_app
from lib import decision_log
from lib import studio_api as api
from mcp_server.openmontage_mcp import mcp
from schemas.artifacts import validate_artifact
from typer.testing import CliRunner


@pytest.fixture()
def projects_root(tmp_path, monkeypatch):
    root = tmp_path / "projects"
    root.mkdir()
    monkeypatch.setenv("OPENMONTAGE_PROJECTS_DIR", str(root))
    monkeypatch.setattr(server_mod, "_summary_cache", {})
    monkeypatch.setattr(server_mod, "_summary_cache_root", None)
    return root


@pytest.fixture()
def client(projects_root, monkeypatch):
    async def no_watch():
        return None

    monkeypatch.setattr(server_mod, "_watch_projects", no_watch)
    with TestClient(server_mod.create_app()) as c:
        yield c


def _make_source_png(project_dir: Path, rel: str = "assets/images/src.png") -> Path:
    p = project_dir / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (640, 480), (45, 90, 140)).save(p)
    return p


def _decision_shape(entry: dict) -> dict:
    return {k: v for k, v in entry.items() if k not in ("decision_id", "actor", "recorded_at")}


def test_health_and_existing_get_routes(client, projects_root):
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json() == {"ok": True, "app": "monebod"}

    r_create = client.post(
        "/api/projects",
        json={"project_id": "demo-get", "pipeline": "editorial-magazine", "title": "Demo Get"},
    )
    assert r_create.status_code == 201

    pd = projects_root / "demo-get"
    img = _make_source_png(pd)

    r_list = client.get("/api/projects")
    assert r_list.status_code == 200
    ids = [p["project_id"] for p in r_list.json()]
    assert "demo-get" in ids

    r_state = client.get("/api/project/demo-get/state")
    assert r_state.status_code == 200
    assert r_state.json()["project_id"] == "demo-get"

    r_media = client.get("/media/demo-get/assets/images/src.png")
    assert r_media.status_code == 200
    assert r_media.content == img.read_bytes()

    r_thumb = client.get("/thumb/demo-get/assets/images/src.png?w=320")
    assert r_thumb.status_code == 200
    assert r_thumb.headers["content-type"] == "image/jpeg"

    assert client.get("/").status_code == 200
    assert client.get("/p/demo-get").status_code == 200


def test_doctor_pipelines_and_capabilities(client):
    doc = client.get("/api/doctor")
    assert doc.status_code == 200
    doc_body = doc.json()
    assert doc_body["ok"] is True
    assert "binaries" in doc_body
    assert "policies" in doc_body

    pipes = client.get("/api/pipelines")
    assert pipes.status_code == 200
    pipe_names = {p["name"] for p in pipes.json()["pipelines"]}
    assert {"editorial-magazine", "cinematic", "beat-synced-mv"}.issubset(pipe_names)

    caps = client.get("/api/capabilities")
    assert caps.status_code == 200
    assert "families" in caps.json()
    assert "pipelines" in caps.json()


def test_http_cli_mcp_parity_and_decision_log_schema(client, projects_root):
    # Create one project per interface
    r_http_init = client.post(
        "/api/projects",
        json={"project_id": "par-http", "pipeline": "editorial-magazine", "title": "Parity"},
    )
    assert r_http_init.status_code == 201
    api.init_project("par-mcp", "editorial-magazine", "Parity")
    api.init_project("par-cli", "editorial-magazine", "Parity")

    crop_inputs = {}
    for pid in ("par-http", "par-mcp", "par-cli"):
        pd = projects_root / pid
        src = _make_source_png(pd)
        crop_inputs[pid] = {
            "operation": "smart_crop",
            "input_path": str(src),
            "target": "200x200",
            "output_path": str(pd / "assets" / "fragments" / "crop.png"),
        }

    # 1. HTTP
    r_stage = client.post(
        "/api/project/par-http/stage",
        json={
            "stage": "fragments",
            "tool": "image_crop",
            "inputs": crop_inputs["par-http"],
            "reason": "crop one fragment",
        },
    )
    assert r_stage.status_code == 200, r_stage.text
    assert r_stage.json()["result"]["success"] is True

    # 2. MCP
    asyncio.run(
        mcp.call_tool(
            "run_stage",
            {
                "project_id": "par-mcp",
                "stage": "fragments",
                "tool": "image_crop",
                "inputs": crop_inputs["par-mcp"],
                "reason": "crop one fragment",
            },
        )
    )

    # 3. CLI
    cli_res = CliRunner().invoke(
        cli_app,
        [
            "stage",
            "par-cli",
            "fragments",
            "--tool",
            "image_crop",
            "--inputs",
            json.dumps(crop_inputs["par-cli"]),
            "--reason",
            "crop one fragment",
        ],
    )
    assert cli_res.exit_code == 0, cli_res.output

    # Verify identical file output, decision_log shape, and schema validity
    logs = {}
    for pid in ("par-http", "par-mcp", "par-cli"):
        assert (projects_root / pid / "assets" / "fragments" / "crop.png").is_file()
        log = decision_log.load(projects_root / pid)
        validate_artifact("decision_log", log)
        logs[pid] = log["decisions"][-1]

    assert logs["par-http"]["actor"] == "human"
    assert logs["par-mcp"]["actor"] == "claude"
    assert logs["par-cli"]["actor"] == "human"
    assert _decision_shape(logs["par-http"]) == _decision_shape(logs["par-mcp"])
    assert _decision_shape(logs["par-http"]) == _decision_shape(logs["par-cli"])


def test_approve_revise_and_put_artifact(client, projects_root):
    assert client.post(
        "/api/projects",
        json={"project_id": "flow", "pipeline": "editorial-magazine", "title": "Flow"},
    ).status_code == 201

    # Stage awaiting human approval
    r_wait = client.post(
        "/api/project/flow/stage",
        json={
            "stage": "feeling_brief",
            "status": "awaiting_human",
            "artifacts": {"feeling_notes": {"theme": "desert brass"}},
            "reason": "draft brief",
        },
    )
    assert r_wait.status_code == 200, r_wait.text

    # Revise moves back to in_progress with feedback
    r_rev = client.post(
        "/api/project/flow/revise",
        json={"stage": "feeling_brief", "reason": "add warmer contrast"},
    )
    assert r_rev.status_code == 200
    assert r_rev.json()["feedback"] == "add warmer contrast"
    cp_rev = json.loads((projects_root / "flow" / "checkpoint_feeling_brief.json").read_text())
    assert cp_rev["status"] == "in_progress"

    # Approve completes gated stage and validates decision_log
    r_app = client.post(
        "/api/project/flow/approve",
        json={"stage": "feeling_brief", "reason": "brief looks right"},
    )
    assert r_app.status_code == 200
    cp_done = json.loads((projects_root / "flow" / "checkpoint_feeling_brief.json").read_text())
    assert cp_done["status"] == "completed"
    assert cp_done["human_approved"] is True

    # PUT artifact
    r_art = client.put(
        "/api/project/flow/artifact/brief",
        json={"version": "1.0", "theme": "updated brass"},
    )
    assert r_art.status_code == 200
    saved = json.loads((projects_root / "flow" / "artifacts" / "brief.json").read_text())
    assert saved["theme"] == "updated brass"

    # Reject tampering with decision_log or traversal in artifact name
    assert client.put("/api/project/flow/artifact/decision_log", json={}).status_code == 400
    assert client.put("/api/project/flow/artifact/%2e%2e", json={}).status_code == 403

    validate_artifact("decision_log", decision_log.load(projects_root / "flow"))


def test_unelected_runway_returns_403_and_quote_elect_flow(client, projects_root):
    assert client.post(
        "/api/projects",
        json={"project_id": "rw-mv", "pipeline": "beat-synced-mv", "title": "Runway MV"},
    ).status_code == 201
    assert client.post(
        "/api/projects",
        json={"project_id": "rw-cin", "pipeline": "cinematic", "title": "Runway Cin"},
    ).status_code == 201

    # Un-elected runway_video on stage MUST return 403
    r_mv = client.post(
        "/api/project/rw-mv/stage",
        json={"stage": "assets", "tool": "runway_video", "inputs": {"prompt": "ocean wave"}},
    )
    assert r_mv.status_code == 403

    r_cin = client.post(
        "/api/project/rw-cin/stage",
        json={"stage": "assets", "tool": "runway_video", "inputs": {"prompt": "ocean wave"}},
    )
    assert r_cin.status_code == 403

    # Bogus election_id MUST return 403
    r_bogus = client.post(
        "/api/project/rw-mv/stage",
        json={
            "stage": "assets",
            "tool": "runway_video",
            "inputs": {"prompt": "ocean wave"},
            "election_id": "el-forged",
        },
    )
    assert r_bogus.status_code == 403

    # Workbench runway_video without election MUST return 403
    r_wb = client.post(
        "/api/workbench/runway_video",
        json={"project_id": "rw-mv", "inputs": {"prompt": "ocean wave"}},
    )
    assert r_wb.status_code == 403

    # Elect missing/invalid quote_id -> 400/403
    assert client.post("/api/project/rw-mv/runway/elect", json={}).status_code == 400
    assert client.post("/api/project/rw-mv/runway/elect", json={"quote_id": "q-invalid"}).status_code == 403

    # Quote -> Elect flow
    r_quote = client.post(
        "/api/project/rw-mv/runway/quote",
        json={
            "stage": "assets",
            "prompt": "sunlit brass astrolabe on raw linen",
            "model": "gen4_turbo",
            "seconds": 4,
            "count": 1,
        },
    )
    assert r_quote.status_code == 200
    qbody = r_quote.json()
    assert qbody["quote_id"].startswith("q-")
    assert qbody["quote"]["credits"] == 20

    r_elect = client.post(
        "/api/project/rw-mv/runway/elect",
        json={"quote_id": qbody["quote_id"], "reason": "approved 20 credits for hero shot"},
    )
    assert r_elect.status_code == 200
    ebody = r_elect.json()
    assert ebody["election_id"].startswith("el-")
    assert ebody["category"] == "paid_election"
    assert ebody["user_approved"] is True

    # Double-electing same quote_id fails
    assert client.post(
        "/api/project/rw-mv/runway/elect",
        json={"quote_id": qbody["quote_id"]},
    ).status_code == 400

    log = decision_log.load(projects_root / "rw-mv")
    validate_artifact("decision_log", log)
    assert any(d.get("election_id") == ebody["election_id"] for d in log["decisions"])


def test_copilot_never_uses_anthropic_api_key(client, monkeypatch):
    assert client.post(
        "/api/projects",
        json={"project_id": "cop", "pipeline": "editorial-magazine", "title": "Copilot"},
    ).status_code == 201

    # Deterministic fallback works offline
    r_det = client.post(
        "/api/project/cop/copilot",
        json={"message": "What is next?", "mode": "deterministic"},
    )
    assert r_det.status_code == 200
    assert r_det.json()["provider"] == "deterministic"
    assert r_det.json()["next_stage"] == "feeling_brief"

    # Claude CLI mode strips ANTHROPIC_API_KEY and uses subscription-first `claude -p`
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-must-be-stripped")
    monkeypatch.setattr("shutil.which", lambda cmd: "/usr/local/bin/claude" if cmd == "claude" else None)

    captured = {}

    def fake_run(cmd, env=None, **kwargs):
        captured["cmd"] = cmd
        captured["env"] = dict(env or {})
        return SimpleNamespace(returncode=0, stdout="Start with the feeling brief.", stderr="")

    monkeypatch.setattr("subprocess.run", fake_run)
    r_cli = client.post(
        "/api/project/cop/copilot",
        json={"message": "Guide me", "mode": "claude"},
    )
    assert r_cli.status_code == 200
    assert r_cli.json()["provider"] == "claude-cli"
    assert r_cli.json()["reply"] == "Start with the feeling brief."
    assert captured["cmd"][:2] == ["/usr/local/bin/claude", "-p"]
    assert "ANTHROPIC_API_KEY" not in captured["env"]


def test_workbench_jobs_and_sse_stream(client, projects_root):
    assert client.post(
        "/api/projects",
        json={"project_id": "wb", "pipeline": "editorial-magazine", "title": "Workbench"},
    ).status_code == 201
    src = _make_source_png(projects_root / "wb")
    out = projects_root / "wb" / "assets" / "fragments" / "wb_crop.png"

    assert client.post("/api/workbench/no_such_tool", json={}).status_code == 404

    r_wb = client.post(
        "/api/workbench/image_crop",
        json={
            "project_id": "wb",
            "inputs": {
                "operation": "smart_crop",
                "input_path": str(src),
                "target": "160x160",
                "output_path": str(out),
            },
        },
    )
    assert r_wb.status_code == 200
    wb_body = r_wb.json()
    assert wb_body["success"] is True
    assert out.is_file()
    job_id = wb_body["job_id"]

    r_jobs = client.get("/api/jobs", params={"project_id": "wb"})
    assert r_jobs.status_code == 200
    assert any(j["job_id"] == job_id and j["status"] == "completed" for j in r_jobs.json()["jobs"])

    with client.stream("GET", f"/api/jobs/{job_id}/stream") as stream_resp:
        assert stream_resp.status_code == 200
        body = "".join(stream_resp.iter_text())
        assert "data:" in body
        assert '"type": "done"' in body

    assert client.get("/api/jobs/job-missing/stream").status_code == 404


def test_preview_security_traversal_and_symlinks(client, projects_root, tmp_path):
    assert client.post(
        "/api/projects",
        json={"project_id": "prev", "pipeline": "editorial-magazine", "title": "Preview"},
    ).status_code == 201

    pd = projects_root / "prev"
    good_file = pd / "assets" / "images" / "ok.txt"
    good_file.parent.mkdir(parents=True, exist_ok=True)
    good_file.write_text("safe preview content", encoding="utf-8")

    # Outside secret file + symlink escape inside project
    outside_secret = tmp_path / "outside_secret.txt"
    outside_secret.write_text("TOP SECRET", encoding="utf-8")
    symlink_file = pd / "assets" / "images" / "escape.txt"
    os.symlink(outside_secret, symlink_file)

    # Valid file succeeds
    r_ok = client.get("/preview/prev/assets/images/ok.txt")
    assert r_ok.status_code == 200
    assert r_ok.text == "safe preview content"

    # Empty file_path rejected
    assert client.get("/preview/prev/").status_code == 400
    assert client.get("/preview/prev").status_code == 400

    # Unknown project -> 404
    assert client.get("/preview/missing-proj/ok.txt").status_code == 404

    # Encoded / path traversal attempts -> 403
    for bad_url in (
        "/preview/prev/%2e%2e/outside_secret.txt",
        "/preview/prev/assets/%2e%2e/%2e%2e/outside_secret.txt",
        "/preview/%2e%2e/outside_secret.txt",
        "/preview/a%2fb/ok.txt",
        "/preview/prev/assets/images/escape.txt",
    ):
        resp = client.get(bad_url)
        assert resp.status_code == 403, f"expected 403 for {bad_url}, got {resp.status_code}: {resp.text}"

    # Raw ASGI scope check with literal '..' and backslash in project_id / raw_path
    app = server_mod.create_app()

    async def _raw_get(raw_path: bytes, path: str) -> int:
        status_holder = {}
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": raw_path,
            "query_string": b"",
            "headers": [],
            "server": ("testserver", 80),
        }

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]

        await app(scope, receive, send)
        return status_holder["status"]

    assert asyncio.run(_raw_get(b"/preview/prev/../outside_secret.txt", "/preview/prev/../outside_secret.txt")) == 403
    assert asyncio.run(_raw_get(b"/preview/prev\\x/ok.txt", "/preview/prev\\x/ok.txt")) == 403
