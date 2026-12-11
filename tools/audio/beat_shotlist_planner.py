"""Beat-locked storyboard and shotlist planner using Whisper + Librosa.

Implements §6.3 Stage 1 & Stage 2:
- Word-level transcription via ``openai-whisper`` (``word_timestamps=True``)
- Percussive harmonic separation (HPSS), beat tracking, onset strength, and
  24 fps RMS interpolation via ``librosa``
- 8-beat bar-quantized ``shots.json`` generation with archetypes
  (``eye_title``, ``kinetic_loss``, ``idol_trio_working``)
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import numpy as np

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

CAMCORDER_DATES = [
    "2019.02.15",
    "2019.03.27",
    "2019.04.08",
    "2019.05.19",
    "2019.06.03",
]

CHARACTER_ASSETS = [
    "public/chars/halo_mascot_rgba.png",
    "public/chars/claude_idol_rgba.png",
    "public/chars/crown_mascot_rgba.png",
]


def transcribe_words(audio_path: Path, model_name: str = "medium") -> dict[str, Any]:
    """Extract word-level timestamps using ``openai-whisper``."""
    import whisper

    model = whisper.load_model(model_name)
    res = model.transcribe(str(audio_path), word_timestamps=True, fp16=False)
    words = [
        {
            "word": str(w.get("word", "")).strip(),
            "start_sec": round(float(w.get("start", 0.0)), 4),
            "end_sec": round(float(w.get("end", 0.0)), 4),
            "prob": round(float(w.get("probability", 1.0)), 4),
        }
        for seg in res.get("segments", [])
        for w in seg.get("words", [])
    ]
    return {
        "language": res.get("language", "en"),
        "full_text": str(res.get("text", "")).strip(),
        "words": words,
    }


def extract_music(track_path: Path, fps: int = 24) -> dict[str, Any]:
    """Analyze beat frames, onset strength, and 24 fps RMS energy via ``librosa``."""
    import librosa

    y, sr = librosa.load(str(track_path), sr=22050, mono=True)
    dur = float(librosa.get_duration(y=y, sr=sr))
    total_f = max(1, int(np.ceil(dur * fps)))

    _, y_perc = librosa.effects.hpss(y)
    tempo, beat_samp = librosa.beat.beat_track(y=y_perc, sr=sr, units="samples")
    tempo_arr = np.asarray(tempo).reshape(-1)
    bpm = float(tempo_arr[0]) if tempo_arr.size > 0 else 0.0
    beat_times = librosa.samples_to_time(beat_samp, sr=sr)

    hop = 512
    onset_env = librosa.onset.onset_strength(y=y_perc, sr=sr, hop_length=hop)
    onset_t = librosa.times_like(onset_env, sr=sr, hop_length=hop)
    onset_peaks = librosa.onset.onset_detect(
        onset_envelope=onset_env, sr=sr, hop_length=hop, units="time"
    )
    rms = librosa.feature.rms(y=y, hop_length=hop)[0]
    rms_t = librosa.times_like(rms, sr=sr, hop_length=hop)

    ft = np.arange(total_f, dtype=np.float64) / float(fps)
    rms_f = np.interp(ft, rms_t, rms) if rms.size > 0 else np.zeros(total_f, dtype=np.float64)
    onset_f = (
        np.interp(ft, onset_t, onset_env)
        if onset_env.size > 0
        else np.zeros(total_f, dtype=np.float64)
    )

    rms_max = max(1e-6, float(np.max(rms_f))) if rms_f.size > 0 else 1.0
    onset_max = max(1e-6, float(np.max(onset_f))) if onset_f.size > 0 else 1.0

    return {
        "fps": fps,
        "duration_sec": round(dur, 4),
        "total_frames": total_f,
        "tempo_bpm": round(bpm, 2),
        "beat_frames": [int(round(float(t) * fps)) for t in beat_times],
        "onset_peak_frames": [int(round(float(t) * fps)) for t in onset_peaks],
        "rms_per_frame": [round(float(v / rms_max), 4) for v in rms_f],
        "onset_per_frame": [round(float(v / onset_max), 4) for v in onset_f],
    }


def build_shotlist(
    music: dict[str, Any],
    words: list[dict[str, Any]],
    *,
    beats_per_shot: int = 8,
) -> dict[str, Any]:
    """Quantize a storyboard shotlist to ``beats_per_shot`` bar boundaries."""
    fps = int(music["fps"])
    total_f = max(1, int(music["total_frames"]))
    beats = sorted(set(int(b) for b in music.get("beat_frames", [])))
    rms = list(music.get("rms_per_frame", []))
    if len(rms) < total_f:
        rms.extend([0.0] * (total_f - len(rms)))

    step = max(1, int(beats_per_shot))
    bounds = [0] + [
        beats[i]
        for i in range(step, len(beats), step)
        if 0 < beats[i] < total_f
    ]
    if bounds[-1] < total_f:
        bounds.append(total_f)

    shots: list[dict[str, Any]] = []
    for idx in range(len(bounds) - 1):
        sf, ef = bounds[idx], bounds[idx + 1]
        if ef <= sf:
            continue
        mean_rms = round(sum(rms[sf:ef]) / max(1, ef - sf), 4)
        s_words = [
            w for w in words if (sf / fps - 0.05) <= float(w.get("start_sec", 0.0)) < (ef / fps)
        ]
        lyric = " ".join(str(w.get("word", "")).strip() for w in s_words).strip()
        if idx == 0:
            arch = "eye_title"
        elif "LOSS" in lyric.upper() or mean_rms >= 0.65:
            arch = "kinetic_loss"
        else:
            arch = "idol_trio_working"

        shots.append(
            {
                "shot_id": f"shot_{idx + 1:03d}",
                "archetype": arch,
                "start_frame": sf,
                "end_frame": ef,
                "duration_frames": ef - sf,
                "camcorder_date": CAMCORDER_DATES[idx % len(CAMCORDER_DATES)],
                "mean_rms": mean_rms,
                "local_beat_frames": [b - sf for b in beats if sf <= b < ef],
                "headline": "LOSS" if arch == "kinetic_loss" else "I SEE",
                "lyric_line": lyric,
                "status_badge": "Claude is working..." if arch == "idol_trio_working" else None,
                "character_assets": list(CHARACTER_ASSETS),
            }
        )

    return {
        "fps": fps,
        "total_frames": total_f,
        "tempo_bpm": music.get("tempo_bpm", 0.0),
        "beats_per_shot": step,
        "shots": shots,
    }


class BeatShotlistPlanner(BaseTool):
    name = "beat_shotlist_planner"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "analysis"
    provider = "librosa"
    stability = ToolStability.PRODUCTION
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["python:whisper", "python:librosa", "python:numpy"]
    install_instructions = "Install openai-whisper, librosa, soundfile, and numpy."
    agent_skills = ["music-to-video", "speech-to-text"]
    capabilities = [
        "beat_tracking",
        "hpss_onset_analysis",
        "word_timestamps",
        "shotlist_planning",
    ]
    best_for = [
        "aligning 24fps storyboard shots strictly to 8-beat musical bar boundaries",
        "extracting Whisper word timestamps alongside HPSS beat/onset/RMS telemetry",
    ]

    input_schema = {
        "type": "object",
        "required": ["track_path"],
        "properties": {
            "track_path": {
                "type": "string",
                "description": "Path to master music/audio track.",
            },
            "brief_path": {
                "type": "string",
                "description": "Optional voice brief audio path for Whisper transcription.",
            },
            "output_path": {
                "type": "string",
                "description": "Output path for shots.json.",
            },
            "features_output_path": {
                "type": "string",
                "description": "Optional output path for audio_features.json.",
            },
            "fps": {"type": "integer", "default": 24},
            "beats_per_shot": {"type": "integer", "default": 8},
            "whisper_model": {"type": "string", "default": "medium"},
            "skip_whisper": {
                "type": "boolean",
                "default": False,
                "description": "Skip Whisper transcription and use provided lyrics_words or empty words.",
            },
            "lyrics_words": {
                "type": "array",
                "description": "Optional pre-computed word timestamp dicts.",
            },
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=2048, vram_mb=0, disk_mb=200, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = ["track_path", "brief_path", "fps", "beats_per_shot", "whisper_model"]
    side_effects = ["writes shots.json and optionally audio_features.json to disk"]

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        raw_track = inputs.get("track_path") or inputs.get("input_path") or inputs.get("audio_path")
        if not raw_track:
            return ToolResult(success=False, error="track_path is required")
        track_path = Path(raw_track)
        if not track_path.is_file():
            return ToolResult(success=False, error=f"Track file not found: {track_path}")

        brief_raw = inputs.get("brief_path")
        brief_path = Path(brief_raw) if brief_raw else None
        if brief_path is not None and not brief_path.is_file():
            return ToolResult(success=False, error=f"Brief file not found: {brief_path}")

        fps = int(inputs.get("fps", 24))
        beats_per_shot = int(inputs.get("beats_per_shot", 8))
        whisper_model = str(inputs.get("whisper_model", "medium"))
        skip_whisper = bool(inputs.get("skip_whisper", False))
        out_path = Path(inputs.get("output_path") or (track_path.parent / "shots.json"))
        features_out = (
            Path(inputs["features_output_path"]) if inputs.get("features_output_path") else None
        )

        start = time.time()
        try:
            music = extract_music(track_path, fps=fps)

            if inputs.get("lyrics_words") is not None:
                lyrics = {
                    "language": "en",
                    "full_text": " ".join(
                        str(w.get("word", "")).strip() for w in inputs["lyrics_words"]
                    ).strip(),
                    "words": list(inputs["lyrics_words"]),
                }
            elif skip_whisper:
                lyrics = {"language": "en", "full_text": "", "words": []}
            else:
                lyrics = transcribe_words(track_path, model_name=whisper_model)

            voice_brief = (
                transcribe_words(brief_path, model_name=whisper_model)
                if (brief_path is not None and not skip_whisper)
                else None
            )

            shotlist = build_shotlist(
                music,
                lyrics["words"],
                beats_per_shot=beats_per_shot,
            )

            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(
                json.dumps(shotlist, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

            artifacts = [str(out_path)]
            features_payload = {
                "voice_brief": voice_brief,
                "lyrics": lyrics,
                "music": music,
            }
            if features_out is not None:
                features_out.parent.mkdir(parents=True, exist_ok=True)
                features_out.write_text(
                    json.dumps(features_payload, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
                artifacts.append(str(features_out))

        except Exception as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                duration_seconds=round(time.time() - start, 3),
            )

        return ToolResult(
            success=True,
            data={
                "shots_path": str(out_path),
                "features_path": str(features_out) if features_out else None,
                "shot_count": len(shotlist["shots"]),
                "fps": fps,
                "total_frames": music["total_frames"],
                "tempo_bpm": music["tempo_bpm"],
                "shotlist": shotlist,
                "audio_features": features_payload,
            },
            artifacts=artifacts,
            duration_seconds=round(time.time() - start, 3),
        )
