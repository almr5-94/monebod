"""The animatic: the storyboard played back at the cut's real timing.

Every shot holds for its own duration. A shot with a storyboard frame shows that frame,
moved the way the camera moves (push in, pull out, pan, tilt, crane); a shot without one
shows a slate card with its id, beat, size, lens, move and description, so timing can be
judged before a single frame is drawn. A band along the bottom carries the shot id, the
running time and the cut into the next shot. A scratch read or temp track can ride under it.

Free and deterministic: one ffmpeg call, no model, no credits.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path
from typing import Any, Optional

from lib.film_company.shots import load_json, resolve_shots

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FPS = 24
LONG_SIDE = 1280
CARD_BG = "0x16181d"
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")

# Camera move -> how the frame moves: zoom from/to, and pan position from/to as a share
# of the room the zoom leaves (0 = left/top edge, 0.5 = centre, 1 = right/bottom edge).
_ZOOM_IN = {"z": (1.0, 1.16), "x": (0.5, 0.5), "y": (0.5, 0.5)}
_ZOOM_OUT = {"z": (1.16, 1.0), "x": (0.5, 0.5), "y": (0.5, 0.5)}
MOTION = {
    "static": {"z": (1.0, 1.0), "x": (0.5, 0.5), "y": (0.5, 0.5)},
    "rack_focus": {"z": (1.0, 1.0), "x": (0.5, 0.5), "y": (0.5, 0.5)},
    "push_in": _ZOOM_IN, "dolly_in": _ZOOM_IN, "zoom_in": _ZOOM_IN,
    "pull_out": _ZOOM_OUT, "dolly_out": _ZOOM_OUT, "zoom_out": _ZOOM_OUT,
    "dolly_zoom": {"z": (1.0, 1.24), "x": (0.5, 0.5), "y": (0.5, 0.5)},
    "pan": {"z": (1.12, 1.12), "x": (0.0, 1.0), "y": (0.5, 0.5)},
    "truck_right": {"z": (1.12, 1.12), "x": (0.0, 1.0), "y": (0.5, 0.5)},
    "tracking": {"z": (1.12, 1.12), "x": (0.0, 1.0), "y": (0.5, 0.5)},
    "truck_left": {"z": (1.12, 1.12), "x": (1.0, 0.0), "y": (0.5, 0.5)},
    "whip_pan": {"z": (1.2, 1.2), "x": (0.0, 1.0), "y": (0.5, 0.5)},
    "tilt": {"z": (1.12, 1.12), "x": (0.5, 0.5), "y": (1.0, 0.0)},
    "pedestal_up": {"z": (1.12, 1.12), "x": (0.5, 0.5), "y": (1.0, 0.0)},
    "crane_up": {"z": (1.12, 1.18), "x": (0.5, 0.5), "y": (1.0, 0.0)},
    "pedestal_down": {"z": (1.12, 1.12), "x": (0.5, 0.5), "y": (0.0, 1.0)},
    "crane_down": {"z": (1.18, 1.12), "x": (0.5, 0.5), "y": (0.0, 1.0)},
    "orbit": {"z": (1.1, 1.1), "x": (0.15, 0.85), "y": (0.5, 0.5)},
    "drone": {"z": (1.0, 1.1), "x": (0.4, 0.6), "y": (0.6, 0.4)},
    "handheld": {"z": (1.06, 1.09), "x": (0.45, 0.55), "y": (0.5, 0.48)},
    "steadicam": {"z": (1.04, 1.1), "x": (0.5, 0.5), "y": (0.5, 0.5)},
    "gimbal": {"z": (1.04, 1.1), "x": (0.5, 0.5), "y": (0.5, 0.5)},
}
SPEED = {"imperceptible": 0.35, "slow": 0.7, "medium": 1.0, "fast": 1.5, "snap": 2.0}


def canvas(aspect: str, long_side: int = LONG_SIDE) -> tuple[int, int]:
    """Even pixel size for an aspect such as '16:9' with the long side at long_side."""
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)\s*", str(aspect))
    if not m:
        raise ValueError(f"aspect must look like 16:9, got {aspect!r}")
    a, b = float(m.group(1)), float(m.group(2))
    if a >= b:
        w, h = long_side, long_side * b / a
    else:
        w, h = long_side * a / b, long_side
    return int(round(w / 2) * 2), int(round(h / 2) * 2)


def _scaled(span: tuple[float, float], factor: float, centre: float) -> tuple[float, float]:
    """Scale a from/to pair around its resting point by the move's speed."""
    lo, hi = span
    return (centre + (lo - centre) * factor, centre + (hi - centre) * factor)


def motion_for(shot: dict[str, Any]) -> dict[str, Any]:
    move = (shot.get("camera") or {}).get("movement") or {}
    kind = move.get("type") or "static"
    base = MOTION.get(kind, MOTION["static"])
    f = SPEED.get(move.get("speed") or "medium", 1.0)
    z0, z1 = base["z"]
    rest = min(z0, z1)
    z = (rest + (z0 - rest) * f, rest + (z1 - rest) * f)
    return {"type": kind, "speed": move.get("speed") or "medium",
            "zoom": [round(max(1.0, v), 4) for v in z],
            "x": [round(min(1.0, max(0.0, v)), 4) for v in _scaled(base["x"], f, 0.5)],
            "y": [round(min(1.0, max(0.0, v)), 4) for v in _scaled(base["y"], f, 0.5)]}


def find_frame(shot: dict[str, Any], frames: dict[str, str], frames_dir: Optional[Path]) -> Optional[str]:
    """The storyboard frame for a shot: given explicitly, set on the shot, or the newest in frames_dir."""
    sid = shot["id"]
    for cand in (frames.get(sid), (shot.get("generation") or {}).get("keyframe")):
        if cand and Path(cand).is_file() and Path(cand).suffix.lower() in IMAGE_EXT:
            return str(Path(cand).resolve())
    if frames_dir and frames_dir.is_dir():
        found = [p for p in frames_dir.iterdir()
                 if p.suffix.lower() in IMAGE_EXT and re.fullmatch(rf"{re.escape(sid)}(_v(\d+))?", p.stem)]
        if found:
            def version(p: Path) -> int:
                m = re.search(r"_v(\d+)$", p.stem)
                return int(m.group(1)) if m else 0
            return str(max(found, key=version).resolve())
    return None


def _words(value: Any) -> str:
    return str(value or "").replace("_", " ").strip()


def _clock(seconds: float) -> str:
    m, s = divmod(max(0.0, seconds), 60)
    return f"{int(m):02d}:{s:04.1f}"


def plan_animatic(bible: Any, shot_specs: Any, *, frames: Optional[dict[str, str]] = None,
                  frames_dir: Optional[str] = None, aspect: Optional[str] = None,
                  long_side: int = LONG_SIDE) -> dict[str, Any]:
    """Segments in cut order: timing, frame or card, camera motion and the burned-in lines."""
    b = load_json(bible)
    resolved = resolve_shots(b, shot_specs)
    aspect = aspect or (b.get("look") or {}).get("aspect_ratio") or "16:9"
    w, h = canvas(aspect, long_side)
    fdir = Path(frames_dir) if frames_dir else None
    frames = dict(frames or {})
    segments: list[dict[str, Any]] = []
    t = 0.0
    shots = resolved["shots"]
    for i, shot in enumerate(shots):
        cam = shot.get("camera") or {}
        dur = float(shot.get("duration_s") or 0)
        if dur <= 0:
            raise ValueError(f"shot {shot['id']} has no duration")
        nxt = shots[i + 1] if i + 1 < len(shots) else None
        cut = (((shot.get("edit") or {}).get("transition_out"))
               or ((nxt or {}).get("edit") or {}).get("transition_in") or ("cut" if nxt else "end"))
        frame = find_frame(shot, frames, fdir)
        size = _words(cam.get("shot_size")).upper()
        lens = f"{cam['lens_mm']:g}mm" if cam.get("lens_mm") else ""
        move = _words(((cam.get("movement") or {}).get("type")) or "static")
        band = "  ·  ".join(x for x in (
            shot["id"].upper(), size, lens, move, f"{_clock(t)}-{_clock(t + dur)}",
            f"{_words(shot.get('beat'))}", f"next: {_words(cut)}") if x)
        card = []
        if not frame:
            card = [f"{shot['id'].upper()}   {_words(shot.get('beat')).upper()}",
                    "  ·  ".join(x for x in (size, lens, move, f"{dur:g} s") if x),
                    *textwrap.wrap(_words(shot.get("description")), 46)[:5],
                    "no storyboard frame yet"]
        segments.append({"shot_id": shot["id"], "order": shot.get("order"), "start_s": round(t, 3),
                         "duration_s": dur, "frame": frame, "motion": motion_for(shot),
                         "band": band, "card": card})
        t += dur
    with_frames = sum(1 for s in segments if s["frame"])
    return {"aspect": aspect, "width": w, "height": h, "fps": FPS, "total_duration_s": round(t, 3),
            "segments": segments,
            "summary": f"{len(segments)} shots, {round(t, 2):g} s, {with_frames} with storyboard frames, "
                       f"{len(segments) - with_frames} as slate cards"}


def _zoompan(seg: dict[str, Any], w: int, h: int) -> str:
    n = max(1, round(seg["duration_s"] * FPS))
    d = max(1, n - 1)
    (z0, z1), (x0, x1), (y0, y1) = seg["motion"]["zoom"], seg["motion"]["x"], seg["motion"]["y"]
    z = f"{z0}+({z1}-{z0})*on/{d}"
    x = f"(iw-iw/zoom)*({x0}+({x1}-{x0})*on/{d})"
    y = f"(ih-ih/zoom)*({y0}+({y1}-{y0})*on/{d})"
    return (f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
            f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={w}x{h}:fps={FPS}")


def _text(tmp: Path, name: str, body: str, font: str, size: int, x: str, y: str, color: str = "white") -> str:
    """drawtext reading from a file, so no shot text ever needs filter escaping."""
    p = tmp / name
    p.write_text(body.replace("%", "%%"), encoding="utf-8")
    return f"drawtext=fontfile={font}:textfile={p}:fontsize={size}:fontcolor={color}:x={x}:y={y}"


def build_command(plan: dict[str, Any], output_path: str, tmp: Path, *,
                  audio_path: Optional[str] = None, burn_band: bool = True) -> list[str]:
    w, h = plan["width"], plan["height"]
    band_h = max(28, h // 14)
    fs_band = max(14, band_h // 2)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    chains: list[str] = []
    for i, seg in enumerate(plan["segments"]):
        if seg["frame"]:
            cmd += ["-i", seg["frame"]]
            vf = [_zoompan(seg, w, h)]
        else:
            cmd += ["-f", "lavfi", "-t", f"{seg['duration_s']}", "-i", f"color=c={CARD_BG}:s={w}x{h}:r={FPS}"]
            vf = []
            line_h = max(22, h // 18)
            top = h // 5
            for j, line in enumerate(seg["card"]):
                big = j == 0
                vf.append(_text(tmp, f"c{i}_{j}.txt", line, FONT_BOLD if big else FONT,
                                int(line_h * (1.3 if big else 0.8)), "(w-text_w)/2",
                                str(top + int(line_h * 1.25 * j) + (0 if big else line_h // 2)),
                                "0x9aa0aa" if j == len(seg["card"]) - 1 else "white"))
        if burn_band:
            vf.append(f"drawbox=x=0:y=ih-{band_h}:w=iw:h={band_h}:color=black@0.6:t=fill")
            vf.append(_text(tmp, f"b{i}.txt", seg["band"], FONT, fs_band, "24", f"h-{band_h}+({band_h}-text_h)/2"))
        vf += [f"trim=duration={seg['duration_s']}", "setpts=PTS-STARTPTS", "setsar=1", "format=yuv420p"]
        chains.append(f"[{i}:v]" + ",".join(vf) + f"[v{i}]")
    n = len(plan["segments"])
    chains.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vout]")
    if audio_path:
        cmd += ["-i", audio_path]
    cmd += ["-filter_complex", ";".join(chains), "-map", "[vout]"]
    if audio_path:
        cmd += ["-map", f"{n}:a:0", "-c:a", "aac", "-b:a", "160k", "-af", f"apad,atrim=0:{plan['total_duration_s']}"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", str(FPS), "-movflags", "+faststart",
            "-t", f"{plan['total_duration_s']}", output_path]
    return cmd


def keep_previous(out: Path) -> Optional[str]:
    """Never overwrite a render: an earlier animatic moves to components/ with a version number."""
    if not out.exists():
        return None
    comp = out.parent / "components"
    comp.mkdir(parents=True, exist_ok=True)
    v = 1
    while (comp / f"{out.stem}_v{v:03d}{out.suffix}").exists():
        v += 1
    dest = comp / f"{out.stem}_v{v:03d}{out.suffix}"
    shutil.move(str(out), dest)
    return str(dest)


def render_animatic(plan: dict[str, Any], output_path: str, *, audio_path: Optional[str] = None,
                    burn_band: bool = True, timeout_s: int = 900) -> dict[str, Any]:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is not installed")
    if audio_path and not Path(audio_path).is_file():
        raise FileNotFoundError(f"audio not found: {audio_path}")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    kept = keep_previous(out)
    with tempfile.TemporaryDirectory(prefix="animatic-") as tmp:  # keep-media-ok: only drawtext .txt files live here
        cmd = build_command(plan, str(out), Path(tmp), audio_path=audio_path, burn_band=burn_band)
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr.strip()[-800:]}")
    return {"path": str(out), "previous_kept_at": kept}
