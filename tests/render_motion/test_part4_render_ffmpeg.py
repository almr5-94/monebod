"""Part 4 Render & Motion Studio Contract Tests (04_part_04_render_and_motion.md §4.3-§4.6).

Covers:
1. runtime_studios/motion_canvas_studio/ scaffold & deterministic seek adapters
2. VideoCompose 4-engine contract (ffmpeg, remotion, hyperframes, motion_canvas)
3. Motion Canvas .mp3 -> 48000 Hz pcm_s16le .wav pre-sync verified via ffprobe
4. HyperFrames --workers 1 rule for WebGL/<video> compositions
5. FfmpegMastering -14 LUFS audio mastering & 5x4 QA contact sheet
6. Runway-MCP-only policy refusals across WanVideo, HunyuanVideo, LtxVideoLocal, ComfyUIVideo
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from tools.base_tool import ToolResult

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STUDIO_DIR = REPO_ROOT / "runtime_studios" / "motion_canvas_studio"

FFMPEG_BIN = shutil.which("ffmpeg")
FFPROBE_BIN = shutil.which("ffprobe")
NODE_BIN = shutil.which("node")


def _ffprobe_json(media_path: Path) -> dict[str, Any]:
    assert FFPROBE_BIN is not None, "ffprobe must be installed on PATH"
    proc = subprocess.run(
        [
            FFPROBE_BIN,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_streams",
            "-show_format",
            str(media_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def _synth_mp3(path: Path, duration_s: float = 1.0, freq: int = 440) -> None:
    assert FFMPEG_BIN is not None, "ffmpeg must be installed on PATH"
    subprocess.run(
        [
            FFMPEG_BIN,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:duration={duration_s}",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-b:a",
            "128k",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )


def _synth_wav(path: Path, duration_s: float = 2.0, freq: int = 440, volume: float = 0.25) -> None:
    assert FFMPEG_BIN is not None, "ffmpeg must be installed on PATH"
    subprocess.run(
        [
            FFMPEG_BIN,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:duration={duration_s}",
            "-af",
            f"volume={volume}",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )


def _synth_mp4(path: Path, duration_s: float = 10.0, fps: int = 2) -> None:
    assert FFMPEG_BIN is not None, "ffmpeg must be installed on PATH"
    subprocess.run(
        [
            FFMPEG_BIN,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size=640x360:rate={fps}:duration={duration_s}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )


# ---------------------------------------------------------------------------
# 1. runtime_studios/motion_canvas_studio/ scaffold & contracts
# ---------------------------------------------------------------------------


def test_motion_canvas_studio_package_json_and_vite_plugins():
    pkg_path = STUDIO_DIR / "package.json"
    vite_path = STUDIO_DIR / "vite.config.ts"
    assert pkg_path.is_file(), f"Missing {pkg_path}"
    assert vite_path.is_file(), f"Missing {vite_path}"

    pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
    for required_pkg in (
        "@motion-canvas/core",
        "@motion-canvas/2d",
        "@motion-canvas/vite-plugin",
        "@motion-canvas/ffmpeg",
        "gsap",
        "motion",
        "animejs",
        "lottie-web",
        "@theatre/core",
        "playwright",
    ):
        assert required_pkg in deps, f"Missing dependency {required_pkg} in package.json"

    vite_src = vite_path.read_text(encoding="utf-8")
    assert "@motion-canvas/vite-plugin" in vite_src
    assert "@motion-canvas/ffmpeg" in vite_src
    assert "motionCanvas(" in vite_src
    assert "ffmpeg()" in vite_src


def test_motion_canvas_project_wav_only_guard():
    project_path = STUDIO_DIR / "src" / "project.ts"
    scene_path = STUDIO_DIR / "src" / "scenes" / "render03Scene.tsx"
    assert project_path.is_file()
    assert scene_path.is_file()

    project_src = project_path.read_text(encoding="utf-8")
    assert "makeProject(" in project_src
    assert ".wav" in project_src
    assert ".mp3" in project_src
    assert "assertWavAudioPath" in project_src
    assert "pcm_s16le" in project_src

    scene_src = scene_path.read_text(encoding="utf-8")
    assert "makeScene2D" in scene_src
    assert "createSignal" in scene_src
    assert "waitUntil(" in scene_src
    assert "yield* circle().scale(2, 0.6);" in scene_src
    assert "yield* line().end(1);" in scene_src


def test_seek_adapters_and_capture_bridge_contracts():
    adapters_path = STUDIO_DIR / "src" / "seekAdapters.ts"
    bridge_path = STUDIO_DIR / "capture_bridge.mjs"
    assert adapters_path.is_file()
    assert bridge_path.is_file()

    adapters_src = adapters_path.read_text(encoding="utf-8")
    assert "__STUDIO_SEEK__" in adapters_src
    assert "gsap.ticker.lagSmoothing(0)" in adapters_src
    assert "createDeterministicGsapAdapter" in adapters_src
    assert "createDeterministicMotionAdapter" in adapters_src
    assert "createDeterministicAnimeAdapter" in adapters_src
    assert "createTimeline" in adapters_src
    assert "createDeterministicLottieAdapter" in adapters_src
    assert "goToAndStop(" in adapters_src
    assert "createDeterministicTheatreAdapter" in adapters_src
    assert "sheet.sequence.position" in adapters_src

    bridge_src = bridge_path.read_text(encoding="utf-8")
    assert "playwright" in bridge_src
    assert "__STUDIO_SEEK__" in bridge_src
    assert "image2pipe" in bridge_src
    assert "yuv420p" in bridge_src
    assert "+faststart" in bridge_src
    assert "'drain'" in bridge_src or '"drain"' in bridge_src

    if NODE_BIN is not None:
        proc = subprocess.run(
            [NODE_BIN, "--check", str(bridge_path)],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 0, f"node --check failed: {proc.stderr}"


# ---------------------------------------------------------------------------
# 2. VideoCompose 4 engines (ffmpeg, remotion, hyperframes, motion_canvas)
# ---------------------------------------------------------------------------


def test_video_compose_exposes_all_four_render_engines():
    from tools.video.video_compose import VideoCompose

    vc = VideoCompose()
    info = vc.get_info()
    engines = info.get("render_engines", {})
    assert set(engines.keys()) >= {"ffmpeg", "remotion", "hyperframes", "motion_canvas"}, (
        f"VideoCompose must surface all 4 render engines, got: {sorted(engines.keys())}"
    )
    assert vc._motion_canvas_available() is True


# ---------------------------------------------------------------------------
# 3. .mp3 -> 48000 Hz pcm_s16le .wav pre-sync (ffprobe)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(FFMPEG_BIN is None or FFPROBE_BIN is None, reason="ffmpeg/ffprobe required")
def test_mp3_to_48000hz_pcm_s16le_wav_presync_ffprobe(tmp_path: Path):
    from tools.video.video_compose import prepare_motion_canvas_audio

    src_mp3 = tmp_path / "voiceover_raw.mp3"
    dst_wav = tmp_path / "voiceover.wav"
    _synth_mp3(src_mp3, duration_s=1.0)

    out_path = Path(prepare_motion_canvas_audio(src_mp3, dst_wav))
    assert out_path.is_file()
    assert out_path.suffix.lower() == ".wav"

    probe = _ffprobe_json(out_path)
    audio_streams = [s for s in probe["streams"] if s.get("codec_type") == "audio"]
    assert len(audio_streams) == 1
    stream = audio_streams[0]
    assert stream["codec_name"] == "pcm_s16le"
    assert int(stream["sample_rate"]) == 48000
    assert int(stream["channels"]) == 2


# ---------------------------------------------------------------------------
# 4. HyperFrames --workers 1 rule for WebGL / <video>
# ---------------------------------------------------------------------------


def test_hyperframes_workers_one_rule_for_webgl_and_video(tmp_path: Path):
    from tools.video.hyperframes_compose import HyperFramesCompose
    from tools.video.video_compose import VideoCompose, hyperframes_worker_count

    assert hyperframes_worker_count(has_webgl=True, has_video=False) == 1
    assert hyperframes_worker_count(has_webgl=False, has_video=True) == 1
    assert hyperframes_worker_count(has_webgl=True, has_video=True) == 1
    assert hyperframes_worker_count(has_webgl=False, has_video=False) >= 2

    # Verify VideoCompose._render_via_hyperframes enforces --workers 1 for WebGL/<video>
    ws = tmp_path / "hf_webgl"
    ws.mkdir()
    (ws / "index.html").write_text(
        '<div id="stage" data-composition-id="c" data-start="0" data-duration="2" '
        'data-width="1920" data-height="1080" data-fps="30">'
        '<canvas id="webgl-canvas"></canvas></div>',
        encoding="utf-8",
    )
    out_mp4 = tmp_path / "out.mp4"

    captured_inputs: list[dict[str, Any]] = []
    captured_cli_args: list[list[str]] = []

    class FakeProc:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_execute(self, hf_inputs: dict[str, Any]) -> ToolResult:
        captured_inputs.append(dict(hf_inputs))
        self._run_hf(["render", "--output", str(out_mp4), "--fps", "30"], cwd=ws)
        return ToolResult(success=True, data={"output": str(out_mp4)})

    def fake_run_hf(args: list[str], **kwargs: Any) -> FakeProc:
        captured_cli_args.append(list(args))
        return FakeProc()

    vc = VideoCompose()
    with (
        patch.object(vc, "_hyperframes_available", return_value=True),
        patch.object(HyperFramesCompose, "_run_hf", side_effect=fake_run_hf),
        patch.object(HyperFramesCompose, "execute", autospec=True, side_effect=fake_execute),
    ):
        res = vc._render_via_hyperframes(
            inputs={
                "workspace_path": str(ws),
                "output_path": str(out_mp4),
                "profile": "landscape",
            },
            edit_decisions={"render_runtime": "hyperframes", "renderer_family": "three_backdrop"},
            asset_manifest={"assets": []},
            resolved_cuts=[],
            output_path=out_mp4,
            profile="landscape",
        )

    assert res.success, f"_render_via_hyperframes failed: {res.error}"
    assert captured_inputs and captured_inputs[0].get("workers") == 1
    assert res.data and res.data.get("workers") == 1
    assert captured_cli_args
    cli = captured_cli_args[0]
    assert "--workers" in cli and cli[cli.index("--workers") + 1] == "1", (
        f"HyperFrames WebGL render must pass `--workers 1`, got: {cli}"
    )


# ---------------------------------------------------------------------------
# 5. FfmpegMastering -14 LUFS audio + 5x4 QA contact sheet
# ---------------------------------------------------------------------------


@pytest.mark.skipif(FFMPEG_BIN is None or FFPROBE_BIN is None, reason="ffmpeg/ffprobe required")
def test_ffmpeg_mastering_lufs_14_and_contact_sheet_5x4(tmp_path: Path):
    from tools.video.ffmpeg_mastering import FfmpegMastering

    mastering = FfmpegMastering()
    assert mastering.name == "ffmpeg_mastering"

    vo_wav = tmp_path / "vo.wav"
    video_mp4 = tmp_path / "base.mp4"
    mastered_mp4 = tmp_path / "mastered.mp4"
    sheet_png = tmp_path / "qa_contact_sheet_5x4.png"

    _synth_wav(vo_wav, duration_s=2.0, freq=440, volume=0.15)
    _synth_mp4(video_mp4, duration_s=10.0, fps=2)

    audio_res = mastering.execute(
        {
            "operation": "master_audio",
            "video_path": str(video_mp4),
            "voiceover_path": str(vo_wav),
            "output_path": str(mastered_mp4),
            "target_i": -14.0,
        }
    )
    assert audio_res.success, f"master_audio failed: {audio_res.error}"
    assert mastered_mp4.is_file()

    # Verify loudness was measured/normalized around -14 LUFS
    lufs_probe = subprocess.run(
        [
            FFMPEG_BIN,
            "-i",
            str(mastered_mp4),
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=7:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert '"input_i"' in lufs_probe.stderr
    json_start = lufs_probe.stderr.rfind("{")
    json_end = lufs_probe.stderr.rfind("}") + 1
    loudness_stats = json.loads(lufs_probe.stderr[json_start:json_end])
    measured_i = float(loudness_stats["input_i"])
    assert -17.0 <= measured_i <= -11.0, f"Expected mastered audio near -14 LUFS, got {measured_i}"

    # Verify 5x4 QA contact sheet
    sheet_res = mastering.execute(
        {
            "operation": "contact_sheet_5x4",
            "input_path": str(video_mp4),
            "output_path": str(sheet_png),
        }
    )
    assert sheet_res.success, f"contact_sheet_5x4 failed: {sheet_res.error}"
    assert sheet_png.is_file()
    assert sheet_res.data["tiles"] == "5x4"
    assert sheet_res.data["tile_count"] == 20

    sheet_probe = _ffprobe_json(sheet_png)
    v_streams = [s for s in sheet_probe["streams"] if s.get("codec_type") == "video"]
    assert len(v_streams) == 1
    assert int(v_streams[0]["width"]) == 5 * 320
    assert int(v_streams[0]["height"]) == 4 * 180


# ---------------------------------------------------------------------------
# 6. Runway-MCP-only policy refusals across legacy local/ComfyUI AI video tools
# ---------------------------------------------------------------------------


def test_runway_mcp_only_policy_refusals():
    from tools.video.comfyui_video import ComfyUIVideo
    from tools.video.hunyuan_video import HunyuanVideo
    import tools.video.ltx_video_local as ltx_mod
    from tools.video.wan_video import WanVideo

    LtxVideoLocal = getattr(ltx_mod, "LtxVideoLocal", None) or getattr(ltx_mod, "LTXVideoLocal")

    tools = [
        ("WanVideo", WanVideo()),
        ("HunyuanVideo", HunyuanVideo()),
        ("LtxVideoLocal", LtxVideoLocal()),
        ("ComfyUIVideo", ComfyUIVideo()),
    ]

    for label, tool in tools:
        result = tool.execute({"prompt": "cinematic neon alley tracking shot", "duration": 5})
        assert result.success is False, f"{label} must refuse execution under Runway-MCP-only policy"
        err = (result.error or "").lower()
        assert "policy" in err and "runway mcp" in err, (
            f"{label} refusal must cite Runway MCP policy, got: {result.error!r}"
        )
