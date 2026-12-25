"""Deliverables planner: every master, cutdown and platform version of one campaign film.

A film company does not ship "the film". It ships a deliverables matrix: the
masters, the 6/15/30/60-second cutdowns, and a version of each for every
platform and aspect (9:16, 4:5, 1:1, 16:9), each with the right shots, trims,
reframes, safe areas, captions and filenames. This tool plans that matrix from
the shot sheet (``shot_specs``) and the production bible, optionally anchored to
the locked master edit (``edit_decisions``), and writes the ffmpeg command lines
that cut every deliverable from the conformed master. It is free, offline and
deterministic: the same inputs always give the same plan.

The craft rules it encodes:

1. **Platform specs** live in :data:`PLATFORM_SPECS`, a plain dict meant to be
   edited when a platform changes its rules. An unknown platform is skipped
   with a note, never guessed.
2. **Cutdowns** (see :func:`select_cutdown`): the hook shot always opens, the
   end card / CTA always closes, and the product shot sits right before the end
   card when there is one. The middle is filled by priority (hero > support >
   insert > cutaway), played in story order, and every shot is trimmed in
   proportion but never below 1.0 s (inserts 0.6 s, end cards 1.5 s so the
   lockup reads). The cut lands within +/-0.25 s of its target, counted in whole
   frames. A 6-second bumper is hook + product (or best hero) + end card only.
   A cutdown longer than the film is skipped with a note, never padded.
3. **Reframes** (see :func:`focus_point`, :func:`reframe_crop`): the shot's
   ``composition.subject_position`` text gives a focus point (left third x=0.33,
   right third x=0.67, centre 0.5, upper/lower y=0.33/0.67) and the crop of the
   target aspect is centred on it and clamped inside the frame.
4. **Captions**: burned in on every vertical or social version (most social
   video plays with the sound off); masters, cutdown masters and YouTube get
   sidecar SRT only. Languages come from the bible. Every SRT is conformed to
   the cut it belongs to, because master-timed captions are wrong on a cutdown.
5. **Filenames**: ``<project>_<kind>_<platform>_<aspect with x>_<seconds>s_v001``
   with ``.mp4`` (``.mov`` for ProRes/DNxHR masters, ``.jpg`` for stills),
   ASCII with Latin digits only.
6. **ffmpeg**: one command per deliverable that seeks each shot out of the
   master, trims it to the exact frame count, crops, scales and concatenates,
   plus one burn-in command per caption language. Commands are strings only;
   they run only when ``render`` is true and ``master_path`` exists. Commands use
   ``-n`` (never overwrite); before rendering, an existing output is moved into
   ``components/`` beside it, never deleted.
"""

from __future__ import annotations

import json
import math
import re
import shlex
import shutil
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from lib.film_company.shots import is_cartoon
from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolCommandError,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)


# ---------------------------------------------------------------------------
# Editable tables
# ---------------------------------------------------------------------------

#: Title-safe margin per side when a platform publishes no figure of its own.
DEFAULT_SAFE_MARGIN = 0.05

#: Platform spec table. ``versions`` lists each aspect the platform takes;
#: ``resolutions`` is ordered largest first (the planner picks the largest one
#: the source master can fill without upscaling). ``social`` means captions are
#: burned in (sound-off viewing). ``max_duration_s`` None means no practical cap.
PLATFORM_SPECS: dict[str, dict[str, Any]] = {
    "instagram_reel": {
        "label": "Instagram Reels",
        "social": True,
        "max_duration_s": 90,
        "codec": "h264",
        "versions": [
            {"aspect_ratio": "9:16", "resolutions": ["1080x1920"],
             "safe_area": {"top": 0.14, "bottom": 0.20}},
        ],
    },
    "instagram_story": {
        "label": "Instagram Stories",
        "social": True,
        "max_duration_s": 60,
        "codec": "h264",
        "versions": [
            {"aspect_ratio": "9:16", "resolutions": ["1080x1920"],
             "safe_area": {"top": 0.14, "bottom": 0.20}},
        ],
    },
    "instagram_feed": {
        "label": "Instagram feed",
        "social": True,
        "max_duration_s": None,
        "codec": "h264",
        "versions": [
            {"aspect_ratio": "4:5", "resolutions": ["1080x1350"]},
        ],
    },
    "youtube": {
        "label": "YouTube",
        "social": False,
        "max_duration_s": None,
        "codec": "h264",
        "versions": [
            {"aspect_ratio": "16:9", "resolutions": ["3840x2160", "1920x1080"]},
        ],
    },
    "youtube_shorts": {
        "label": "YouTube Shorts",
        "social": True,
        "max_duration_s": 60,
        "codec": "h264",
        # YouTube publishes no fixed figure; these keep text clear of the title
        # bar at the bottom and the action rail on the right.
        "versions": [
            {"aspect_ratio": "9:16", "resolutions": ["1080x1920"],
             "safe_area": {"top": 0.12, "bottom": 0.20, "right": 0.10}},
        ],
    },
    "tiktok": {
        "label": "TikTok",
        "social": True,
        "max_duration_s": None,
        "codec": "h264",
        "versions": [
            {"aspect_ratio": "9:16", "resolutions": ["1080x1920"],
             "safe_area": {"top": 0.10, "bottom": 0.22, "right": 0.12}},
        ],
    },
    "linkedin": {
        "label": "LinkedIn",
        "social": True,
        "max_duration_s": 600,
        "codec": "h264",
        "versions": [
            {"aspect_ratio": "1:1", "resolutions": ["1080x1080"]},
            {"aspect_ratio": "16:9", "resolutions": ["1920x1080"]},
        ],
    },
    "meta_ads": {
        "label": "Meta ads (Facebook + Instagram placements)",
        "social": True,
        "max_duration_s": None,
        "codec": "h264",
        "versions": [
            {"aspect_ratio": "1:1", "resolutions": ["1080x1080"]},
            {"aspect_ratio": "4:5", "resolutions": ["1080x1350"]},
            {"aspect_ratio": "9:16", "resolutions": ["1080x1920"],
             "safe_area": {"top": 0.14, "bottom": 0.20}},
        ],
    },
    "x": {
        "label": "X",
        "social": True,
        "max_duration_s": 140,
        "codec": "h264",
        "versions": [
            {"aspect_ratio": "16:9", "resolutions": ["1920x1080"]},
            {"aspect_ratio": "1:1", "resolutions": ["1080x1080"]},
        ],
    },
}

#: Codec name (as written in the bible) -> container and ffmpeg arguments.
#: ``{preset}`` is filled from the ``encode_preset`` input (x264/x265 only).
CODECS: dict[str, dict[str, Any]] = {
    "h264": {
        "ext": ".mp4", "pix_fmt": "yuv420p",
        "video": ["-c:v", "libx264", "-preset", "{preset}", "-crf", "18", "-profile:v", "high"],
        "audio": ["-c:a", "aac", "-b:a", "320k"],
        "extra": ["-movflags", "+faststart"],
    },
    "h265": {
        "ext": ".mp4", "pix_fmt": "yuv420p",
        "video": ["-c:v", "libx265", "-preset", "{preset}", "-crf", "20", "-tag:v", "hvc1"],
        "audio": ["-c:a", "aac", "-b:a", "320k"],
        "extra": ["-movflags", "+faststart"],
    },
    "prores_422": {
        "ext": ".mov", "pix_fmt": "yuv422p10le",
        "video": ["-c:v", "prores_ks", "-profile:v", "2", "-vendor", "apl0"],
        "audio": ["-c:a", "pcm_s24le"], "extra": [],
    },
    "prores_422hq": {
        "ext": ".mov", "pix_fmt": "yuv422p10le",
        "video": ["-c:v", "prores_ks", "-profile:v", "3", "-vendor", "apl0"],
        "audio": ["-c:a", "pcm_s24le"], "extra": [],
    },
    "prores_4444": {
        "ext": ".mov", "pix_fmt": "yuva444p10le",
        "video": ["-c:v", "prores_ks", "-profile:v", "4", "-vendor", "apl0"],
        "audio": ["-c:a", "pcm_s24le"], "extra": [],
    },
    "dnxhr_hq": {
        "ext": ".mov", "pix_fmt": "yuv422p",
        "video": ["-c:v", "dnxhd", "-profile:v", "dnxhr_hq"],
        "audio": ["-c:a", "pcm_s24le"], "extra": [],
    },
}
CODEC_ALIASES = {"avc": "h264", "x264": "h264", "hevc": "h265", "x265": "h265",
                 "prores": "prores_422hq", "prores_hq": "prores_422hq", "dnxhr": "dnxhr_hq"}

PRIORITY_RANK = {"hero": 0, "support": 1, "insert": 2, "cutaway": 3}
#: Within one priority, which story beats an editor keeps first in a short cut.
BEAT_RANK = {"payoff": 0, "reveal": 1, "turn": 2, "proof": 3, "problem": 4,
             "setup": 5, "montage": 6, "breath": 7}
END_BEATS = ("cta", "brand_outro")

MIN_SHOT_S = 1.0        # no shot plays shorter than this in a cutdown ...
MIN_INSERT_S = 0.6      # ... except inserts, which read faster
MIN_END_CARD_S = 1.5    # the logo + CTA lockup must stay up long enough to read
BUMPER_MAX_S = 6.0      # a cut this short is hook + product/hero + end card only
TOLERANCE_S = 0.25      # every cut lands within this of its target
MIN_CUE_S = 0.2         # caption fragments shorter than this are dropped on conform
AUDIO_EDGE_FADE_S = 0.005  # tiny fades at every cut point stop audio clicks

SRT_TIME = re.compile(
    r"(\d+):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d+):(\d{2}):(\d{2})[,.](\d{3})"
)


class _Skip(Exception):
    """A requested deliverable cannot be planned honestly (reason in args[0])."""


# ---------------------------------------------------------------------------
# Small pure helpers
# ---------------------------------------------------------------------------

def _latin_digits(text: str) -> str:
    """Rewrite every Unicode decimal digit as its Latin form.

    Digit-normalising helper (the one sanctioned exception to the Latin-digits
    rule): a project title typed with Arabic-Indic digits must still give
    filenames with ``0-9`` only.
    """
    out = []
    for ch in text:
        if ch.isdigit() and not ("0" <= ch <= "9"):
            try:
                out.append(str(unicodedata.decimal(ch)))
                continue
            except (TypeError, ValueError):
                pass
        out.append(ch)
    return "".join(out)


def _slug(text: str, default: str = "campaign") -> str:
    text = unicodedata.normalize("NFKD", _latin_digits(str(text or ""))).lower()
    text = re.sub(r"[^a-z0-9-]+", "_", text).strip("_-")
    return re.sub(r"_+", "_", text) or default


def _parse_aspect(text: str) -> float:
    a, b = str(text).split(":")
    return float(a) / float(b)


def _aspect_tag(text: str) -> str:
    return str(text).replace(":", "x").replace(".", "p")


def _parse_resolution(text: Optional[str]) -> Optional[tuple[int, int]]:
    m = re.fullmatch(r"\s*(\d+)\s*[xX]\s*(\d+)\s*", str(text or ""))
    return (int(m.group(1)), int(m.group(2))) if m else None


def _seconds_tag(seconds: float) -> str:
    if abs(seconds - round(seconds)) < 1e-6:
        return str(int(round(seconds)))
    return f"{seconds:.1f}".replace(".", "p")


def _round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


def _q(arg: str) -> str:
    """Quote one argument for a readable, copy-pasteable POSIX command line."""
    if arg and re.fullmatch(r"[A-Za-z0-9_@%+=:,./\-]+", arg):
        return arg
    if not re.search(r'["$`\\!]', arg):
        return f'"{arg}"'
    return shlex.quote(arg)


def _cmd(args: list[str]) -> str:
    return " ".join(_q(a) for a in args)


def _fmt(x: float) -> str:
    return f"{x:.4f}".rstrip("0").rstrip(".") or "0"


def focus_point(subject_position: Optional[str]) -> tuple[float, float, str]:
    """Map free-text ``subject_position`` to a focus point (x, y) in 0-1.

    "left third" -> x 0.33, "right third" -> 0.67, "center"/"centre"/"middle"
    -> 0.5; "upper"/"top" -> y 0.33, "lower"/"bottom" -> 0.67. Explicit
    ``x=0.4 y=0.6`` numbers win. Missing text centres the crop.
    """
    text = str(subject_position or "").strip().lower()
    if not text:
        return 0.5, 0.5, "no subject_position; centred"
    fx, fy = 0.5, 0.5
    if "left" in text:
        fx = 0.3333
    elif "right" in text:
        fx = 0.6667
    if "lower" in text or "bottom" in text:
        fy = 0.6667
    elif "upper" in text or "top" in text:
        fy = 0.3333
    mx = re.search(r"\bx\s*[=:]\s*(0?\.\d+|1(?:\.0+)?|0)\b", text)
    my = re.search(r"\by\s*[=:]\s*(0?\.\d+|1(?:\.0+)?|0)\b", text)
    if mx:
        fx = float(mx.group(1))
    if my:
        fy = float(my.group(1))
    return fx, fy, f"subject '{subject_position}' -> focus ({fx:.2f}, {fy:.2f})"


def reframe_crop(source_aspect: float, target_aspect: float, fx: float, fy: float) -> dict[str, float]:
    """Largest crop of ``target_aspect`` inside a ``source_aspect`` frame, centred on (fx, fy).

    Fractions of the source frame; the window is clamped so it never leaves the
    frame (a subject at the edge gets an off-centre crop, not black bars).
    """
    if abs(source_aspect - target_aspect) < 1e-3:
        return {"x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0}
    if target_aspect < source_aspect:
        w, h = round(target_aspect / source_aspect, 6), 1.0
    else:
        w, h = 1.0, round(source_aspect / target_aspect, 6)
    x = min(max(fx - w / 2, 0.0), 1.0 - w)
    y = min(max(fy - h / 2, 0.0), 1.0 - h)
    x, y = round(x, 6), round(y, 6)
    x = min(x, round(1.0 - w, 6))
    y = min(y, round(1.0 - h, 6))
    return {"x": max(x, 0.0), "y": max(y, 0.0), "w": w, "h": h}


def _is_end_card(shot: dict[str, Any]) -> bool:
    return shot.get("priority") == "end_card" or shot.get("beat") in END_BEATS


def _min_frames(shot: dict[str, Any], fps: float) -> int:
    if _is_end_card(shot):
        floor_s = MIN_END_CARD_S
    elif shot.get("priority") == "insert":
        floor_s = MIN_INSERT_S
    else:
        floor_s = MIN_SHOT_S
    return int(math.ceil(floor_s * fps - 1e-9))


def allocate_frames(maxes: list[int], mins: list[int], target: int) -> list[int]:
    """Trim every shot in proportion to its length, never below its floor.

    Water-filling: shots whose proportional share would fall under their floor
    are pinned to it and the rest share what is left. Rounded to whole frames
    by largest remainder so the total is exact.
    """
    n = len(maxes)
    mins = [min(m, x) for m, x in zip(mins, maxes)]
    total = min(target, sum(maxes))
    pinned = [False] * n
    ratio = 1.0
    while True:
        free = sum(maxes[i] for i in range(n) if not pinned[i])
        budget = total - sum(mins[i] for i in range(n) if pinned[i])
        ratio = min(1.0, budget / free) if free else 0.0
        newly = [i for i in range(n) if not pinned[i] and maxes[i] * ratio < mins[i]]
        if not newly:
            break
        for i in newly:
            pinned[i] = True
    exact = [float(mins[i]) if pinned[i] else maxes[i] * ratio for i in range(n)]
    frames = [max(mins[i], min(maxes[i], int(math.floor(exact[i] + 1e-9)))) for i in range(n)]
    remainder = total - sum(frames)
    order = sorted(range(n), key=lambda i: (-(exact[i] - math.floor(exact[i] + 1e-9)), i))
    while remainder > 0:
        moved = False
        for i in order:
            if remainder and frames[i] < maxes[i]:
                frames[i] += 1
                remainder -= 1
                moved = True
        if not moved:
            break
    while remainder < 0:
        moved = False
        for i in sorted(range(n), key=lambda i: (-(frames[i] - mins[i]), i)):
            if remainder and frames[i] > mins[i]:
                frames[i] -= 1
                remainder += 1
                moved = True
        if not moved:
            break
    return frames


def select_cutdown(timeline: list[dict[str, Any]], target_s: float, fps: float) -> list[dict[str, Any]]:
    """Pick and trim the shots of one cutdown from the master timeline.

    Returns segments in play order: ``{"seg", "role", "frames", "trim"}``.
    Hook first, middle in story order, product, end card last. Raises
    :class:`_Skip` when the target cannot be met honestly.
    """
    if not timeline:
        raise _Skip("the master timeline has no shots")
    film_frames = sum(s["frames"] for s in timeline)
    target_f = _round_half_up(target_s * fps)
    tol_f = int(math.floor(TOLERANCE_S * fps + 1e-9))
    if target_f > film_frames + tol_f:
        raise _Skip(
            f"the film is {film_frames / fps:.2f} s; a {_seconds_tag(target_s)} s cutdown "
            "would need padding, so it is skipped"
        )

    def last(beat: str) -> Optional[dict[str, Any]]:
        return next((s for s in reversed(timeline) if s["shot"].get("beat") == beat), None)

    opening = next((s for s in timeline if s["shot"].get("beat") == "hook"), None)
    ends = [s for s in timeline if _is_end_card(s["shot"]) and s is not opening]
    closing = ends[-1] if ends else None
    if is_cartoon({"shots": [s["shot"] for s in timeline]}):
        opening = opening or next((s for s in timeline if s["shot"].get("beat") == "cold_open"), None)
        closing = closing or last("tag") or last("title")
        missing = [n for n, s in (("a cold_open or hook to open on", opening), ("a tag or title to close on", closing)) if s is None]
        if missing:
            raise _Skip("the episode has no shot marked as " + " and no shot marked as ".join(missing))
    hook = opening or timeline[0]
    end = closing or (timeline[-1] if timeline[-1] is not hook else None)
    products = [s for s in timeline if s["shot"].get("beat") == "product" and s is not hook and s is not end]
    product = products[-1] if products else None

    def rank(s: dict[str, Any]) -> tuple[int, int, int]:
        shot = s["shot"]
        return (PRIORITY_RANK.get(shot.get("priority", ""), 4),
                BEAT_RANK.get(shot.get("beat", ""), 8), s["start_f"])

    candidates = sorted(
        (s for s in timeline if s is not hook and s is not end and s is not product
         and not _is_end_card(s["shot"])),
        key=rank,
    )
    if product is None and target_s <= BUMPER_MAX_S and candidates:
        product = candidates.pop(0)  # bumper: the best hero stands in for the product

    def mins_of(segs: list[dict[str, Any]]) -> int:
        return sum(min(_min_frames(s["shot"], fps), s["frames"]) for s in segs)

    fixed = [s for s in (hook, product, end) if s is not None]
    if mins_of(fixed) > target_f and product is not None:
        fixed.remove(product)
        product = None
    if mins_of(fixed) > target_f:
        raise _Skip(f"hook + end card need {mins_of(fixed) / fps:.2f} s, more than {target_s} s")

    middle: list[dict[str, Any]] = []
    if target_s > BUMPER_MAX_S:
        for cand in candidates:
            chosen = fixed + middle
            if sum(s["frames"] for s in chosen) >= target_f:
                break
            if mins_of(chosen) + min(_min_frames(cand["shot"], fps), cand["frames"]) <= target_f:
                middle.append(cand)
    middle.sort(key=lambda s: s["start_f"])

    ordered: list[tuple[dict[str, Any], str]] = [(hook, "hook")]
    ordered += [(s, "middle") for s in middle]
    if product is not None:
        ordered.append((product, "product"))
    if end is not None:
        ordered.append((end, "end_card"))

    available = sum(s["frames"] for s, _ in ordered)
    if available < target_f - tol_f:
        raise _Skip(f"only {available / fps:.2f} s of usable shots for a {target_s} s cut")
    frames = allocate_frames(
        [s["frames"] for s, _ in ordered],
        [_min_frames(s["shot"], fps) for s, _ in ordered],
        target_f,
    )
    out = []
    for (seg, role), n in zip(ordered, frames):
        if n >= seg["frames"]:
            trim = "full"
        elif role == "hook":
            trim = "head"      # the first frames ARE the hook
        elif role == "end_card":
            trim = "tail"      # keep the resolved lockup
        else:
            trim = "centre"    # action peaks mid-shot
        out.append({"seg": seg, "role": role, "frames": n, "trim": trim})
    return out


def parse_srt(text: str) -> list[tuple[float, float, str]]:
    cues = []
    for block in re.split(r"\r?\n\s*\r?\n", text.strip()):
        lines = [ln for ln in block.splitlines() if ln.strip()]
        for i, line in enumerate(lines):
            m = SRT_TIME.search(line)
            if m:
                g = [int(v) for v in m.groups()]
                start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
                end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
                cues.append((start, end, "\n".join(lines[i + 1:])))
                break
    return cues


def conform_cues(cues: list[tuple[float, float, str]], segments: list[tuple[float, float]]) -> list[tuple[float, float, str]]:
    """Re-time master-timeline captions onto a cut made of ``segments`` (master in/out, play order)."""
    out = []
    cursor = 0.0
    for a, b in segments:
        for start, end, text in cues:
            s, e = max(start, a), min(end, b)
            if e - s >= MIN_CUE_S:
                out.append((round(cursor + s - a, 3), round(cursor + e - a, 3), text))
        cursor += b - a
    return out


def format_srt(cues: list[tuple[float, float, str]]) -> str:
    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3_600_000)
        m, ms = divmod(ms, 60_000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    return "".join(f"{i}\n{ts(s)} --> {ts(e)}\n{t}\n\n" for i, (s, e, t) in enumerate(cues, 1))


# ---------------------------------------------------------------------------
# The tool
# ---------------------------------------------------------------------------

class DeliverablesPlanner(BaseTool):
    name = "deliverables_planner"
    version = "0.1.0"
    tier = ToolTier.PUBLISH
    capability = "publishing"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies: list[str] = []  # planning needs nothing; render=true needs ffmpeg + ffprobe
    install_instructions = "Planning is pure Python. To render, install ffmpeg (which ships ffprobe)."

    agent_skills = ["ffmpeg"]
    capabilities = [
        "plan_deliverables", "plan_cutdowns", "plan_platform_versions",
        "reframe_crops", "conform_captions", "render_deliverables",
    ]
    supports = {
        "local_offline": True,
        "free": True,
        "deterministic": True,
        "kinds": ["master", "cutdown", "platform_version", "still"],
        "platforms": sorted(PLATFORM_SPECS),
        "render": "optional (render=true + master_path)",
    }
    best_for = [
        "planning every master, 6/15/30/60 s cutdown and platform version of a campaign film",
        "per-shot reframe crops (9:16, 4:5, 1:1) from a 16:9 master, centred on the subject",
        "exact ffmpeg trim + crop + scale + concat commands and filenames for a deliverables matrix",
    ]
    not_good_for = [
        "editing the master itself (use the edit stage and edit_decisions)",
        "writing captions or re-mixing music for cutdowns (it conforms existing SRTs and straight-cuts the mix)",
    ]
    fallback_tools: list[str] = []

    input_schema = {
        "type": "object",
        "required": ["shot_specs", "bible"],
        "properties": {
            "shot_specs": {"type": ["object", "string"], "description": "shot_specs artifact or a path to it."},
            "bible": {"type": ["object", "string"], "description": "production_bible artifact or a path to it."},
            "edit_decisions": {"type": ["object", "string"],
                               "description": "Optional locked master edit; its primary cuts define the master timeline."},
            "project": {"type": "string", "default": "campaign", "description": "Project slug used in filenames."},
            "master_path": {"type": "string", "description": "Conformed master file the commands cut from."},
            "render": {"type": "boolean", "default": False,
                       "description": "Run the commands (needs master_path to exist and ffmpeg)."},
            "render_ids": {"type": "array", "items": {"type": "string"},
                           "description": "Render only these deliverable ids (default: all)."},
            "output_path": {"type": "string", "description": "Write the plan JSON here."},
            "output_dir": {"type": "string",
                           "description": "Where rendered files go (default: 'deliverables' beside output_path, else ./deliverables)."},
            "captions": {"type": "object", "additionalProperties": {"type": "string"},
                         "description": "Master-timeline SRT per language, e.g. {\"en\": \"captions/en.srt\"}; conformed per cut on render."},
            "master_has_audio": {"type": "boolean", "default": True,
                                 "description": "Used when the master cannot be probed."},
            "encode_preset": {"type": "string", "default": "slow", "description": "x264/x265 preset."},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "plan": {"type": "object", "description": "deliverables_plan artifact"},
            "output_path": {"type": ["string", "null"]},
            "counts": {"type": "object"},
            "rendered": {"type": "array", "items": {"type": "string"}},
        },
    }
    artifact_schema = {"$ref": "monebod/artifacts/deliverables_plan"}

    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=10, network_required=False)
    side_effects = [
        "writes the plan JSON to output_path when given",
        "with render=true: writes rendered deliverables, conformed SRTs and stills to output_dir; "
        "an existing output is moved into output_dir/components/, never deleted",
    ]
    user_visible_verification = [
        "Check every cutdown opens on the hook and closes on the end card",
        "Watch one vertical version: subject inside the crop, captions above the platform UI",
        "ffprobe a rendered file: resolution and duration match the plan",
    ]

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    # ---- input loading ----

    @staticmethod
    def _load(value: Any, label: str) -> Optional[dict[str, Any]]:
        if value is None or value == "":
            return None
        if isinstance(value, dict):
            return value
        if isinstance(value, (str, Path)):
            path = Path(value).expanduser()
            if not path.is_file():
                raise ValueError(f"{label} not found: {path}")
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict):
                raise ValueError(f"{label} must be a JSON object: {path}")
            return data
        raise ValueError(f"{label} must be an object or a path")

    @staticmethod
    def _schema_note(name: str, data: dict[str, Any]) -> Optional[str]:
        try:
            from schemas.artifacts import validate_artifact
            validate_artifact(name, data)
        except Exception as exc:  # planning goes on; the note says what is off
            return f"{name} does not fully match its schema: {str(exc).splitlines()[0][:200]}"
        return None

    # ---- probing ----

    def _probe(self, path: Path) -> Optional[dict[str, Any]]:
        if shutil.which("ffprobe") is None:
            return None
        try:
            proc = self.run_command([
                "ffprobe", "-v", "error", "-show_entries",
                "stream=codec_type,width,height,r_frame_rate:format=duration", "-of", "json", str(path),
            ], timeout=60)
            data = json.loads(proc.stdout or "{}")
        except (ToolCommandError, OSError, ValueError):
            return None
        streams = data.get("streams") or []
        video = next((s for s in streams if s.get("codec_type") == "video"), {})
        fps = None
        if video.get("r_frame_rate") and "/" in video["r_frame_rate"]:
            num, den = video["r_frame_rate"].split("/")
            fps = round(float(num) / float(den), 3) if float(den) else None
        try:
            duration = round(float((data.get("format") or {}).get("duration")), 3)
        except (TypeError, ValueError):
            duration = None
        return {
            "width": video.get("width"), "height": video.get("height"), "fps": fps,
            "duration_s": duration,
            "has_audio": any(s.get("codec_type") == "audio" for s in streams),
        }

    # ---- master timeline ----

    @staticmethod
    def _timeline(shots: list[dict[str, Any]], edit: Optional[dict[str, Any]], fps: float,
                  notes: list[str]) -> tuple[list[dict[str, Any]], str]:
        indexed = sorted(enumerate(shots), key=lambda p: (p[1].get("order", p[0] + 1), p[0]))
        ordered = [s for _, s in indexed]
        if edit and edit.get("cuts"):
            by_id = {str(s["id"]): s for s in ordered}
            timeline: list[dict[str, Any]] = []
            used: set[str] = set()
            cursor = 0.0
            for cut in edit["cuts"]:
                if cut.get("layer", "primary") != "primary":
                    continue
                length = max(0.0, (float(cut["out_seconds"]) - float(cut["in_seconds"])) / float(cut.get("speed") or 1.0))
                shot = by_id.get(str(cut.get("id")))
                if shot is None:
                    for sid, cand in by_id.items():
                        token = re.compile(rf"(?<![A-Za-z0-9]){re.escape(sid)}(?![A-Za-z0-9])")
                        if token.search(str(cut.get("id", ""))) or token.search(str(cut.get("source", ""))):
                            shot = cand
                            break
                start_f, end_f = _round_half_up(cursor * fps), _round_half_up((cursor + length) * fps)
                cursor += length
                if shot is None:
                    notes.append(f"edit cut {cut.get('id')} matches no shot; its time stays in the master but no cutdown uses it")
                    continue
                if shot["id"] in used:
                    notes.append(f"shot {shot['id']} appears in more than one edit cut; cutdowns use its first cut")
                    continue
                used.add(shot["id"])
                timeline.append({"shot": shot, "shot_id": shot["id"], "start_f": start_f,
                                 "frames": end_f - start_f})
            if timeline:
                for s in ordered:
                    if s["id"] not in used:
                        notes.append(f"shot {s['id']} is not in the edit, so no deliverable uses it")
                return timeline, "edit_decisions"
            notes.append("no edit cut matched a shot id; the master timeline was rebuilt from shot durations")
        timeline = []
        cursor_f = 0
        for shot in ordered:
            frames = _round_half_up(float(shot.get("duration_s", 0)) * fps)
            timeline.append({"shot": shot, "shot_id": shot["id"], "start_f": cursor_f, "frames": frames})
            cursor_f += frames
        return timeline, "shot_specs"

    # ---- execute ----

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        try:
            shot_specs = self._load(inputs.get("shot_specs"), "shot_specs")
            bible = self._load(inputs.get("bible"), "bible")
            edit = self._load(inputs.get("edit_decisions"), "edit_decisions")
        except (ValueError, json.JSONDecodeError) as exc:
            return ToolResult(success=False, error=str(exc))
        if not shot_specs or not isinstance(shot_specs.get("shots"), list) or not shot_specs["shots"]:
            return ToolResult(success=False, error="shot_specs needs a non-empty shots list")
        if not bible:
            return ToolResult(success=False, error="bible is required")
        if any("id" not in s or "duration_s" not in s for s in shot_specs["shots"]):
            return ToolResult(success=False, error="every shot needs an id and a duration_s")

        try:
            plan, render_jobs, out_dir = self._plan(inputs, shot_specs, bible, edit)
        except ValueError as exc:
            return ToolResult(success=False, error=str(exc))

        rendered: list[str] = []
        failures: list[str] = []
        if render_jobs is not None:
            rendered, failures = self._render(plan, render_jobs, out_dir, inputs)

        from schemas.artifacts import validate_artifact
        try:
            validate_artifact("deliverables_plan", plan)
        except Exception as exc:
            return ToolResult(success=False, error=f"plan failed its own schema: {str(exc).splitlines()[0]}",
                              data={"plan": plan})

        output_path = inputs.get("output_path")
        artifacts = list(rendered)
        if output_path:
            path = Path(output_path).expanduser()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            artifacts.insert(0, str(path))

        counts: dict[str, int] = {}
        for d in plan["deliverables"]:
            counts[d["kind"]] = counts.get(d["kind"], 0) + 1
        counts["skipped"] = len(plan["skipped"])
        return ToolResult(
            success=not failures,
            error="; ".join(failures) if failures else None,
            data={"plan": plan, "output_path": str(output_path) if output_path else None,
                  "counts": counts, "rendered": rendered},
            artifacts=artifacts,
            cost_usd=0.0,
        )

    def _plan(self, inputs: dict[str, Any], shot_specs: dict[str, Any], bible: dict[str, Any],
              edit: Optional[dict[str, Any]]) -> tuple[dict[str, Any], Optional[list[str]], Path]:
        notes: list[str] = []
        skipped: list[dict[str, Any]] = []
        for name, data in (("shot_specs", shot_specs), ("production_bible", bible)):
            msg = self._schema_note(name, data)
            if msg:
                notes.append(msg)

        project = _slug(inputs.get("project") or "campaign")
        look = bible.get("look") or {}
        deliv_cfg = bible.get("deliverables") or {}
        fps = float(look.get("fps") or 24)
        source_aspect_text = str(look.get("aspect_ratio") or "16:9")
        source_res = _parse_resolution(look.get("resolution"))

        master_path = inputs.get("master_path")
        master_exists = bool(master_path) and Path(str(master_path)).expanduser().is_file()
        probe = self._probe(Path(str(master_path)).expanduser()) if master_exists else None
        has_audio = bool(inputs.get("master_has_audio", True))
        if probe:
            has_audio = probe["has_audio"]
            if probe.get("width") and probe.get("height"):
                source_res = (int(probe["width"]), int(probe["height"]))
                probed_aspect = source_res[0] / source_res[1]
                if abs(probed_aspect - _parse_aspect(source_aspect_text)) > 0.01:
                    notes.append(
                        f"master is {source_res[0]}x{source_res[1]}, not the bible's {source_aspect_text}; "
                        "crops use the master's real shape"
                    )
                    source_aspect_text = f"{source_res[0]}:{source_res[1]}"
            if probe.get("fps") and abs(probe["fps"] - fps) > 0.01:
                notes.append(f"master runs at {probe['fps']} fps, the bible at {fps}; outputs are conformed to {fps} fps")
        source_aspect = _parse_aspect(source_aspect_text)
        master_ref = str(master_path) if master_path else "master.mov"
        if not master_path:
            notes.append("no master_path given: commands cut from 'master.mov'; point them at the conformed master")

        timeline, timeline_source = self._timeline(shot_specs["shots"], edit, fps, notes)
        film_frames = sum(s["frames"] for s in timeline)
        film_s = round(film_frames / fps, 4)
        if probe and probe.get("duration_s") and probe["duration_s"] + TOLERANCE_S < film_s:
            notes.append(f"master file is {probe['duration_s']} s but the timeline is {film_s} s; late shots may come up short")

        languages = list(deliv_cfg.get("caption_languages") or (bible.get("story") or {}).get("languages") or [])
        typography = (bible.get("brand") or {}).get("typography") or {}

        out_dir_input = inputs.get("output_dir")
        if out_dir_input:
            out_dir = Path(str(out_dir_input))
        elif inputs.get("output_path"):
            out_dir = Path(str(inputs["output_path"])).parent / "deliverables"
        else:
            out_dir = Path("deliverables")

        ctx = {
            "project": project, "fps": fps, "source_aspect": source_aspect, "source_res": source_res,
            "master_ref": master_ref, "has_audio": has_audio, "languages": languages,
            "typography": typography, "out_dir": out_dir,
            "preset": str(inputs.get("encode_preset") or "slow"),
        }

        full_play = [{"seg": s, "role": "story", "frames": s["frames"], "trim": "full"} for s in timeline]
        targets = []
        for t in deliv_cfg.get("cutdowns_seconds") or []:
            try:
                t = float(t)
            except (TypeError, ValueError):
                continue
            if t > 0 and t not in targets:
                targets.append(t)
        cut_plays: dict[float, list[dict[str, Any]]] = {}
        for t in targets:
            try:
                cut_plays[t] = select_cutdown(timeline, t, fps)
            except _Skip as exc:
                skipped.append({"kind": "cutdown", "target_duration_s": t, "reason": str(exc.args[0])})
                notes.append(f"{_seconds_tag(t)} s cutdown skipped: {exc.args[0]}")

        deliverables: list[dict[str, Any]] = []
        masters = list(deliv_cfg.get("masters") or [])
        if not masters:
            masters = [{"aspect_ratio": source_aspect_text if ":" in str(look.get("aspect_ratio") or "") else "16:9",
                        "resolution": look.get("resolution") or "1920x1080", "fps": fps, "codec": "h264"}]
            notes.append("bible lists no masters; planned one master at the source aspect")

        for m in masters:
            aspect = str(m["aspect_ratio"])
            res = str(m.get("resolution") or self._default_resolution(aspect, source_res))
            codec = str(m.get("codec") or "h264")
            deliverables.append(self._deliverable(ctx, "master", "generic", aspect, res, codec,
                                                  film_s, full_play, social=False, safe=None))
            for t, play in cut_plays.items():
                deliverables.append(self._deliverable(ctx, "cutdown", "generic", aspect, res, codec,
                                                      t, play, social=False, safe=None))
            deliverables.append(self._still(ctx, aspect, res, timeline))

        platform_specs_used: dict[str, Any] = {}
        for platform in deliv_cfg.get("platforms") or []:
            spec = PLATFORM_SPECS.get(platform)
            if spec is None:
                skipped.append({"kind": "platform_version", "platform": str(platform),
                                "reason": "platform not in the spec table; add it to PLATFORM_SPECS"})
                notes.append(f"unknown platform '{platform}' skipped")
                continue
            platform_specs_used[platform] = json.loads(json.dumps(spec))
            cap = spec.get("max_duration_s")
            for version in spec["versions"]:
                aspect = version["aspect_ratio"]
                res = self._pick_resolution(version["resolutions"], aspect, source_res)
                lengths: list[tuple[float, list[dict[str, Any]]]] = [(film_s, full_play)]
                lengths += list(cut_plays.items())
                for t, play in lengths:
                    if cap is not None and t > cap + 1e-6:
                        skipped.append({"kind": "platform_version", "platform": platform, "aspect_ratio": aspect,
                                        "target_duration_s": t,
                                        "reason": f"{spec['label']} caps video at {cap} s"})
                        continue
                    deliverables.append(self._deliverable(
                        ctx, "platform_version", platform, aspect, res, spec.get("codec", "h264"), t, play,
                        social=bool(spec.get("social")), safe=version.get("safe_area")))

        seen: set[str] = set()
        unique: list[dict[str, Any]] = []
        for d in deliverables:  # two masters of one aspect: keep both, tell them apart by codec
            if d["id"] in seen and d["kind"] == "still":
                continue
            if d["id"] in seen:
                d["id"] = f"{d['id']}_{_slug(d['codec'])}"
                if any(u["filename"] == d["filename"] for u in unique):
                    notes.append(f"{d['filename']} is planned twice; bump one to v002 before delivery")
            seen.add(d["id"])
            unique.append(d)
        deliverables = unique

        plan = {
            "version": "1.0",
            "project": project,
            "title": str(bible.get("title") or ""),
            "source_master": {
                "path": str(master_path) if master_path else None,
                "aspect_ratio": source_aspect_text,
                "resolution": f"{source_res[0]}x{source_res[1]}" if source_res else None,
                "fps": fps,
                "duration_s": film_s,
                "has_audio": has_audio,
                "timeline_source": timeline_source,
                "probed": bool(probe),
                "timeline": [{"shot_id": s["shot_id"], "in_s": round(s["start_f"] / fps, 4),
                              "out_s": round((s["start_f"] + s["frames"]) / fps, 4)} for s in timeline],
            },
            "platform_specs_used": platform_specs_used,
            "deliverables": deliverables,
            "skipped": skipped,
            "notes": notes,
            "metadata": {
                "tool": self.name,
                "tool_version": self.version,
                "cutdown_targets_s": targets,
                "rules": {
                    "tolerance_s": TOLERANCE_S, "min_shot_s": MIN_SHOT_S, "min_insert_s": MIN_INSERT_S,
                    "min_end_card_s": MIN_END_CARD_S, "bumper_max_s": BUMPER_MAX_S,
                },
            },
        }

        render_jobs: Optional[list[str]] = None
        if inputs.get("render"):
            if not master_exists:
                notes.append("render=true but master_path is missing or not a file: plan only, nothing rendered")
            elif shutil.which("ffmpeg") is None:
                notes.append("render=true but ffmpeg is not installed: plan only, nothing rendered")
            else:
                wanted = inputs.get("render_ids")
                ids = [d["id"] for d in deliverables]
                if wanted:
                    unknown = [w for w in wanted if w not in ids]
                    if unknown:
                        notes.append(f"render_ids not in the plan: {', '.join(unknown)}")
                    render_jobs = [i for i in ids if i in set(wanted)]
                else:
                    render_jobs = ids
        return plan, render_jobs, out_dir

    # ---- deliverable builders ----

    @staticmethod
    def _default_resolution(aspect: str, source_res: Optional[tuple[int, int]]) -> str:
        a = _parse_aspect(aspect)
        short = 1080
        if a >= 1:
            return f"{int(round(short * a / 2) * 2)}x{short}"
        return f"{short}x{int(round(short / a / 2) * 2)}"

    @staticmethod
    def _pick_resolution(options: list[str], aspect: str, source_res: Optional[tuple[int, int]]) -> str:
        """Largest listed resolution the source can fill without upscaling, else the smallest."""
        if len(options) == 1 or not source_res:
            return options[0]
        for opt in options:
            w, h = _parse_resolution(opt) or (0, 0)
            if w <= source_res[0] and h <= source_res[1]:
                return opt
        return options[-1]

    def _safe_area(self, safe: Optional[dict[str, float]]) -> dict[str, float]:
        safe = safe or {}
        return {side: float(safe.get(side, DEFAULT_SAFE_MARGIN)) for side in ("top", "bottom", "left", "right")}

    def _shot_entries(self, ctx: dict[str, Any], aspect: str, play: list[dict[str, Any]],
                      safe_area: dict[str, float]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        fps = ctx["fps"]
        target_aspect = _parse_aspect(aspect)
        entries, segments = [], []
        for item in play:
            seg, n = item["seg"], item["frames"]
            shot = seg["shot"]
            start = seg["start_f"]
            if item["trim"] == "tail":
                start = seg["start_f"] + seg["frames"] - n
            elif item["trim"] == "centre":
                start = seg["start_f"] + (seg["frames"] - n) // 2
            comp = shot.get("composition") or {}
            fx, fy, focus_reason = focus_point(comp.get("subject_position"))
            crop = reframe_crop(ctx["source_aspect"], target_aspect, fx, fy)
            native = crop == {"x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0}
            role = item["role"]
            why = {
                "hook": "cold open opens the cut" if shot.get("beat") == "cold_open" else "hook opens the cut",
                "middle": f"{shot.get('priority', 'shot')} {shot.get('beat', '')} fills the middle in story order".replace("  ", " "),
                "product": "product shot sits right before the end card",
                "end_card": f"{shot['beat']} closes the cut" if shot.get("beat") in ("tag", "title") else "end card closes the cut",
                "story": "plays as edited",
            }[role]
            length = f"{n / fps:.2f} of {seg['frames'] / fps:.2f} s, {item['trim']} kept" if item["trim"] != "full" else f"{n / fps:.2f} s, full"
            frame_note = "native aspect, full frame" if native else f"reframed {aspect}: {focus_reason}"
            extras = []
            if not native and _is_end_card(shot):
                extras.append(f"end card is a graphic: supply a native {aspect} end card rather than cropping it")
            if not native and ((shot.get("camera") or {}).get("movement") or {}).get("type") not in (None, "static"):
                extras.append("camera moves: check the subject stays inside the crop through the move")
            if not native and fy > 0.55 and safe_area["bottom"] >= 0.15:
                extras.append(f"subject sits low where the platform UI covers the bottom {int(round(safe_area['bottom'] * 100))}%: check it is not hidden")
            entries.append({
                "shot_id": str(shot["id"]),
                "in_s": round(start / fps, 4),
                "out_s": round((start + n) / fps, 4),
                "duration_s": round(n / fps, 4),
                "trim": item["trim"],
                "role": role,
                "focus": {"x": fx, "y": fy},
                "crop": crop,
                "reason": "; ".join([f"{why} ({length})", frame_note] + extras),
            })
            segments.append({"start_f": start, "frames": n, "crop": crop})
        return entries, segments

    def _codec(self, codec: str, notes: list[str]) -> tuple[str, dict[str, Any]]:
        key = CODEC_ALIASES.get(codec.lower(), codec.lower())
        if key not in CODECS:
            notes.append(f"codec '{codec}' is not in the codec table; encoded as h264")
            key = "h264"
        return key, CODECS[key]

    def _deliverable(self, ctx: dict[str, Any], kind: str, platform: str, aspect: str, res: str, codec: str,
                     target_s: float, play: list[dict[str, Any]], *, social: bool,
                     safe: Optional[dict[str, float]]) -> dict[str, Any]:
        fps = ctx["fps"]
        notes: list[str] = []
        codec_key, cspec = self._codec(codec, notes)
        safe_area = self._safe_area(safe)
        shots, segments = self._shot_entries(ctx, aspect, play, safe_area)
        actual = round(sum(s["frames"] for s in segments) / fps, 4)
        full_length = kind == "master" or all(p["role"] == "story" for p in play)
        seconds = _round_half_up(actual) if full_length else target_s
        stem_tail = f"{platform}_{_aspect_tag(aspect)}_{_seconds_tag(seconds)}s"
        did = f"{kind}_{stem_tail}"
        stem = f"{ctx['project']}_{did}_v001"
        filename = stem + cspec["ext"]
        out_dir: Path = ctx["out_dir"]
        out_path = out_dir / filename

        w, h = _parse_resolution(res) or (1920, 1080)
        vertical = _parse_aspect(aspect) < 1
        burn_in = (social or vertical) and kind == "platform_version"
        languages = list(ctx["languages"])
        captions: dict[str, Any] = {"burn_in": burn_in, "languages": languages}
        srt_paths = [out_dir / "captions" / f"{stem}_{lang}.srt" for lang in languages]
        if burn_in:
            captions["srt_sources"] = [str(p) for p in srt_paths]
            captions["burned_files"] = [str(out_dir / f"{stem}_{lang}{cspec['ext']}") for lang in languages]
            captions["style"] = {
                "fonts": {lang: self._font_for(lang, ctx["typography"]) for lang in languages},
                "margin_bottom_fraction": safe_area["bottom"],
                "font_size": 10 if vertical else 12,
            }
        else:
            captions["sidecar_files"] = [str(p) for p in srt_paths]

        commands = [self._render_command(ctx, segments, w, h, cspec, out_path)]
        if burn_in:
            for lang, srt, burned in zip(languages, srt_paths, captions["burned_files"]):
                commands.append(self._burn_command(ctx, out_path, srt, Path(burned), lang, safe_area,
                                                   captions["style"]["font_size"], cspec))

        if not full_length:
            if ctx["has_audio"]:
                notes.append("audio is a straight cut of the master mix with 5 ms edge fades; have the mixer re-conform music for this length")
        else:
            notes.append("full-length version of the master edit")
        if kind in ("master", "cutdown"):
            notes.append("textless (clean) master: captions ship as sidecar SRT, never burned in")
        elif burn_in:
            notes.append(f"{filename} is the clean platform encode; the burned-in files per language are the ones to post")
        if ctx["source_res"] and shots and shots[0]["crop"]["h"] > 0:
            crop_px_h = shots[0]["crop"]["h"] * ctx["source_res"][1]
            factor = h / crop_px_h if crop_px_h else 1.0
            if factor > 1.05:
                notes.append(f"reframe upscales x{factor:.2f} from the {ctx['source_res'][0]}x{ctx['source_res'][1]} master; finish at a higher resolution or shoot native {aspect}")
        if abs(actual - target_s) > TOLERANCE_S + 1e-6:
            notes.append(f"runs {actual} s against a {target_s} s target")

        return {
            "id": did.replace("-", "_"),
            "kind": kind,
            "platform": platform,
            "aspect_ratio": aspect,
            "resolution": f"{w}x{h}",
            "fps": fps,
            "codec": codec_key,
            "target_duration_s": round(float(target_s), 4),
            "actual_duration_s": actual,
            "shots": shots,
            "safe_area": safe_area,
            "captions": captions,
            "filename": filename,
            "ffmpeg": commands,
            "notes": notes,
        }

    def _still(self, ctx: dict[str, Any], aspect: str, res: str, timeline: list[dict[str, Any]]) -> dict[str, Any]:
        """Poster frame / thumbnail: the middle of the product shot (else the first hero after the hook)."""
        fps = ctx["fps"]
        pick = next((s for s in timeline if s["shot"].get("beat") == "product"), None)
        if pick is None:
            pick = next((s for s in timeline if s["shot"].get("priority") == "hero" and s["shot"].get("beat") != "hook"),
                        timeline[0])
        frame = pick["start_f"] + pick["frames"] // 2
        comp = pick["shot"].get("composition") or {}
        fx, fy, focus_reason = focus_point(comp.get("subject_position"))
        crop = reframe_crop(ctx["source_aspect"], _parse_aspect(aspect), fx, fy)
        w, h = _parse_resolution(res) or (1920, 1080)
        did = f"still_generic_{_aspect_tag(aspect)}_0s"
        filename = f"{ctx['project']}_{did}_v001.jpg"
        out_path = ctx["out_dir"] / filename
        t = round(frame / fps, 4)
        vf = ",".join(f for f in (self._crop_filter(crop), f"scale={w}:{h}:flags=lanczos", "setsar=1") if f)
        cmd = _cmd(["ffmpeg", "-hide_banner", "-n", "-ss", _fmt(t), "-i", ctx["master_ref"],
                    "-frames:v", "1", "-vf", vf, "-q:v", "2", str(out_path)])
        return {
            "id": did,
            "kind": "still",
            "platform": "generic",
            "aspect_ratio": aspect,
            "resolution": f"{w}x{h}",
            "fps": fps,
            "codec": "jpeg",
            "target_duration_s": 0,
            "actual_duration_s": 0,
            "shots": [{
                "shot_id": str(pick["shot"]["id"]), "in_s": t, "out_s": t, "duration_s": 0,
                "trim": "frame", "role": "poster_frame", "focus": {"x": fx, "y": fy}, "crop": crop,
                "reason": f"poster frame from the middle of {pick['shot']['id']} ({pick['shot'].get('beat', 'shot')}); {focus_reason}",
            }],
            "safe_area": self._safe_area(None),
            "captions": {"burn_in": False, "languages": []},
            "filename": filename,
            "ffmpeg": [cmd],
            "notes": ["key art / thumbnail frame; check the product reads at thumbnail size"],
        }

    @staticmethod
    def _font_for(lang: str, typography: dict[str, Any]) -> str:
        if lang.split("-")[0] in ("ar", "fa", "ur") and typography.get("arabic"):
            return str(typography["arabic"])
        return str(typography.get("body") or typography.get("display") or "Sans")

    # ---- ffmpeg command builders ----

    @staticmethod
    def _crop_filter(crop: dict[str, float]) -> str:
        if crop == {"x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0}:
            return ""
        return f"crop=w=iw*{crop['w']:.6f}:h=ih*{crop['h']:.6f}:x=iw*{crop['x']:.6f}:y=ih*{crop['y']:.6f}"

    def _render_command(self, ctx: dict[str, Any], segments: list[dict[str, Any]], w: int, h: int,
                        cspec: dict[str, Any], out_path: Path) -> str:
        """One ffmpeg line: seek each shot out of the master, trim to exact frames, crop, scale, concat."""
        fps = ctx["fps"]
        merged: list[dict[str, Any]] = []
        for seg in segments:  # contiguous shots sharing one crop become one input
            last = merged[-1] if merged else None
            if last and last["crop"] == seg["crop"] and last["start_f"] + last["frames"] == seg["start_f"]:
                last["frames"] += seg["frames"]
            else:
                merged.append(dict(seg))
        fps_txt = _fmt(fps)
        args = ["ffmpeg", "-hide_banner", "-n"]
        chains, labels = [], []
        for i, seg in enumerate(merged):
            start_s = seg["start_f"] / fps
            dur_s = seg["frames"] / fps
            args += ["-ss", _fmt(round(start_s, 4)), "-t", _fmt(round(dur_s + 0.5 / fps, 4)), "-i", ctx["master_ref"]]
            vf = [f"fps={fps_txt}", f"trim=end_frame={seg['frames']}", "setpts=PTS-STARTPTS",
                  self._crop_filter(seg["crop"]), f"scale={w}:{h}:flags=lanczos", "setsar=1",
                  f"format={cspec['pix_fmt']}"]
            chains.append(f"[{i}:v]" + ",".join(f for f in vf if f) + f"[v{i}]")
            labels.append(f"[v{i}]")
            if ctx["has_audio"]:
                fade_out = max(0.0, dur_s - AUDIO_EDGE_FADE_S)
                chains.append(
                    f"[{i}:a]atrim=end={_fmt(round(dur_s, 4))},asetpts=PTS-STARTPTS,"
                    "aformat=sample_rates=48000:channel_layouts=stereo,"
                    f"afade=t=in:d={AUDIO_EDGE_FADE_S},afade=t=out:st={_fmt(round(fade_out, 4))}:d={AUDIO_EDGE_FADE_S}[a{i}]"
                )
                labels.append(f"[a{i}]")
        a_flag = 1 if ctx["has_audio"] else 0
        chains.append("".join(labels) + f"concat=n={len(merged)}:v=1:a={a_flag}" + ("[outv][outa]" if a_flag else "[outv]"))
        args += ["-filter_complex", ";".join(chains), "-map", "[outv]"]
        if a_flag:
            args += ["-map", "[outa]"]
        video = [a.replace("{preset}", ctx["preset"]) for a in cspec["video"]]
        args += video + ["-pix_fmt", cspec["pix_fmt"], "-r", fps_txt]
        if a_flag:
            args += cspec["audio"] + ["-ar", "48000"]
        args += cspec["extra"] + [str(out_path)]
        return _cmd(args)

    def _burn_command(self, ctx: dict[str, Any], clean: Path, srt: Path, burned: Path, lang: str,
                      safe: dict[str, float], font_size: int, cspec: dict[str, Any]) -> str:
        """Burn one language's conformed SRT inside the safe area (libass units: 384x288)."""
        font = self._font_for(lang, ctx["typography"]).replace(",", " ").replace("'", "")
        style = (f"FontName={font},FontSize={font_size},Alignment=2,Outline=1,Shadow=0,"
                 f"MarginV={_round_half_up(safe['bottom'] * 288) + 4},"
                 f"MarginL={_round_half_up(safe['left'] * 384)},MarginR={_round_half_up(safe['right'] * 384)}")
        vf = f"subtitles=filename='{srt}':force_style='{style}'"
        args = ["ffmpeg", "-hide_banner", "-n", "-i", str(clean), "-vf", vf]
        args += [a.replace("{preset}", ctx["preset"]) for a in cspec["video"]] + ["-pix_fmt", cspec["pix_fmt"]]
        if ctx["has_audio"]:
            args += ["-c:a", "copy"]
        args += cspec["extra"] + [str(burned)]
        return _cmd(args)

    # ---- rendering ----

    @staticmethod
    def _archive_if_exists(target: Path) -> Optional[str]:
        """Move an existing output into components/ beside it (generated media is never deleted)."""
        if not target.is_file():
            return None
        components = target.parent / "components"
        components.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        archived = components / f"{target.stem}.{stamp}{target.suffix}"
        counter = 1
        while archived.exists():
            archived = components / f"{target.stem}.{stamp}_{counter}{target.suffix}"
            counter += 1
        shutil.move(str(target), str(archived))
        return str(archived)

    def _write_conformed_srts(self, d: dict[str, Any], captions_in: dict[str, str]) -> list[str]:
        written = []
        paths = d["captions"].get("srt_sources") or d["captions"].get("sidecar_files") or []
        segments = [(s["in_s"], s["out_s"]) for s in d["shots"]]
        for lang, target in zip(d["captions"]["languages"], paths):
            src = captions_in.get(lang)
            if not src or not Path(src).expanduser().is_file():
                continue
            cues = parse_srt(Path(src).expanduser().read_text(encoding="utf-8-sig"))
            target_path = Path(target)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            self._archive_if_exists(target_path)
            target_path.write_text(format_srt(conform_cues(cues, segments)), encoding="utf-8")
            written.append(str(target_path))
        return written

    def _render(self, plan: dict[str, Any], job_ids: list[str], out_dir: Path,
                inputs: dict[str, Any]) -> tuple[list[str], list[str]]:
        out_dir.mkdir(parents=True, exist_ok=True)
        captions_in = {str(k): str(v) for k, v in (inputs.get("captions") or {}).items()}
        rendered: list[str] = []
        failures: list[str] = []
        by_id = {d["id"]: d for d in plan["deliverables"]}
        for did in job_ids:
            d = by_id[did]
            record: dict[str, Any] = {"status": "rendered", "outputs": [], "archived": [], "notes": []}
            main_out = out_dir / d["filename"]
            moved = self._archive_if_exists(main_out)
            if moved:
                record["archived"].append(moved)
            try:
                self.run_command(shlex.split(d["ffmpeg"][0]), timeout=3600)
            except (ToolCommandError, OSError) as exc:
                record.update(status="failed", error=str(exc)[-400:])
                failures.append(f"{did}: render failed")
                d["render"] = record
                continue
            record["outputs"].append(str(main_out))
            rendered.append(str(main_out))
            probe = self._probe(main_out) if d["kind"] != "still" else None
            if probe:
                record["probe"] = {k: v for k, v in probe.items() if v is not None}
            if d["kind"] != "still" and captions_in:
                for srt in self._write_conformed_srts(d, captions_in):
                    record["outputs"].append(srt)
                    rendered.append(srt)
            if d["captions"]["burn_in"]:
                for cmd, srt, burned in zip(d["ffmpeg"][1:], d["captions"]["srt_sources"], d["captions"]["burned_files"]):
                    if not Path(srt).is_file():
                        record["notes"].append(f"captions pending: {srt} not found, burn-in not run")
                        record["status"] = "partial"
                        continue
                    moved = self._archive_if_exists(Path(burned))
                    if moved:
                        record["archived"].append(moved)
                    try:
                        self.run_command(shlex.split(cmd), timeout=3600)
                        record["outputs"].append(burned)
                        rendered.append(burned)
                    except (ToolCommandError, OSError) as exc:
                        record["status"] = "partial"
                        record["notes"].append(f"burn-in failed for {Path(burned).name}: {str(exc)[-200:]}")
            if not record["archived"]:
                record.pop("archived")
            if not record["notes"]:
                record.pop("notes")
            d["render"] = record
        return rendered, failures
