"""film_qc: broadcast-style technical QC on tiny synthetic clips made with ffmpeg."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import jsonschema
import pytest

from schemas.artifacts import load_schema, validate_artifact
from tools.analysis.film_qc import FilmQc, flash_windows, zigzag_transitions

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe not installed",
)

SIZE = "320x180"
FPS = 24
RATE = 48000


def _ffmpeg(*args: str) -> None:
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args],
        check=True,
        capture_output=True,
    )


def _encode(out: Path, *args: str) -> Path:
    _ffmpeg(*args, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", str(RATE), str(out))
    return out


@pytest.fixture(scope="module")
def clips(tmp_path_factory) -> dict[str, Path]:
    d = tmp_path_factory.mktemp("film_qc")
    made: dict[str, Path] = {}

    # Clean: moving picture, sine normalised to about -14 LUFS.
    made["clean"] = _encode(
        d / "clean.mp4",
        "-f", "lavfi", "-i", f"testsrc2=s={SIZE}:r={FPS}:d=3",
        "-f", "lavfi", "-i", f"sine=f=440:r={RATE}:d=3",
        "-filter_complex", f"[1:a]loudnorm=I=-14:TP=-2:LRA=7,aresample={RATE}[a]",
        "-map", "0:v", "-map", "[a]", "-shortest",
    )

    # Flash: full black / full white, switching every 2 frames, for 2 s.
    made["flash"] = _encode(
        d / "flash.mp4",
        "-f", "lavfi",
        "-i", f"color=c=black:s={SIZE}:r={FPS}:d=2,format=yuv420p,"
              "geq=lum='if(lt(mod(N\\,4)\\,2)\\,16\\,235)':cb=128:cr=128",
        "-f", "lavfi", "-i", f"sine=f=440:r={RATE}:d=2",
        "-map", "0:v", "-map", "1:a", "-shortest",
    )

    # 1 s picture, 1.5 s black, 1 s picture.
    made["mid_black"] = _encode(
        d / "mid_black.mp4",
        "-f", "lavfi", "-i", f"testsrc2=s={SIZE}:r={FPS}:d=1",
        "-f", "lavfi", "-i", f"color=c=black:s={SIZE}:r={FPS}:d=1.5",
        "-f", "lavfi", "-i", f"testsrc2=s={SIZE}:r={FPS}:d=1",
        "-f", "lavfi", "-i", f"sine=f=440:r={RATE}:d=3.5",
        "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
        "-map", "[v]", "-map", "3:a",
    )

    # 0.25 s of black at the head, inside the default 0.5 s allowance.
    made["head_black"] = _encode(
        d / "head_black.mp4",
        "-f", "lavfi", "-i", f"color=c=black:s={SIZE}:r={FPS}:d=0.25",
        "-f", "lavfi", "-i", f"testsrc2=s={SIZE}:r={FPS}:d=2",
        "-f", "lavfi", "-i", f"sine=f=440:r={RATE}:d=2.25",
        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
        "-map", "[v]", "-map", "2:a",
    )

    # Near full-scale sine: far louder than -8 LUFS.
    made["loud"] = _encode(
        d / "loud.mp4",
        "-f", "lavfi", "-i", f"testsrc2=s={SIZE}:r={FPS}:d=2",
        "-f", "lavfi", "-i", f"aevalsrc=0.9*sin(2*PI*440*t):s={RATE}:d=2",
        "-map", "0:v", "-map", "1:a", "-shortest",
    )

    # Picture only, no audio stream.
    silent = d / "no_audio.mp4"
    _ffmpeg("-f", "lavfi", "-i", f"testsrc2=s={SIZE}:r={FPS}:d=2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(silent))
    made["no_audio"] = silent

    junk = d / "not_video.mp4"
    junk.write_text("this is not a video file\n", encoding="utf-8")
    made["junk"] = junk
    return made


def _run(path: Path, **inputs):
    return FilmQc().execute({"input_path": str(path), **inputs})


def _by_name(report: dict) -> dict[str, dict]:
    return {c["name"]: c for c in report["checks"]}


def test_clean_clip_passes_spec_and_loudness(clips):
    spec = {"width": 320, "height": 180, "fps": 24, "duration_s": 3.0,
            "video_codec": "h264", "sample_rate": RATE}
    result = _run(clips["clean"], spec=spec)
    assert result.success, result.error
    report = result.data
    checks = _by_name(report)
    for name in ("probe", "spec_resolution", "spec_fps", "spec_duration", "spec_video_codec",
                 "spec_audio", "spec_sample_rate", "loudness_integrated", "true_peak",
                 "black_frames", "freeze_frames", "silence", "flash", "broadcast_range"):
        assert checks[name]["passed"], checks[name]
    assert abs(checks["loudness_integrated"]["measured"] + 14.0) <= 1.0
    assert report["passed"] is True
    assert report["summary"]["blockers"] == 0
    assert report["probe"]["width"] == 320 and report["probe"]["height"] == 180
    assert report["probe"]["sample_rate"] == RATE
    # The face gate is only a reminder: a note, never a blocker.
    assert checks["face_gate"]["severity"] == "note"


def test_flash_clip_is_a_blocker(clips):
    report = _run(clips["flash"]).data
    flash = _by_name(report)["flash"]
    assert flash["passed"] is False
    assert flash["severity"] == "blocker"
    assert flash["measured"]["max_flashes_per_s"] > 3
    assert flash["at_s"], "flash finding must carry timestamps"
    assert report["passed"] is False


def test_mid_programme_black_is_a_blocker(clips):
    report = _run(clips["mid_black"]).data
    checks = _by_name(report)
    black = checks["black_frames"]
    assert black["passed"] is False
    assert black["severity"] == "blocker"
    assert black["at_s"] and abs(black["at_s"][0] - 1.0) < 0.1
    assert black["measured"]["intervals"][0]["position"] == "middle"
    # One dip to black and back 1.5 s later is not a flash pair.
    assert checks["flash"]["passed"] is True
    assert report["passed"] is False


def test_short_head_black_is_allowed(clips):
    black = _by_name(_run(clips["head_black"], checks=["black"]).data)["black_frames"]
    assert black["passed"] is True
    assert black["measured"]["intervals"][0]["position"] == "head"
    assert black["measured"]["intervals"][0]["allowed"] is True


def test_too_loud_clip_is_a_blocker(clips):
    checks = _by_name(_run(clips["loud"]).data)
    loud = checks["loudness_integrated"]
    assert loud["passed"] is False
    assert loud["severity"] == "blocker"
    assert loud["measured"] > -8.0


def test_spec_mismatch_is_a_blocker(clips):
    report = _run(clips["clean"], spec={"width": 1920, "height": 1080}).data
    res = _by_name(report)["spec_resolution"]
    assert res["passed"] is False
    assert res["severity"] == "blocker"
    assert res["measured"] == {"width": 320, "height": 180}
    assert res["expected"] == {"width": 1920, "height": 1080}
    assert report["passed"] is False


def test_missing_file_fails(tmp_path):
    result = _run(tmp_path / "nope.mp4")
    assert result.success is False
    assert "not found" in result.error.lower()


def test_unreadable_file_fails(clips):
    result = _run(clips["junk"])
    assert result.success is False
    assert "ffprobe" in result.error


def test_no_audio_when_not_required_skips_loudness(clips):
    report = _run(clips["no_audio"], spec={"audio_required": False}).data
    checks = _by_name(report)
    assert checks["spec_audio"]["passed"] is True
    assert checks["loudness_integrated"]["severity"] == "note"
    assert checks["loudness_integrated"]["passed"] is True
    assert "skipped" in checks["loudness_integrated"]["message"].lower()
    assert report["passed"] is True


def test_no_audio_when_required_is_a_blocker(clips):
    report = _run(clips["no_audio"]).data
    assert _by_name(report)["spec_audio"]["passed"] is False
    assert report["passed"] is False


def test_checks_subset_runs_only_those(clips):
    report = _run(clips["clean"], checks=["black"]).data
    assert [c["name"] for c in report["checks"]] == ["probe", "black_frames"]


def test_unknown_check_name_is_rejected(clips):
    result = _run(clips["clean"], checks=["vibes"])
    assert result.success is False
    assert "vibes" in result.error


def test_report_validates_and_is_written(clips, tmp_path):
    out = tmp_path / "qc" / "qc_report.json"
    result = _run(clips["flash"], output_path=str(out))
    assert result.success
    validate_artifact("qc_report", result.data)
    assert result.artifacts == [str(out)]
    on_disk = json.loads(out.read_text(encoding="utf-8"))
    validate_artifact("qc_report", on_disk)
    assert on_disk == json.loads(json.dumps(result.data))


def test_report_is_deterministic(clips):
    first = _run(clips["mid_black"]).data
    second = _run(clips["mid_black"]).data
    assert first == second


def test_schema_is_valid_draft_2020_12():
    schema = load_schema("qc_report")
    assert schema["$id"] == "monebod/artifacts/qc_report"
    jsonschema.Draft202012Validator.check_schema(schema)
    with pytest.raises(jsonschema.ValidationError):
        validate_artifact("qc_report", {"version": "1.0", "passed": True,
                                        "checks": [{"name": "x", "passed": True, "severity": "fatal",
                                                    "measured": None, "expected": None, "message": ""}]})


def test_flash_counting_on_series():
    # Toggling every 2 frames for 24 frames = 11 changes in one second -> 5 flashes;
    # one dip and back -> 1 flash; changes smaller than the threshold -> none.
    times = [i / 24 for i in range(24)]
    toggling = [16 if (i // 2) % 2 == 0 else 235 for i in range(24)]
    transitions = zigzag_transitions(times, toggling, 25.5)
    assert len(transitions) == 11
    worst, over = flash_windows(transitions)
    assert worst == 5 and over == [transitions[0]]
    dip = [120] * 6 + [16] * 12 + [120] * 6
    worst, over = flash_windows(zigzag_transitions(times, dip, 25.5))
    assert worst == 1 and not over
    shimmer = [120 if i % 2 else 140 for i in range(24)]
    assert zigzag_transitions(times, shimmer, 25.5) == []


def test_registry_discovers_film_qc():
    from tools.tool_registry import registry

    registry.discover()
    tool = registry.get("film_qc")
    assert tool is not None
    info = tool.get_info()
    assert info["capability"] == "analysis"
    assert info["provider"] == "ffmpeg"
    assert tool.estimate_cost({"input_path": "x.mp4"}) == 0.0


# ---- limits a style may set
@pytest.fixture(scope="module")
def talking(tmp_path_factory) -> Path:
    """A held drawing on a full HD frame where only a 70 x 35 px mouth opens and shuts every 3 frames."""
    return _encode(
        tmp_path_factory.mktemp("talking") / "talking.mp4",
        "-f", "lavfi", "-i", f"color=c=0xE8D9B5:s=1920x1080:r={FPS}:d=6",
        "-f", "lavfi", "-i", f"sine=f=440:r={RATE}:d=6",
        "-vf", "drawbox=x=925:y=600:w=70:h=35:color=0x2B2B33:t=fill:enable='lt(mod(n,6),3)'", "-shortest",
    )


def _one(path: Path, group: str, **spec) -> dict:
    result = FilmQc().execute({"input_path": str(path), "checks": [group], "spec": spec})
    assert result.success, result.error
    return next(c for c in result.data["checks"] if c["name"].startswith(group))


def test_a_talking_mouth_is_not_a_freeze_at_the_fine_setting(talking):
    assert not _one(talking, "freeze")["passed"]
    assert _one(talking, "freeze", freeze_noise=0.0003)["passed"]


def test_flash_limit_only_goes_down(clips):
    result = FilmQc().execute({"input_path": str(clips["flash"]), "spec": {"flash_max_per_s": 5}})
    assert not result.success and "only be lowered from 3" in result.error
    assert not _one(clips["flash"], "flash", flash_max_per_s=1)["passed"]


def test_four_flashes_in_a_second_block_and_a_stricter_style_blocks_two(tmp_path):
    def clip(count: int) -> Path:
        return _encode(tmp_path / f"f{count}.mp4", "-f", "lavfi",
                       "-i", f"color=c=black:s={SIZE}:r={FPS}:d=2,format=yuv420p,"
                             f"geq=lum='if(lt(N\\,{count * 6})*gte(mod(N\\,6)\\,3)\\,235\\,16)':cb=128:cr=128",
                       "-f", "lavfi", "-i", f"sine=f=440:r={RATE}:d=2", "-shortest")

    four = _one(clip(4), "flash")
    assert (four["passed"], four["severity"]) == (False, "blocker")
    two = clip(2)
    assert _one(two, "flash")["passed"]
    assert not _one(two, "flash", flash_max_per_s=1)["passed"]


def test_planned_quiet_can_be_allowed_by_style(tmp_path):
    clip = _encode(tmp_path / "quiet.mp4", "-f", "lavfi", "-i", f"testsrc2=s={SIZE}:r={FPS}:d=6",
                   "-f", "lavfi", "-i", f"sine=f=440:r={RATE}:d=6", "-af", "volume=0:enable='between(t,1.5,4.5)'", "-shortest")
    assert not _one(clip, "silence")["passed"]
    assert _one(clip, "silence", silence_min_s=4)["passed"]
