"""GPU and local production environment preflight audit tool.

Queries PyTorch CUDA capabilities (SM compute capability, BF16, native FP8
Tensor Core support), ``nvidia-smi`` VRAM/driver telemetry, and local media
toolchain binaries (``ffmpeg``, ``ffprobe``, ``blender``).
"""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
import time
from typing import Any

from tools._comfyui.client import RTX_5060_TI_16GB_LAUNCH_FLAGS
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


def _probe_binary(cmd: str, version_arg: str = "-version") -> dict[str, Any]:
    """Locate a binary on PATH and return its first version line if present."""
    path = shutil.which(cmd)
    if not path:
        return {"available": False, "path": None, "version": None}
    version_line: str | None = None
    try:
        proc = subprocess.run(
            [path, version_arg],
            capture_output=True,
            text=True,
            timeout=10,
        )
        raw = (proc.stdout or proc.stderr or "").strip()
        if raw:
            version_line = raw.splitlines()[0].strip()
    except Exception:
        version_line = None
    return {"available": True, "path": path, "version": version_line}


def _query_nvidia_smi() -> dict[str, Any]:
    """Query nvidia-smi for GPU name, driver version, and VRAM MiB metrics."""
    smi_path = shutil.which("nvidia-smi")
    if not smi_path:
        return {"available": False, "gpus": []}
    try:
        proc = subprocess.run(
            [
                smi_path,
                "--query-gpu=index,name,driver_version,memory.total,memory.free",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0:
            return {"available": False, "gpus": [], "error": proc.stderr.strip()}
        gpus: list[dict[str, Any]] = []
        for line in proc.stdout.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 5:
                continue
            gpus.append(
                {
                    "index": int(parts[0]),
                    "name": parts[1],
                    "driver_version": parts[2],
                    "vram_total_mb": int(float(parts[3])),
                    "vram_free_mb": int(float(parts[4])),
                }
            )
        return {"available": True, "path": smi_path, "gpus": gpus}
    except Exception as exc:
        return {"available": False, "gpus": [], "error": str(exc)}


def _query_torch_cuda() -> dict[str, Any]:
    """Query PyTorch CUDA device name, SM version, BF16, and FP8 capability."""
    try:
        import torch
    except Exception as exc:
        return {
            "torch_available": False,
            "cuda_available": False,
            "pytorch_version": None,
            "cuda_version": None,
            "gpu_name": None,
            "sm": None,
            "sm_tuple": None,
            "bf16": False,
            "fp8_hw": False,
            "vram_total_mb": None,
            "vram_free_mb": None,
            "error": str(exc),
        }

    cuda_ok = bool(torch.cuda.is_available())
    info: dict[str, Any] = {
        "torch_available": True,
        "cuda_available": cuda_ok,
        "pytorch_version": getattr(torch, "__version__", None),
        "cuda_version": getattr(torch.version, "cuda", None),
        "gpu_name": None,
        "sm": None,
        "sm_tuple": None,
        "bf16": False,
        "fp8_hw": False,
        "vram_total_mb": None,
        "vram_free_mb": None,
    }
    if not cuda_ok:
        return info

    cap = torch.cuda.get_device_capability(0)
    props = torch.cuda.get_device_properties(0)
    total_mb = int(props.total_memory // (1024 * 1024))
    free_mb: int | None = None
    try:
        free_bytes, _ = torch.cuda.mem_get_info(0)
        free_mb = int(free_bytes // (1024 * 1024))
    except Exception:
        free_mb = None

    info.update(
        {
            "gpu_name": torch.cuda.get_device_name(0),
            "sm": f"{cap[0]}.{cap[1]}",
            "sm_tuple": [int(cap[0]), int(cap[1])],
            "bf16": bool(torch.cuda.is_bf16_supported()),
            "fp8_hw": bool((int(cap[0]), int(cap[1])) >= (8, 9)),
            "vram_total_mb": total_mb,
            "vram_free_mb": free_mb,
        }
    )
    return info


def _query_apple_silicon() -> dict[str, Any]:
    """Query Apple Silicon Metal / Unified Memory and PyTorch MPS availability on macOS."""
    if sys.platform != "darwin":
        return {"is_apple_silicon": False, "mps_available": False, "metal_available": False}

    brand = ""
    mem_mb: int | None = None
    try:
        brand = subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"],
            text=True,
            timeout=5,
        ).strip()
    except Exception:
        brand = platform.processor() or "Apple Silicon"
    try:
        mem_bytes = int(
            subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=5).strip()
        )
        mem_mb = mem_bytes // (1024 * 1024)
    except Exception:
        mem_mb = None

    mps_ok = False
    torch_ver: str | None = None
    try:
        import torch

        torch_ver = getattr(torch, "__version__", None)
        mps_backend = getattr(getattr(torch, "backends", None), "mps", None)
        mps_ok = bool(mps_backend and mps_backend.is_available())
    except Exception:
        pass

    is_arm64 = platform.machine().lower() in ("arm64", "aarch64") or "apple" in brand.lower()
    metal_ok = is_arm64 or mps_ok
    return {
        "is_apple_silicon": is_arm64,
        "mps_available": mps_ok,
        "metal_available": metal_ok,
        "gpu_name": f"{brand} (Metal)" if brand else "Apple Silicon (Metal)",
        "sm": "apple-metal" if metal_ok else None,
        "bf16": bool(metal_ok),
        "vram_total_mb": mem_mb,
        "pytorch_version": torch_ver,
    }


def _recommend_comfyui_flags(
    vram_total_mb: int | None,
    sm_tuple: list[int] | None,
    *,
    is_apple_silicon: bool = False,
) -> list[str]:
    """Select ComfyUI launch flags matching the §5.5 hardware tier matrix (and Apple Silicon Metal/MPS)."""
    if is_apple_silicon:
        return ["--use-pytorch-cross-attention", "--offline", "--disable-partner-nodes"]
    if vram_total_mb is None:
        return ["--cpu", "--offline", "--disable-partner-nodes"]
    if vram_total_mb <= 10240:
        return ["--novram", "--cache-none", "--disable-smart-memory", "--offline", "--disable-partner-nodes"]
    if vram_total_mb <= 13312:
        return ["--lowvram", "--cache-none", "--offline", "--disable-partner-nodes"]
    if vram_total_mb <= 20480:
        return list(RTX_5060_TI_16GB_LAUNCH_FLAGS)
    if vram_total_mb <= 28672:
        return ["--fast", "fp8_matrix_mult", "cublas_ops", "--cache-lru", "2", "--offline", "--disable-partner-nodes"]
    flags = ["--fast", "fp8_matrix_mult", "cublas_ops", "autotune", "--highvram", "--offline", "--disable-partner-nodes"]
    if sm_tuple and tuple(sm_tuple) < (8, 9):
        return ["--highvram", "--offline", "--disable-partner-nodes"]
    return flags


def run_gpu_preflight() -> dict[str, Any]:
    """Collect real GPU (CUDA or Apple Silicon Metal/MPS), PyTorch, and media toolchain telemetry."""
    torch_info = _query_torch_cuda()
    apple_info = _query_apple_silicon()
    smi_info = _query_nvidia_smi()
    ffmpeg_info = _probe_binary("ffmpeg", "-version")
    ffprobe_info = _probe_binary("ffprobe", "-version")
    blender_info = _probe_binary("blender", "--version")
    if not blender_info["available"]:
        try:
            from tools.graphics.blender_world import find_blender

            found_b = find_blender()
            if found_b is not None:
                proc = subprocess.run([str(found_b), "--version"], capture_output=True, text=True, timeout=10)
                line = (proc.stdout or proc.stderr or "").strip().splitlines()[0] if (proc.stdout or proc.stderr) else None
                blender_info = {"available": True, "path": str(found_b), "version": line}
        except Exception:
            pass

    primary_smi = smi_info["gpus"][0] if smi_info.get("gpus") else {}
    use_apple = bool(apple_info.get("metal_available") and not torch_info.get("cuda_available"))
    gpu_name = (
        torch_info.get("gpu_name")
        or primary_smi.get("name")
        or (apple_info.get("gpu_name") if use_apple else None)
    )
    vram_total_mb = (
        primary_smi.get("vram_total_mb")
        or torch_info.get("vram_total_mb")
        or (apple_info.get("vram_total_mb") if use_apple else None)
    )
    vram_free_mb = primary_smi.get("vram_free_mb") or torch_info.get("vram_free_mb")
    sm = torch_info.get("sm") or (apple_info.get("sm") if use_apple else None)
    sm_tuple = torch_info.get("sm_tuple")

    return {
        "gpu_name": gpu_name,
        "cuda_available": bool(torch_info.get("cuda_available")),
        "mps_available": bool(apple_info.get("mps_available")),
        "metal_available": bool(apple_info.get("metal_available")),
        "sm": sm,
        "sm_tuple": sm_tuple,
        "bf16": bool(torch_info.get("bf16") or apple_info.get("bf16")),
        "fp8_hw": bool(torch_info.get("fp8_hw")),
        "vram_total_mb": vram_total_mb,
        "vram_free_mb": vram_free_mb,
        "driver_version": primary_smi.get("driver_version"),
        "pytorch_version": torch_info.get("pytorch_version") or apple_info.get("pytorch_version"),
        "cuda_version": torch_info.get("cuda_version"),
        "ffmpeg": bool(ffmpeg_info["available"]),
        "ffmpeg_path": ffmpeg_info["path"],
        "ffmpeg_version": ffmpeg_info["version"],
        "ffprobe": bool(ffprobe_info["available"]),
        "ffprobe_path": ffprobe_info["path"],
        "blender": bool(blender_info["available"]),
        "blender_path": blender_info["path"],
        "blender_version": blender_info["version"],
        "comfyui_launch_flags": _recommend_comfyui_flags(
            vram_total_mb, sm_tuple, is_apple_silicon=use_apple
        ),
        "nvidia_smi": smi_info,
    }


class GpuPreflight(BaseTool):
    name = "gpu_preflight"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "analysis"
    provider = "local"
    stability = ToolStability.PRODUCTION
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies: list[str] = []
    install_instructions = (
        "Ensure PyTorch with CUDA, NVIDIA drivers (nvidia-smi), FFmpeg, and Blender "
        "are installed on the workstation."
    )
    agent_skills = ["ffmpeg"]
    capabilities = [
        "gpu_audit",
        "vram_check",
        "environment_preflight",
        "launch_flags_recommendation",
    ]
    best_for = [
        "verifying GPU compute capability (SM), BF16, FP8 hardware, and VRAM before rendering",
        "auditing ffmpeg and blender availability on the workstation",
    ]

    input_schema = {
        "type": "object",
        "required": [],
        "properties": {
            "require_gpu": {
                "type": "boolean",
                "default": False,
                "description": "Fail preflight if no CUDA GPU is available.",
            },
            "min_vram_mb": {
                "type": "integer",
                "default": 0,
                "description": "Minimum required total VRAM in MiB.",
            },
            "require_ffmpeg": {
                "type": "boolean",
                "default": False,
                "description": "Fail preflight if ffmpeg is not on PATH.",
            },
            "require_blender": {
                "type": "boolean",
                "default": False,
                "description": "Fail preflight if blender is not on PATH.",
            },
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=0, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = ["require_gpu", "min_vram_mb", "require_ffmpeg", "require_blender"]
    side_effects: list[str] = []

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        report = run_gpu_preflight()

        failures: list[str] = []
        if inputs.get("require_gpu") and not (
            report["cuda_available"] or report.get("mps_available") or report.get("metal_available")
        ):
            failures.append("GPU acceleration (CUDA or Apple Metal/MPS) required but not available")
        min_vram = int(inputs.get("min_vram_mb") or 0)
        if min_vram > 0:
            total = report.get("vram_total_mb") or 0
            if total < min_vram:
                failures.append(f"VRAM {total} MiB < required {min_vram} MiB")
        if inputs.get("require_ffmpeg") and not report["ffmpeg"]:
            failures.append("ffmpeg not found on PATH")
        if inputs.get("require_blender") and not report["blender"]:
            failures.append("blender not found on PATH")

        elapsed = round(time.time() - start, 3)
        if failures:
            return ToolResult(
                success=False,
                error="; ".join(failures),
                data=report,
                duration_seconds=elapsed,
            )
        return ToolResult(
            success=True,
            data=report,
            duration_seconds=elapsed,
        )
