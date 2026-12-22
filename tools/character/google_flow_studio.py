"""Google Flow studio companion tool (characters, Agent-Mode instructions, scenes, movies, voice, credits)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tools._google_flow.client import (
    GoogleFlowError,
    archive_existing_media,
    extract_output_paths,
    find_gflow_binary,
    has_saved_profile,
    run_gflow,
)
from tools.base_tool import (
    BaseTool,
    DependencyError,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

_FREE_OR_READONLY_OPS = frozenset(
    {
        "auth_status",
        "credits",
        "models",
        "prompt_tools",
        "capabilities",
        "project_list",
        "project_create",
        "character_list",
        "character_show",
        "character_voices",
        "character_rm",
        "instructions_list",
        "instructions_add",
        "instructions_enable",
        "instructions_disable",
        "instructions_rm",
        "instructions_toggle_mode",
        "instructions_apply",
        "movie_template",
        "scene_show",
        "data_list",
    }
)


class GoogleFlowStudio(BaseTool):
    """Full-ecosystem wrapper around Google Flow's studio, character, brief, and project commands."""

    name = "google_flow_studio"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "google_flow_studio"
    provider = "google_flow"
    stability = ToolStability.PRODUCTION
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.API
    agent_skills = ["google-flow"]

    dependencies: list[str] = []
    install_instructions = (
        "Install gflow-cli (`uv tool install gflow-cli`) and authenticate once "
        "with `gflow auth login --browser chrome`."
    )

    capabilities = [
        "auth_status",
        "credits",
        "models",
        "prompt_tools",
        "capabilities",
        "project_management",
        "character_management",
        "agent_instructions",
        "movie_pipeline",
        "scene_compose",
        "voice_tts",
        "audio_sfx",
        "catalog_list",
    ]
    supports = {
        "characters": True,
        "agent_mode_instructions": True,
        "movie_toml": True,
        "scene_compose": True,
        "credits_preflight": True,
        "live_model_catalog": True,
    }
    best_for = [
        "managing Flow @Character entities and preset voices",
        "managing persistent Agent-Mode project instruction cards",
        "running multi-scene Flow movie.toml & Scene compositions",
        "credit-free preflight checks (auth_status, credits, models, catalog)",
    ]

    input_schema = {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": [
                    "auth_status",
                    "credits",
                    "models",
                    "prompt_tools",
                    "capabilities",
                    "project_list",
                    "project_create",
                    "character_create",
                    "character_list",
                    "character_show",
                    "character_voices",
                    "character_rm",
                    "instructions_list",
                    "instructions_add",
                    "instructions_enable",
                    "instructions_disable",
                    "instructions_rm",
                    "instructions_toggle_mode",
                    "instructions_apply",
                    "movie_run",
                    "movie_template",
                    "scene_create",
                    "scene_show",
                    "voice_tts",
                    "audio_generate",
                    "data_list",
                ],
            },
            "profile": {"type": "string"},
            "flow_project": {"type": "string"},
            "title": {"type": "string"},
            "name": {"type": "string"},
            "card_id": {"type": "string"},
            "character_id": {"type": "string"},
            "face_prompt": {"type": "string"},
            "body_prompt": {"type": "string"},
            "image_path": {"type": "string"},
            "body_image_path": {"type": "string"},
            "voice": {"type": "string"},
            "personality": {"type": "string"},
            "format_prompt": {"type": "boolean", "default": False},
            "text": {"type": "string"},
            "refs": {"type": "array", "items": {"type": "string"}},
            "enabled": {"type": "boolean"},
            "manifest_path": {"type": "string"},
            "clip_refs": {"type": "array", "items": {"type": "string"}},
            "scene_id": {"type": "string"},
            "data_kind": {"type": "string", "enum": ["images", "videos", "projects", "errors", "profiles"], "default": "images"},
            "provider": {"type": "string", "enum": ["edge", "gemini"], "default": "edge"},
            "dry_run": {"type": "boolean", "default": False},
            "stitch": {"type": "boolean", "default": False},
            "max_credits": {"type": "integer", "minimum": 0},
            "output_path": {"type": "string"},
            "output_dir": {"type": "string"},
        },
    }
    output_schema = {"type": "object"}
    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=512, disk_mb=100, network_required=True)

    def check_dependencies(self) -> None:
        if not find_gflow_binary():
            raise DependencyError(f"gflow binary not found. {self.install_instructions}")
        if not has_saved_profile():
            raise DependencyError(f"No authenticated Google Flow profile found. {self.install_instructions}")

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def is_credit_free_operation(self, operation: str) -> bool:
        return operation in _FREE_OR_READONLY_OPS

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        try:
            self.check_dependencies()
        except DependencyError as exc:
            return ToolResult(success=False, error=str(exc))

        op = str(inputs.get("operation") or "").strip().lower()
        profile = inputs.get("profile")
        flow_project = inputs.get("flow_project")
        output_path = inputs.get("output_path")
        output_dir = inputs.get("output_dir")

        if output_path:
            out_p = Path(str(output_path))
            out_p.parent.mkdir(parents=True, exist_ok=True)
            archive_existing_media(out_p)
        if output_dir:
            Path(str(output_dir)).mkdir(parents=True, exist_ok=True)

        args: list[str] = []
        append_json = True

        if op == "auth_status":
            args = ["auth", "status"]
            append_json = False
        elif op == "credits":
            args = ["credits", "user"]
        elif op == "models":
            args = ["models", "list"]
        elif op == "prompt_tools":
            args = ["tools", "list"]
        elif op == "capabilities":
            args = ["capabilities"]
        elif op == "project_list":
            args = ["project", "list"]
        elif op == "project_create":
            args = ["project", "create"]
            if inputs.get("title") or inputs.get("name"):
                args.extend(["--title", str(inputs.get("title") or inputs.get("name"))])
        elif op == "character_list":
            if not flow_project:
                return ToolResult(success=False, error="character_list requires 'flow_project'.")
            args = ["character", "list", "--project", str(flow_project)]
        elif op == "character_show":
            if not flow_project:
                return ToolResult(success=False, error="character_show requires 'flow_project'.")
            args = ["character", "show", "--project", str(flow_project)]
            if inputs.get("character_id"):
                args.extend(["--id", str(inputs["character_id"])])
            elif inputs.get("name"):
                args.extend(["--name", str(inputs["name"])])
        elif op == "character_voices":
            args = ["character", "voices"]
        elif op == "character_rm":
            if not flow_project:
                return ToolResult(success=False, error="character_rm requires 'flow_project'.")
            args = ["character", "rm", "--project", str(flow_project)]
            if inputs.get("character_id"):
                args.extend(["--id", str(inputs["character_id"])])
            elif inputs.get("name"):
                args.extend(["--name", str(inputs["name"])])
        elif op == "character_create":
            name = str(inputs.get("name") or "").strip()
            if not flow_project or not name:
                return ToolResult(success=False, error="character_create requires 'flow_project' and 'name'.")
            args = ["character", "create", "--project", str(flow_project), "--name", name]
            if inputs.get("image_path"):
                args.extend(["--image", str(inputs["image_path"])])
                if inputs.get("body_image_path"):
                    args.extend(["--body-image", str(inputs["body_image_path"])])
            elif inputs.get("face_prompt"):
                args.extend(["--face-prompt", str(inputs["face_prompt"])])
                if inputs.get("body_prompt"):
                    args.extend(["--body-prompt", str(inputs["body_prompt"])])
            else:
                return ToolResult(success=False, error="character_create requires 'image_path' or 'face_prompt'.")
            if inputs.get("voice"):
                args.extend(["--voice", str(inputs["voice"])])
            if inputs.get("personality"):
                args.extend(["--personality", str(inputs["personality"])])
            if inputs.get("format_prompt"):
                args.append("--format-prompt")
        elif op == "instructions_list":
            if not flow_project:
                return ToolResult(success=False, error="instructions_list requires 'flow_project'.")
            args = ["instructions", "list", "--project", str(flow_project)]
        elif op == "instructions_add":
            title = str(inputs.get("title") or inputs.get("name") or "").strip()
            text = str(inputs.get("text") or "").strip()
            if not flow_project or not title or not text:
                return ToolResult(success=False, error="instructions_add requires 'flow_project', 'title', and 'text'.")
            args = ["instructions", "add", title, "--text", text, "--project", str(flow_project)]
            for ref in inputs.get("refs") or []:
                args.extend(["--ref", str(ref)])
            if inputs.get("enabled") is False:
                args.append("--disabled")
            append_json = False
        elif op in ("instructions_enable", "instructions_disable", "instructions_rm"):
            sub = op.split("_", 1)[1]
            if not flow_project:
                return ToolResult(success=False, error=f"{op} requires 'flow_project'.")
            args = ["instructions", sub, "--project", str(flow_project)]
            if inputs.get("card_id"):
                args.extend(["--id", str(inputs["card_id"])])
            elif inputs.get("title") or inputs.get("name"):
                args.append(str(inputs.get("title") or inputs.get("name")))
            append_json = False
        elif op == "instructions_toggle_mode":
            if not flow_project:
                return ToolResult(success=False, error="instructions_toggle_mode requires 'flow_project'.")
            args = ["instructions", "toggle-mode", "--project", str(flow_project)]
            if inputs.get("enabled") is True:
                args.append("--on")
            elif inputs.get("enabled") is False:
                args.append("--off")
            append_json = False
        elif op == "instructions_apply":
            manifest = str(inputs.get("manifest_path") or "").strip()
            if not flow_project or not manifest:
                return ToolResult(success=False, error="instructions_apply requires 'flow_project' and 'manifest_path'.")
            args = ["instructions", "apply", manifest, "--project", str(flow_project)]
            append_json = False
        elif op == "movie_run":
            manifest = str(inputs.get("manifest_path") or "").strip()
            if not manifest:
                return ToolResult(success=False, error="movie_run requires 'manifest_path'.")
            args = ["movie", "run", manifest]
            if output_dir:
                args.extend(["--out-dir", str(output_dir)])
            if inputs.get("dry_run"):
                args.append("--dry-run")
            if inputs.get("stitch"):
                args.append("--stitch")
            if inputs.get("max_credits") is not None:
                args.extend(["--max-credits", str(int(inputs["max_credits"]))])
            append_json = False
        elif op == "movie_template":
            out_target = str(output_path or inputs.get("manifest_path") or "movie.toml")
            args = ["movie", "template", out_target]
            append_json = False
        elif op == "scene_create":
            clip_refs = [str(c) for c in (inputs.get("clip_refs") or []) if str(c).strip()]
            if not clip_refs:
                return ToolResult(success=False, error="scene_create requires 'clip_refs'.")
            args = ["scene", "create", *clip_refs]
            if flow_project:
                args.extend(["--project", str(flow_project)])
            if output_path:
                args.extend(["--out-file", str(output_path)])
        elif op == "scene_show":
            scene_id = str(inputs.get("scene_id") or "").strip()
            if not scene_id:
                return ToolResult(success=False, error="scene_show requires 'scene_id'.")
            args = ["scene", "show", scene_id]
            if flow_project:
                args.extend(["--project", str(flow_project)])
        elif op == "voice_tts":
            text = str(inputs.get("text") or "").strip()
            if not text or not output_path:
                return ToolResult(success=False, error="voice_tts requires 'text' and 'output_path'.")
            args = [
                "voice",
                "tts",
                text,
                "--out-file",
                str(output_path),
                "--provider",
                str(inputs.get("provider") or "edge"),
            ]
            if inputs.get("voice"):
                args.extend(["--voice", str(inputs["voice"])])
        elif op == "audio_generate":
            manifest = str(inputs.get("manifest_path") or "").strip()
            if not manifest:
                return ToolResult(success=False, error="audio_generate requires 'manifest_path'.")
            args = ["audio", "generate", manifest]
            if inputs.get("dry_run"):
                args.append("--dry-run")
            if inputs.get("max_credits") is not None:
                args.extend(["--max-credits", str(int(inputs["max_credits"]))])
        elif op == "data_list":
            kind = str(inputs.get("data_kind") or "images").strip().lower()
            args = ["data", "list", kind]
        else:
            return ToolResult(success=False, error=f"Unsupported google_flow_studio operation {op!r}.")

        try:
            payload = run_gflow(args, profile=profile, append_json=append_json)
        except GoogleFlowError as exc:
            return ToolResult(success=False, error=str(exc), data={"flow_error": exc.payload})

        paths = extract_output_paths(payload, explicit_out=str(output_path) if output_path else None)
        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "operation": op,
                "outputs": paths,
                "flow_response": payload,
            },
            artifacts=paths,
            cost_usd=0.0,
        )
