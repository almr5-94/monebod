"""Zero-sample procedural DSP audio synthesizer (48 kHz stereo PCM16 WAV).

Implements §7.3 (``synth_murmuration_audio.py``):
- Dry binaural sub-bass harmonic drone (``55.0 / 82.41 / 110.0 Hz``)
- FFT ``1/sqrt(f)`` pink-noise swells through time-varying 2nd-order Butterworth
  bandpass ``sosfilt`` with 50% Hann overlap-add and equal-power panning
- Poisson-triggered 5-eigenmode stone collision grains (``1, 1.58, 2.34, 3.19, 4.41``)
  with 2.5 ms broadband transient clicks
- 4-comb Schroeder reverb bus (``wet=0.26``) on wind + impacts
- Hyperbolic tangent soft limiter (``np.tanh(mix * 1.15) * 0.89``)
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import numpy as np
from scipy import signal
from scipy.io import wavfile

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

SR = 48000
STONE_EIGENMODE_RATIOS = (1.0, 1.58, 2.34, 3.19, 4.41)
SCHROEDER_DELAYS = (1425, 1781, 1973, 2097)
SCHROEDER_GAINS = (0.74, 0.71, 0.68, 0.66)


def pink_noise(n: int, rng: np.random.Generator) -> np.ndarray:
    """Generate ``1/sqrt(f)`` spectrally shaped pink noise via rFFT."""
    fft = np.fft.rfft(rng.standard_normal(n))
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    freqs[0] = 1.0
    x = np.fft.irfft(fft / np.sqrt(freqs), n=n)
    return x / (np.max(np.abs(x)) + 1e-8)


def synth_wind(
    dur: float,
    spd_c: np.ndarray,
    pan_c: np.ndarray,
    *,
    seed: int = 101,
) -> np.ndarray:
    """Synthesize stereo wind swells via pink noise + Butterworth ``sosfilt`` OLA."""
    n = max(2048, int(dur * SR))
    rng = np.random.default_rng(seed)
    pl = pink_noise(n, rng)
    pr = pink_noise(n, rng)
    blk, hop = 2048, 1024
    win = signal.windows.hann(blk, sym=False)
    out = np.zeros((n, 2), dtype=np.float64)
    for s in range(0, max(1, n - blk), hop):
        mid = min(s + blk // 2, len(spd_c) - 1)
        ns = float(np.clip((spd_c[mid] - 7.0) / 15.0, 0.0, 1.0))
        sos = signal.butter(
            2,
            [140.0 + ns * 220.0, 480.0 + ns * 980.0],
            btype="bandpass",
            fs=SR,
            output="sos",
        )
        g = 0.22 + 0.36 * ns
        ang = (float(pan_c[mid]) + 1.0) * np.pi * 0.25
        out[s : s + blk, 0] += signal.sosfilt(sos, pl[s : s + blk]) * win * g * np.cos(ang)
        out[s : s + blk, 1] += signal.sosfilt(sos, pr[s : s + blk]) * win * g * np.sin(ang)
    return out[: int(dur * SR)] if int(dur * SR) > 0 else out


def synth_stone_impacts(
    dur: float,
    coll_c: np.ndarray,
    pan_c: np.ndarray,
    *,
    seed: int = 404,
) -> np.ndarray:
    """Synthesize Poisson-triggered 5-eigenmode modal stone collision grains."""
    n = max(1, int(dur * SR))
    rng = np.random.default_rng(seed)
    out = np.zeros((n, 2), dtype=np.float64)
    step = int(0.01 * SR)
    tail = min(int(0.18 * SR), max(1, n - 1))
    for idx in range(0, max(1, n - tail), step):
        rate = float(coll_c[min(idx, len(coll_c) - 1)])
        for _ in range(rng.poisson((0.15 + rate * 14.0) * 0.12)):
            off = idx + int(rng.integers(0, step))
            if off >= n:
                continue
            glen = int(rng.uniform(0.035, 0.12) * SR)
            t = np.arange(glen) / SR
            f0 = rng.uniform(290.0, 740.0)
            grain = np.zeros(glen, dtype=np.float64)
            for k, r in enumerate(STONE_EIGENMODE_RATIOS):
                if f0 * r < SR * 0.45:
                    dec = rng.uniform(0.008, 0.038) / (1.0 + 0.45 * k)
                    grain += (
                        (1.0 / (1.0 + 0.7 * k))
                        * np.exp(-t / dec)
                        * np.sin(2.0 * np.pi * f0 * r * t + rng.uniform(0.0, 2.0 * np.pi))
                    )
            cl = min(glen, int(0.0025 * SR))
            grain[:cl] += rng.standard_normal(cl) * np.exp(-t[:cl] / 0.0006) * 0.65
            grain *= rng.uniform(0.04, 0.14)
            pan = float(np.clip(pan_c[min(off, len(pan_c) - 1)] + rng.uniform(-0.35, 0.35), -1.0, 1.0))
            end = min(n, off + glen)
            seg = grain[: end - off]
            ang = (pan + 1.0) * np.pi * 0.25
            out[off:end, 0] += seg * np.cos(ang)
            out[off:end, 1] += seg * np.sin(ang)
    return out


def synth_drone(dur: float) -> np.ndarray:
    """Synthesize dry binaural sub-bass drone (55.0 / 82.41 / 110.0 Hz)."""
    n = max(1, int(dur * SR))
    t = np.arange(n) / SR
    lfo = 0.5 + 0.5 * np.sin(2.0 * np.pi * 0.08 * t)
    l = (
        0.38 * np.sin(2.0 * np.pi * 55.0 * t + 0.4 * np.sin(2.0 * np.pi * 0.22 * t))
        + 0.18 * np.sin(2.0 * np.pi * 82.41 * t) * (0.6 + 0.4 * lfo)
        + 0.10 * np.sin(2.0 * np.pi * 110.0 * t)
    )
    r = (
        0.38 * np.sin(2.0 * np.pi * 55.35 * t + 0.4 * np.sin(2.0 * np.pi * 0.19 * t))
        + 0.18 * np.sin(2.0 * np.pi * 82.70 * t) * (0.6 + 0.4 * (1.0 - lfo))
        + 0.10 * np.sin(2.0 * np.pi * 110.25 * t)
    )
    env = np.ones(n, dtype=np.float64)
    f = min(int(1.5 * SR), n // 2)
    if f > 0:
        env[:f] = np.linspace(0.0, 1.0, f)
        env[-f:] = np.linspace(1.0, 0.0, f)
    return np.stack([l * env, r * env], axis=1) * 0.42


def schroeder_reverb(st: np.ndarray, wet: float = 0.26) -> np.ndarray:
    """Apply 4 parallel Schroeder comb filters to stereo audio."""
    wet_bus = np.zeros_like(st)
    for ch in range(2):
        acc = np.zeros(len(st), dtype=np.float64)
        for d, g in zip(SCHROEDER_DELAYS, SCHROEDER_GAINS):
            b = np.zeros(d + 1, dtype=np.float64)
            b[d] = 1.0
            a = np.zeros(d + 1, dtype=np.float64)
            a[0] = 1.0
            a[d] = -g
            acc += signal.lfilter(b, a, st[:, ch])
        wet_bus[:, ch] = acc * 0.25
    return st * (1.0 - wet) + wet_bus * wet


def synthesize_audio(
    out_wav: Path,
    *,
    telemetry: list[dict[str, Any]] | None = None,
    duration_seconds: float = 20.0,
    wet: float = 0.26,
    seed: int = 0,
) -> dict[str, Any]:
    """Synthesize the full 3-stem DSP mix and write 48 kHz stereo PCM16 WAV."""
    if telemetry:
        ts = np.array([float(r["t"]) for r in telemetry], dtype=np.float64)
        dur = max(float(ts[-1]), 1.0)
        n = max(1, int(dur * SR))
        st = np.linspace(0.0, dur, n)
        spd = np.interp(st, ts, [float(r["mean_speed"]) for r in telemetry])
        col = np.interp(st, ts, [float(r["collision_rate"]) for r in telemetry])
        pan = np.interp(st, ts, [float(r["stereo_pan"]) for r in telemetry])
    else:
        dur = max(float(duration_seconds), 0.25)
        n = max(1, int(dur * SR))
        st = np.linspace(0.0, dur, n)
        spd = 13.0 + 4.5 * np.sin(2.0 * np.pi * 0.12 * st)
        col = 0.08 + 0.06 * np.maximum(0.0, np.sin(2.0 * np.pi * 0.25 * st))
        pan = 0.45 * np.sin(2.0 * np.pi * 0.09 * st)

    wind = synth_wind(dur, spd, pan, seed=101 + seed)
    impacts = synth_stone_impacts(dur, col, pan, seed=404 + seed)
    min_len = min(len(wind), len(impacts))
    drone = synth_drone(dur)
    min_len = min(min_len, len(drone))

    mix = schroeder_reverb(wind[:min_len] + impacts[:min_len], wet=wet) + drone[:min_len]
    limited = np.clip(np.tanh(mix * 1.15) * 0.89, -1.0, 1.0)
    pcm16 = np.int16(limited * 32767)

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(str(out_wav), SR, pcm16)

    rms = float(np.sqrt(np.mean(np.square(limited))))
    peak = float(np.max(np.abs(limited)))
    rms_dbfs = round(20.0 * float(np.log10(max(rms, 1e-12))), 2)
    peak_dbfs = round(20.0 * float(np.log10(max(peak, 1e-12))), 2)

    return {
        "output_path": str(out_wav),
        "sample_rate": SR,
        "channels": 2,
        "bit_depth": 16,
        "duration_seconds": round(min_len / SR, 4),
        "samples": int(min_len),
        "rms_dbfs": rms_dbfs,
        "peak_dbfs": peak_dbfs,
    }


class ProceduralDspSynth(BaseTool):
    name = "procedural_dsp_synth"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "audio_processing"
    provider = "scipy"
    stability = ToolStability.PRODUCTION
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.LOCAL

    dependencies = ["python:numpy", "python:scipy"]
    install_instructions = "Install numpy and scipy."
    agent_skills = ["sound-effects", "music"]
    capabilities = [
        "procedural_audio_synthesis",
        "binaural_drone",
        "pink_noise_wind",
        "modal_stone_impacts",
        "schroeder_reverb",
    ]
    best_for = [
        "synthesizing zero-sample 48 kHz stereo ambient beds and impact foley from telemetry",
    ]

    input_schema = {
        "type": "object",
        "required": ["output_path"],
        "properties": {
            "output_path": {
                "type": "string",
                "description": "Destination path for the 48 kHz stereo PCM16 WAV.",
            },
            "telemetry_path": {
                "type": "string",
                "description": "Optional flock_telemetry.json path.",
            },
            "telemetry": {
                "type": "array",
                "description": "Optional inline telemetry rows [{t, mean_speed, collision_rate, stereo_pan}].",
            },
            "duration_seconds": {
                "type": "number",
                "default": 20.0,
                "description": "Fallback duration in seconds when telemetry is omitted.",
            },
            "wet": {
                "type": "number",
                "default": 0.26,
                "description": "Schroeder reverb wet mix (0.0-1.0).",
            },
            "seed": {
                "type": "integer",
                "default": 0,
            },
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=100, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = ["output_path", "telemetry_path", "duration_seconds", "seed"]
    side_effects = ["writes 48 kHz stereo PCM16 WAV file to output_path"]

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        out_path = Path(inputs.get("output_path") or "procedural_dsp_audio.wav")
        duration_seconds = float(inputs.get("duration_seconds", 20.0))
        wet = float(inputs.get("wet", 0.26))
        seed = int(inputs.get("seed", 0))

        telemetry = inputs.get("telemetry")
        tele_path_raw = inputs.get("telemetry_path")
        if telemetry is None and tele_path_raw:
            tele_path = Path(tele_path_raw)
            if not tele_path.is_file():
                return ToolResult(success=False, error=f"Telemetry file not found: {tele_path}")
            telemetry = json.loads(tele_path.read_text(encoding="utf-8"))

        start = time.time()
        try:
            meta = synthesize_audio(
                out_path,
                telemetry=telemetry,
                duration_seconds=duration_seconds,
                wet=wet,
                seed=seed,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                duration_seconds=round(time.time() - start, 3),
            )

        return ToolResult(
            success=True,
            data=meta,
            artifacts=[str(out_path)],
            seed=seed,
            duration_seconds=round(time.time() - start, 3),
        )
