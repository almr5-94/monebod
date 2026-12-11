"""Multi-speaker podcast episode assembly, EBU R128 -14 LUFS mastering, ID3 chapters & RSS 2.0 feed.

Features:
- Multi-speaker turn assembly with configurable inter-turn silence padding and per-speaker gain
- Two-pass EBU R128 loudness normalization targeting ``-14 LUFS`` (WAV PCM16 + MP3)
- ID3v2.3 ``CHAP`` chapter metadata embedding via FFmpeg ``FFMETADATA1`` + JSON chapters sidecar
- Valid RSS 2.0 + iTunes / Podcasting 2.0 XML feed generator
"""

from __future__ import annotations

import email.utils
import json
import re
import subprocess
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

ITUNES_NS = "http://www.itunes.com/dtds/podcast-1.0.dtd"
PODCAST_NS = "https://podcastindex.org/namespace/1.0"
DEFAULT_TARGET_LUFS = -14.0
DEFAULT_LRA = 11.0
DEFAULT_TRUE_PEAK = -1.5


def _probe_duration_seconds(audio_path: Path) -> float:
    """Return duration of an audio file in seconds via ffprobe."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(audio_path),
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    data = json.loads(proc.stdout)
    return max(0.0, float(data.get("format", {}).get("duration", 0.0) or 0.0))


def _escape_ffmetadata(value: str) -> str:
    """Escape special FFMETADATA1 characters (``=``, ``;``, ``#``, ``\\``, newline)."""
    out = value.replace("\\", "\\\\")
    for ch in ("=", ";", "#"):
        out = out.replace(ch, f"\\{ch}")
    return out.replace("\n", "\\\n")


def _build_ffmetadata(
    *,
    title: str,
    artist: str,
    album: str,
    chapters: list[dict[str, Any]],
) -> str:
    """Build an ``FFMETADATA1`` text document with global ID3 tags and ``[CHAPTER]`` entries."""
    lines = [
        ";FFMETADATA1",
        f"title={_escape_ffmetadata(title)}",
        f"artist={_escape_ffmetadata(artist)}",
        f"album={_escape_ffmetadata(album)}",
        "",
    ]
    for ch in chapters:
        start_ms = int(round(float(ch.get("start_seconds", 0.0)) * 1000.0))
        end_ms = int(round(float(ch.get("end_seconds", start_ms / 1000.0 + 1.0)) * 1000.0))
        if end_ms <= start_ms:
            end_ms = start_ms + 1
        ch_title = str(ch.get("title") or ch.get("label") or "Chapter")
        lines.extend(
            [
                "[CHAPTER]",
                "TIMEBASE=1/1000",
                f"START={start_ms}",
                f"END={end_ms}",
                f"title={_escape_ffmetadata(ch_title)}",
                "",
            ]
        )
    return "\n".join(lines)


def _measure_ebur128_lufs(audio_path: Path) -> float | None:
    """Measure integrated loudness (LUFS) of an audio file via FFmpeg ``ebur128``."""
    proc = subprocess.run(
        [
            "ffmpeg",
            "-i",
            str(audio_path),
            "-af",
            "ebur128=framelog=quiet",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    matches = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", proc.stderr or "")
    if matches:
        return float(matches[-1])
    return None


def _loudnorm_to_wav(
    in_wav: Path,
    out_wav: Path,
    *,
    target_lufs: float = DEFAULT_TARGET_LUFS,
    lra: float = DEFAULT_LRA,
    true_peak: float = DEFAULT_TRUE_PEAK,
) -> dict[str, Any]:
    """Normalize *in_wav* to *target_lufs* EBU R128 and write 48 kHz stereo PCM16 *out_wav*."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    base_filter = f"loudnorm=I={target_lufs}:LRA={lra}:TP={true_peak}"

    # Pass 1: measure loudnorm stats
    pass1 = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(in_wav),
            "-af",
            f"{base_filter}:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )

    measured: dict[str, Any] = {}
    stderr = pass1.stderr or ""
    json_match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr, re.DOTALL)
    if json_match:
        try:
            measured = json.loads(json_match.group(0))
        except json.JSONDecodeError:
            measured = {}

    use_two_pass = (
        measured
        and all(
            k in measured
            for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
        )
        and all(
            str(measured[k]).lstrip("-").replace(".", "", 1).isdigit()
            for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
        )
    )

    if use_two_pass:
        af = (
            f"{base_filter}:"
            f"measured_I={measured['input_i']}:"
            f"measured_TP={measured['input_tp']}:"
            f"measured_LRA={measured['input_lra']}:"
            f"measured_thresh={measured['input_thresh']}:"
            f"offset={measured['target_offset']}:"
            f"linear=true:print_format=summary"
        )
    else:
        af = base_filter

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(in_wav),
            "-af",
            af,
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=180,
    )

    integrated = _measure_ebur128_lufs(out_wav)
    return {
        "target_lufs": target_lufs,
        "integrated_lufs": integrated,
        "two_pass": bool(use_two_pass),
    }


def _format_itunes_duration(seconds: float) -> str:
    """Format seconds as ``HH:MM:SS`` for ``<itunes:duration>``."""
    total = max(0, int(round(seconds)))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def generate_rss_feed(
    *,
    show_title: str,
    show_link: str,
    show_description: str,
    episodes: list[dict[str, Any]],
    language: str = "en",
    author: str = "",
    email_addr: str = "",
    category: str = "Technology",
    explicit: bool = False,
    artwork_url: str = "",
    output_path: Path | None = None,
) -> str:
    """Generate an RSS 2.0 + iTunes / Podcasting 2.0 XML podcast feed."""
    ET.register_namespace("itunes", ITUNES_NS)
    ET.register_namespace("podcast", PODCAST_NS)

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = show_title
    ET.SubElement(channel, "link").text = show_link
    ET.SubElement(channel, "description").text = show_description
    ET.SubElement(channel, "language").text = language
    ET.SubElement(channel, "lastBuildDate").text = email.utils.format_datetime(
        datetime.now(timezone.utc)
    )

    if author:
        ET.SubElement(channel, f"{{{ITUNES_NS}}}author").text = author
    ET.SubElement(channel, f"{{{ITUNES_NS}}}explicit").text = "true" if explicit else "false"
    if category:
        ET.SubElement(channel, f"{{{ITUNES_NS}}}category", {"text": category})
    if artwork_url:
        ET.SubElement(channel, f"{{{ITUNES_NS}}}image", {"href": artwork_url})
    if email_addr:
        owner = ET.SubElement(channel, f"{{{ITUNES_NS}}}owner")
        if author:
            ET.SubElement(owner, f"{{{ITUNES_NS}}}name").text = author
        ET.SubElement(owner, f"{{{ITUNES_NS}}}email").text = email_addr

    for ep in episodes:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = str(ep.get("title", "Episode"))
        ET.SubElement(item, "description").text = str(ep.get("description", ""))
        ET.SubElement(item, "guid", {"isPermaLink": "false"}).text = str(
            ep.get("guid") or uuid.uuid4()
        )
        pub_date = ep.get("pub_date") or email.utils.format_datetime(datetime.now(timezone.utc))
        ET.SubElement(item, "pubDate").text = str(pub_date)

        enclosure_url = str(ep.get("enclosure_url") or "")
        enclosure_bytes = int(ep.get("length_bytes", 0) or 0)
        enclosure_type = str(ep.get("mime_type") or "audio/mpeg")
        ET.SubElement(
            item,
            "enclosure",
            {
                "url": enclosure_url,
                "length": str(enclosure_bytes),
                "type": enclosure_type,
            },
        )
        if ep.get("duration_seconds") is not None:
            ET.SubElement(item, f"{{{ITUNES_NS}}}duration").text = _format_itunes_duration(
                float(ep["duration_seconds"])
            )
        if ep.get("episode_number") is not None:
            ET.SubElement(item, f"{{{ITUNES_NS}}}episode").text = str(ep["episode_number"])
        if ep.get("season_number") is not None:
            ET.SubElement(item, f"{{{ITUNES_NS}}}season").text = str(ep["season_number"])
        ET.SubElement(item, f"{{{ITUNES_NS}}}explicit").text = (
            "true" if ep.get("explicit", explicit) else "false"
        )
        if ep.get("chapters_url"):
            ET.SubElement(
                item,
                f"{{{PODCAST_NS}}}chapters",
                {"url": str(ep["chapters_url"]), "type": "application/json+chapters"},
            )

    ET.indent(rss, space="  ")
    xml_text = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
        rss, encoding="unicode"
    ) + "\n"
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(xml_text, encoding="utf-8")
    return xml_text


class PodcastMaster(BaseTool):
    name = "podcast_master"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "audio_processing"
    provider = "ffmpeg"
    stability = ToolStability.PRODUCTION
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["cmd:ffmpeg", "cmd:ffprobe"]
    install_instructions = "Install FFmpeg (with libmp3lame) and ffprobe."
    agent_skills = ["ffmpeg", "text-to-speech"]
    capabilities = [
        "podcast_assembly",
        "loudness_mastering_r128",
        "id3_chapters",
        "rss_podcast_feed",
    ]
    best_for = [
        "assembling multi-speaker podcast episodes normalized to -14 LUFS",
        "generating MP3 with embedded ID3 chapter markers and RSS 2.0 podcast XML",
    ]

    input_schema = {
        "type": "object",
        "required": ["output_dir"],
        "properties": {
            "output_dir": {
                "type": "string",
                "description": "Directory for master WAV, MP3, chapters.json, and feed.xml.",
            },
            "segments": {
                "type": "array",
                "description": "Ordered speaker turns [{path, speaker, title, pause_ms, gain_db}].",
                "items": {"type": "object"},
            },
            "audio_paths": {
                "type": "array",
                "description": "Shorthand list of audio file paths if segments is omitted.",
                "items": {"type": "string"},
            },
            "intro_path": {"type": "string"},
            "outro_path": {"type": "string"},
            "gap_ms": {"type": "integer", "default": 250},
            "episode_stem": {"type": "string", "default": "episode_master"},
            "episode_title": {"type": "string", "default": "Untitled Episode"},
            "episode_description": {"type": "string", "default": ""},
            "episode_number": {"type": "integer"},
            "season_number": {"type": "integer"},
            "show_title": {"type": "string", "default": "Monebod Podcast"},
            "show_link": {"type": "string", "default": "https://example.com/podcast"},
            "show_description": {"type": "string", "default": "Automated podcast feed."},
            "author": {"type": "string", "default": ""},
            "email": {"type": "string", "default": ""},
            "language": {"type": "string", "default": "en"},
            "category": {"type": "string", "default": "Technology"},
            "explicit": {"type": "boolean", "default": False},
            "artwork_url": {"type": "string", "default": ""},
            "base_media_url": {"type": "string", "default": "https://example.com/media"},
            "target_lufs": {"type": "number", "default": DEFAULT_TARGET_LUFS},
            "mp3_bitrate": {"type": "string", "default": "192k"},
            "chapters": {
                "type": "array",
                "description": "Optional explicit chapters [{title, start_seconds, end_seconds?}].",
                "items": {"type": "object"},
            },
            "existing_episodes": {
                "type": "array",
                "description": "Optional prior RSS episode dicts to include in feed.xml.",
                "items": {"type": "object"},
            },
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=512, vram_mb=0, disk_mb=500, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = ["output_dir", "episode_stem", "episode_title", "target_lufs"]
    side_effects = ["writes master WAV, MP3, chapters JSON, and RSS 2.0 XML to output_dir"]

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def _normalize_segment_inputs(self, inputs: dict[str, Any]) -> list[dict[str, Any]]:
        raw_segments = list(inputs.get("segments") or [])
        if not raw_segments and inputs.get("audio_paths"):
            raw_segments = [{"path": p} for p in inputs["audio_paths"]]

        items: list[dict[str, Any]] = []
        if inputs.get("intro_path"):
            items.append(
                {
                    "path": inputs["intro_path"],
                    "speaker": "Intro",
                    "title": "Intro",
                    "pause_ms": int(inputs.get("gap_ms", 250)),
                    "gain_db": 0.0,
                }
            )
        for idx, seg in enumerate(raw_segments):
            path_val = seg.get("path") or seg.get("audio_path")
            if not path_val:
                raise ValueError(f"Segment {idx} is missing 'path'")
            items.append(
                {
                    "path": str(path_val),
                    "speaker": seg.get("speaker"),
                    "title": seg.get("title") or seg.get("chapter_title"),
                    "pause_ms": int(seg.get("pause_ms", seg.get("gap_ms", inputs.get("gap_ms", 250)))),
                    "gain_db": float(seg.get("gain_db", 0.0)),
                }
            )
        if inputs.get("outro_path"):
            items.append(
                {
                    "path": inputs["outro_path"],
                    "speaker": "Outro",
                    "title": "Outro",
                    "pause_ms": 0,
                    "gain_db": 0.0,
                }
            )
        return items

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        out_dir = Path(inputs.get("output_dir") or ".")
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = str(inputs.get("episode_stem") or "episode_master")
        master_wav = Path(inputs.get("output_wav_path") or (out_dir / f"{stem}.wav"))
        master_mp3 = Path(inputs.get("output_mp3_path") or (out_dir / f"{stem}.mp3"))
        rss_path = Path(inputs.get("rss_path") or (out_dir / "feed.xml"))
        chapters_json_path = out_dir / f"{stem}_chapters.json"

        try:
            segments = self._normalize_segment_inputs(inputs)
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))
        if not segments:
            return ToolResult(success=False, error="At least one segment or audio_path is required")

        for seg in segments:
            if not Path(seg["path"]).is_file():
                return ToolResult(success=False, error=f"Segment audio not found: {seg['path']}")

        start = time.time()
        target_lufs = float(inputs.get("target_lufs", DEFAULT_TARGET_LUFS))
        lra = float(inputs.get("lra", DEFAULT_LRA))
        true_peak = float(inputs.get("true_peak", DEFAULT_TRUE_PEAK))
        mp3_bitrate = str(inputs.get("mp3_bitrate", "192k"))

        try:
            with tempfile.TemporaryDirectory() as tmp_dir:
                tmp = Path(tmp_dir)
                concat_entries: list[str] = []
                timeline_cursor = 0.0
                auto_chapters: list[dict[str, Any]] = []
                assembled_segments: list[dict[str, Any]] = []

                for idx, seg in enumerate(segments):
                    src_path = Path(seg["path"])
                    norm_seg = tmp / f"seg_{idx:04d}.wav"
                    af_parts = []
                    if abs(seg["gain_db"]) > 1e-6:
                        af_parts.append(f"volume={seg['gain_db']}dB")
                    cmd = ["ffmpeg", "-y", "-i", str(src_path)]
                    if af_parts:
                        cmd.extend(["-af", ",".join(af_parts)])
                    cmd.extend(["-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(norm_seg)])
                    subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=60)

                    seg_dur = _probe_duration_seconds(norm_seg)
                    seg_start = timeline_cursor
                    seg_end = seg_start + seg_dur
                    concat_entries.append(f"file '{norm_seg}'")

                    assembled_segments.append(
                        {
                            "index": idx,
                            "speaker": seg.get("speaker"),
                            "title": seg.get("title"),
                            "start_seconds": round(seg_start, 3),
                            "end_seconds": round(seg_end, 3),
                            "duration_seconds": round(seg_dur, 3),
                        }
                    )

                    if seg.get("title"):
                        auto_chapters.append(
                            {
                                "title": str(seg["title"]),
                                "start_seconds": round(seg_start, 3),
                                "end_seconds": round(seg_end, 3),
                            }
                        )
                    elif seg.get("speaker"):
                        auto_chapters.append(
                            {
                                "title": f"{seg['speaker']}",
                                "start_seconds": round(seg_start, 3),
                                "end_seconds": round(seg_end, 3),
                            }
                        )

                    timeline_cursor = seg_end

                    pause_ms = int(seg.get("pause_ms", 0))
                    if pause_ms > 0 and idx < len(segments) - 1:
                        gap_wav = tmp / f"gap_{idx:04d}.wav"
                        gap_sec = pause_ms / 1000.0
                        subprocess.run(
                            [
                                "ffmpeg",
                                "-y",
                                "-f",
                                "lavfi",
                                "-i",
                                "anullsrc=r=48000:cl=stereo",
                                "-t",
                                f"{gap_sec:.4f}",
                                "-c:a",
                                "pcm_s16le",
                                str(gap_wav),
                            ],
                            check=True,
                            capture_output=True,
                            text=True,
                            timeout=30,
                        )
                        concat_entries.append(f"file '{gap_wav}'")
                        timeline_cursor += gap_sec

                concat_txt = tmp / "concat.txt"
                concat_txt.write_text("\n".join(concat_entries) + "\n", encoding="utf-8")
                assembled_wav = tmp / "assembled.wav"
                subprocess.run(
                    [
                        "ffmpeg",
                        "-y",
                        "-f",
                        "concat",
                        "-safe",
                        "0",
                        "-i",
                        str(concat_txt),
                        "-ar",
                        "48000",
                        "-ac",
                        "2",
                        "-c:a",
                        "pcm_s16le",
                        str(assembled_wav),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=180,
                )

                loudnorm_stats = _loudnorm_to_wav(
                    assembled_wav,
                    master_wav,
                    target_lufs=target_lufs,
                    lra=lra,
                    true_peak=true_peak,
                )

                total_dur = _probe_duration_seconds(master_wav)
                explicit_chapters = inputs.get("chapters")
                if explicit_chapters:
                    chapters: list[dict[str, Any]] = []
                    for i, ch in enumerate(explicit_chapters):
                        s_sec = float(ch.get("start_seconds", ch.get("time_seconds", 0.0)))
                        if "end_seconds" in ch and ch["end_seconds"] is not None:
                            e_sec = float(ch["end_seconds"])
                        elif i + 1 < len(explicit_chapters):
                            nxt = explicit_chapters[i + 1]
                            e_sec = float(nxt.get("start_seconds", nxt.get("time_seconds", total_dur)))
                        else:
                            e_sec = total_dur
                        chapters.append(
                            {
                                "title": str(ch.get("title") or ch.get("label") or f"Chapter {i + 1}"),
                                "start_seconds": round(s_sec, 3),
                                "end_seconds": round(max(s_sec, e_sec), 3),
                            }
                        )
                else:
                    chapters = auto_chapters

                ep_title = str(inputs.get("episode_title") or "Untitled Episode")
                show_title = str(inputs.get("show_title") or "Monebod Podcast")
                author = str(inputs.get("author") or show_title)

                ffmeta_path = tmp / "ffmetadata.txt"
                ffmeta_path.write_text(
                    _build_ffmetadata(
                        title=ep_title,
                        artist=author,
                        album=show_title,
                        chapters=chapters,
                    ),
                    encoding="utf-8",
                )

                master_mp3.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run(
                    [
                        "ffmpeg",
                        "-y",
                        "-i",
                        str(master_wav),
                        "-i",
                        str(ffmeta_path),
                        "-map",
                        "0:a",
                        "-map_metadata",
                        "1",
                        "-id3v2_version",
                        "3",
                        "-write_id3v1",
                        "1",
                        "-c:a",
                        "libmp3lame",
                        "-b:a",
                        mp3_bitrate,
                        str(master_mp3),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=180,
                )

            chapters_payload = {
                "version": "1.2.0",
                "chapters": [
                    {
                        "startTime": ch["start_seconds"],
                        "title": ch["title"],
                    }
                    for ch in chapters
                ],
            }
            chapters_json_path.write_text(
                json.dumps(chapters_payload, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

            base_media_url = str(inputs.get("base_media_url") or "https://example.com/media").rstrip("/")
            enclosure_url = f"{base_media_url}/{master_mp3.name}"
            chapters_url = f"{base_media_url}/{chapters_json_path.name}" if chapters else None

            current_episode = {
                "title": ep_title,
                "description": str(inputs.get("episode_description") or ""),
                "guid": str(inputs.get("episode_guid") or f"{stem}-{uuid.uuid4().hex[:8]}"),
                "pub_date": inputs.get("pub_date")
                or email.utils.format_datetime(datetime.now(timezone.utc)),
                "enclosure_url": enclosure_url,
                "length_bytes": master_mp3.stat().st_size,
                "mime_type": "audio/mpeg",
                "duration_seconds": total_dur,
                "episode_number": inputs.get("episode_number"),
                "season_number": inputs.get("season_number"),
                "chapters_url": chapters_url,
            }
            all_episodes = [current_episode] + list(inputs.get("existing_episodes") or [])

            rss_xml = generate_rss_feed(
                show_title=show_title,
                show_link=str(inputs.get("show_link") or "https://example.com/podcast"),
                show_description=str(inputs.get("show_description") or "Automated podcast feed."),
                episodes=all_episodes,
                language=str(inputs.get("language") or "en"),
                author=author,
                email_addr=str(inputs.get("email") or ""),
                category=str(inputs.get("category") or "Technology"),
                explicit=bool(inputs.get("explicit", False)),
                artwork_url=str(inputs.get("artwork_url") or ""),
                output_path=rss_path,
            )

        except Exception as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                duration_seconds=round(time.time() - start, 3),
            )

        return ToolResult(
            success=True,
            data={
                "master_wav_path": str(master_wav),
                "master_mp3_path": str(master_mp3),
                "rss_path": str(rss_path),
                "chapters_json_path": str(chapters_json_path),
                "duration_seconds": round(total_dur, 3),
                "target_lufs": target_lufs,
                "integrated_lufs": loudnorm_stats["integrated_lufs"],
                "two_pass_loudnorm": loudnorm_stats["two_pass"],
                "chapter_count": len(chapters),
                "chapters": chapters,
                "segments": assembled_segments,
                "mp3_size_bytes": master_mp3.stat().st_size,
                "rss_xml_bytes": len(rss_xml.encode("utf-8")),
            },
            artifacts=[
                str(master_wav),
                str(master_mp3),
                str(rss_path),
                str(chapters_json_path),
            ],
            duration_seconds=round(time.time() - start, 3),
        )
