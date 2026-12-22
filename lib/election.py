"""Elections: a paid action runs only with an election ID the human approved.

Flow (identical for the MCP server, the ``om`` CLI and the agent):
  1. ``quote_runway(...)`` or ``quote_flow(...)`` -> credits and cost shown to the human.
  2. The human elects it -> ``record_election(...)`` writes a ``paid_election`` decision
     (user_approved=True, cost, election_id) to the project's decision log.
  3. Before the paid call, ``require(project_dir, election_id)`` checks the log; no election, no call.
Free actions (CC0 museums, Pexels, Pixabay, seeded drawing, local layout) need no election.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Optional

import yaml

from lib import decision_log
from tools._google_flow.client import (
    FLOW_IMAGE_MODEL_WIRE,
    resolve_flow_image_model,
    resolve_flow_video_model,
)

COSTS = Path(__file__).resolve().parents[1] / "config" / "runway_costs.yaml"
FLOW_COSTS = Path(__file__).resolve().parents[1] / "config" / "google_flow_costs.yaml"

_FLOW_IMAGE_OPS = frozenset({"image", "t2i", "i2i", "layers", "svg", "image_upscale", "upscale_2k", "upscale_4k"})
_FLOW_VIDEO_OPS = frozenset({"video", "t2v", "i2v", "r2v", "video_edit", "extend", "video_extend", "video_upscale", "movie_run"})


class ElectionRequired(PermissionError):
    """Raised when a paid action is attempted without an approved election."""


def quote_runway(model: str = "gen4_image", count: int = 1, resolution: str = "1080p",
                 seconds: float = 0) -> dict[str, Any]:
    table = yaml.safe_load(COSTS.read_text(encoding="utf-8"))
    if model in table["image"]:
        per = table["image"][model]
        credits_each = per.get(resolution, per.get("any"))
        if credits_each is None:
            raise ValueError(f"{model} has no price for {resolution}: {sorted(per)}")
        credits = credits_each * count
    elif model in table["video_per_second"]:
        credits_each = table["video_per_second"][model] * seconds
        credits = credits_each * count
    else:
        raise ValueError(f"unknown Runway model {model!r}; known: {sorted(table['image']) + sorted(table['video_per_second'])}")
    return {"provider": "runway_mcp", "model": model, "count": count, "resolution": resolution,
            "credits_each": credits_each, "credits": credits, "usd": round(credits * table["credit_usd"], 2),
            "source": str(COSTS.relative_to(COSTS.parents[1]))}


def quote_flow(
    model: str = "nano3",
    count: int = 1,
    operation: str = "t2i",
    aspect: str = "16:9",
    duration: int = 0,
    resolution: str = "720p",
) -> dict[str, Any]:
    """Quote a Google Flow image or video generation (enforcing Nano Banana 3 for images)."""
    table = yaml.safe_load(FLOW_COSTS.read_text(encoding="utf-8"))
    op = (operation or "t2i").strip().lower()

    if op in _FLOW_IMAGE_OPS:
        canonical_model = resolve_flow_image_model(model)
        img_rates = table["image"][canonical_model]
        rate_key = {
            "image": "t2i",
            "image_upscale": "upscale_2k",
        }.get(op, op)
        credits_each = img_rates.get(rate_key, 0)
        credits = credits_each * count
        return {
            "provider": "google_flow",
            "model": canonical_model,
            "model_wire": FLOW_IMAGE_MODEL_WIRE,
            "operation": op,
            "count": count,
            "aspect": aspect,
            "resolution": resolution,
            "credits_each": credits_each,
            "credits": credits,
            "usd": 0.0,
            "billing": table.get("billing", "google_flow_credits"),
            "source": str(FLOW_COSTS.relative_to(FLOW_COSTS.parents[1])),
        }

    if op in _FLOW_VIDEO_OPS:
        canonical_model = resolve_flow_video_model(model, default="omni-1.2-flash")
        vid_rates = table["video"][canonical_model]
        rate_key = {
            "video": "per_clip",
            "t2v": "per_clip",
            "i2v": "per_clip",
            "r2v": "per_clip",
            "video_edit": "edit",
            "extend": "extend",
            "video_extend": "extend",
            "video_upscale": "upscale_4k" if str(resolution).lower() == "4k" else "upscale_1080p",
            "movie_run": "per_clip",
        }.get(op, "per_clip")
        credits_each = vid_rates.get(rate_key, 20)
        credits = credits_each * count
        return {
            "provider": "google_flow",
            "model": canonical_model,
            "operation": op,
            "count": count,
            "aspect": aspect,
            "duration": duration,
            "resolution": resolution,
            "credits_each": credits_each,
            "credits": credits,
            "usd": 0.0,
            "billing": table.get("billing", "google_flow_credits"),
            "source": str(FLOW_COSTS.relative_to(FLOW_COSTS.parents[1])),
        }

    raise ValueError(f"unknown Google Flow operation {operation!r}")


def record_election(project_dir: str | Path, *, stage: str, subject: str, quote: dict[str, Any],
                    reason: str, actor: str = "human", options: Optional[list[dict[str, Any]]] = None) -> dict[str, Any]:
    """The human said yes to this paid call (with this cost). Returns the decision with its election_id."""
    eid = "el-" + uuid.uuid4().hex[:10]
    provider = quote.get("provider", "runway_mcp")
    if provider == "google_flow":
        via = "Google Flow"
    elif provider == "runway_mcp":
        via = "Runway MCP"
    else:
        via = provider
    opts = options or [
        {"option_id": "pay", "label": f"{quote['model']} x{quote['count']} via {via}", "score": 1,
         "reason": f"{quote['credits']} credits (~${quote['usd']})"},
        {"option_id": "free", "label": "free route (museums, Pexels, Pixabay, seeded drawing)", "score": 0,
         "reason": "no cost"}]
    return decision_log.record(project_dir, stage=stage, category="paid_election", subject=subject, options=opts,
                               selected="pay", reason=reason, actor=actor, user_approved=True, election_id=eid,
                               cost={"amount": float(quote["credits"]), "unit": "credits", "provider": provider})


def check_dual_provider_coverage(project_dir: str | Path) -> dict[str, Any]:
    """Check whether a project's paid elections cover BOTH Google Flow and Runway MCP."""
    by_provider: dict[str, int] = {}
    for d in decision_log.load(project_dir)["decisions"]:
        if d.get("category") != "paid_election" or not d.get("user_approved"):
            continue
        cost = d.get("cost") or {}
        prov = str(cost.get("provider") or "").strip()
        if prov:
            by_provider[prov] = by_provider.get(prov, 0) + 1
    has_flow = by_provider.get("google_flow", 0) > 0
    has_runway = by_provider.get("runway_mcp", 0) > 0
    missing: list[str] = []
    if not has_flow:
        missing.append("google_flow")
    if not has_runway:
        missing.append("runway_mcp")
    return {
        "providers_used": sorted(by_provider),
        "has_google_flow": has_flow,
        "has_runway_mcp": has_runway,
        "dual_provider_satisfied": has_flow and has_runway,
        "missing_providers": missing,
        "elections_by_provider": by_provider,
    }


def require(project_dir: str | Path, election_id: Optional[str]) -> dict[str, Any]:
    """Return the approved election or raise ElectionRequired."""
    if not election_id:
        raise ElectionRequired("this action costs credits: quote it, let the human elect it, then pass election_id")
    for d in decision_log.load(project_dir)["decisions"]:
        if d.get("category") == "paid_election" and d.get("election_id") == election_id and d.get("user_approved"):
            return d
    raise ElectionRequired(f"no approved election {election_id!r} in {decision_log.path(project_dir)}")
