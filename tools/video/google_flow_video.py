"""Google Flow video tool (Omni 1.2 Flash, Veo 3.1 Lite, edit, extend, upscale, chain, assemble, captions)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tools._google_flow.client import (
    FLOW_VIDEO_ASPECTS,
    GoogleFlowError,
    archive_existing_media,
    extract_output_paths,
    find_gflow_binary,
    has_saved_profile,
    resolve_flow_video_model,
    run_gflow,
)
from tools.base_tool import (
    BaseTool,
    DependencyError,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

_FLOW_VID_OPS_WITH_JSON = frozenset(
    {
        "text_to_video",
        "image_to_video",
        "reference_to_video",
        "video_edit",
        "extend",
        "upscale",
        "chain",
        "assemble",
        "transcribe",
        "captions",
        "download",
    }
)


def _collect_video_refs(inputs: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    for key in ("reference_image_paths", "reference_image_urls", "refs"):
        val = inputs.get(key)
        if isinstance(val, (list, tuple)):
            for item in val:
                if item and str(item).strip():
                    refs.append(str(item).strip())
    for key in ("ref", "image_url"):
        val = inputs.get(key)
        if val and str(val).strip():
            s = str(val).strip()
            if s not in refs:
                refs.append(s)
    return refs


class GoogleFlowVideo(BaseTool):
    """Google Flow video generation and post-production tool."""

    name = "google_flow_video"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "video_generation"
    provider = "google_flow"
    stability = ToolStability.PRODUCTION
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API
    quality_score = 0.90
    agent_skills = ["google-flow"]

    dependencies: list[str] = []
    install_instructions = (
        "Install gflow-cli (`uv tool install gflow-cli`) and authenticate once "
        "with `gflow auth login --browser chrome`."
    )

    capabilities = [
        "text_to_video",
        "image_to_video",
        "reference_to_video",
        "video_edit",
        "video_extend",
        "video_upscale",
        "video_chain",
        "video_assemble",
        "video_transcribe",
        "video_captions",
        "video_download",
    ]
    supports = {
        "text_to_video": True,
        "image_to_video": True,
        "reference_to_video": True,
        "reference_image": True,
        "multiple_reference_images": True,
        "end_frame_interpolation": True,
        "video_edit": True,
        "video_extend": True,
        "video_upscale": True,
        "native_audio": True,
        "camera_direction": True,
        "cinematic_quality": True,
        "character_consistency": True,
    }
    best_for = [
        "Omni 1.2 Flash (3-15s, up to 7 reference images/characters)",
        "Veo 3.1 Lite (4/6/8s fast clips with native audio)",
        "start-frame to end-frame interpolation (i2v)",
        "server-side continuous video extension (video extend) and Omni video editing",
        "1080p/4K video upscaling and credit-free clip assembly/transcription/captions",
        "dual-provider video production paired with Runway MCP",
    ]
    not_good_for = ["still image generation (use google_flow_image with nano3 + Runway MCP)"]

    input_schema = {
        "type": "object",
        "properties": {
            "operation": {
                "type": "string",
                "enum": sorted(_FLOW_VID_OPS_WITH_JSON),
                "default": "text_to_video",
            },
            "prompt": {"type": "string"},
            "prompts": {"type": "array", "items": {"type": "string"}},
            "model": {
                "type": "string",
                "enum": ["omni-1.2-flash", "omni-1.2", "veo-lite", "veo-lite-lp"],
                "default": "omni-1.2-flash",
            },
            "aspect_ratio": {
                "type": "string",
                "enum": list(FLOW_VIDEO_ASPECTS),
                "default": "16:9",
            },
            "duration": {"type": ["integer", "string"]},
            "resolution": {"type": "string", "enum": ["360p", "720p"]},
            "count": {"type": "integer", "minimum": 1, "maximum": 4, "default": 1},
            "reference_image_path": {"type": "string"},
            "initial_frame": {"type": "string"},
            "last_image_path": {"type": "string"},
            "end_frame": {"type": "string"},
            "reference_image_paths": {"type": "array", "items": {"type": "string"}},
            "refs": {"type": "array", "items": {"type": "string"}},
            "video_path": {"type": "string"},
            "source": {"type": "string"},
            "media_id": {"type": "string"},
            "scale": {"type": "string", "enum": ["4k", "1080p", "720p", "270p"], "default": "1080p"},
            "manifest_path": {"type": "string"},
            "clips": {"type": "array", "items": {"type": "string"}},
            "audio_paths": {"type": "array", "items": {"type": "string"}},
            "music_path": {"type": "string"},
            "voiceover_path": {"type": "string"},
            "srt_path": {"type": "string"},
            "reference_entities": {"type": "array", "items": {"type": "string"}},
            "reference_entity_names": {"type": "array", "items": {"type": "string"}},
            "prompt_tools": {"type": "array", "items": {"type": "string"}},
            "max_credits": {"type": "integer", "minimum": 0},
            "flow_project": {"type": "string"},
            "flow_project_name": {"type": "string"},
            "profile": {"type": "string"},
            "browser_visibility": {"type": "string", "enum": ["auto", "headless", "headed"]},
            "output_path": {"type": "string"},
            "output_dir": {"type": "string"},
        },
    }
    output_schema = {"type": "object"}
    artifact_schema = {"artifact": "video"}
    resource_profile = ResourceProfile(cpu_cores=2, ram_mb=1024, disk_mb=500, network_required=True)
    retry_policy = RetryPolicy(max_retries=1, backoff_seconds=3.0, retryable_errors=["429", "503"])

    def check_dependencies(self) -> None:
        if not find_gflow_binary():
            raise DependencyError(f"gflow binary not found. {self.install_instructions}")
        if not has_saved_profile():
            raise DependencyError(f"No authenticated Google Flow profile found. {self.install_instructions}")

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        # Billed to Google Flow account credits (25k+ plan balance), not separate USD API key.
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        try:
            self.check_dependencies()
        except DependencyError as exc:
            return ToolResult(success=False, error=str(exc))

        op = str(inputs.get("operation") or "text_to_video").strip().lower()
        if op not in _FLOW_VID_OPS_WITH_JSON:
            return ToolResult(success=False, error=f"Unsupported google_flow_video operation {op!r}.")

        default_model = "veo-lite" if op == "chain" else "omni-1.2-flash"
        model_alias = str(inputs.get("model") or default_model)
        if op in ("text_to_video", "image_to_video", "reference_to_video", "video_edit", "chain"):
            try:
                model_alias = resolve_flow_video_model(inputs.get("model"), default=default_model)
            except ValueError as exc:
                return ToolResult(success=False, error=str(exc))

        output_path = inputs.get("output_path")
        output_dir = inputs.get("output_dir")
        if output_path:
            out_p = Path(str(output_path))
            out_p.parent.mkdir(parents=True, exist_ok=True)
            archive_existing_media(out_p)
        if output_dir:
            Path(str(output_dir)).mkdir(parents=True, exist_ok=True)

        profile = inputs.get("profile")
        flow_project = inputs.get("flow_project")
        flow_project_name = inputs.get("flow_project_name")
        browser_visibility = inputs.get("browser_visibility")
        aspect_ratio = str(inputs.get("aspect_ratio") or "16:9")
        if aspect_ratio not in FLOW_VIDEO_ASPECTS:
            aspect_ratio = "16:9"

        args: list[str] = []

        def _append_common_gen_flags() -> None:
            if inputs.get("duration") is not None:
                args.extend(["--duration", str(int(str(inputs["duration"]).rstrip("s")))])
            if inputs.get("resolution") and model_alias.startswith("omni"):
                args.extend(["--resolution", str(inputs["resolution"])])
            if inputs.get("count") is not None:
                args.extend(["--count", str(int(inputs["count"]))])
            for eid in inputs.get("reference_entities") or []:
                args.extend(["--reference-entity", str(eid)])
            for ename in inputs.get("reference_entity_names") or []:
                args.extend(["--reference-entity-name", str(ename)])
            for ptool in inputs.get("prompt_tools") or []:
                args.extend(["-t", str(ptool)])
            if inputs.get("max_credits") is not None:
                args.extend(["--max-credits", str(int(inputs["max_credits"]))])
            if flow_project:
                args.extend(["--project", str(flow_project)])
            if flow_project_name:
                args.extend(["--project-name", str(flow_project_name)])
            if output_path:
                args.extend(["--out-file", str(output_path)])
            elif output_dir:
                args.extend(["--out-dir", str(output_dir)])
            if browser_visibility:
                args.extend(["--browser-visibility", str(browser_visibility)])

        if op == "text_to_video":
            prompt = str(inputs.get("prompt") or "").strip()
            if not prompt:
                return ToolResult(success=False, error="google_flow_video (text_to_video) requires 'prompt'.")
            args.extend(["video", "t2v", "--model", model_alias, "--aspect", aspect_ratio])
            _append_common_gen_flags()
            args.append(prompt)

        elif op == "image_to_video":
            prompt = str(inputs.get("prompt") or "").strip()
            init_frame = str(
                inputs.get("initial_frame")
                or inputs.get("reference_image_path")
                or inputs.get("reference_image_url")
                or ""
            ).strip()
            if not prompt or not init_frame:
                return ToolResult(
                    success=False,
                    error="google_flow_video (image_to_video) requires 'prompt' and 'initial_frame'/'reference_image_path'.",
                )
            args.extend(["video", "i2v", "--initial-frame", init_frame, "--model", model_alias, "--aspect", aspect_ratio])
            end_frame = inputs.get("end_frame") or inputs.get("last_image_path")
            if end_frame:
                args.extend(["--end-frame", str(end_frame)])
            _append_common_gen_flags()
            args.append(prompt)

        elif op == "reference_to_video":
            prompt = str(inputs.get("prompt") or "").strip()
            refs = _collect_video_refs(inputs)
            entities = inputs.get("reference_entities") or []
            if not prompt or (not refs and not entities):
                return ToolResult(
                    success=False,
                    error="google_flow_video (reference_to_video) requires 'prompt' and at least one ref or reference_entity.",
                )
            args.extend(["video", "r2v", "--model", model_alias, "--aspect", aspect_ratio])
            for ref in refs:
                args.extend(["--ref", ref])
            _append_common_gen_flags()
            args.append(prompt)

        elif op == "video_edit":
            source = str(inputs.get("source") or inputs.get("video_path") or inputs.get("media_id") or "").strip()
            prompt = str(inputs.get("prompt") or "").strip()
            if not source or not prompt:
                return ToolResult(success=False, error="google_flow_video (video_edit) requires 'source'/'video_path' and 'prompt'.")
            edit_model = "omni-1.2-flash" if model_alias.startswith("veo") else model_alias
            args.extend(["video", "edit", source, prompt, "--model", edit_model])
            for ref in _collect_video_refs(inputs):
                args.extend(["--ref", ref])
            if inputs.get("aspect_ratio"):
                args.extend(["--aspect", aspect_ratio])
            if inputs.get("resolution"):
                args.extend(["--resolution", str(inputs["resolution"])])
            if inputs.get("count") is not None:
                args.extend(["-n", str(int(inputs["count"]))])
            for ptool in inputs.get("prompt_tools") or []:
                args.extend(["-t", str(ptool)])
            if inputs.get("max_credits") is not None:
                args.extend(["--max-credits", str(int(inputs["max_credits"]))])
            if flow_project:
                args.extend(["--project", str(flow_project)])
            if flow_project_name:
                args.extend(["--project-name", str(flow_project_name)])
            if output_path:
                args.extend(["--out-file", str(output_path)])
            elif output_dir:
                args.extend(["--out-dir", str(output_dir)])

        elif op == "extend":
            source = str(inputs.get("source") or inputs.get("video_path") or inputs.get("media_id") or "").strip()
            prompts = [str(p) for p in (inputs.get("prompts") or []) if str(p).strip()]
            if not prompts and inputs.get("prompt"):
                prompts = [str(inputs["prompt"]).strip()]
            if not source or not prompts:
                return ToolResult(success=False, error="google_flow_video (extend) requires 'source' and 'prompt'/'prompts'.")
            args.extend(["video", "extend", source, *prompts, "--yes"])
            if inputs.get("aspect_ratio"):
                args.extend(["--aspect", aspect_ratio])
            if inputs.get("duration") is not None:
                args.extend(["--duration", str(int(str(inputs["duration"]).rstrip("s")))])
            for ref in _collect_video_refs(inputs):
                args.extend(["--ref", ref])
            if inputs.get("max_credits") is not None:
                args.extend(["--max-credits", str(int(inputs["max_credits"]))])
            if flow_project:
                args.extend(["--project", str(flow_project)])
            if output_path:
                args.extend(["--out-file", str(output_path)])
            if browser_visibility:
                args.extend(["--browser-visibility", str(browser_visibility)])

        elif op == "upscale":
            media_id = str(inputs.get("media_id") or inputs.get("source") or "").strip()
            if not media_id:
                return ToolResult(success=False, error="google_flow_video (upscale) requires 'media_id'.")
            args.extend(["video", "upscale", media_id])
            if inputs.get("scale"):
                args.extend(["--scale", str(inputs["scale"]).lower()])
            if output_dir:
                args.extend(["--out", str(output_dir)])
            elif output_path:
                args.extend(["--out", str(Path(str(output_path)).parent)])
            if flow_project:
                args.extend(["--project", str(flow_project)])
            if browser_visibility:
                args.extend(["--browser-visibility", str(browser_visibility)])

        elif op == "chain":
            manifest = str(inputs.get("manifest_path") or "").strip()
            if not manifest:
                return ToolResult(success=False, error="google_flow_video (chain) requires 'manifest_path'.")
            args.extend(["video", "chain", manifest, "--model", model_alias, "--yes"])
            if flow_project:
                args.extend(["--project", str(flow_project)])
            if output_dir:
                args.extend(["--out-dir", str(output_dir)])
            if browser_visibility:
                args.extend(["--browser-visibility", str(browser_visibility)])

        elif op == "assemble":
            clips = [str(c) for c in (inputs.get("clips") or []) if str(c).strip()]
            if not clips or not output_path:
                return ToolResult(success=False, error="google_flow_video (assemble) requires 'clips' and 'output_path'.")
            args.extend(["video", "assemble", *clips, "--out-file", str(output_path)])
            if inputs.get("music_path"):
                args.extend(["--music", str(inputs["music_path"])])
            if inputs.get("voiceover_path"):
                args.extend(["--voiceover", str(inputs["voiceover_path"])])

        elif op == "transcribe":
            source = str(inputs.get("source") or inputs.get("video_path") or "").strip()
            if not source:
                return ToolResult(success=False, error="google_flow_video (transcribe) requires 'source'/'video_path'.")
            args.extend(["video", "transcribe", source])
            if output_path:
                args.extend(["--out-file", str(output_path)])

        elif op == "captions":
            source = str(inputs.get("source") or inputs.get("video_path") or "").strip()
            if not source:
                return ToolResult(success=False, error="google_flow_video (captions) requires 'source'/'video_path'.")
            args.extend(["video", "captions", source])
            if inputs.get("srt_path"):
                args.extend(["--srt", str(inputs["srt_path"])])
            if output_path:
                args.extend(["--out-file", str(output_path)])

        elif op == "download":
            media_id = str(inputs.get("media_id") or "").strip()
            if not media_id:
                return ToolResult(success=False, error="google_flow_video (download) requires 'media_id'.")
            args.extend(["download", media_id])
            if output_dir:
                args.extend(["--out", str(output_dir)])
            elif output_path:
                args.extend(["--out", str(Path(str(output_path)).parent)])

        try:
            payload = run_gflow(args, profile=profile)
        except GoogleFlowError as exc:
            return ToolResult(success=False, error=str(exc), data={"flow_error": exc.payload})

        paths = extract_output_paths(payload, explicit_out=str(output_path) if output_path else None)
        primary_out = paths[0] if paths else (str(output_path) if output_path else None)
        data: dict[str, Any] = {
            "provider": self.provider,
            "model": model_alias,
            "operation": op,
            "outputs": paths,
            "flow_response": payload,
        }
        if primary_out:
            data["output_path"] = primary_out
        if payload.get("media_id"):
            data["media_id"] = payload["media_id"]

        return ToolResult(
            success=True,
            data=data,
            artifacts=paths,
            cost_usd=0.0,
            model=model_alias,
        )
