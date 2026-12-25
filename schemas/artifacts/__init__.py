"""Artifact schema loading and validation utilities."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema

SCHEMA_DIR = Path(__file__).parent

ARTIFACT_NAMES = [
    "research_brief",
    "proposal_packet",
    "brief",
    "script",
    "character_design",
    "rig_plan",
    "pose_library",
    "scene_plan",
    "action_timeline",
    "asset_manifest",
    "edit_decisions",
    "render_report",
    "publish_log",
    "review",
    "cost_log",
    "decision_log",
    "source_media_review",
    "final_review",
    "character_qa_report",
    "video_analysis_brief",
    # Print studio (image-studio and magazine pipelines)
    "print_brief",
    "studio_proposal",
    "editorial_copy",
    "layout_plan",
    "print_render",
    "print_review",
    # Family tree wall prints (family-tree pipeline)
    "family_records",
    # Editorial art stack and Maison (editorial-magazine, maison-* pipelines)
    "quality_gate",
    "maison_critique",
    "maison_inventory",
    "shot_list",
    # Extended production domains (games, interactive web/mobile, 3D, relight, CV, geo, audio, carousels)
    "game_manifest",
    "scrollytelling_spec",
    "relight_gbuffers",
    "world_3d_spec",
    "cv_telemetry",
    "geospatial_map",
    "web_app_spec",
    "mobile_app_spec",
    "podcast_episode",
    "carousel_deck",
    # Film company (campaign-film pipeline): bible -> atomic shots -> office -> continuity -> mix -> deliverables -> QC
    "production_bible",
    "shot_specs",
    "production_office",
    "continuity_report",
    "mix_report",
    "deliverables_plan",
    "qc_report",
    # Cartoon shows (cartoon-series and cartoon-episode pipelines)
    "style_pack",
    "series_bible",
    "continuity_ledger",
    "voice_cast",
    "season_plan",
]


def load_schema(name: str) -> dict:
    """Load a JSON schema by artifact name."""
    path = SCHEMA_DIR / f"{name}.schema.json"
    if not path.exists():
        raise FileNotFoundError(f"Schema not found: {path}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def validate_artifact(name: str, data: dict[str, Any]) -> None:
    """Validate artifact data against its schema. Raises on failure."""
    schema = load_schema(name)
    jsonschema.validate(instance=data, schema=schema)


def list_schemas() -> list[str]:
    """List all available artifact schema names."""
    return [p.stem.replace(".schema", "") for p in SCHEMA_DIR.glob("*.schema.json")]
