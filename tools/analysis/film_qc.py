"""Broadcast-style technical QC of a rendered video file.

Free, local and deterministic: one ffprobe call plus at most two ffmpeg
decode passes (one video, one audio) using stock analysis filters. The
result is a ``qc_report`` artifact (schemas/artifacts/qc_report.schema.json).

Checks, grouped by the names accepted in the ``checks`` input:

- probe      container and streams (always runs)
- spec       resolution, fps, duration, video codec, audio present, sample rate
- loudness   integrated LUFS and true peak (loudnorm measure pass)
- black      blackdetect; head/tail allowance; long black mid-programme blocks
- freeze     freezedetect; warning with timestamps
- silence    silencedetect mid-programme; warning
- flash      photosensitive flash risk from per-frame mean luma (signalstats);
             a Harding-style approximation, plus a cheap red-flash warning
- clipping   frames touching code value 0 or max (signalstats); a note
- face_gate  reminder that the vision face gate must have passed (no vision here)

``passed`` in the report is true when no blocker-severity check failed.
``ToolResult.success`` only says that QC ran; it is False only when the file
is missing, ffprobe cannot read it, or the inputs are invalid.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolCommandError,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

BLOCKER = "blocker"
WARNING = "warning"
NOTE = "note"

CHECK_GROUPS = (
    "spec",
    "loudness",
    "black",
    "freeze",
    "silence",
    "flash",
    "clipping",
    "face_gate",
)
VIDEO_GROUPS = {"black", "freeze", "flash", "clipping"}
AUDIO_GROUPS = {"loudness", "silence"}

DEFAULT_SPEC: dict[str, Any] = {
    "duration_tolerance_s": 0.5,
    "audio_required": True,
    "sample_rate": 48000,
    "loudness_target_lufs": -14.0,
    "loudness_tolerance": 1.0,
    "true_peak_max_db": -1.0,
    "allow_black_head_tail_s": 0.5,
}

FPS_TOLERANCE = 0.01
BLACK_MIN_S = 0.1
BLACK_PIX_TH = 0.10
MID_BLACK_BLOCKER_S = 1.0
FREEZE_NOISE = 0.003
FREEZE_MIN_S = 2.0
SILENCE_NOISE_DB = -50
SILENCE_MIN_S = 2.0
FLASH_CHANGE_FRACTION = 0.10  # of full code range (25.5 on 0-255)
FLASH_MAX_PER_WINDOW = 3
FLASH_WINDOW_S = 1.0
CLIP_FRAME_FRACTION = 0.25
MAX_TIMESTAMPS = 50

CODEC_ALIASES = {
    "avc": "h264",
    "avc1": "h264",
    "x264": "h264",
    "h265": "hevc",
    "hvc1": "hevc",
    "x265": "hevc",
    "vp09": "vp9",
    "av01": "av1",
}

_SIGNALSTATS_KEYS = ("YAVG", "YMIN", "YMAX", "VAVG")


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #


def _check(
    name: str,
    passed: bool,
    severity: str,
    measured: Any,
    expected: Any,
    message: str,
    at_s: Optional[list[float]] = None,
) -> dict[str, Any]:
    check: dict[str, Any] = {
        "name": name,
        "passed": bool(passed),
        "severity": severity,
        "measured": measured,
        "expected": expected,
        "message": message,
    }
    if at_s:
        check["at_s"] = [round(max(0.0, float(t)), 3) for t in at_s[:MAX_TIMESTAMPS]]
    return check


def _unmeasured(name: str, severity: str, expected: Any, why: str) -> dict[str, Any]:
    """A check that could not be measured is not passed: unverified is not clean."""
    return _check(name, False, severity, None, expected, f"Could not measure: {why}")


def _to_float(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _to_int(value: Any) -> Optional[int]:
    number = _to_float(value)
    return int(number) if number is not None else None


def _parse_rate(rate: Any) -> Optional[float]:
    if not rate or not isinstance(rate, str):
        return None
    if "/" in rate:
        num, den = rate.split("/", 1)
        num_f, den_f = _to_float(num), _to_float(den)
        if num_f is None or not den_f:
            return None
        return num_f / den_f if num_f else None
    return _to_float(rate)


def _fmt_s(seconds: float) -> str:
    return f"{seconds:.2f}s"


def _bit_depth(pix_fmt: Optional[str]) -> int:
    """Bits per luma sample from an ffmpeg pix_fmt name (yuv420p10le -> 10)."""
    if pix_fmt:
        match = re.search(r"p(\d{1,2})(?:le|be)?$", pix_fmt)
        if match:
            bits = int(match.group(1))
            if 8 < bits <= 16:
                return bits
    return 8


# --------------------------------------------------------------------------- #
# 1. Probe
# --------------------------------------------------------------------------- #


def summarise_probe(data: dict[str, Any]) -> dict[str, Any]:
    """Reduce ffprobe JSON to the report's ``probe`` block."""
    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    video = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video"
            and not (s.get("disposition") or {}).get("attached_pic")
        ),
        None,
    )
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)

    duration = _to_float(fmt.get("duration"))
    if duration is None and video is not None:
        duration = _to_float(video.get("duration"))

    fps = None
    if video is not None:
        fps = _parse_rate(video.get("avg_frame_rate")) or _parse_rate(video.get("r_frame_rate"))

    return {
        "duration_s": round(duration, 3) if duration is not None else None,
        "width": _to_int(video.get("width")) if video else None,
        "height": _to_int(video.get("height")) if video else None,
        "fps": round(fps, 4) if fps else None,
        "video_codec": video.get("codec_name") if video else None,
        "pix_fmt": video.get("pix_fmt") if video else None,
        "audio_codec": audio.get("codec_name") if audio else None,
        "sample_rate": _to_int(audio.get("sample_rate")) if audio else None,
        "channels": _to_int(audio.get("channels")) if audio else None,
        "bitrate": _to_int(fmt.get("bit_rate")),
        "format_name": fmt.get("format_name"),
        "has_video": video is not None,
        "has_audio": audio is not None,
        "_video_index": video.get("index") if video else None,
        "_audio_index": audio.get("index") if audio else None,
    }


def check_probe(probe: dict[str, Any]) -> dict[str, Any]:
    measured = {
        "has_video": probe["has_video"],
        "has_audio": probe["has_audio"],
        "format_name": probe["format_name"],
        "duration_s": probe["duration_s"],
    }
    if not probe["has_video"]:
        return _check(
            "probe", False, BLOCKER, measured, {"has_video": True},
            "No video stream found: this is not a picture master.",
        )
    if not probe["duration_s"]:
        return _check(
            "probe", False, BLOCKER, measured, {"duration_s": "> 0"},
            "Container reports no duration.",
        )
    return _check(
        "probe", True, BLOCKER, measured, {"has_video": True, "duration_s": "> 0"},
        f"{probe['format_name']}: {probe['video_codec']} {probe['width']}x{probe['height']}"
        f" @ {probe['fps']} fps, {_fmt_s(probe['duration_s'])}"
        + (f", audio {probe['audio_codec']} {probe['sample_rate']} Hz" if probe["has_audio"] else ", no audio"),
    )


# --------------------------------------------------------------------------- #
# 2. Spec conformance
# --------------------------------------------------------------------------- #


def _norm_codec(name: Any) -> str:
    text = str(name or "").strip().lower()
    return CODEC_ALIASES.get(text, text)


def check_spec(probe: dict[str, Any], spec: dict[str, Any]) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []

    if "width" in spec or "height" in spec:
        expected = {k: spec[k] for k in ("width", "height") if k in spec}
        measured = {"width": probe["width"], "height": probe["height"]}
        ok = all(measured[k] == v for k, v in expected.items())
        checks.append(_check(
            "spec_resolution", ok, BLOCKER, measured, expected,
            f"Resolution {probe['width']}x{probe['height']}"
            + (" matches spec." if ok else f" does not match spec {spec.get('width', '*')}x{spec.get('height', '*')}."),
        ))

    if "fps" in spec:
        target = float(spec["fps"])
        fps = probe["fps"]
        ok = fps is not None and abs(fps - target) <= FPS_TOLERANCE
        checks.append(_check(
            "spec_fps", ok, BLOCKER, fps, {"fps": target, "tolerance": FPS_TOLERANCE},
            f"Frame rate {fps} fps" + (" matches spec." if ok else f" does not match spec {target} fps."),
        ))

    if "duration_s" in spec:
        target = float(spec["duration_s"])
        tol = float(spec["duration_tolerance_s"])
        duration = probe["duration_s"]
        ok = duration is not None and abs(duration - target) <= tol
        checks.append(_check(
            "spec_duration", ok, BLOCKER, duration, {"duration_s": target, "tolerance_s": tol},
            f"Duration {duration}s" + (" is within" if ok else " is outside") + f" {target}s +/- {tol}s.",
        ))

    if spec.get("video_codec"):
        ok = _norm_codec(probe["video_codec"]) == _norm_codec(spec["video_codec"])
        checks.append(_check(
            "spec_video_codec", ok, BLOCKER, probe["video_codec"], spec["video_codec"],
            f"Video codec {probe['video_codec']}" + (" matches spec." if ok else f" is not {spec['video_codec']}."),
        ))

    required = bool(spec["audio_required"])
    has_audio = probe["has_audio"]
    ok = has_audio or not required
    checks.append(_check(
        "spec_audio", ok, BLOCKER, has_audio, {"audio_required": required},
        "Audio stream present." if has_audio
        else ("No audio stream, and audio is required." if required else "No audio stream; audio not required."),
    ))

    if has_audio and spec.get("sample_rate"):
        target = int(spec["sample_rate"])
        rate = probe["sample_rate"]
        ok = rate == target
        checks.append(_check(
            "spec_sample_rate", ok, BLOCKER, rate, target,
            f"Audio sample rate {rate} Hz" + (" matches spec." if ok else f" is not {target} Hz."),
        ))

    return checks


# --------------------------------------------------------------------------- #
# 3. Loudness + 6. Silence (one audio pass)
# --------------------------------------------------------------------------- #


def parse_loudnorm(stderr: str) -> Optional[dict[str, Optional[float]]]:
    """Read the loudnorm measure-pass JSON from ffmpeg stderr."""
    match = None
    for match in re.finditer(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr, re.S):
        pass
    if match is None:
        return None
    try:
        raw = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return {
        "integrated_lufs": _to_float(raw.get("input_i")),
        "true_peak_db": _to_float(raw.get("input_tp")),
        "lra_lu": _to_float(raw.get("input_lra")),
    }


def check_loudness(stats: Optional[dict[str, Optional[float]]], spec: dict[str, Any]) -> list[dict[str, Any]]:
    target = float(spec["loudness_target_lufs"])
    tol = float(spec["loudness_tolerance"])
    tp_max = float(spec["true_peak_max_db"])
    expected_i = {"target_lufs": target, "warning_outside_lu": tol, "blocker_outside_lu": 2 * tol}
    expected_tp = {"max_dbtp": tp_max}
    if stats is None:
        return [
            _unmeasured("loudness_integrated", BLOCKER, expected_i, "loudnorm printed no measurement."),
            _unmeasured("true_peak", BLOCKER, expected_tp, "loudnorm printed no measurement."),
        ]

    checks: list[dict[str, Any]] = []
    lufs = stats["integrated_lufs"]
    if lufs is None:
        checks.append(_check(
            "loudness_integrated", False, BLOCKER, None, expected_i,
            "No measurable programme loudness (silent or too short to gate).",
        ))
    else:
        deviation = abs(lufs - target)
        if deviation > 2 * tol:
            passed, severity, verdict = False, BLOCKER, "outside the blocker limit"
        elif deviation > tol:
            passed, severity, verdict = False, WARNING, "outside the warning limit"
        else:
            passed, severity, verdict = True, BLOCKER, "within tolerance"
        checks.append(_check(
            "loudness_integrated", passed, severity, round(lufs, 2), expected_i,
            f"Integrated loudness {lufs:.1f} LUFS vs target {target:.1f} +/- {tol:g} LU: {verdict}.",
        ))

    peak = stats["true_peak_db"]
    if peak is None:
        checks.append(_check(
            "true_peak", True, BLOCKER, None, expected_tp, "No signal peak (silent audio).",
        ))
    else:
        ok = peak <= tp_max
        checks.append(_check(
            "true_peak", ok, BLOCKER, round(peak, 2), expected_tp,
            f"True peak {peak:.1f} dBTP" + (" is within" if ok else " exceeds") + f" the {tp_max:.1f} dBTP ceiling.",
        ))
    return checks


def _pair_intervals(starts: list[float], ends: list[float], duration: Optional[float]) -> list[tuple[float, float]]:
    """Pair start/end events in order; an open interval runs to the end of file."""
    intervals: list[tuple[float, float]] = []
    for i, start in enumerate(starts):
        end = ends[i] if i < len(ends) else duration
        if end is None:
            continue
        intervals.append((start, max(start, end)))
    return intervals


def parse_silence(stderr: str, duration: Optional[float]) -> list[tuple[float, float]]:
    starts = [float(m) for m in re.findall(r"silence_start:\s*(-?[\d.]+)", stderr)]
    ends = [float(m) for m in re.findall(r"silence_end:\s*(-?[\d.]+)", stderr)]
    return _pair_intervals([max(0.0, s) for s in starts], ends, duration)


def _edge_epsilon(fps: Optional[float]) -> float:
    return max(2.0 / fps, 0.05) if fps else 0.1


def resolve_limits(spec: dict[str, Any]) -> dict[str, Any]:
    """The style-dependent limits, defaulting to the film constants. Raises ValueError in plain words."""
    limits: dict[str, Any] = {"freeze_min_s": FREEZE_MIN_S, "freeze_noise": FREEZE_NOISE,
                              "silence_min_s": SILENCE_MIN_S, "flash_max_per_s": FLASH_MAX_PER_WINDOW}
    for key in limits:
        value = spec.get(key)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{key} must be a number, got {value!r}")
        limits[key] = value
    for key in ("freeze_min_s", "silence_min_s"):
        if not limits[key] > 0:
            raise ValueError(f"{key} must be above 0 seconds, got {limits[key]}")
    if not 0 < limits["freeze_noise"] < 1:
        raise ValueError(f"freeze_noise must be between 0 and 1, got {limits['freeze_noise']}")
    flash = limits["flash_max_per_s"]
    if flash != int(flash) or not 0 <= flash <= FLASH_MAX_PER_WINDOW:
        raise ValueError(f"flash_max_per_s can only be lowered from {FLASH_MAX_PER_WINDOW} to protect viewers with "
                         f"photosensitive epilepsy; got {flash}")
    limits["flash_max_per_s"] = int(flash)
    return limits


def check_silence(intervals: list[tuple[float, float]], duration: Optional[float], fps: Optional[float],
                  min_s: float = SILENCE_MIN_S) -> dict[str, Any]:
    eps = _edge_epsilon(fps)
    rows, offending = [], []
    for start, end in intervals:
        at_head = start <= eps
        at_tail = duration is not None and end >= duration - eps
        position = "entire" if at_head and at_tail else "head" if at_head else "tail" if at_tail else "middle"
        rows.append({
            "start_s": round(start, 3), "end_s": round(end, 3),
            "duration_s": round(end - start, 3), "position": position,
        })
        if position == "middle":
            offending.append(start)
    expected = {"noise_db": SILENCE_NOISE_DB, "min_duration_s": min_s, "mid_programme_allowed": False}
    if offending:
        return _check(
            "silence", False, WARNING, {"intervals": rows}, expected,
            f"{len(offending)} silence gap(s) of {min_s:g}s or more mid-programme.",
            at_s=offending,
        )
    msg = "No silence mid-programme."
    if rows:
        msg += f" {len(rows)} silent stretch(es) at head/tail only."
    return _check("silence", True, WARNING, {"intervals": rows}, expected, msg)


# --------------------------------------------------------------------------- #
# 4. Black + 5. Freeze + 7. Flash + 8. Clipping (one video pass)
# --------------------------------------------------------------------------- #


def parse_black(stderr: str) -> list[tuple[float, float]]:
    return [
        (max(0.0, float(s)), float(e))
        for s, e in re.findall(r"black_start:\s*(-?[\d.]+)\s+black_end:\s*(-?[\d.]+)", stderr)
    ]


def parse_freeze(stderr: str, duration: Optional[float]) -> list[tuple[float, float]]:
    starts = [float(m) for m in re.findall(r"freeze_start:\s*(-?[\d.]+)", stderr)]
    ends = [float(m) for m in re.findall(r"freeze_end:\s*(-?[\d.]+)", stderr)]
    return _pair_intervals([max(0.0, s) for s in starts], ends, duration)


def parse_signalstats(stdout: str, fps: Optional[float]) -> list[dict[str, float]]:
    """Per-frame signalstats values from ``metadata=print:file=-`` output."""
    frames: list[dict[str, float]] = []
    current: Optional[dict[str, float]] = None
    for line in stdout.splitlines():
        if line.startswith("frame:"):
            match = re.search(r"pts_time:(\S+)", line)
            t = _to_float(match.group(1)) if match else None
            if t is None:
                t = (len(frames) / fps) if fps else float(len(frames))
            current = {"t": t}
            frames.append(current)
            continue
        if current is None or not line.startswith("lavfi.signalstats."):
            continue
        key, _, value = line[len("lavfi.signalstats."):].partition("=")
        if key in _SIGNALSTATS_KEYS:
            number = _to_float(value)
            if number is not None:
                current[key] = number
    return frames


def check_black(
    intervals: list[tuple[float, float]],
    duration: Optional[float],
    fps: Optional[float],
    allow_head_tail_s: float,
) -> dict[str, Any]:
    eps = _edge_epsilon(fps)
    slack = (0.5 / fps) if fps else 0.02
    rows, offending = [], []
    worst = None
    for start, end in intervals:
        length = end - start
        at_head = start <= eps
        at_tail = duration is not None and end >= duration - eps
        if at_head and at_tail:
            position, severity = "entire", BLOCKER
        elif at_head or at_tail:
            position = "head" if at_head else "tail"
            severity = None if length <= allow_head_tail_s + slack else WARNING
        else:
            position = "middle"
            severity = BLOCKER if length > MID_BLACK_BLOCKER_S else WARNING
        rows.append({
            "start_s": round(start, 3), "end_s": round(end, 3), "duration_s": round(length, 3),
            "position": position, "allowed": severity is None,
        })
        if severity is not None:
            offending.append((start, end, position, severity))
            if worst != BLOCKER:
                worst = severity

    expected = {
        "allow_head_tail_s": allow_head_tail_s,
        "mid_programme_blocker_over_s": MID_BLACK_BLOCKER_S,
        "detect_min_s": BLACK_MIN_S,
        "pix_th": BLACK_PIX_TH,
    }
    if not offending:
        msg = "No black segments." if not rows else f"{len(rows)} black segment(s), all within the head/tail allowance."
        return _check("black_frames", True, BLOCKER, {"intervals": rows}, expected, msg)
    parts = [f"{pos} {_fmt_s(s)}-{_fmt_s(e)} ({sev})" for s, e, pos, sev in offending]
    return _check(
        "black_frames", False, worst or WARNING, {"intervals": rows}, expected,
        "Black segments: " + "; ".join(parts[:10]) + ".",
        at_s=[s for s, _, _, _ in offending],
    )


def check_freeze(intervals: list[tuple[float, float]], min_s: float = FREEZE_MIN_S,
                 noise: float = FREEZE_NOISE) -> dict[str, Any]:
    rows = [
        {"start_s": round(s, 3), "end_s": round(e, 3), "duration_s": round(e - s, 3)}
        for s, e in intervals
    ]
    expected = {"noise": noise, "min_duration_s": min_s}
    if not rows:
        return _check("freeze_frames", True, WARNING, {"intervals": []}, expected, "No frozen picture.")
    return _check(
        "freeze_frames", False, WARNING, {"intervals": rows}, expected,
        f"{len(rows)} frozen stretch(es) of {min_s:g}s or more (check they are intended holds).",
        at_s=[s for s, _ in intervals],
    )


def zigzag_transitions(times: list[float], values: list[float], threshold: float) -> list[float]:
    """Times at which a luminance swing of at least ``threshold`` completes.

    Consecutive transitions found this way always alternate in direction, so
    two of them make one flash (a pair of opposing changes).
    """
    if not values:
        return []
    transitions: list[float] = []
    direction = 0
    lo_v = hi_v = values[0]
    pivot_v = values[0]
    ext_t, ext_v = times[0], values[0]
    for t, v in zip(times[1:], values[1:]):
        if direction == 0:
            lo_v, hi_v = min(lo_v, v), max(hi_v, v)
            if v - lo_v >= threshold:
                direction, pivot_v, ext_t, ext_v = 1, lo_v, t, v
            elif hi_v - v >= threshold:
                direction, pivot_v, ext_t, ext_v = -1, hi_v, t, v
            continue
        # Strict comparisons: a transition is timed at the first frame that
        # reaches the new level, so a long hold is not mistaken for a flash.
        if direction == 1:
            if v > ext_v:
                ext_t, ext_v = t, v
            elif ext_v - v >= threshold:
                transitions.append(ext_t)
                direction, pivot_v, ext_t, ext_v = -1, ext_v, t, v
        else:
            if v < ext_v:
                ext_t, ext_v = t, v
            elif v - ext_v >= threshold:
                transitions.append(ext_t)
                direction, pivot_v, ext_t, ext_v = 1, ext_v, t, v
    if direction != 0 and abs(ext_v - pivot_v) >= threshold:
        transitions.append(ext_t)
    return transitions


def flash_windows(transitions: list[float], window_s: float = FLASH_WINDOW_S,
                  limit: int = FLASH_MAX_PER_WINDOW) -> tuple[int, list[float]]:
    """Max flashes in any window, and start times of windows over the limit."""
    worst = 0
    over: list[float] = []
    j = 0
    n = len(transitions)
    for i in range(n):
        if j < i:
            j = i
        while j < n and transitions[j] < transitions[i] + window_s:
            j += 1
        flashes = (j - i) // 2
        worst = max(worst, flashes)
        if flashes > limit and (not over or transitions[i] >= over[-1] + window_s):
            over.append(transitions[i])
    return worst, over


def check_flash(frames: list[dict[str, float]], pix_fmt: Optional[str],
                limit: int = FLASH_MAX_PER_WINDOW) -> list[dict[str, Any]]:
    max_code = float(2 ** _bit_depth(pix_fmt) - 1)
    threshold = FLASH_CHANGE_FRACTION * max_code
    expected = {
        "max_flashes_per_s": limit,
        "min_luma_change": round(threshold, 2),
        "min_luma_change_fraction": FLASH_CHANGE_FRACTION,
        "window_s": FLASH_WINDOW_S,
    }
    luma = [(f["t"], f["YAVG"]) for f in frames if "YAVG" in f]
    if not luma:
        return [_unmeasured("flash", BLOCKER, expected, "signalstats returned no luma values.")]

    times = [t for t, _ in luma]
    transitions = zigzag_transitions(times, [v for _, v in luma], threshold)
    worst, over = flash_windows(transitions, limit=limit)
    measured = {
        "max_flashes_per_s": worst,
        "flashes_total": len(transitions) // 2,
        "frames": len(luma),
    }
    approx = "Approximation of the Harding / ITU-R BT.1702 general-flash rule on full-frame mean luma, not a certified test."
    if over:
        checks = [_check(
            "flash", False, BLOCKER, measured, expected,
            f"Photosensitive risk: up to {worst} flashes in one second (limit {limit}). {approx}",
            at_s=over,
        )]
    else:
        checks = [_check(
            "flash", True, BLOCKER, measured, expected,
            f"At most {worst} flash(es) in any second (limit {limit}). {approx}",
        )]

    # Red flash: cheap because the same pass already carries mean Cr (VAVG).
    red = [(f["t"], max(0.0, f["VAVG"] - (max_code + 1) / 2)) for f in frames if "VAVG" in f]
    if red:
        red_transitions = zigzag_transitions([t for t, _ in red], [v for _, v in red], threshold)
        red_worst, red_over = flash_windows(red_transitions, limit=limit)
        red_measured = {"max_red_flashes_per_s": red_worst, "red_flashes_total": len(red_transitions) // 2}
        red_expected = {"max_red_flashes_per_s": limit, "min_cr_change": round(threshold, 2)}
        note = "Rough red-flash approximation from mean Cr; review the flagged seconds by eye."
        checks.append(_check(
            "red_flash", not red_over, WARNING, red_measured, red_expected,
            (f"Up to {red_worst} red flashes in one second. {note}" if red_over
             else f"At most {red_worst} red flash(es) in any second. {note}"),
            at_s=red_over or None,
        ))
    return checks


def check_clipping(frames: list[dict[str, float]], pix_fmt: Optional[str]) -> dict[str, Any]:
    max_code = float(2 ** _bit_depth(pix_fmt) - 1)
    expected = {"max_clipped_frame_fraction": CLIP_FRAME_FRACTION, "clip_codes": [0, int(max_code)]}
    rows = [f for f in frames if "YMIN" in f and "YMAX" in f]
    if not rows:
        return _unmeasured("broadcast_range", NOTE, expected, "signalstats returned no luma range.")
    clipped = [f for f in rows if f["YMAX"] >= max_code or f["YMIN"] <= 0]
    fraction = len(clipped) / len(rows)
    measured = {"frames": len(rows), "clipped_frames": len(clipped), "fraction": round(fraction, 4)}
    if fraction > CLIP_FRAME_FRACTION:
        return _check(
            "broadcast_range", False, NOTE, measured, expected,
            f"{fraction:.0%} of frames touch luma code 0 or {int(max_code)}: likely clipped or full-range"
            " video; check it is legal for the delivery.",
            at_s=[clipped[0]["t"]],
        )
    return _check(
        "broadcast_range", True, NOTE, measured, expected,
        f"{fraction:.0%} of frames touch luma code 0 or {int(max_code)}.",
    )


# --------------------------------------------------------------------------- #
# 9. Face gate reminder
# --------------------------------------------------------------------------- #


def check_face_gate(face_gate_passed: Optional[bool]) -> dict[str, Any]:
    expected = "run_face_gate / face_gate_project passed on every frame with people"
    if face_gate_passed is None:
        return _check(
            "face_gate", False, NOTE, "not_run_by_film_qc", expected,
            "This tool does not run vision. The face gate (run_face_gate / face_gate_project) must have"
            " passed on frames with people before delivery; pass face_gate_passed to record its result.",
        )
    return _check(
        "face_gate", bool(face_gate_passed), NOTE, bool(face_gate_passed), expected,
        "Face gate result supplied by the caller: " + ("passed." if face_gate_passed else "FAILED; fix before delivery."),
    )


# --------------------------------------------------------------------------- #
# Tool
# --------------------------------------------------------------------------- #


class FilmQc(BaseTool):
    name = "film_qc"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "analysis"
    provider = "ffmpeg"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["cmd:ffmpeg", "cmd:ffprobe"]
    install_instructions = (
        "Install ffmpeg (includes ffprobe):\n"
        "  Windows: winget install ffmpeg\n"
        "  macOS: brew install ffmpeg\n"
        "  Linux: sudo apt install ffmpeg"
    )
    agent_skills = ["ffmpeg"]

    capabilities = [
        "technical_qc",
        "spec_conformance",
        "loudness_qc",
        "black_frame_detection",
        "freeze_frame_detection",
        "silence_detection",
        "photosensitive_flash_check",
        "broadcast_range_check",
    ]
    best_for = [
        "final technical QC of a rendered master before delivery",
        "checking a render against a delivery spec (resolution, fps, duration, codec, audio)",
        "loudness / true-peak, black, freeze, silence and flash-risk checks",
    ]
    not_good_for = [
        "judging creative quality or faces (use the face gate and visual QA tools)",
        "certified Harding/PSE compliance (this is an approximation)",
    ]

    input_schema = {
        "type": "object",
        "required": ["input_path"],
        "properties": {
            "input_path": {"type": "string", "description": "Rendered video file to check."},
            "spec": {
                "type": "object",
                "description": "Delivery spec to check against; any key may be omitted.",
                "properties": {
                    "width": {"type": "integer"},
                    "height": {"type": "integer"},
                    "fps": {"type": "number"},
                    "duration_s": {"type": "number"},
                    "duration_tolerance_s": {"type": "number", "default": 0.5},
                    "video_codec": {"type": "string"},
                    "audio_required": {"type": "boolean", "default": True},
                    "sample_rate": {"type": "integer", "default": 48000},
                    "loudness_target_lufs": {"type": "number", "default": -14.0},
                    "loudness_tolerance": {"type": "number", "default": 1.0},
                    "true_peak_max_db": {"type": "number", "default": -1.0},
                    "allow_black_head_tail_s": {"type": "number", "default": 0.5},
                    "freeze_min_s": {"type": "number", "default": FREEZE_MIN_S,
                                     "description": "A still picture this long is reported. A style with long held drawings raises it."},
                    "freeze_noise": {"type": "number", "default": FREEZE_NOISE,
                                     "description": "Freeze sensitivity; 0.0003 sees a small moving mouth on a held drawing."},
                    "silence_min_s": {"type": "number", "default": SILENCE_MIN_S},
                    "flash_max_per_s": {"type": "integer", "default": FLASH_MAX_PER_WINDOW,
                                        "description": "A style may make the photosensitive limit stricter, never looser."},
                },
            },
            "duration_tolerance_s": {
                "type": "number",
                "description": "Same as spec.duration_tolerance_s (spec wins when both are given).",
            },
            "allow_black_head_tail_s": {
                "type": "number",
                "description": "Same as spec.allow_black_head_tail_s (spec wins when both are given).",
            },
            "checks": {
                "type": "array",
                "items": {"type": "string", "enum": list(CHECK_GROUPS)},
                "description": "Run only these check groups (the probe always runs). Default: all.",
            },
            "face_gate_passed": {
                "type": "boolean",
                "description": "Result of run_face_gate / face_gate_project, recorded in the face_gate note.",
            },
            "output_path": {"type": "string", "description": "Write the qc_report JSON here."},
        },
    }

    resource_profile = ResourceProfile(cpu_cores=2, ram_mb=512, vram_mb=0, disk_mb=0, network_required=False)
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = ["input_path", "spec", "checks", "face_gate_passed"]
    side_effects = ["writes qc_report JSON to output_path when given"]
    user_visible_verification = [
        "Read every failed blocker in the qc_report and fix it before delivery",
        "Scrub to each at_s timestamp of a flash, black or freeze finding and look at it",
    ]

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    # -- subprocess passes ------------------------------------------------- #

    @staticmethod
    def _timeout(duration: Optional[float]) -> int:
        return int(max(120.0, (duration or 0.0) * 4 + 60))

    def _ffprobe(self, path: Path) -> dict[str, Any]:
        proc = self.run_command(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            timeout=60,
        )
        data = json.loads(proc.stdout or "{}")
        if not isinstance(data, dict) or not data.get("streams"):
            raise ValueError("ffprobe found no streams")
        return data

    def _video_pass(self, path: Path, probe: dict[str, Any], groups: set[str], limits: dict[str, Any]) -> tuple[str, str]:
        filters = []
        if "black" in groups:
            filters.append(f"blackdetect=d={BLACK_MIN_S}:pix_th={BLACK_PIX_TH}")
        if "freeze" in groups:
            filters.append(f"freezedetect=n={limits['freeze_noise']:g}:d={limits['freeze_min_s']:g}")
        if groups & {"flash", "clipping"}:
            filters.append("signalstats,metadata=print:file=-")
        cmd = [
            "ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-i", str(path),
            "-map", f"0:{probe['_video_index']}", "-an", "-sn", "-dn",
            "-vf", ",".join(filters), "-f", "null", "-",
        ]
        proc = self.run_command(cmd, timeout=self._timeout(probe["duration_s"]))
        return proc.stdout or "", proc.stderr or ""

    def _audio_pass(self, path: Path, probe: dict[str, Any], groups: set[str], limits: dict[str, Any]) -> str:
        filters = []
        if "silence" in groups:
            filters.append(f"silencedetect=n={SILENCE_NOISE_DB}dB:d={limits['silence_min_s']:g}")
        if "loudness" in groups:
            filters.append("loudnorm=print_format=json")
        cmd = [
            "ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-i", str(path),
            "-map", f"0:{probe['_audio_index']}", "-vn", "-sn", "-dn",
            "-af", ",".join(filters), "-f", "null", "-",
        ]
        proc = self.run_command(cmd, timeout=self._timeout(probe["duration_s"]))
        return proc.stderr or ""

    # -- main -------------------------------------------------------------- #

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        input_path = Path(str(inputs.get("input_path", "")))
        if not inputs.get("input_path") or not input_path.is_file():
            return ToolResult(success=False, error=f"File not found: {input_path}")

        requested = inputs.get("checks")
        if requested is None:
            groups = set(CHECK_GROUPS)
        else:
            unknown = sorted(set(requested) - set(CHECK_GROUPS))
            if unknown:
                return ToolResult(
                    success=False,
                    error=f"Unknown check(s) {unknown}; valid: {list(CHECK_GROUPS)}",
                )
            groups = set(requested)

        spec_in = inputs.get("spec") or {}
        if not isinstance(spec_in, dict):
            return ToolResult(success=False, error="spec must be an object")
        spec = dict(DEFAULT_SPEC)
        for key in ("duration_tolerance_s", "allow_black_head_tail_s"):
            if inputs.get(key) is not None:
                spec[key] = inputs[key]
        spec.update({k: v for k, v in spec_in.items() if v is not None})
        try:
            limits = resolve_limits(spec_in)
        except ValueError as exc:
            return ToolResult(success=False, error=str(exc))

        try:
            probe = summarise_probe(self._ffprobe(input_path))
        except (ToolCommandError, subprocess.TimeoutExpired, json.JSONDecodeError, ValueError, OSError) as exc:
            return ToolResult(success=False, error=f"ffprobe cannot read {input_path}: {exc}")

        checks: list[dict[str, Any]] = [check_probe(probe)]
        duration, fps = probe["duration_s"], probe["fps"]

        if "spec" in groups:
            checks.extend(check_spec(probe, spec))

        # Audio pass: loudness + silence.
        audio_groups = groups & AUDIO_GROUPS
        if audio_groups:
            if not probe["has_audio"]:
                if "loudness" in audio_groups:
                    if spec["audio_required"]:
                        checks.append(_check(
                            "loudness_integrated", False, BLOCKER, None,
                            {"target_lufs": spec["loudness_target_lufs"]},
                            "No audio stream to measure, and audio is required.",
                        ))
                    else:
                        checks.append(_check(
                            "loudness_integrated", True, NOTE, None, None,
                            "Skipped: no audio stream and audio is not required.",
                        ))
            else:
                try:
                    stderr = self._audio_pass(input_path, probe, audio_groups, limits)
                    if "loudness" in audio_groups:
                        checks.extend(check_loudness(parse_loudnorm(stderr), spec))
                    if "silence" in audio_groups:
                        checks.append(check_silence(parse_silence(stderr, duration), duration, fps,
                                                    limits["silence_min_s"]))
                except (ToolCommandError, subprocess.TimeoutExpired) as exc:
                    why = f"ffmpeg audio pass failed: {str(exc)[:300]}"
                    if "loudness" in audio_groups:
                        checks.append(_unmeasured("loudness_integrated", BLOCKER, None, why))
                        checks.append(_unmeasured("true_peak", BLOCKER, None, why))
                    if "silence" in audio_groups:
                        checks.append(_unmeasured("silence", WARNING, None, why))

        # Video pass: black + freeze + signalstats (flash, clipping).
        video_groups = groups & VIDEO_GROUPS
        if video_groups and probe["has_video"]:
            try:
                stdout, stderr = self._video_pass(input_path, probe, video_groups, limits)
                frames = parse_signalstats(stdout, fps) if video_groups & {"flash", "clipping"} else []
                if "black" in video_groups:
                    checks.append(check_black(
                        parse_black(stderr), duration, fps, float(spec["allow_black_head_tail_s"]),
                    ))
                if "freeze" in video_groups:
                    checks.append(check_freeze(parse_freeze(stderr, duration), limits["freeze_min_s"],
                                               limits["freeze_noise"]))
                if "flash" in video_groups:
                    checks.extend(check_flash(frames, probe["pix_fmt"], limits["flash_max_per_s"]))
                if "clipping" in video_groups:
                    checks.append(check_clipping(frames, probe["pix_fmt"]))
            except (ToolCommandError, subprocess.TimeoutExpired) as exc:
                why = f"ffmpeg video pass failed: {str(exc)[:300]}"
                for group, name, severity in (
                    ("black", "black_frames", BLOCKER),
                    ("freeze", "freeze_frames", WARNING),
                    ("flash", "flash", BLOCKER),
                    ("clipping", "broadcast_range", NOTE),
                ):
                    if group in video_groups:
                        checks.append(_unmeasured(name, severity, None, why))

        if "face_gate" in groups:
            face = inputs.get("face_gate_passed")
            checks.append(check_face_gate(None if face is None else bool(face)))

        failed = [c for c in checks if not c["passed"]]
        report: dict[str, Any] = {
            "version": "1.0",
            "passed": not any(c["severity"] == BLOCKER for c in failed),
            "file": str(input_path),
            "spec": spec,
            "probe": {k: v for k, v in probe.items() if not k.startswith("_")},
            "checks": checks,
            "summary": {
                "checks_run": len(checks),
                "blockers": sum(1 for c in failed if c["severity"] == BLOCKER),
                "warnings": sum(1 for c in failed if c["severity"] == WARNING),
                "notes": sum(1 for c in failed if c["severity"] == NOTE),
            },
            "metadata": {
                "tool": self.name,
                "tool_version": self.version,
                "check_groups": [g for g in CHECK_GROUPS if g in groups],
                "thresholds": {
                    "fps_tolerance": FPS_TOLERANCE,
                    "blackdetect": {"d": BLACK_MIN_S, "pix_th": BLACK_PIX_TH},
                    "mid_black_blocker_over_s": MID_BLACK_BLOCKER_S,
                    "freezedetect": {"n": limits["freeze_noise"], "d": limits["freeze_min_s"]},
                    "silencedetect": {"n_db": SILENCE_NOISE_DB, "d": limits["silence_min_s"]},
                    "flash": {
                        "change_fraction": FLASH_CHANGE_FRACTION,
                        "max_per_window": limits["flash_max_per_s"],
                        "window_s": FLASH_WINDOW_S,
                    },
                    "clipped_frame_fraction": CLIP_FRAME_FRACTION,
                },
            },
        }

        from schemas.artifacts import validate_artifact

        try:
            validate_artifact("qc_report", report)
        except Exception as exc:  # a bug in this tool, never a QC result
            return ToolResult(success=False, data=report, error=f"qc_report failed its own schema: {exc}")

        artifacts: list[str] = []
        output_path = inputs.get("output_path")
        if output_path:
            out = Path(output_path)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            artifacts.append(str(out))

        return ToolResult(
            success=True,
            data=report,
            artifacts=artifacts,
            cost_usd=0.0,
            duration_seconds=round(time.time() - start, 2),
        )
