"""Push Press biomechanics grader using MediaPipe Pose, OpenCV, SciPy, and Matplotlib.

Implements the deterministic 9-check 100-point Push Press grading rubric from §7.4:
- ``operation="grade_telemetry"``: Grades synthetic or tracked 8-channel frame
  telemetry with ``idle -> dip -> press -> lockout -> lower`` phase detection.
- ``operation="grade_video"``: Extracts 33-keypoint MediaPipe PoseLandmarker
  landmarks, calibrates scale via 0.45 m plate HoughCircles, tracks the barbell
  endcap with hybrid HoughCircles + pyramidal Lucas-Kanade optical flow,
  differentiates velocity via Savitzky-Golay, and renders a 410 px dark HUD +
  Matplotlib ``Agg`` dual-axis chart piped as ``bgr24`` into FFmpeg H.264.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)

DEFAULT_MODEL_PATH = Path("/home/abood/.monebod/models/pose_landmarker_heavy.task")
HUD_PANEL_WIDTH = 410

TELEMETRY_CHANNELS = (
    "elbow_deg",
    "torso_deg",
    "lowback_mm",
    "knee_deg",
    "forearm_deg",
    "bar_midfoot_cm",
    "bar_vs_sh_cm",
    "bar_speed_ms",
)

_CHANNEL_ALIASES: dict[str, tuple[str, ...]] = {
    "elbow_deg": ("elbow_deg", "elbow"),
    "torso_deg": ("torso_deg", "torso_back_deg", "torso"),
    "lowback_mm": ("lowback_mm", "low_back_mm", "lumbar_mm"),
    "knee_deg": ("knee_deg", "knee"),
    "forearm_deg": ("forearm_deg", "forearm_from_vertical_deg", "forearm"),
    "bar_midfoot_cm": ("bar_midfoot_cm", "bar_ahead_midfoot_cm", "bar_midfoot"),
    "bar_vs_sh_cm": ("bar_vs_sh_cm", "bar_vs_shoulder_cm", "bar_vs_shoulder"),
    "bar_speed_ms": ("bar_speed_ms", "bar_speed", "speed_ms"),
}


@dataclass
class RepRecord:
    """State and aggregated metrics for a single Push Press repetition."""

    rep_idx: int
    start_frame: int
    end_frame: int = -1
    dip_started: bool = False
    dip_min_knee_deg: float = 180.0
    dip_torso_deg: float = 0.0
    press_start_t: float = 0.0
    lockout_start_t: float = 0.0
    lockout_end_t: float = 0.0
    lower_end_t: float = 0.0
    peak_speed_up: float = 0.0
    up_speeds: list[float] = field(default_factory=list)
    lockout_elbows: list[float] = field(default_factory=list)
    lockout_arm_vert: list[float] = field(default_factory=list)
    lockout_bar_midfoot_cm: list[float] = field(default_factory=list)
    lockout_lowback_mm: list[float] = field(default_factory=list)
    lockout_lean_deg: list[float] = field(default_factory=list)
    rack_forearm_deg: Optional[float] = None
    score: int = 100
    checks: dict[str, tuple[str, str]] = field(default_factory=dict)
    cue: tuple[str, str] = ("green", "Dip depth in range")


def score_rep(rep: RepRecord) -> tuple[int, dict[str, tuple[str, str]], tuple[str, str]]:
    """Evaluate the deterministic 9-check 100-point Push Press rubric."""
    if not rep.dip_started and rep.dip_min_knee_deg >= 180.0 and not rep.lockout_elbows:
        waiting_checks = {
            "Elbow lockout": ("waiting", "waiting"),
            "Lowering time": ("waiting", "waiting"),
        }
        return 100, waiting_checks, ("green", "Dip depth in range")

    score = 100
    checks: dict[str, tuple[str, str]] = {}
    cues: list[tuple[int, str, str]] = []

    def eval_check(name: str, ok: bool, val_str: str, pen: int, msg: str) -> None:
        nonlocal score
        checks[name] = ("green" if ok else "amber", val_str)
        if not ok:
            score -= pen
            cues.append((pen, "amber", msg))

    torso_pen = min(10, max(1, int(round(abs(rep.dip_torso_deg) - 8.0)))) if abs(rep.dip_torso_deg) > 8.0 else 0
    eval_check(
        "Torso vertical in the dip",
        abs(rep.dip_torso_deg) <= 8.0,
        f"{abs(rep.dip_torso_deg):.0f}°",
        torso_pen,
        f"Keep torso upright in dip, {rep.dip_torso_deg:.0f}°",
    )
    eval_check(
        "Dip depth, knee",
        118.0 <= rep.dip_min_knee_deg <= 142.0,
        f"{rep.dip_min_knee_deg:.0f}°",
        8,
        f"Adjust dip knee depth, {rep.dip_min_knee_deg:.0f}°",
    )

    if rep.lockout_elbows:
        me = float(np.median(rep.lockout_elbows))
        eval_check(
            "Elbow lockout",
            me >= 172.0,
            f"{me:.0f}°",
            max(2, int(round((172.0 - me) * 0.8))),
            f"Lock the elbows out fully, {me:.0f}° at the top",
        )
    else:
        checks["Elbow lockout"] = ("waiting", "waiting")

    if rep.lockout_arm_vert:
        ma = float(np.median(rep.lockout_arm_vert))
        eval_check(
            "Arm vertical at the top",
            abs(ma) <= 8.0,
            f"{ma:+.0f}°",
            4,
            f"Press straight overhead, {ma:+.0f}°",
        )
    else:
        checks["Arm vertical at the top"] = ("waiting", "waiting")

    if rep.lockout_bar_midfoot_cm:
        mc = float(np.median(rep.lockout_bar_midfoot_cm))
        eval_check(
            "Bar over midfoot at the top",
            abs(mc) <= 4.0,
            f"{mc:.0f} cm",
            5,
            f"Stack bar over midfoot, {mc:+.0f} cm",
        )
    else:
        checks["Bar over midfoot at the top"] = ("waiting", "waiting")

    if rep.lockout_lowback_mm:
        mm = float(np.median(rep.lockout_lowback_mm))
        eval_check(
            "Low back arch at the top",
            abs(mm) <= 15.0,
            f"{mm:+.0f} mm",
            6,
            f"Brace ribs down, lumbar {mm:+.0f} mm",
        )
    else:
        checks["Low back arch at the top"] = ("waiting", "waiting")

    if rep.lockout_lean_deg:
        ml = float(np.median(rep.lockout_lean_deg))
        eval_check(
            "Lean-back at the top",
            abs(ml) <= 7.0,
            f"{abs(ml):.0f}°",
            5,
            f"Reduce lean-back at top, {ml:.0f}°",
        )
    else:
        checks["Lean-back at the top"] = ("waiting", "waiting")

    if rep.rack_forearm_deg is not None:
        eval_check(
            "Forearm vertical in the rack",
            abs(rep.rack_forearm_deg) <= 12.0,
            f"{rep.rack_forearm_deg:.0f}°",
            3,
            "Stack forearm under bar",
        )
    else:
        checks["Forearm vertical in the rack"] = ("waiting", "waiting")

    if rep.lower_end_t > rep.lockout_end_t >= 0 and (rep.end_frame >= 0 or rep.lockout_end_t > 0):
        lt = rep.lower_end_t - rep.lockout_end_t
        eval_check(
            "Lowering time",
            lt >= 0.45,
            f"{lt:.1f} s",
            3,
            f"Control lowering tempo, {lt:.1f} s",
        )
    else:
        checks["Lowering time"] = ("waiting", "waiting")

    cues.sort(key=lambda item: -item[0])
    cue = (cues[0][1], cues[0][2]) if cues else ("green", "Dip depth in range")
    return max(0, score), checks, cue


def angle_3pt(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    """Return interior angle in degrees at vertex ``b``."""
    ba, bc = a - b, c - b
    denom = float(np.linalg.norm(ba) * np.linalg.norm(bc)) + 1e-8
    cos_val = float(np.clip(np.dot(ba, bc) / denom, -1.0, 1.0))
    return float(np.degrees(np.arccos(cos_val)))


def signed_vertical_angle(p_low: np.ndarray, p_high: np.ndarray, sign: float) -> float:
    """Return signed angle in degrees from vertical; positive leans backward."""
    vec = p_high - p_low
    return float(np.degrees(math.atan2(-vec[0] * sign, -vec[1] + 1e-8)))


def _savgol_window(n: int, fps: float) -> int:
    """Select an odd Savitzky-Golay window size (11 at 30 fps, 21 at 60 fps)."""
    target = 21 if fps >= 50.0 else 11
    odd_n = n if n % 2 == 1 else n - 1
    return max(5, min(target, odd_n))


def _differentiate_vertical(pos_m: np.ndarray, fps: float) -> tuple[np.ndarray, np.ndarray]:
    """Compute Savitzky-Golay velocity (m/s) and smoothed position."""
    from scipy.signal import savgol_filter

    n = len(pos_m)
    if n == 0:
        return np.array([], dtype=np.float64), np.array([], dtype=np.float64)
    if n < 5:
        vel = np.gradient(pos_m, 1.0 / fps) if n >= 2 else np.zeros_like(pos_m)
        return vel.astype(np.float64), pos_m.astype(np.float64)

    win = _savgol_window(n, fps)
    vel = savgol_filter(pos_m, win, 3, deriv=1, delta=1.0 / fps)
    smoothed = savgol_filter(pos_m, win, 3)
    return vel.astype(np.float64), smoothed.astype(np.float64)


class BarbellTracker:
    """Hybrid Hough-circle + Lucas-Kanade optical-flow barbell endcap tracker."""

    def __init__(self, plate_diameter_m: float = 0.45) -> None:
        self.plate_m = plate_diameter_m
        self.prev_gray: Optional[np.ndarray] = None
        self.prev_pt: Optional[np.ndarray] = None
        self.m_per_px: Optional[float] = None

    def update(
        self,
        frame_bgr: np.ndarray,
        wrist_px: np.ndarray,
        height_px: float,
        lifter_m: float,
    ) -> np.ndarray:
        """Estimate barbell endcap pixel coordinate for the current frame."""
        import cv2

        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape
        wx = int(np.clip(wrist_px[0], 0, max(0, w - 1)))
        wy = int(np.clip(wrist_px[1], 0, max(0, h - 1)))
        r = max(45, int(w * 0.08))
        x0, y0 = max(0, wx - r), max(0, wy - r)
        x1, y1 = min(w, wx + r), min(h, wy + r)

        det: Optional[np.ndarray] = None
        if x1 - x0 > 12 and y1 - y0 > 12:
            roi = cv2.GaussianBlur(gray[y0:y1, x0:x1], (5, 5), 1.2)
            circles = cv2.HoughCircles(
                roi,
                cv2.HOUGH_GRADIENT,
                1.2,
                20,
                param1=90,
                param2=24,
                minRadius=6,
                maxRadius=max(8, int(r * 0.75)),
            )
            if circles is not None and len(circles[0]) > 0:
                best = min(
                    circles[0],
                    key=lambda c: math.hypot((c[0] + x0) - wx, (c[1] + y0) - wy),
                )
                det = np.array([best[0] + x0, best[1] + y0], dtype=np.float32)
                if self.m_per_px is None and best[2] > 28:
                    self.m_per_px = self.plate_m / (2.0 * float(best[2]))

        if self.m_per_px is None and height_px > 100:
            self.m_per_px = lifter_m / height_px

        if self.prev_gray is not None and self.prev_pt is not None:
            nxt, st, _ = cv2.calcOpticalFlowPyrLK(
                self.prev_gray,
                gray,
                self.prev_pt.reshape(1, 1, 2),
                None,
                winSize=(21, 21),
                maxLevel=3,
            )
            if st is not None and st[0, 0] == 1 and np.linalg.norm(nxt[0, 0] - wrist_px) < r * 1.4:
                det = nxt[0, 0] if det is None else (0.55 * det + 0.45 * nxt[0, 0])

        pt = det if det is not None else np.asarray(wrist_px, dtype=np.float32)
        self.prev_gray = gray
        self.prev_pt = pt.copy()
        return pt


def render_chart_bgr(
    times: np.ndarray,
    h_cm: np.ndarray,
    v_ms: np.ndarray,
    idx: int,
    w: int = 380,
    h: int = 130,
) -> np.ndarray:
    """Render the Matplotlib Agg dual-axis bar height + velocity chart as BGR."""
    import cv2
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax1 = plt.subplots(figsize=(w / 100.0, h / 100.0), dpi=100)
    try:
        fig.patch.set_facecolor("#1e2024")
        ax1.set_facecolor("#1e2024")
        ax1.plot(times, h_cm, color="#3a404a", lw=1.0)
        ax1.plot(times[: idx + 1], h_cm[: idx + 1], color="#4dd0e1", lw=1.8)
        ax1.fill_between(times[: idx + 1], 0, h_cm[: idx + 1], color="#4dd0e1", alpha=0.14)
        ax1.axhline(0, color="#666d78", lw=0.7, ls="--")
        ax1.axvline(times[idx], color="#ff5252", lw=1.0)
        ax1.set_ylim(-15, 75)
        t_end = times[-1] if times[-1] > times[0] else times[0] + 1.0
        ax1.set_xlim(times[0], t_end)
        ax1.tick_params(colors="#9aa0a6", labelsize=7)
        for spine in ("top", "right"):
            ax1.spines[spine].set_visible(False)

        ax2 = ax1.twinx()
        ax2.plot(times[: idx + 1], v_ms[: idx + 1], color="#ef5350", lw=1.1, alpha=0.85)
        ax2.set_ylim(-1.6, 1.6)
        ax2.axis("off")

        plt.tight_layout(pad=0.2)
        fig.canvas.draw()
        rgba = np.asarray(fig.canvas.buffer_rgba())
        bgr = cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGR)
        if bgr.shape[1] != w or bgr.shape[0] != h:
            bgr = cv2.resize(bgr, (w, h), interpolation=cv2.INTER_AREA)
        return bgr
    finally:
        plt.close(fig)


def draw_hud(
    frame: np.ndarray,
    lm: dict[str, np.ndarray],
    trail: list[tuple[int, int]],
    tel: dict[str, float],
    phase: str,
    reps: list[RepRecord],
    rep: RepRecord,
    chart: np.ndarray,
    cur_t: float,
    tot_t: float,
) -> np.ndarray:
    """Composite skeletal badges, bar trail, and the 410 px dark biomechanics HUD."""
    import cv2

    vh, vw = frame.shape[:2]
    pw = HUD_PANEL_WIDTH
    out_w = vw + pw
    if out_w % 2 != 0:
        out_w += 1
    out_h = vh if vh % 2 == 0 else vh + 1

    canvas = np.full((out_h, out_w, 3), (30, 32, 36), dtype=np.uint8)
    vis = frame.copy()

    if lm and "midfoot" in lm:
        mfx = int(lm["midfoot"][0])
        for y in range(40, vh - 30, 14):
            cv2.line(vis, (mfx, y), (mfx, min(vh - 30, y + 6)), (220, 220, 220), 1)
        for pt in trail[-45:]:
            cv2.circle(vis, pt, 3, (235, 235, 235), -1, cv2.LINE_AA)
        for a, b in (
            ("wrist", "elbow"),
            ("elbow", "shoulder"),
            ("shoulder", "hip"),
            ("hip", "knee"),
            ("knee", "ankle"),
        ):
            if a in lm and b in lm:
                cv2.line(
                    vis,
                    tuple(lm[a].astype(int)),
                    tuple(lm[b].astype(int)),
                    (120, 240, 140),
                    2,
                    cv2.LINE_AA,
                )
        if all(k in lm for k in ("elbow", "shoulder", "hip", "knee")):
            badges = [
                ("1", lm["elbow"], (210, 140, 255)),
                ("2", 0.5 * (lm["shoulder"] + lm["hip"]), (70, 180, 255)),
                ("3", 0.72 * lm["hip"] + 0.28 * lm["shoulder"], (120, 240, 130)),
                ("4", lm["knee"], (120, 240, 130)),
            ]
            for lbl, pt, col in badges:
                bx, by = int(pt[0]) + 24, int(pt[1])
                cv2.circle(vis, (bx, by), 10, (28, 30, 34), -1)
                cv2.circle(vis, (bx, by), 10, col, 2)
                cv2.putText(vis, lbl, (bx - 4, by + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.42, col, 1, cv2.LINE_AA)

    canvas[:vh, :vw] = vis
    px = vw + 16
    cv2.putText(
        canvas,
        f"PUSH PRESS   {rep.score}/100",
        (px, 38),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (245, 245, 245),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        f"side view, rep {rep.rep_idx} of {max(3, len(reps))}   ({cur_t:.1f}/{tot_t:.0f}s)",
        (px, 60),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.43,
        (165, 170, 178),
        1,
        cv2.LINE_AA,
    )
    for i, ph in enumerate(("dip", "press", "lockout", "lower")):
        x0 = px + i * 94
        bg = (235, 165, 40) if ph == phase else (50, 54, 62)
        fg = (15, 18, 22) if ph == phase else (180, 185, 192)
        cv2.rectangle(canvas, (x0, 72), (x0 + 88, 96), bg, -1)
        cv2.putText(canvas, ph, (x0 + 16, 89), cv2.FONT_HERSHEY_SIMPLEX, 0.44, fg, 1)

    ch, cw = chart.shape[:2]
    chart_bottom = 106
    if 106 + ch < out_h - 60:
        fit_w = min(cw, pw - 24)
        canvas[106 : 106 + ch, px : px + fit_w] = chart[:, :fit_w]
        chart_bottom = 106 + ch

    y0 = chart_bottom + 38
    spd = tel["bar_speed_ms"]
    lbl_s = "bar rising" if spd > 0.08 else ("bar lowering" if spd < -0.08 else "bar still")
    if y0 < out_h - 48:
        cv2.putText(
            canvas,
            f"{abs(spd):.2f} m/s  {lbl_s}",
            (px, y0),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.72,
            (245, 245, 245),
            2,
            cv2.LINE_AA,
        )

    mid_lbl = "Bar ahead of midfoot" if tel["bar_midfoot_cm"] >= 0 else "Bar behind midfoot"
    rows = [
        ("1 Elbow", f"{tel['elbow_deg']:.0f} deg"),
        ("2 Torso back", f"{tel['torso_deg']:.0f} deg"),
        ("3 Low back vs start", f"{tel['lowback_mm']:+.0f} mm"),
        ("4 Knee", f"{tel['knee_deg']:.0f} deg"),
        ("Forearm from vertical", f"{tel['forearm_deg']:.0f} deg"),
        (mid_lbl, f"{abs(tel['bar_midfoot_cm']):.0f} cm"),
        ("Bar vs shoulder", f"{tel['bar_vs_sh_cm']:+.0f} cm"),
    ]
    for idx_r, (k, v) in enumerate(rows):
        yr = y0 + 28 + idx_r * 22
        if yr < out_h - 56:
            cv2.putText(canvas, k, (px, yr), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (205, 210, 218), 1, cv2.LINE_AA)
            cv2.putText(canvas, v, (px + 290, yr), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (130, 230, 240), 1, cv2.LINE_AA)

    cc, ct = rep.cue
    banner_col = (50, 210, 110) if cc == "green" else (40, 190, 245)
    cv2.rectangle(canvas, (px, out_h - 42), (out_w - 14, out_h - 12), banner_col, -1)
    cv2.putText(canvas, ct[:48], (px + 10, out_h - 22), cv2.FONT_HERSHEY_SIMPLEX, 0.43, (18, 20, 24), 1, cv2.LINE_AA)
    return canvas


def _extract_channel(frame: dict[str, Any], channel: str) -> Optional[float]:
    """Read a telemetry channel from a frame dict using canonical or alias keys."""
    for key in _CHANNEL_ALIASES[channel]:
        val = frame.get(key)
        if val is not None:
            return float(val)
    return None


def _run_phase_machine(
    metrics: list[dict[str, float]],
    times: np.ndarray,
    vel_ms: np.ndarray,
    h_cm_series: np.ndarray,
) -> tuple[list[RepRecord], list[str], list[RepRecord]]:
    """Run the idle -> dip -> press -> lockout -> lower Push Press phase FSM."""
    phase = "idle"
    reps: list[RepRecord] = [RepRecord(1, 0)]
    active = reps[0]
    ph_seq: list[str] = []
    rep_seq: list[RepRecord] = []

    for i, m in enumerate(metrics):
        v = float(vel_ms[i])
        h_cm = float(h_cm_series[i])
        t = float(times[i])
        m["bar_speed_ms"] = v

        if phase == "idle" and m["knee_deg"] < 162.0 and h_cm < 18.0:
            phase = "dip"
            active.start_frame = i
            active.dip_started = True
            active.dip_min_knee_deg = m["knee_deg"]
            active.dip_torso_deg = m["torso_deg"]
        elif phase == "dip":
            if m["knee_deg"] < active.dip_min_knee_deg:
                active.dip_min_knee_deg = m["knee_deg"]
                active.dip_torso_deg = m["torso_deg"]
            if v > 0.18 and h_cm > 8.0:
                phase = "press"
                active.press_start_t = t
        elif phase == "press":
            active.peak_speed_up = max(active.peak_speed_up, v)
            if v > 0.05:
                active.up_speeds.append(v)
            if h_cm > 42.0 and abs(v) < 0.14:
                phase = "lockout"
                active.lockout_start_t = t
        elif phase == "lockout":
            active.lockout_elbows.append(m["elbow_deg"])
            active.lockout_arm_vert.append(m["forearm_deg"])
            active.lockout_bar_midfoot_cm.append(m["bar_midfoot_cm"])
            active.lockout_lowback_mm.append(m["lowback_mm"])
            active.lockout_lean_deg.append(m["torso_deg"])
            if v < -0.18:
                phase = "lower"
                active.lockout_end_t = t
        elif phase == "lower" and h_cm < 14.0 and abs(v) < 0.14:
            active.lower_end_t = t
            active.rack_forearm_deg = m["forearm_deg"]
            active.end_frame = i
            active.score, active.checks, active.cue = score_rep(active)
            phase = "idle"
            active = RepRecord(len(reps) + 1, i + 1)
            reps.append(active)

        active.score, active.checks, active.cue = score_rep(active)
        ph_seq.append(phase)
        rep_seq.append(active)

    return reps, ph_seq, rep_seq


def _serialize_reps(reps: list[RepRecord]) -> list[dict[str, Any]]:
    """Convert started RepRecords into JSON-serializable summary dicts."""
    started = [r for r in reps if r.dip_started or r.end_frame >= 0 or r.lockout_elbows]
    rep1_peak = started[0].peak_speed_up if started and started[0].peak_speed_up > 0 else None
    serialized: list[dict[str, Any]] = []

    for rep in started:
        avg_up = float(np.mean(rep.up_speeds)) if rep.up_speeds else 0.0
        press_time = (
            round(rep.lockout_start_t - rep.press_start_t, 3)
            if rep.lockout_start_t > rep.press_start_t
            else 0.0
        )
        hold_at_top = (
            round(rep.lockout_end_t - rep.lockout_start_t, 3)
            if rep.lockout_end_t > rep.lockout_start_t
            else 0.0
        )
        lowering_time = (
            round(rep.lower_end_t - rep.lockout_end_t, 3)
            if rep.lower_end_t > rep.lockout_end_t
            else None
        )
        peak_vs_rep1 = (
            round(((rep.peak_speed_up - rep1_peak) / rep1_peak) * 100.0, 1)
            if rep1_peak and rep.rep_idx > 1 and rep.peak_speed_up > 0
            else None
        )

        serialized.append(
            {
                "rep_idx": rep.rep_idx,
                "start_frame": rep.start_frame,
                "end_frame": rep.end_frame,
                "completed": rep.end_frame >= 0,
                "score": rep.score,
                "checks": {
                    k: {"status": status, "value": val}
                    for k, (status, val) in rep.checks.items()
                },
                "cue": {"level": rep.cue[0], "message": rep.cue[1]},
                "dip_min_knee_deg": round(rep.dip_min_knee_deg, 2),
                "dip_torso_deg": round(rep.dip_torso_deg, 2),
                "press_time_s": press_time,
                "peak_speed_up_ms": round(rep.peak_speed_up, 3),
                "avg_speed_up_ms": round(avg_up, 3),
                "hold_at_top_s": hold_at_top,
                "lowering_time_s": lowering_time,
                "peak_speed_vs_rep1_pct": peak_vs_rep1,
                "elbow_lockout_median_deg": round(float(np.median(rep.lockout_elbows)), 2)
                if rep.lockout_elbows
                else None,
                "arm_vertical_median_deg": round(float(np.median(rep.lockout_arm_vert)), 2)
                if rep.lockout_arm_vert
                else None,
                "bar_midfoot_median_cm": round(float(np.median(rep.lockout_bar_midfoot_cm)), 2)
                if rep.lockout_bar_midfoot_cm
                else None,
                "lowback_median_mm": round(float(np.median(rep.lockout_lowback_mm)), 2)
                if rep.lockout_lowback_mm
                else None,
                "lean_back_median_deg": round(float(np.median(rep.lockout_lean_deg)), 2)
                if rep.lockout_lean_deg
                else None,
                "rack_forearm_deg": round(rep.rack_forearm_deg, 2)
                if rep.rack_forearm_deg is not None
                else None,
            }
        )
    return serialized


class BiomechanicsGrader(BaseTool):
    """Monocular Push Press biomechanics grader and HUD compositor."""

    name = "biomechanics_grader"
    version = "0.1.0"
    tier = ToolTier.ANALYZE
    capability = "cv_analytics"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL
    dependencies: list[str] = []
    install_instructions = (
        "Requires opencv-python, mediapipe, scipy, matplotlib, numpy, ffmpeg, and "
        "/home/abood/.monebod/models/pose_landmarker_heavy.task for grade_video "
        "(numpy + scipy suffice for grade_telemetry)."
    )
    capabilities = [
        "push_press_grading",
        "biomechanics_telemetry",
        "pose_landmarks",
        "barbell_tracking",
        "hud_overlay_render",
    ]
    best_for = [
        "Grading Push Press lifting form from side-view gym footage",
        "Scoring synthetic or extracted 8-channel barbell/joint telemetry against the 9-check 100-pt rubric",
        "Rendering a 410 px dark biomechanics HUD with Matplotlib dual-axis velocity/height chart",
    ]
    not_good_for = [
        "Oblique camera angles >15 deg off the sagittal plane",
        "Multi-person crowd pose grading",
    ]
    resource_profile = ResourceProfile(
        cpu_cores=4, ram_mb=2048, vram_mb=0, disk_mb=200, network_required=False
    )
    side_effects = ["writes annotated MP4 video and/or JSON grading report"]
    idempotency_key_fields = ["operation", "input_path", "output_path", "lifter_height_m"]

    input_schema = {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["grade_telemetry", "grade_video", "doctor"],
            },
            "telemetry": {
                "type": "array",
                "items": {"type": "object"},
                "description": "8-channel per-frame telemetry dicts for grade_telemetry",
            },
            "fps": {"type": "number", "default": 30.0, "minimum": 1.0},
            "input_path": {"type": "string", "description": "Input video path for grade_video"},
            "output_path": {"type": "string", "description": "Output MP4 or JSON report path"},
            "json_output_path": {"type": "string", "description": "Optional JSON report sidecar path"},
            "model_path": {
                "type": "string",
                "default": str(DEFAULT_MODEL_PATH),
                "description": "MediaPipe PoseLandmarker .task bundle path",
            },
            "lifter_height_m": {"type": "number", "default": 1.78, "minimum": 0.5, "maximum": 2.5},
            "plate_diameter_m": {"type": "number", "default": 0.45, "minimum": 0.1, "maximum": 1.0},
            "render_video": {"type": "boolean", "default": True},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "operation": {"type": "string"},
            "exercise": {"type": "string"},
            "frame_count": {"type": "integer"},
            "rep_count": {"type": "integer"},
            "overall_score": {"type": ["integer", "null"]},
            "reps": {"type": "array"},
            "phases": {"type": "array"},
            "telemetry": {"type": "array"},
        },
    }

    @staticmethod
    def _has_module(name: str) -> bool:
        try:
            __import__(name)
            return True
        except ImportError:
            return False

    def _resolve_model_path(self, explicit: Optional[str] = None) -> Path:
        if explicit:
            return Path(explicit).expanduser()
        if DEFAULT_MODEL_PATH.is_file():
            return DEFAULT_MODEL_PATH
        local_fallback = Path("models/pose_landmarker_heavy.task")
        return local_fallback if local_fallback.is_file() else DEFAULT_MODEL_PATH

    def get_status(self) -> ToolStatus:
        core_ok = self._has_module("numpy") and self._has_module("scipy")
        if not core_ok:
            return ToolStatus.UNAVAILABLE
        video_ok = (
            self._has_module("cv2")
            and self._has_module("mediapipe")
            and self._has_module("matplotlib")
            and shutil.which("ffmpeg") is not None
            and self._resolve_model_path().is_file()
        )
        return ToolStatus.AVAILABLE if video_ok else ToolStatus.DEGRADED

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        operation = (inputs.get("operation") or "").strip().lower()
        if not operation:
            operation = "grade_telemetry" if "telemetry" in inputs else "grade_video"

        start = time.time()
        try:
            if operation == "doctor":
                result = self._run_doctor(inputs)
            elif operation == "grade_telemetry":
                result = self._grade_telemetry(inputs)
            elif operation == "grade_video":
                result = self._grade_video(inputs)
            else:
                result = ToolResult(
                    success=False,
                    error=f"Unsupported operation {operation!r}; expected grade_telemetry, grade_video, or doctor.",
                )
        except Exception as exc:
            result = ToolResult(success=False, error=f"BiomechanicsGrader failed: {exc}")

        result.duration_seconds = round(time.time() - start, 3)
        return result

    def _run_doctor(self, inputs: dict[str, Any]) -> ToolResult:
        model_path = self._resolve_model_path(inputs.get("model_path"))
        checks = {
            "numpy": self._has_module("numpy"),
            "scipy": self._has_module("scipy"),
            "cv2": self._has_module("cv2"),
            "mediapipe": self._has_module("mediapipe"),
            "matplotlib": self._has_module("matplotlib"),
            "ffmpeg": shutil.which("ffmpeg") is not None,
            "pose_landmarker_model": model_path.is_file(),
        }
        return ToolResult(
            success=all(checks.values()),
            data={
                "operation": "doctor",
                "status": self.get_status().value,
                "model_path": str(model_path),
                "checks": checks,
            },
        )

    def _grade_telemetry(self, inputs: dict[str, Any]) -> ToolResult:
        raw_frames = inputs.get("telemetry")
        if not isinstance(raw_frames, list) or not raw_frames:
            return ToolResult(
                success=False,
                error="grade_telemetry requires a non-empty 'telemetry' list of frame dicts.",
            )

        fps = float(inputs.get("fps") or 30.0)
        if fps <= 0:
            return ToolResult(success=False, error="fps must be positive.")

        n = len(raw_frames)
        times_list: list[float] = []
        metrics: list[dict[str, float]] = []
        has_explicit_speed = True
        bar_y_m: list[float] = []
        bar_sh_cm: list[float] = []

        for idx, frame in enumerate(raw_frames):
            if not isinstance(frame, dict):
                return ToolResult(
                    success=False,
                    error=f"Telemetry frame {idx} must be a dict, got {type(frame).__name__}.",
                )
            t_val = frame.get("timestamp_s", frame.get("t"))
            times_list.append(float(t_val) if t_val is not None else idx / fps)

            row: dict[str, float] = {}
            for ch in TELEMETRY_CHANNELS:
                val = _extract_channel(frame, ch)
                if ch == "bar_speed_ms":
                    if val is None:
                        has_explicit_speed = False
                        val = 0.0
                elif val is None:
                    val = 0.0
                row[ch] = val

            sh_cm = row["bar_vs_sh_cm"]
            bar_sh_cm.append(sh_cm)
            y_m = frame.get("bar_y_m")
            bar_y_m.append(float(y_m) if y_m is not None else sh_cm / 100.0)
            metrics.append(row)

        times = np.asarray(times_list, dtype=np.float64)
        if has_explicit_speed:
            vel_ms = np.asarray([m["bar_speed_ms"] for m in metrics], dtype=np.float64)
            h_cm_series = np.asarray(bar_sh_cm, dtype=np.float64)
        else:
            vel_ms, _ = _differentiate_vertical(np.asarray(bar_y_m, dtype=np.float64), fps)
            _, h_cm_series = _differentiate_vertical(np.asarray(bar_sh_cm, dtype=np.float64), fps)

        reps, ph_seq, _ = _run_phase_machine(metrics, times, vel_ms, h_cm_series)
        serialized_reps = _serialize_reps(reps)
        overall_score = (
            int(round(sum(r["score"] for r in serialized_reps) / len(serialized_reps)))
            if serialized_reps
            else None
        )
        if overall_score is not None:
            window_score = overall_score
        else:
            # Score short telemetry windows against biomechanical thresholds across all 8 channels
            med_elbow = float(np.median([m["elbow_deg"] for m in metrics]))
            med_torso = float(np.median([abs(m["torso_deg"]) for m in metrics]))
            med_lowback = float(np.median([abs(m["lowback_mm"]) for m in metrics]))
            med_forearm = float(np.median([abs(m["forearm_deg"]) for m in metrics]))
            med_midfoot = float(np.median([abs(m["bar_midfoot_cm"]) for m in metrics]))
            min_knee = float(np.min([m["knee_deg"] for m in metrics]))
            penalty = (
                max(0.0, 170.0 - med_elbow) * 1.1
                + max(0.0, med_torso - 6.0) * 1.5
                + max(0.0, med_lowback - 10.0) * 1.0
                + max(0.0, med_forearm - 8.0) * 1.2
                + max(0.0, med_midfoot - 4.0) * 2.5
                + max(0.0, 120.0 - min_knee) * 0.5
            )
            window_score = max(0, min(100, int(round(100.0 - penalty))))

        data: dict[str, Any] = {
            "operation": "grade_telemetry",
            "exercise": "push_press",
            "fps": fps,
            "frame_count": n,
            "duration_seconds": round(float(times[-1] - times[0]) if n > 1 else 0.0, 3),
            "rep_count": len(serialized_reps),
            "overall_score": overall_score,
            "score": window_score,
            "rep_scores": [r["score"] for r in serialized_reps],
            "reps": serialized_reps,
            "phases": ph_seq,
            "telemetry": metrics,
        }

        artifacts: list[str] = []
        out_raw = inputs.get("output_path")
        if out_raw:
            out_path = Path(out_raw)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            artifacts.append(str(out_path))
            data["output_path"] = str(out_path)

        return ToolResult(success=True, data=data, artifacts=artifacts)

    def _grade_video(self, inputs: dict[str, Any]) -> ToolResult:
        raw_input = inputs.get("input_path") or inputs.get("video_path")
        if not raw_input:
            return ToolResult(success=False, error="grade_video requires 'input_path'.")

        video_path = Path(raw_input)
        if not video_path.is_file():
            return ToolResult(success=False, error=f"Input video not found: {video_path}")

        model_path = self._resolve_model_path(inputs.get("model_path"))
        if not model_path.is_file():
            return ToolResult(
                success=False,
                error=f"PoseLandmarker model not found: {model_path}",
            )

        render_video = bool(inputs.get("render_video", True))
        if render_video and shutil.which("ffmpeg") is None:
            return ToolResult(success=False, error="ffmpeg binary not found on PATH.")

        import cv2
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision as mp_vision

        lifter_m = float(inputs.get("lifter_height_m") or inputs.get("lifter_m") or 1.78)
        plate_m = float(inputs.get("plate_diameter_m") or 0.45)

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return ToolResult(success=False, error=f"Unable to open video: {video_path}")

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if fps <= 0.0:
            fps = float(inputs.get("fps") or 30.0)
        vw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        vh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        opts = mp_vision.PoseLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
            running_mode=mp_vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=0.6,
            min_tracking_confidence=0.6,
        )
        landmarker = mp_vision.PoseLandmarker.create_from_options(opts)
        tracker = BarbellTracker(plate_m)

        frames: list[np.ndarray] = []
        lms_seq: list[dict[str, np.ndarray]] = []
        bar_y: list[float] = []
        bar_sh: list[float] = []
        metrics: list[dict[str, float]] = []
        lumbar_0: Optional[float] = None
        last_ts_ms = -1

        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                idx = len(frames)
                frames.append(frame)
                ts_ms = max(last_ts_ms + 1, int(round(idx * 1000.0 / fps)))
                last_ts_ms = ts_ms

                mp_img = mp.Image(
                    image_format=mp.ImageFormat.SRGB,
                    data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB),
                )
                res = landmarker.detect_for_video(mp_img, ts_ms)
                if res.pose_landmarks:
                    pts = res.pose_landmarks[0]
                    right = pts[0].x >= pts[8].x
                    sign = 1.0 if right else -1.0
                    side = (12, 14, 16, 24, 26, 28, 30, 32) if right else (11, 13, 15, 23, 25, 27, 29, 31)
                    lm = {
                        name: np.array([pts[i].x * vw, pts[i].y * vh], dtype=np.float64)
                        for name, i in zip(
                            ("shoulder", "elbow", "wrist", "hip", "knee", "ankle", "heel", "toe"),
                            side,
                        )
                    }
                    lm["midfoot"] = 0.5 * (lm["heel"] + lm["toe"])
                    stand_px = abs(lm["heel"][1] - pts[0].y * vh) * 1.08
                    lm["bar"] = tracker.update(frame, lm["wrist"], stand_px, lifter_m).astype(np.float64)
                    scale = tracker.m_per_px or (lifter_m / max(stand_px, 200.0))
                    lx = 0.72 * lm["hip"][0] + 0.28 * lm["shoulder"][0]
                    if lumbar_0 is None:
                        lumbar_0 = lx
                    bar_y.append(-lm["bar"][1] * scale)
                    bar_sh.append((lm["shoulder"][1] - lm["bar"][1]) * scale * 100.0)
                    metrics.append(
                        {
                            "elbow_deg": angle_3pt(lm["shoulder"], lm["elbow"], lm["wrist"]),
                            "torso_deg": signed_vertical_angle(lm["hip"], lm["shoulder"], sign),
                            "lowback_mm": (lx - lumbar_0) * sign * scale * 1000.0,
                            "knee_deg": angle_3pt(lm["hip"], lm["knee"], lm["ankle"]),
                            "forearm_deg": abs(signed_vertical_angle(lm["elbow"], lm["wrist"], sign)),
                            "bar_midfoot_cm": (lm["bar"][0] - lm["midfoot"][0]) * sign * scale * 100.0,
                            "bar_vs_sh_cm": bar_sh[-1],
                        }
                    )
                    lms_seq.append(lm)
                else:
                    bar_y.append(bar_y[-1] if bar_y else 0.0)
                    bar_sh.append(bar_sh[-1] if bar_sh else 0.0)
                    metrics.append(
                        metrics[-1].copy()
                        if metrics
                        else {k: 0.0 for k in TELEMETRY_CHANNELS if k != "bar_speed_ms"}
                    )
                    lms_seq.append(lms_seq[-1] if lms_seq else {})
        finally:
            cap.release()
            landmarker.close()

        n = len(frames)
        if n == 0:
            return ToolResult(success=False, error=f"Video contains 0 readable frames: {video_path}")

        times = np.arange(n, dtype=np.float64) / fps
        vel_ms, _ = _differentiate_vertical(np.asarray(bar_y, dtype=np.float64), fps)
        _, sm_h = _differentiate_vertical(np.asarray(bar_sh, dtype=np.float64), fps)

        reps, ph_seq, rep_seq = _run_phase_machine(metrics, times, vel_ms, sm_h)
        serialized_reps = _serialize_reps(reps)
        overall_score = (
            int(round(sum(r["score"] for r in serialized_reps) / len(serialized_reps)))
            if serialized_reps
            else None
        )

        artifacts: list[str] = []
        out_mp4: Optional[Path] = None
        if render_video:
            out_mp4 = Path(
                inputs.get("output_path")
                or str(video_path.with_name(f"{video_path.stem}_graded.mp4"))
            )
            out_mp4.parent.mkdir(parents=True, exist_ok=True)
            out_w = vw + HUD_PANEL_WIDTH
            if out_w % 2 != 0:
                out_w += 1
            out_h = vh if vh % 2 == 0 else vh + 1

            cmd = [
                "ffmpeg",
                "-y",
                "-f",
                "rawvideo",
                "-vcodec",
                "rawvideo",
                "-pix_fmt",
                "bgr24",
                "-s",
                f"{out_w}x{out_h}",
                "-r",
                f"{fps:.3f}",
                "-i",
                "-",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(out_mp4),
            ]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
            assert proc.stdin is not None
            trail: list[tuple[int, int]] = []
            try:
                for i in range(n):
                    if lms_seq[i] and "bar" in lms_seq[i]:
                        trail.append((int(lms_seq[i]["bar"][0]), int(lms_seq[i]["bar"][1])))
                    chart = render_chart_bgr(times, sm_h, vel_ms, i)
                    hud = draw_hud(
                        frames[i],
                        lms_seq[i],
                        trail,
                        metrics[i],
                        ph_seq[i],
                        reps,
                        rep_seq[i],
                        chart,
                        float(times[i]),
                        float(times[-1]),
                    )
                    proc.stdin.write(hud.tobytes())
            finally:
                proc.stdin.close()
            stderr_bytes = proc.stderr.read() if proc.stderr else b""
            rc = proc.wait()
            if rc != 0:
                err_msg = stderr_bytes.decode("utf-8", errors="replace").strip()
                return ToolResult(
                    success=False,
                    error=f"FFmpeg exited with code {rc}: {err_msg}",
                )
            artifacts.append(str(out_mp4))

        data: dict[str, Any] = {
            "operation": "grade_video",
            "exercise": "push_press",
            "input_path": str(video_path),
            "output_path": str(out_mp4) if out_mp4 else None,
            "model_path": str(model_path),
            "fps": fps,
            "video_width": vw,
            "video_height": vh,
            "frame_count": n,
            "duration_seconds": round(float(n / fps), 3),
            "calibrated_m_per_px": tracker.m_per_px,
            "rep_count": len(serialized_reps),
            "overall_score": overall_score,
            "rep_scores": [r["score"] for r in serialized_reps],
            "reps": serialized_reps,
            "phases": ph_seq,
            "telemetry": metrics,
        }

        json_raw = inputs.get("json_output_path")
        if json_raw:
            json_path = Path(json_raw)
            json_path.parent.mkdir(parents=True, exist_ok=True)
            json_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            artifacts.append(str(json_path))
            data["json_output_path"] = str(json_path)

        return ToolResult(success=True, data=data, artifacts=artifacts)
