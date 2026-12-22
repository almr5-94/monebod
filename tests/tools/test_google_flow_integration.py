"""Tests for Google Flow integration inside Monebod (Nano Banana 3 pin, dual-provider + full Flow stack)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backlot import server as server_mod
from lib import decision_log, election
from lib import studio_api as api
from mcp_server import monebod_mcp
from schemas.artifacts import validate_artifact
from tools._google_flow import client as gf_client
from tools.character.google_flow_studio import GoogleFlowStudio
from tools.graphics.google_flow_image import GoogleFlowImage
from tools.graphics.image_selector import ImageSelector
from tools.tool_registry import registry
from tools.video.google_flow_video import GoogleFlowVideo
from tools.video.video_selector import VideoSelector


@pytest.fixture()
def flow_env(tmp_path, monkeypatch):
    bin_path = tmp_path / "gflow"
    bin_path.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    bin_path.chmod(0o755)
    home_dir = tmp_path / "gflow-cli"
    prof = home_dir / "profile_default" / "Default"
    prof.mkdir(parents=True)
    (prof / "Cookies").write_text("dummy", encoding="utf-8")
    monkeypatch.setenv("GFLOW_CLI_BIN", str(bin_path))
    monkeypatch.setenv("GFLOW_CLI_HOME", str(home_dir))
    return tmp_path


@pytest.fixture()
def studio_client(tmp_path, monkeypatch):
    root = tmp_path / "projects"
    root.mkdir()
    monkeypatch.setenv("OPENMONTAGE_PROJECTS_DIR", str(root))
    monkeypatch.setattr(server_mod, "_summary_cache", {})
    monkeypatch.setattr(server_mod, "_summary_cache_root", None)

    async def no_watch():
        return None

    monkeypatch.setattr(server_mod, "_watch_projects", no_watch)
    with TestClient(server_mod.create_app()) as c:
        yield c, root


def test_model_policies_and_media_archival(tmp_path):
    assert gf_client.resolve_flow_image_model(None) == "nano3"
    assert gf_client.resolve_flow_image_model("nano-3") == "nano3"
    assert gf_client.resolve_flow_image_model("BELUGA_THINKING_MED") == "nano3"
    for bad in ("nano2", "nano-2.1", "nano-pro", "nano2-lite", "image4"):
        with pytest.raises(ValueError, match="Nano Banana 3"):
            gf_client.resolve_flow_image_model(bad)

    assert gf_client.resolve_flow_video_model(None) == "omni-1.2-flash"
    assert gf_client.resolve_flow_video_model("omni-1.2") == "omni-1.2-flash"
    assert gf_client.resolve_flow_video_model("veo-lite") == "veo-lite"
    assert gf_client.resolve_flow_video_model("veo-lite-lp") == "veo-lite-lp"
    for retired in ("omni-flash", "veo-fast", "veo-quality"):
        with pytest.raises(ValueError, match="retired"):
            gf_client.resolve_flow_video_model(retired)

    target = tmp_path / "shot.png"
    target.write_bytes(b"first")
    archived = gf_client.archive_existing_media(target)
    assert archived is not None and archived.exists()
    assert archived.parent == tmp_path / "components"
    assert not target.exists()


def test_registry_discovers_google_flow_tools_and_selectors(flow_env):
    registry.clear()
    registry.discover()

    img_tool = registry.get("google_flow_image")
    vid_tool = registry.get("google_flow_video")
    studio_tool = registry.get("google_flow_studio")

    assert img_tool is not None and img_tool.get_status().value == "available"
    assert vid_tool is not None and vid_tool.get_status().value == "available"
    assert studio_tool is not None and studio_tool.get_status().value == "available"

    img_rank = ImageSelector().execute({"prompt": "editorial portrait", "operation": "rank"})
    assert img_rank.success
    assert any(r["tool_name"] == "google_flow_image" for r in img_rank.data["rankings"])

    vid_rank = VideoSelector().execute({"prompt": "cinematic neon alley", "operation": "rank"})
    assert vid_rank.success
    assert any(r["tool_name"] == "google_flow_video" for r in vid_rank.data["rankings"])


def test_google_flow_image_operations_enforce_nano3(flow_env, monkeypatch):
    calls: list[list[str]] = []

    def fake_run(args, *, profile=None, timeout=600, cwd=None, append_json=True):
        calls.append(list(args))
        out_path = None
        if "--out-file" in args:
            out_path = Path(args[args.index("--out-file") + 1])
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"png")
        return {"status": "ok", "media_id": "m-img-1", "output_file": str(out_path) if out_path else None}

    monkeypatch.setattr("tools.graphics.google_flow_image.run_gflow", fake_run)
    tool = GoogleFlowImage()

    # Reject non-nano3 models
    bad_res = tool.execute({"prompt": "x", "model": "nano2"})
    assert not bad_res.success and "Nano Banana 3" in (bad_res.error or "")

    # t2i defaults to nano3
    out1 = flow_env / "out1.png"
    res_t2i = tool.execute({"prompt": "sunset dunes", "aspect_ratio": "16:9", "output_path": str(out1)})
    assert res_t2i.success
    assert res_t2i.data["model"] == "nano3"
    assert res_t2i.data["model_wire"] == "BELUGA_THINKING_MED"
    assert "--model" in calls[-1] and calls[-1][calls[-1].index("--model") + 1] == "nano3"

    # i2i multi-ref + entity
    res_i2i = tool.execute({
        "prompt": "editorial remix",
        "image_paths": ["a.png", "b.png"],
        "reference_entities": ["char-1"],
        "thinking_level": "high",
        "output_path": str(flow_env / "out2.png"),
    })
    assert res_i2i.success
    assert calls[-1][:2] == ["image", "i2i"]
    assert calls[-1].count("--ref") == 2
    assert "--reference-entity" in calls[-1]
    assert "--thinking-level" in calls[-1]

    # layers, svg, upscale, upload
    assert tool.execute({"operation": "layers", "media_id": "m-img-1", "output_dir": str(flow_env / "layers")}).success
    assert calls[-1][:3] == ["image", "layers", "m-img-1"]

    assert tool.execute({"operation": "svg", "prompt": "poster", "aspect_ratio": "3:4", "embed": True, "output_dir": str(flow_env / "svg")}).success
    assert calls[-1][:3] == ["image", "svg", "poster"]

    assert tool.execute({"operation": "upscale", "media_id": "m-img-1", "scale": "2k"}).success
    assert calls[-1][:5] == ["image", "upscale", "m-img-1", "--scale", "2k"]

    assert tool.execute({"operation": "upload", "image_path": str(out1), "flow_project": "proj-1"}).success
    assert calls[-1][:3] == ["image", "upload", str(out1)]


def test_google_flow_video_and_studio_operations(flow_env, monkeypatch):
    img_calls: list[tuple[list[str], bool]] = []
    studio_calls: list[tuple[list[str], bool]] = []

    def fake_vid_run(args, *, profile=None, timeout=600, cwd=None, append_json=True):
        img_calls.append((list(args), append_json))
        out_path = None
        if "--out-file" in args:
            out_path = Path(args[args.index("--out-file") + 1])
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"mp4")
        return {"status": "ok", "media_id": "m-vid-1", "output_file": str(out_path) if out_path else None}

    def fake_studio_run(args, *, profile=None, timeout=600, cwd=None, append_json=True):
        studio_calls.append((list(args), append_json))
        return {"status": "ok", "credits": 25050}

    monkeypatch.setattr("tools.video.google_flow_video.run_gflow", fake_vid_run)
    monkeypatch.setattr("tools.character.google_flow_studio.run_gflow", fake_studio_run)

    vid = GoogleFlowVideo()
    # Reject retired models
    assert not vid.execute({"prompt": "wave", "model": "veo-fast"}).success

    # i2v with initial + end frame
    out_mp4 = flow_env / "clip.mp4"
    res_i2v = vid.execute({
        "operation": "image_to_video",
        "prompt": "slow push in",
        "initial_frame": "start.png",
        "end_frame": "end.png",
        "model": "omni-1.2-flash",
        "duration": 6,
        "resolution": "720p",
        "output_path": str(out_mp4),
    })
    assert res_i2v.success
    assert img_calls[-1][0][:2] == ["video", "i2v"]
    assert "--initial-frame" in img_calls[-1][0] and "--end-frame" in img_calls[-1][0]

    # extend, edit, upscale, assemble, transcribe, captions, download
    assert vid.execute({"operation": "extend", "source": "m-vid-1", "prompt": "continues", "duration": 5}).success
    assert img_calls[-1][0][:3] == ["video", "extend", "m-vid-1"]
    assert vid.execute({"operation": "video_edit", "source": "m-vid-1", "prompt": "add rain", "refs": ["r.png"]}).success
    assert img_calls[-1][0][:4] == ["video", "edit", "m-vid-1", "add rain"]
    assert vid.execute({"operation": "upscale", "media_id": "m-vid-1", "scale": "1080p"}).success
    assert img_calls[-1][0][:5] == ["video", "upscale", "m-vid-1", "--scale", "1080p"]
    assert vid.execute({"operation": "assemble", "clips": ["a.mp4", "b.mp4"], "output_path": str(flow_env / "asm.mp4")}).success
    assert vid.execute({"operation": "transcribe", "source": str(out_mp4)}).success
    assert vid.execute({"operation": "captions", "source": str(out_mp4), "srt_path": "c.srt"}).success
    assert vid.execute({"operation": "download", "media_id": "m-vid-1"}).success

    studio = GoogleFlowStudio()
    assert studio.execute({"operation": "auth_status"}).success
    assert studio_calls[-1] == (["auth", "status"], False)
    assert studio.execute({"operation": "credits"}).success
    assert studio_calls[-1] == (["credits", "user"], True)
    assert studio.execute({"operation": "character_create", "flow_project": "p1", "name": "Hero", "face_prompt": "portrait", "voice": "Charon"}).success
    assert studio.execute({"operation": "instructions_add", "flow_project": "p1", "title": "House", "text": "warm editorial light"}).success
    assert studio_calls[-1][1] is False
    assert studio.execute({"operation": "movie_run", "manifest_path": "movie.toml", "dry_run": True}).success
    assert studio.execute({"operation": "scene_create", "clip_refs": ["wf1:0-4"], "flow_project": "p1"}).success
    assert studio.execute({"operation": "voice_tts", "text": "hello", "output_path": str(flow_env / "vo.mp3")}).success


def test_dual_provider_plan_and_backlot_flow_routes(flow_env, studio_client):
    client, root = studio_client
    assert client.post(
        "/api/projects",
        json={"project_id": "dual-demo", "pipeline": "cinematic", "title": "Dual Demo"},
    ).status_code == 201

    # Un-elected google_flow_video via workbench MUST return 403
    r_wb = client.post(
        "/api/workbench/google_flow_video",
        json={"project_id": "dual-demo", "inputs": {"prompt": "ocean wave"}},
    )
    assert r_wb.status_code == 403

    # Non-nano3 quote MUST be rejected
    r_bad = client.post(
        "/api/project/dual-demo/flow/quote",
        json={"stage": "assets", "prompt": "studio watch", "operation": "t2i", "model": "nano2"},
    )
    assert r_bad.status_code == 400

    # Dual generation plan spans BOTH google_flow (nano3) and runway_mcp
    plan = api.prepare_dual_generation_plan(
        "dual-demo",
        stage="assets",
        assets=[
            {"kind": "image", "prompt": "brass astrolabe on travertine"},
            {"kind": "video", "prompt": "slow orbit around the astrolabe", "duration": 5},
        ],
    )
    assert plan["dual_provider_satisfied"] is True
    assert set(plan["providers_planned"]) == {"google_flow", "runway_mcp"}
    flow_leg = next(l for l in plan["legs"] if l["provider"] == "google_flow")
    assert flow_leg["quote"]["model"] == "nano3"

    # Flow HTTP quote -> elect flow
    r_q = client.post(
        "/api/project/dual-demo/flow/quote",
        json={"stage": "assets", "prompt": "brass astrolabe", "operation": "t2i", "model": "nano3"},
    )
    assert r_q.status_code == 200
    qid = r_q.json()["quote_id"]
    assert r_q.json()["quote"]["model"] == "nano3"

    r_e = client.post(
        "/api/project/dual-demo/flow/elect",
        json={"quote_id": qid, "reason": "approved Nano Banana 3 still"},
    )
    assert r_e.status_code == 200
    eid_flow = r_e.json()["election_id"]

    # Record complementary Runway election -> dual-provider coverage satisfied
    rw_q = api.prepare_runway_call("dual-demo", stage="assets", prompt="orbit astrolabe", model="gen4_turbo", seconds=4)
    api.record_election(
        "dual-demo",
        stage="assets",
        subject="Runway gen4_turbo",
        model="gen4_turbo",
        seconds=4,
        reason="approved Runway clip",
        quote_id=rw_q["quote_id"],
    )
    cov = api.check_dual_provider_coverage("dual-demo")
    assert cov["dual_provider_satisfied"] is True
    assert cov["has_google_flow"] and cov["has_runway_mcp"]

    log = decision_log.load(root / "dual-demo")
    validate_artifact("decision_log", log)
    assert any(d.get("election_id") == eid_flow for d in log["decisions"])


def test_mcp_and_doctor_and_capabilities_expose_google_flow(flow_env):
    caps = api.list_capabilities()
    assert "Google Flow" in caps["image_generation"]
    assert "Runway MCP" in caps["image_generation"]
    assert caps["dual_provider_policy"]["flow_enforced_image_model"] == "nano3"

    doc = api.doctor_report()
    assert doc["tools"]["google-flow"]["status"] == "ready"

    assert "GoogleFlowImage" in monebod_mcp.WORKBENCH_TOOLS
    assert "GoogleFlowVideo" in monebod_mcp.WORKBENCH_TOOLS
    assert "GoogleFlowStudio" in monebod_mcp.WORKBENCH_TOOLS
    assert hasattr(monebod_mcp, "prepare_flow_call")
    assert hasattr(monebod_mcp, "prepare_dual_generation_plan")
    assert hasattr(monebod_mcp, "check_dual_provider_coverage")
