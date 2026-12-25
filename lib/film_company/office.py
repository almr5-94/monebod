"""The production office: budget, shoot order, call sheets and the elections still owed.

It prices every compiled request with the same quote tables the elections use (``lib/election.py``), groups
shots into shoot days the way a first AD would (one location, one cast and wardrobe per day, so references
stay locked), and lists every capability the human still has to elect. It spends nothing.
"""

from __future__ import annotations

from typing import Any, Optional

from lib import election
from lib.film_company.compiler import compile_sheet
from lib.film_company.shots import index, load_json


def _price(req: dict[str, Any]) -> dict[str, Any]:
    a = req.get("args") or {}
    line = {"provider": req.get("provider"), "operation": a.get("operation") or req.get("purpose"),
            "model": a.get("model"), "count": a.get("count", 1), "flow_credits": 0.0, "runway_credits": 0.0,
            "usd": 0.0, "free": bool(req.get("free"))}
    try:
        if req.get("provider") == "google_flow":
            q = election.quote_flow(a.get("model", "nano3"), a.get("count", 1), a.get("operation", "t2i"),
                                    a.get("aspect", "16:9"), int(a.get("duration") or 0), a.get("resolution", "720p"))
            line["flow_credits"] = float(q.get("credits") or 0)
            line["model"] = q.get("model", line["model"])
        elif req.get("provider") == "runway_mcp":
            q = election.quote_runway(a.get("model", "gen4_image"), a.get("count", 1), a.get("resolution", "1080p"),
                                      float(a.get("seconds") or 0))
            line["runway_credits"] = float(q.get("credits") or 0)
            line["usd"] = float(q.get("usd") or 0)
    except (ValueError, KeyError) as exc:
        line["unpriced"] = str(exc)
    line["free"] = line["free"] or (line["flow_credits"] == 0 and line["runway_credits"] == 0 and line["usd"] == 0
                                    and "unpriced" not in line)
    return line


def plan_office(bible: Any, shot_specs: Any, *, include_alternates: bool = False,
                style_pack: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    bible = load_json(bible)
    specs = load_json(shot_specs)
    compiled = compile_sheet(bible, specs, stage="shoot", style_pack=style_pack)
    scenes = index(specs.get("scenes"))
    locs = index(bible.get("locations"))
    shots_by_id = {s["id"]: s for s in specs.get("shots") or []}

    # Storyboard frames: one free Nano Banana 3 still per shot before any video credit is spent.
    lines: list[dict[str, Any]] = []
    for c in compiled["shots"]:
        lines.append({"shot_id": c["shot_id"], "department": "storyboard-artist", "item": "storyboard frame (nano3)",
                      "provider": "google_flow", "model": "nano3", "operation": "t2i", "count": 1,
                      "flow_credits": 0.0, "runway_credits": 0.0, "usd": 0.0, "free": True})
        for req in c["requests"] + (c["alternates"] if include_alternates else []):
            line = _price(req)
            dept = "generation-operator" if req.get("provider") in ("google_flow", "runway_mcp") else "producer"
            line.update({"shot_id": c["shot_id"], "department": dept,
                         "item": f"{req.get('purpose')} via {req.get('provider')}" + (" (alternate)" if req in c["alternates"] else "")})
            lines.append(line)

    totals = {"flow_credits": round(sum(x["flow_credits"] for x in lines), 2),
              "runway_credits": round(sum(x["runway_credits"] for x in lines), 2),
              "usd": round(sum(x["usd"] for x in lines), 2),
              "free_items": sum(1 for x in lines if x["free"]),
              "paid_items": sum(1 for x in lines if not x["free"])}
    prod = bible.get("production") or {}
    ceiling = {k: prod[f"budget_{k}"] for k in ("flow_credits", "runway_credits", "usd") if prod.get(f"budget_{k}") is not None}
    within = all(totals[k] <= v for k, v in ceiling.items()) if ceiling else True

    # Shoot days: one location + cast/wardrobe combination per day, in order of first appearance.
    days: list[dict[str, Any]] = []
    key_to_day: dict[tuple, dict[str, Any]] = {}
    for c in compiled["shots"]:
        raw = shots_by_id.get(c["shot_id"], {})
        sc = scenes.get(raw.get("scene_id"), {})
        chars = []
        for ch in (raw.get("blocking") or {}).get("characters") or []:
            chars.append((ch.get("cast_id"), ch.get("wardrobe_set") or (sc.get("wardrobe") or {}).get(ch.get("cast_id"))))
        key = (sc.get("location_id"), sc.get("time_of_day"), tuple(sorted(set(chars))))
        if key not in key_to_day:
            loc = locs.get(sc.get("location_id"), {})
            cast_words = ", ".join(f"{cid} in {w}" for cid, w in key[2]) or "no cast"
            day = {"day": len(days) + 1, "label": f"{loc.get('name', sc.get('location_id'))} ({sc.get('time_of_day', 'any time')}) - {cast_words}",
                   "shots": [], "location_id": sc.get("location_id"), "cast": sorted({cid for cid, _ in key[2] if cid}),
                   "why_grouped": "same location, light and wardrobe, so the references stay locked for every take"}
            key_to_day[key] = day
            days.append(day)
        key_to_day[key]["shots"].append(c["shot_id"])

    compiled_by_id = {c["shot_id"]: c for c in compiled["shots"]}
    cast = index(bible.get("cast"))
    call_sheets = []
    for day in days:
        loc = locs.get(day["location_id"], {})
        sc_times = {scenes.get(shots_by_id[s].get("scene_id"), {}).get("time_of_day") for s in day["shots"]}
        cast_rows = []
        for cid in day["cast"]:
            member = cast.get(cid, {})
            sets = sorted({ch.get("wardrobe_set") or (scenes.get(shots_by_id[s].get("scene_id"), {}).get("wardrobe") or {}).get(cid)
                           for s in day["shots"] for ch in (shots_by_id[s].get("blocking") or {}).get("characters") or []
                           if ch.get("cast_id") == cid} - {None})
            cast_rows.append({"cast_id": cid, "wardrobe_set": ", ".join(sets),
                              "references": [r for r in [member.get("flow_character_id")] + (member.get("reference_images") or []) if r]})
        props_used = sorted({p.get("prop_id") for s in day["shots"]
                             for p in (shots_by_id[s].get("production_design") or {}).get("props") or [] if p.get("prop_id")})
        shot_rows = []
        for sid in day["shots"]:
            c = compiled_by_id[sid]
            video = next((r for r in c["requests"] if r.get("purpose") in ("video", "edit")), c["requests"][0] if c["requests"] else {})
            shot_rows.append({"shot_id": sid, "route": c["route"], "model": (video.get("args") or {}).get("model"),
                              "duration_s": c["duration_s"], "references": c["references"]["images"] + c["references"]["characters"]})
        call_sheets.append({"day": day["day"], "location": loc.get("name", day["location_id"]),
                            "time_of_day": ", ".join(sorted(t for t in sc_times if t)), "cast": cast_rows, "props": props_used,
                            "shots": shot_rows,
                            "notes": ["make every keyframe first (free, Nano Banana 3), approve them, then spend video credits",
                                      "run the face gate on every frame with a person; a failed face is a new seed, never a retouch",
                                      "move rejected takes into components/ beside the work; never delete media",
                                      "record each clip's tool and media or job id beside the file"]})

    providers = {r["provider"] for c in compiled["shots"] for r in c["requests"]}
    needs_people = any(c["face_gate"] for c in compiled["shots"])
    has_dialogue = any((s.get("sound") or {}).get("dialogue") or (s.get("sound") or {}).get("vo_line") for s in specs.get("shots") or [])
    paid_video = [c["shot_id"] for c in compiled["shots"] if any(r.get("purpose") in ("video", "edit") for r in c["requests"])]
    stills = [c["shot_id"] for c in compiled["shots"] if any(r.get("purpose") in ("keyframe", "still")
              or str(r.get("purpose")).startswith("key drawing") for r in c["requests"])]
    elections = []
    if stills:
        elections.append({"capability": "image generation (keyframes and stills)", "shots": stills,
                          "options": ["google_flow_image nano3 (0 credits)", "Runway gen4_image (8 credits each at 1080p)",
                                      "free stock stills where a real photo serves"],
                          "why": "Rule Zero: the human picks the image tool before the first frame"})
    if paid_video:
        elections.append({"capability": "video generation", "shots": paid_video,
                          "options": ["google_flow_video omni-1.2-flash (3-15 s)", "google_flow_video veo-lite (4/6/8 s, native audio)",
                                      "Runway gen4_turbo (5/10 s)", "Runway gen4_aleph for edits", "free stock footage where it truly serves"],
                          "why": "every paid take is elected; the quote above is shown first"})
    if has_dialogue:
        elections.append({"capability": "voice", "shots": [s["id"] for s in specs.get("shots") or [] if (s.get("sound") or {}).get("dialogue") or (s.get("sound") or {}).get("vo_line")],
                          "options": ["google_flow_studio voice tts", "piper_tts (free, local)", "elevenlabs_tts"],
                          "why": "the cast's voice is a casting decision"})
    elections.append({"capability": "music", "shots": [],
                      "options": ["music_library (free)", "pixabay_music (free)", "freesound_music (free)", "generated score"],
                      "why": "free sources are checked in that order before any paid generation"})
    if not ({"google_flow", "runway_mcp"} <= providers) and paid_video:
        elections.append({"capability": "dual provider coverage", "shots": paid_video,
                          "options": ["elect at least one shot on the other provider", "owner waives the pairing for this film"],
                          "why": "the owner's rule pairs Google Flow and the Runway MCP on AI productions; only "
                                 + ", ".join(sorted(providers & {"google_flow", "runway_mcp"})) + " is planned"})
    if needs_people:
        elections.append({"capability": "face gate mode", "shots": [c["shot_id"] for c in compiled["shots"] if c["face_gate"]],
                          "options": ["local vision model (free)", "Claude vision review"], "why": "it runs on every frame with a person"})

    return {"version": "1.0",
            "budget": {"lines": lines, "totals": totals, "ceiling": ceiling, "within_ceiling": within},
            "schedule": {"days": days}, "call_sheets": call_sheets, "elections_needed": elections,
            "metadata": {"shots": len(compiled["shots"]), "providers_planned": sorted(providers),
                         "directed_share": compiled["summary"]["directed_share"]}}


def office_summary(office: dict[str, Any], *, ceiling: Optional[dict[str, Any]] = None) -> str:
    t = office["budget"]["totals"]
    return (f"{office['metadata']['shots']} shots over {len(office['schedule']['days'])} shoot days; "
            f"{t['flow_credits']:g} Flow credits, {t['runway_credits']:g} Runway credits, ${t['usd']:g}; "
            f"{t['free_items']} free items, {t['paid_items']} paid")
