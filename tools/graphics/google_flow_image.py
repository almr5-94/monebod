"""Google Flow image tool (Nano Banana 3 mandatory, plus layers, SVG, 2K/4K upscale, upload)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tools._google_flow.client import (
    FLOW_IMAGE_ASPECTS,
    FLOW_IMAGE_MODEL,
    FLOW_IMAGE_MODEL_WIRE,
    GoogleFlowError,
    archive_existing_media,
    extract_output_paths,
    find_gflow_binary,
    has_saved_profile,
    resolve_flow_image_model,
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


def _collect_refs(inputs: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    for key in ("refs", "images", "image_paths", "image_urls"):
        val = inputs.get(key)
        if isinstance(val, (list, tuple)):
            for item in val:
                if item and str(item).strip():
                    refs.append(str(item).strip())
    for key in ("ref", "image_path", "image_url"):
        val = inputs.get(key)
        if val and str(val).strip():
            s = str(val).strip()
            if s not in refs:
                refs.append(s)
    return refs


class GoogleFlowImage(BaseTool):
    """Google Flow image generation & editing strictly pinned to Nano Banana 3 (`nano3`)."""

    name = "google_flow_image"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "image_generation"
    provider = "google_flow"
    stability = ToolStability.PRODUCTION
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API
    quality_score = 0.92
    agent_skills = ["google-flow"]

    dependencies: list[str] = []
    install_instructions = (
        "Install gflow-cli (`uv tool install gflow-cli`) and authenticate once "
        "with `gflow auth login --browser chrome`."
    )

    capabilities = [
        "generate_image",
        "text_to_image",
        "image_to_image",
        "image_edit",
        "rgba_layers",
        "layered_svg",
        "image_upscale",
        "image_upload",
        "character_reference",
        "nanobanana3",
    ]
    supports = {
        "text_to_image": True,
        "image_edit": True,
        "style_transfer": True,
        "multiple_reference_images": True,
        "max_references": 14,
        "character_consistency": True,
        "rgba_layers": True,
        "layered_svg": True,
        "upscale_2k_4k": True,
        "thinking_level": True,
        "nanobanana3": True,
    }
    best_for = [
        "Nano Banana 3 (BELUGA_THINKING_MED) photorealistic and editorial stills",
        "multi-reference image-to-image consistency (up to 14 refs + Flow @Character entities)",
        "RGBA transparent layer extraction (image layers) and layered vector SVG (image svg)",
        "2K/4K Flow image upscaling",
        "dual-provider image production paired with Runway MCP",
    ]
    not_good_for = ["AI video generation (use google_flow_video + Runway MCP)"]

    input_schema = {
        "type": "object",
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["auto", "t2i", "i2i", "layers", "svg", "upscale", "upload"],
                "default": "auto",
            },
            "prompt": {"type": "string", "description": "Prompt text for generation, edit, layers, or SVG."},
            "model": {
                "type": "string",
                "enum": ["nano3", "nano-3", "BELUGA_THINKING_MED"],
                "default": FLOW_IMAGE_MODEL,
                "description": "Pinned to Nano Banana 3 (`nano3` / `BELUGA_THINKING_MED`).",
            },
            "aspect_ratio": {
                "type": "string",
                "enum": list(FLOW_IMAGE_ASPECTS),
                "default": "16:9",
            },
            "n": {"type": "integer", "minimum": 1, "maximum": 4, "default": 1},
            "count": {"type": "integer", "minimum": 1, "maximum": 4},
            "generation_mode": {"type": "string", "enum": ["generate", "edit"]},
            "image_path": {"type": "string"},
            "image_paths": {"type": "array", "items": {"type": "string"}},
            "images": {"type": "array", "items": {"type": "string"}},
            "refs": {"type": "array", "items": {"type": "string"}},
            "media_id": {"type": "string", "description": "Flow media UUID for upscale/layers/svg."},
            "scale": {"type": "string", "enum": ["2k", "4k"], "default": "2k"},
            "embed": {"type": "boolean", "default": True},
            "thinking_level": {"type": "string", "enum": ["low", "medium", "high"]},
            "reference_entities": {"type": "array", "items": {"type": "string"}},
            "reference_entity_names": {"type": "array", "items": {"type": "string"}},
            "prompt_tools": {"type": "array", "items": {"type": "string"}},
            "instructions": {"type": "array", "items": {"type": "string"}},
            "ui_mode": {"type": "string", "enum": ["auto", "classic", "agentic"]},
            "flow_project": {"type": "string"},
            "flow_project_name": {"type": "string"},
            "profile": {"type": "string"},
            "browser_visibility": {"type": "string", "enum": ["auto", "headless", "headed"]},
            "output_path": {"type": "string"},
            "output_dir": {"type": "string"},
        },
    }
    output_schema = {"type": "object"}
    artifact_schema = {"artifact": "image"}
    resource_profile = ResourceProfile(cpu_cores=2, ram_mb=1024, disk_mb=200, network_required=True)
    retry_policy = RetryPolicy(max_retries=1, backoff_seconds=2.0, retryable_errors=["429", "503"])

    def check_dependencies(self) -> None:
        if not find_gflow_binary():
            raise DependencyError(f"gflow binary not found. {self.install_instructions}")
        if not has_saved_profile():
            raise DependencyError(f"No authenticated Google Flow profile found. {self.install_instructions}")

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        # Billed to Google Flow plan quota/credits, not separate USD API billing.
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        try:
            self.check_dependencies()
        except DependencyError as exc:
            return ToolResult(success=False, error=str(exc))

        op = str(inputs.get("operation") or "auto").strip().lower()
        refs = _collect_refs(inputs)
        if op == "auto":
            op = "i2i" if (refs or inputs.get("generation_mode") == "edit") else "t2i"

        model_alias = FLOW_IMAGE_MODEL
        if op in ("t2i", "i2i"):
            try:
                model_alias = resolve_flow_image_model(inputs.get("model"))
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
        args: list[str] = ["image"]

        if op in ("t2i", "i2i"):
            prompt = str(inputs.get("prompt") or "").strip()
            if not prompt:
                return ToolResult(success=False, error=f"google_flow_image ({op}) requires 'prompt'.")
            if op == "i2i" and not refs:
                return ToolResult(success=False, error="google_flow_image (i2i) requires at least one reference image.")

            args.extend([op, "--provider", "flow", "--model", model_alias])
            if inputs.get("aspect_ratio"):
                args.extend(["--aspect", str(inputs["aspect_ratio"])])
            count = inputs.get("count", inputs.get("n"))
            if count is not None:
                args.extend(["-n", str(int(count))])
            for ref in refs:
                args.extend(["--ref", ref])
            if output_path:
                args.extend(["--out-file", str(output_path)])
            elif output_dir:
                args.extend(["--out", str(output_dir)])
            if flow_project:
                args.extend(["--project", str(flow_project)])
            if flow_project_name:
                args.extend(["--project-name", str(flow_project_name)])
            for eid in inputs.get("reference_entities") or []:
                args.extend(["--reference-entity", str(eid)])
            for ename in inputs.get("reference_entity_names") or []:
                args.extend(["--reference-entity-name", str(ename)])
            for ptool in inputs.get("prompt_tools") or []:
                args.extend(["-t", str(ptool)])
            for inst in inputs.get("instructions") or []:
                args.extend(["-i", str(inst)])
            if inputs.get("ui_mode"):
                args.extend(["--ui-mode", str(inputs["ui_mode"])])
            if inputs.get("thinking_level"):
                args.extend(["--thinking-level", str(inputs["thinking_level"])])
            if browser_visibility:
                args.extend(["--browser-visibility", str(browser_visibility)])
            args.append(prompt)

        elif op == "layers":
            source = str(inputs.get("media_id") or (refs[0] if refs else "") or "").strip()
            if not source:
                return ToolResult(success=False, error="google_flow_image (layers) requires 'media_id' or 'image_path'.")
            args.extend(["layers", source])
            if inputs.get("prompt"):
                args.extend(["--prompt", str(inputs["prompt"])])
            if flow_project:
                args.extend(["--project", str(flow_project)])
            if output_dir:
                args.extend(["--out-dir", str(output_dir)])
            elif output_path:
                args.extend(["--out-dir", str(Path(str(output_path)).parent)])
            if browser_visibility:
                args.extend(["--browser-visibility", str(browser_visibility)])

        elif op == "svg":
            prompt = str(inputs.get("prompt") or "").strip()
            if not prompt:
                return ToolResult(success=False, error="google_flow_image (svg) requires 'prompt'.")
            args.extend(["svg", prompt])
            if inputs.get("aspect_ratio"):
                args.extend(["--aspect", str(inputs["aspect_ratio"])])
            base_img = inputs.get("media_id") or inputs.get("image_path")
            if base_img:
                args.extend(["--image", str(base_img)])
            for ref in refs:
                if str(ref) != str(base_img):
                    args.extend(["--ref", str(ref)])
            if inputs.get("embed") is False:
                args.append("--no-embed")
            elif inputs.get("embed") is True:
                args.append("--embed")
            if flow_project:
                args.extend(["--project", str(flow_project)])
            if output_dir:
                args.extend(["--out-dir", str(output_dir)])
            elif output_path:
                args.extend(["--out-dir", str(Path(str(output_path)).parent)])
            if browser_visibility:
                args.extend(["--browser-visibility", str(browser_visibility)])

        elif op == "upscale":
            media_id = str(inputs.get("media_id") or "").strip()
            if not media_id:
                return ToolResult(success=False, error="google_flow_image (upscale) requires 'media_id'.")
            scale = str(inputs.get("scale") or "2k").strip().lower()
            args.extend(["upscale", media_id, "--scale", scale])
            if output_dir:
                args.extend(["--out", str(output_dir)])
            elif output_path:
                args.extend(["--out", str(Path(str(output_path)).parent)])
            if flow_project:
                args.extend(["--project", str(flow_project)])

        elif op == "upload":
            img = str(inputs.get("image_path") or (refs[0] if refs else "") or "").strip()
            if not img:
                return ToolResult(success=False, error="google_flow_image (upload) requires 'image_path'.")
            args.extend(["upload", img])
            if flow_project:
                args.extend(["--project", str(flow_project)])

        else:
            return ToolResult(success=False, error=f"Unsupported google_flow_image operation {op!r}.")

        try:
            payload = run_gflow(args, profile=profile)
        except GoogleFlowError as exc:
            return ToolResult(success=False, error=str(exc), data={"flow_error": exc.payload})

        paths = extract_output_paths(payload, explicit_out=str(output_path) if output_path else None)
        primary_out = paths[0] if paths else (str(output_path) if output_path else None)
        data: dict[str, Any] = {
            "provider": self.provider,
            "model": model_alias,
            "model_wire": FLOW_IMAGE_MODEL_WIRE,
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
