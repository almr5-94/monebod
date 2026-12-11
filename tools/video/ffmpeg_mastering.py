"""FFmpeg broadcast mastering, filtergraph compositing, and raw RGBA piping tool.

Implements the Layer 2 FFmpeg mastering patterns from Part 4 (§4.4):
- Two-pass linear EBU R128 loudness normalization (I=-14, TP=-1.5, LRA=7)
  with sidechain-compressed BGM ducking and brickwall limiter.
- 5x4 frame-and-timecode QA contact sheet generation.
- Normalized multi-clip xfade/acrossfade transitions (prevents timebase mismatch).
- ProRes 4444 / RGBA alpha overlay compositing.
- ASS karaoke subtitle burn-in.
- Zero-disk-I/O stdin raw RGBA frame piping to H.264 MP4.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Optional

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ResumeSupport,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)


@lru_cache(maxsize=16)
def ffmpeg_has_filter(filter_name: str) -> bool:
    """Return True if the active ffmpeg binary supports *filter_name*."""
    try:
        proc = subprocess.run(
            ["ffmpeg", "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return re.search(rf"\b{re.escape(filter_name)}\b", proc.stdout or "") is not None
    except Exception:
        return False


def stamp_grid_badges(
    sheet_path: Path,
    *,
    columns: int,
    rows: int,
    tile_width: int,
    tile_height: int,
    labels: list[str],
    margin: int = 0,
    padding: int = 0,
) -> None:
    """Stamp crisp yellow-on-black tile labels with Pillow when FFmpeg lacks drawtext."""
    from PIL import Image, ImageDraw, ImageFont

    with Image.open(sheet_path) as raw_img:
        img = raw_img.convert("RGB")
    draw = ImageDraw.Draw(img, "RGBA")
    font = ImageFont.load_default()
    step_x = tile_width + padding
    step_y = tile_height + padding
    for idx, label in enumerate(labels):
        col = idx % columns
        row = idx // columns
        if row >= rows:
            break
        x = margin + col * step_x + 8
        y = margin + row * step_y + 8
        if x >= img.width or y >= img.height:
            continue
        bbox = draw.textbbox((x, y), label, font=font)
        draw.rectangle([bbox[0] - 3, bbox[1] - 2, bbox[2] + 3, bbox[3] + 2], fill=(0, 0, 0, 175))
        draw.text((x, y), label, fill=(255, 255, 0, 255), font=font)
    img.save(sheet_path)


def _escape_filter_path(path: Path) -> str:
    """Escape a filesystem path for FFmpeg filtergraph arguments."""
    s = str(path).replace("\\", "/")
    s = s.replace(":", "\\:")
    s = s.replace("'", "\\'")
    return s


def _parse_loudnorm_json(stderr_text: str) -> dict[str, Any]:
    """Extract the JSON measurement block emitted by FFmpeg loudnorm Pass 1."""
    if not stderr_text:
        raise ValueError("FFmpeg loudnorm Pass 1 produced no stderr output")
    # Locate the last JSON object in stderr (loudnorm prints it at the end).
    matches = list(re.finditer(r"\{[^{}]*\}", stderr_text, re.DOTALL))
    for match in reversed(matches):
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict) and (
            "input_i" in parsed or "measured_I" in parsed
        ):
            return parsed
    raise ValueError(
        "Could not parse loudnorm JSON measurements from FFmpeg stderr: "
        + stderr_text[-400:]
    )


def _to_float_or_str(val: Any) -> float | str:
    try:
        return float(val)
    except (TypeError, ValueError):
        return str(val)


class FfmpegMastering(BaseTool):
    name = "ffmpeg_mastering"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "video_post"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["cmd:ffmpeg"]
    install_instructions = (
        "Install FFmpeg: https://ffmpeg.org/download.html\n"
        "macOS: brew install ffmpeg\n"
        "Linux: sudo apt-get install -y ffmpeg"
    )
    agent_skills = ["ffmpeg", "motion-graphics"]

    capabilities = [
        "master_audio",
        "contact_sheet_5x4",
        "normalized_xfade",
        "prores_alpha_overlay",
        "burn_ass_karaoke",
        "pipe_raw_rgba_to_mp4",
    ]

    best_for = [
        "Broadcast audio mastering (2-pass EBU R128 loudnorm + BGM sidechain ducking)",
        "20-tile 5x4 visual QA contact sheets with frame & timecode stamps",
        "Normalized multi-clip xfade transitions across heterogeneous clips",
        "ProRes 4444 alpha compositing and ASS karaoke subtitle burn-in",
        "Zero-disk raw RGBA frame piping from Python/NumPy into MP4",
    ]
    not_good_for = [
        "Full React/HTML scene composition (use video_compose with remotion/hyperframes/motion_canvas)",
    ]

    input_schema = {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": [
                    "master_audio",
                    "contact_sheet_5x4",
                    "normalized_xfade",
                    "prores_alpha_overlay",
                    "burn_ass_karaoke",
                    "pipe_raw_rgba_to_mp4",
                ],
            },
            "input_path": {"type": "string"},
            "output_path": {"type": "string"},
            "voiceover_path": {"type": "string"},
            "bgm_path": {"type": "string"},
            "video_path": {"type": "string"},
            "clips": {"type": "array", "items": {"type": "string"}},
            "clip_a": {"type": "string"},
            "clip_b": {"type": "string"},
            "transition": {"type": "string", "default": "smoothleft"},
            "duration": {"type": "number", "default": 0.5},
            "offset": {"type": "number"},
            "fps": {"type": "integer", "default": 60},
            "width": {"type": "integer", "default": 1920},
            "height": {"type": "integer", "default": 1080},
            "base_path": {"type": "string"},
            "overlay_path": {"type": "string"},
            "start_seconds": {"type": "number", "default": 0.0},
            "x": {"type": "integer", "default": 0},
            "y": {"type": "integer", "default": 0},
            "ass_path": {"type": "string"},
            "fonts_dir": {"type": "string"},
            "crf": {"type": "integer", "default": 16},
            "preset": {"type": "string", "default": "medium"},
            "raw_rgba_path": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=4, ram_mb=2048, vram_mb=0, disk_mb=2000, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=1, retryable_errors=["FFmpeg error"])
    resume_support = ResumeSupport.FROM_START
    idempotency_key_fields = ["operation", "input_path", "voiceover_path", "output_path"]
    side_effects = ["writes mastered video, audio, or PNG output to output_path"]
    user_visible_verification = [
        "Inspect output audio loudness, contact sheet tiles, or rendered MP4",
    ]

    # ------------------------------------------------------------------
    # BaseTool execution dispatcher
    # ------------------------------------------------------------------

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        operation = inputs.get("operation")
        if not operation:
            return ToolResult(success=False, error="operation is required")
        start = time.time()
        try:
            if operation == "master_audio":
                data = self.master_audio(inputs)
            elif operation == "contact_sheet_5x4":
                data = self.contact_sheet_5x4(inputs)
            elif operation == "normalized_xfade":
                data = self.normalized_xfade(inputs)
            elif operation == "prores_alpha_overlay":
                data = self.prores_alpha_overlay(inputs)
            elif operation == "burn_ass_karaoke":
                data = self.burn_ass_karaoke(inputs)
            elif operation == "pipe_raw_rgba_to_mp4":
                data = self._pipe_from_inputs(inputs)
            else:
                return ToolResult(success=False, error=f"Unknown operation: {operation}")
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))

        out_path = data.get("output_path")
        artifacts = [str(out_path)] if out_path else []
        return ToolResult(
            success=True,
            data=data,
            artifacts=artifacts,
            duration_seconds=round(time.time() - start, 2),
        )

    # ------------------------------------------------------------------
    # FFmpeg helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _run_ffmpeg(cmd: list[str], *, timeout: int = 600) -> subprocess.CompletedProcess[str]:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"FFmpeg failed (exit {proc.returncode}): {(proc.stderr or '')[-1200:]}"
            )
        return proc

    @staticmethod
    def _probe_media(path: Path) -> dict[str, Any]:
        cmd = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type",
            "-of",
            "json",
            str(path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
        if proc.returncode != 0:
            return {"duration": None, "has_audio": False}
        try:
            payload = json.loads(proc.stdout or "{}")
        except json.JSONDecodeError:
            return {"duration": None, "has_audio": False}
        duration_raw = (payload.get("format") or {}).get("duration")
        try:
            duration = float(duration_raw) if duration_raw is not None else None
        except (TypeError, ValueError):
            duration = None
        streams = payload.get("streams") or []
        has_audio = any(s.get("codec_type") == "audio" for s in streams)
        return {"duration": duration, "has_audio": has_audio}

    # ------------------------------------------------------------------
    # 1. Two-pass linear EBU R128 + BGM sidechain ducking
    # ------------------------------------------------------------------

    def master_audio(
        self,
        voiceover_path: str | Path | dict[str, Any] | None = None,
        *,
        bgm_path: Optional[str | Path] = None,
        output_path: Optional[str | Path] = None,
        video_path: Optional[str | Path] = None,
        target_i: float = -14.0,
        target_tp: float = -1.5,
        target_lra: float = 7.0,
        bgm_volume_db: float = -14.0,
        sidechain_threshold: float = 0.02,
        sidechain_ratio: float = 8,
        sidechain_attack: float = 15,
        sidechain_release: float = 350,
        limiter_limit: float = 0.95,
    ) -> dict[str, Any]:
        """Run 2-pass linear EBU R128 normalization with optional BGM sidechain ducking."""
        if isinstance(voiceover_path, dict):
            opts = voiceover_path
            vo_raw = opts.get("voiceover_path") or opts.get("input_path")
            bgm_path = opts.get("bgm_path", bgm_path)
            output_path = opts.get("output_path", output_path)
            video_path = opts.get("video_path", video_path)
            target_i = float(opts.get("target_i", target_i))
            target_tp = float(opts.get("target_tp", target_tp))
            target_lra = float(opts.get("target_lra", target_lra))
            bgm_volume_db = float(opts.get("bgm_volume_db", bgm_volume_db))
            sidechain_threshold = float(opts.get("sidechain_threshold", sidechain_threshold))
            sidechain_ratio = float(opts.get("sidechain_ratio", sidechain_ratio))
            sidechain_attack = float(opts.get("sidechain_attack", sidechain_attack))
            sidechain_release = float(opts.get("sidechain_release", sidechain_release))
            limiter_limit = float(opts.get("limiter_limit", limiter_limit))
        else:
            vo_raw = voiceover_path

        if not vo_raw:
            raise ValueError("voiceover_path (or input_path) is required for master_audio")
        vo = Path(vo_raw)
        if not vo.exists():
            raise FileNotFoundError(f"Voiceover file not found: {vo}")

        bgm = Path(bgm_path) if bgm_path else None
        if bgm is not None and not bgm.exists():
            raise FileNotFoundError(f"BGM file not found: {bgm}")

        vid = Path(video_path) if video_path else None
        if vid is not None and not vid.exists():
            raise FileNotFoundError(f"Video file not found: {vid}")

        if output_path is None:
            default_ext = vid.suffix if vid is not None else ".wav"
            out_path = vo.with_name(f"{vo.stem}_mastered{default_ext}")
        else:
            out_path = Path(output_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        # Pass 1: measure true integrated loudness, true peak, LRA, threshold, offset
        pass1_af = f"loudnorm=I={target_i:g}:TP={target_tp:g}:LRA={target_lra:g}:print_format=json"
        pass1_cmd = [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(vo),
            "-af",
            pass1_af,
            "-f",
            "null",
            "-",
        ]
        pass1_proc = self._run_ffmpeg(pass1_cmd)
        stats = _parse_loudnorm_json(pass1_proc.stderr)

        m_i = stats.get("input_i", stats.get("measured_I"))
        m_tp = stats.get("input_tp", stats.get("measured_TP"))
        m_lra = stats.get("input_lra", stats.get("measured_LRA"))
        m_thresh = stats.get("input_thresh", stats.get("measured_thresh"))
        offset = stats.get("target_offset", stats.get("offset", "0.0"))

        pass2_loudnorm = (
            f"loudnorm=I={target_i:g}:TP={target_tp:g}:LRA={target_lra:g}"
            f":measured_I={m_i}:measured_TP={m_tp}:measured_LRA={m_lra}"
            f":measured_thresh={m_thresh}:offset={offset}:linear=true"
        )

        # Build Pass 2 command
        is_wav_out = out_path.suffix.lower() == ".wav"
        audio_encode_flags = (
            ["-ar", "48000", "-ac", "2", "-acodec", "pcm_s16le"]
            if is_wav_out
            else ["-c:a", "aac", "-b:a", "256k", "-ar", "48000"]
        )

        sidechain_filter = (
            f"sidechaincompress=threshold={sidechain_threshold:g}"
            f":ratio={sidechain_ratio:g}:attack={sidechain_attack:g}"
            f":release={sidechain_release:g}:makeup=1"
        )
        limiter_filter = f"alimiter=limit={limiter_limit:g}"

        if vid is not None and bgm is not None:
            fc = (
                f"[1:a]{pass2_loudnorm},aresample=48000,asplit=2[vo_mix][vo_sc];"
                f"[2:a]volume={bgm_volume_db:g}dB,aresample=48000[bgm_base];"
                f"[bgm_base][vo_sc]{sidechain_filter}[bgm_ducked];"
                f"[vo_mix][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
                f"{limiter_filter}[aout]"
            )
            pass2_cmd = [
                "ffmpeg", "-y",
                "-i", str(vid),
                "-i", str(vo),
                "-i", str(bgm),
                "-filter_complex", fc,
                "-map", "0:v",
                "-map", "[aout]",
                "-c:v", "copy",
                *audio_encode_flags,
                str(out_path),
            ]
        elif bgm is not None:
            fc = (
                f"[0:a]{pass2_loudnorm},aresample=48000,asplit=2[vo_mix][vo_sc];"
                f"[1:a]volume={bgm_volume_db:g}dB,aresample=48000[bgm_base];"
                f"[bgm_base][vo_sc]{sidechain_filter}[bgm_ducked];"
                f"[vo_mix][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
                f"{limiter_filter}[aout]"
            )
            pass2_cmd = [
                "ffmpeg", "-y",
                "-i", str(vo),
                "-i", str(bgm),
                "-filter_complex", fc,
                "-map", "[aout]",
                *audio_encode_flags,
                str(out_path),
            ]
        elif vid is not None:
            fc = f"[1:a]{pass2_loudnorm},{limiter_filter}[aout]"
            pass2_cmd = [
                "ffmpeg", "-y",
                "-i", str(vid),
                "-i", str(vo),
                "-filter_complex", fc,
                "-map", "0:v",
                "-map", "[aout]",
                "-c:v", "copy",
                *audio_encode_flags,
                str(out_path),
            ]
        else:
            pass2_cmd = [
                "ffmpeg", "-y",
                "-i", str(vo),
                "-af", f"{pass2_loudnorm},{limiter_filter}",
                *audio_encode_flags,
                str(out_path),
            ]

        self._run_ffmpeg(pass2_cmd)

        # Measure actual mastered output loudness so callers receive output telemetry
        verify_cmd = [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(out_path),
            "-af",
            pass1_af,
            "-f",
            "null",
            "-",
        ]
        verify_proc = self._run_ffmpeg(verify_cmd)
        out_stats = _parse_loudnorm_json(verify_proc.stderr)
        out_i = out_stats.get("input_i", out_stats.get("measured_I", m_i))
        out_tp = out_stats.get("input_tp", out_stats.get("measured_TP", m_tp))
        out_lra = out_stats.get("input_lra", out_stats.get("measured_LRA", m_lra))
        out_thresh = out_stats.get("input_thresh", out_stats.get("measured_thresh", m_thresh))

        return {
            "output_path": str(out_path),
            "measured_i": _to_float_or_str(out_i),
            "measured_tp": _to_float_or_str(out_tp),
            "measured_lra": _to_float_or_str(out_lra),
            "measured_thresh": _to_float_or_str(out_thresh),
            "input_i": _to_float_or_str(m_i),
            "offset": _to_float_or_str(offset),
        }

    # ------------------------------------------------------------------
    # 2. 5x4 QA contact sheet
    # ------------------------------------------------------------------

    def contact_sheet_5x4(
        self,
        input_path: str | Path | dict[str, Any] | None = None,
        *,
        output_path: Optional[str | Path] = None,
        fps: float = 2,
        width: int = 320,
        height: int = 180,
        columns: int = 5,
        rows: int = 4,
    ) -> dict[str, Any]:
        """Generate a 20-tile 5x4 QA contact sheet PNG with frame and timecode stamps."""
        if isinstance(input_path, dict):
            opts = input_path
            in_raw = opts.get("input_path") or opts.get("video_path")
            output_path = opts.get("output_path", output_path)
            fps = float(opts.get("fps", fps))
            width = int(opts.get("width", width))
            height = int(opts.get("height", height))
            columns = int(opts.get("columns", columns))
            rows = int(opts.get("rows", rows))
        else:
            in_raw = input_path

        if not in_raw:
            raise ValueError("input_path is required for contact_sheet_5x4")
        in_p = Path(in_raw)
        if not in_p.exists():
            raise FileNotFoundError(f"Input video not found: {in_p}")

        out_p = Path(output_path) if output_path else in_p.with_name(f"{in_p.stem}_contact_sheet_5x4.png")
        out_p.parent.mkdir(parents=True, exist_ok=True)

        fps_str = f"{fps:g}"
        has_drawtext = ffmpeg_has_filter("drawtext")
        if has_drawtext:
            vf = (
                f"fps={fps_str},scale={width}:{height},"
                r"drawtext=text='f=%{n} t=%{pts\:hms}':x=8:y=8:fontsize=14:fontcolor=yellow:box=1:boxcolor=black@0.65,"
                f"tile={columns}x{rows}"
            )
        else:
            # macOS Homebrew core ffmpeg is built without libfreetype/drawtext.
            vf = f"fps={fps_str},scale={width}:{height},tile={columns}x{rows}"
        cmd = [
            "ffmpeg", "-y",
            "-i", str(in_p),
            "-vf", vf,
            "-frames:v", "1",
            str(out_p),
        ]
        self._run_ffmpeg(cmd)
        if not has_drawtext:
            labels = []
            for idx in range(columns * rows):
                sec = idx / fps if fps > 0 else 0.0
                mins, rem = divmod(sec, 60.0)
                labels.append(f"f={idx} t={int(mins):02d}:{rem:05.2f}")
            stamp_grid_badges(
                out_p,
                columns=columns,
                rows=rows,
                tile_width=width,
                tile_height=height,
                labels=labels,
            )
        return {
            "output_path": str(out_p),
            "tiles": f"{columns}x{rows}",
            "tile_count": columns * rows,
            "tile_width": width,
            "tile_height": height,
        }

    # ------------------------------------------------------------------
    # 3. Normalized multi-clip xfade
    # ------------------------------------------------------------------

    def normalized_xfade(
        self,
        clips: list[str | Path] | dict[str, Any] | None = None,
        *,
        output_path: Optional[str | Path] = None,
        transition: str = "smoothleft",
        duration: float = 0.5,
        offset: Optional[float] = None,
        fps: int = 60,
        width: int = 1920,
        height: int = 1080,
        crf: int = 16,
    ) -> dict[str, Any]:
        """Normalize FPS/scale/SAR/pix_fmt/timebase across inputs and join with xfade."""
        if isinstance(clips, dict):
            opts = clips
            raw_clips = opts.get("clips")
            if not raw_clips and opts.get("clip_a") and opts.get("clip_b"):
                raw_clips = [opts["clip_a"], opts["clip_b"]]
            output_path = opts.get("output_path", output_path)
            transition = str(opts.get("transition", transition))
            duration = float(opts.get("duration", duration))
            offset = opts.get("offset", offset)
            fps = int(opts.get("fps", fps))
            width = int(opts.get("width", width))
            height = int(opts.get("height", height))
            crf = int(opts.get("crf", crf))
        else:
            raw_clips = clips

        if not raw_clips or len(raw_clips) < 2:
            raise ValueError("At least 2 clips are required for normalized_xfade")

        clip_paths = [Path(c) for c in raw_clips]
        for p in clip_paths:
            if not p.exists():
                raise FileNotFoundError(f"Clip not found: {p}")

        out_p = Path(output_path) if output_path else clip_paths[0].with_name(f"{clip_paths[0].stem}_xfade.mp4")
        out_p.parent.mkdir(parents=True, exist_ok=True)

        probes = [self._probe_media(p) for p in clip_paths]
        all_have_audio = all(pr["has_audio"] for pr in probes)

        filter_parts: list[str] = []
        for idx in range(len(clip_paths)):
            filter_parts.append(
                f"[{idx}:v]fps={fps},scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,settb=AVTB[v{idx}]"
            )

        # Chain xfade across all video branches
        prev_v = "v0"
        # Cumulative timeline duration before the next xfade starts
        first_dur = probes[0]["duration"]
        if offset is not None and len(clip_paths) == 2:
            cur_offset = float(offset)
        else:
            cur_offset = max(0.0, (first_dur if first_dur is not None else 5.0) - duration)

        for idx in range(1, len(clip_paths)):
            out_label = "vout" if idx == len(clip_paths) - 1 else f"vx{idx}"
            filter_parts.append(
                f"[{prev_v}][v{idx}]xfade=transition={transition}:duration={duration:g}:offset={cur_offset:g}[{out_label}]"
            )
            prev_v = out_label
            if idx < len(clip_paths) - 1:
                next_dur = probes[idx]["duration"]
                cur_offset += max(0.0, (next_dur if next_dur is not None else 5.0) - duration)

        maps = ["-map", "[vout]"]
        if all_have_audio:
            prev_a = "0:a"
            for idx in range(1, len(clip_paths)):
                out_a = "aout" if idx == len(clip_paths) - 1 else f"ax{idx}"
                filter_parts.append(
                    f"[{prev_a}][{idx}:a]acrossfade=d={duration:g}:c1=tri:c2=tri[{out_a}]"
                )
                prev_a = out_a
            maps.extend(["-map", "[aout]"])

        cmd = ["ffmpeg", "-y"]
        for p in clip_paths:
            cmd.extend(["-i", str(p)])
        cmd.extend([
            "-filter_complex", ";".join(filter_parts),
            *maps,
            "-c:v", "libx264",
            "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
        ])
        if all_have_audio:
            cmd.extend(["-c:a", "aac", "-b:a", "192k"])
        cmd.append(str(out_p))

        self._run_ffmpeg(cmd)
        return {
            "output_path": str(out_p),
            "clip_count": len(clip_paths),
            "transition": transition,
            "duration": duration,
            "has_audio": all_have_audio,
        }

    # ------------------------------------------------------------------
    # 4. ProRes 4444 alpha overlay compositing
    # ------------------------------------------------------------------

    def prores_alpha_overlay(
        self,
        base_path: str | Path | dict[str, Any] | None = None,
        *,
        overlay_path: Optional[str | Path] = None,
        output_path: Optional[str | Path] = None,
        start_seconds: float = 0.0,
        x: int = 0,
        y: int = 0,
        eof_action: str = "pass",
        shortest: int = 0,
        crf: int = 16,
    ) -> dict[str, Any]:
        """Composite a transparent ProRes 4444 / RGBA overlay onto a base video."""
        if isinstance(base_path, dict):
            opts = base_path
            base_raw = opts.get("base_path") or opts.get("input_path")
            overlay_path = opts.get("overlay_path", overlay_path)
            output_path = opts.get("output_path", output_path)
            start_seconds = float(opts.get("start_seconds", start_seconds))
            x = int(opts.get("x", x))
            y = int(opts.get("y", y))
            eof_action = str(opts.get("eof_action", eof_action))
            shortest = int(opts.get("shortest", shortest))
            crf = int(opts.get("crf", crf))
        else:
            base_raw = base_path

        if not base_raw:
            raise ValueError("base_path (or input_path) is required for prores_alpha_overlay")
        if not overlay_path:
            raise ValueError("overlay_path is required for prores_alpha_overlay")

        base_p = Path(base_raw)
        ovl_p = Path(overlay_path)
        if not base_p.exists():
            raise FileNotFoundError(f"Base video not found: {base_p}")
        if not ovl_p.exists():
            raise FileNotFoundError(f"Overlay file not found: {ovl_p}")

        out_p = Path(output_path) if output_path else base_p.with_name(f"{base_p.stem}_overlay.mp4")
        out_p.parent.mkdir(parents=True, exist_ok=True)

        fc = (
            f"[1:v]setpts=PTS-STARTPTS+{start_seconds:g}/TB[ovl];"
            f"[0:v][ovl]overlay=x={x}:y={y}:eof_action={eof_action}:shortest={shortest}[vout]"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", str(base_p),
            "-i", str(ovl_p),
            "-filter_complex", fc,
            "-map", "[vout]",
            "-map", "0:a?",
            "-c:v", "libx264",
            "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            "-movflags", "+faststart",
            str(out_p),
        ]
        self._run_ffmpeg(cmd)
        return {
            "output_path": str(out_p),
            "start_seconds": start_seconds,
            "x": x,
            "y": y,
        }

    # ------------------------------------------------------------------
    # 5. Burn ASS karaoke subtitles
    # ------------------------------------------------------------------

    def burn_ass_karaoke(
        self,
        input_path: str | Path | dict[str, Any] | None = None,
        *,
        ass_path: Optional[str | Path] = None,
        output_path: Optional[str | Path] = None,
        fonts_dir: Optional[str | Path] = None,
        crf: int = 16,
    ) -> dict[str, Any]:
        """Burn styled ASS karaoke captions (supporting \\k tags & custom fonts)."""
        if isinstance(input_path, dict):
            opts = input_path
            in_raw = opts.get("input_path") or opts.get("video_path")
            ass_path = opts.get("ass_path") or opts.get("subtitle_path") or ass_path
            output_path = opts.get("output_path", output_path)
            fonts_dir = opts.get("fonts_dir", fonts_dir)
            crf = int(opts.get("crf", crf))
        else:
            in_raw = input_path

        if not in_raw:
            raise ValueError("input_path is required for burn_ass_karaoke")
        if not ass_path:
            raise ValueError("ass_path is required for burn_ass_karaoke")

        in_p = Path(in_raw)
        ass_p = Path(ass_path)
        if not in_p.exists():
            raise FileNotFoundError(f"Input video not found: {in_p}")
        if not ass_p.exists():
            raise FileNotFoundError(f"ASS subtitle file not found: {ass_p}")

        out_p = Path(output_path) if output_path else in_p.with_name(f"{in_p.stem}_ass_karaoke.mp4")
        out_p.parent.mkdir(parents=True, exist_ok=True)

        vf = f"ass={_escape_filter_path(ass_p)}"
        if fonts_dir:
            vf += f":fontsdir={_escape_filter_path(Path(fonts_dir))}"

        cmd = [
            "ffmpeg", "-y",
            "-i", str(in_p),
            "-vf", vf,
            "-c:v", "libx264",
            "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            "-movflags", "+faststart",
            str(out_p),
        ]
        self._run_ffmpeg(cmd)
        return {
            "output_path": str(out_p),
            "ass_path": str(ass_p),
        }

    # ------------------------------------------------------------------
    # 6. Zero-disk stdin raw RGBA pipe helper
    # ------------------------------------------------------------------

    def _pipe_from_inputs(self, inputs: dict[str, Any]) -> dict[str, Any]:
        width = int(inputs.get("width", 1920))
        height = int(inputs.get("height", 1080))
        fps = int(inputs.get("fps", 60))
        output_path = inputs.get("output_path")
        if not output_path:
            raise ValueError("output_path is required for pipe_raw_rgba_to_mp4")

        frames = inputs.get("frames")
        if frames is None and inputs.get("raw_rgba_path"):
            raw_bytes = Path(inputs["raw_rgba_path"]).read_bytes()
            frame_size = width * height * 4
            if frame_size <= 0 or len(raw_bytes) % frame_size != 0:
                raise ValueError("raw_rgba_path byte size is not a multiple of width*height*4")
            frames = [
                raw_bytes[i : i + frame_size]
                for i in range(0, len(raw_bytes), frame_size)
            ]
        if frames is None:
            raise ValueError("frames (or raw_rgba_path) is required for pipe_raw_rgba_to_mp4")

        return self.pipe_raw_rgba_to_mp4(
            frames,
            width=width,
            height=height,
            fps=fps,
            output_path=output_path,
            crf=int(inputs.get("crf", 16)),
            preset=str(inputs.get("preset", "medium")),
            pix_fmt=str(inputs.get("pix_fmt", "yuv420p")),
        )

    def pipe_raw_rgba_to_mp4(
        self,
        frames: Iterable[bytes | bytearray | memoryview | Any],
        *,
        width: int = 1920,
        height: int = 1080,
        fps: int = 60,
        output_path: str | Path = "out/piped.mp4",
        crf: int = 16,
        preset: str = "medium",
        pix_fmt: str = "yuv420p",
    ) -> dict[str, Any]:
        """Stream raw uncompressed RGBA buffers into FFmpeg pipe:0 -> H.264 MP4."""
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        expected_bytes = int(width) * int(height) * 4

        cmd = [
            "ffmpeg", "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "rgba",
            "-s", f"{width}x{height}",
            "-r", str(fps),
            "-i", "pipe:0",
            "-c:v", "libx264",
            "-preset", preset,
            "-crf", str(crf),
            "-pix_fmt", pix_fmt,
            "-movflags", "+faststart",
            str(out_p),
        ]

        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        assert proc.stdin is not None

        frames_written = 0
        try:
            for frame in frames:
                buf = frame.tobytes() if hasattr(frame, "tobytes") else bytes(frame)
                if len(buf) != expected_bytes:
                    raise ValueError(
                        f"Frame {frames_written} has {len(buf)} bytes, expected {expected_bytes} ({width}x{height}x4)"
                    )
                proc.stdin.write(buf)
                frames_written += 1
        finally:
            try:
                proc.stdin.close()
            except Exception:
                pass
            proc.stdin = None

        stderr_bytes = proc.stderr.read() if proc.stderr is not None else b""
        proc.wait()
        if proc.returncode != 0:
            err_tail = (stderr_bytes or b"").decode("utf-8", errors="replace")[-1200:]
            raise RuntimeError(f"FFmpeg rgba pipe failed (exit {proc.returncode}): {err_tail}")
        if frames_written == 0:
            raise ValueError("No frames were written to pipe_raw_rgba_to_mp4")

        return {
            "output_path": str(out_p),
            "frames_written": frames_written,
            "width": width,
            "height": height,
            "fps": fps,
        }
