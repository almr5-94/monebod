"""The script supervisor: continuity checks across the whole shot sheet, before a single credit is spent.

These are craft checks on the plan (the 180-degree line, screen direction, wardrobe, light direction, jump
cuts, reference limits), not rules over what a model writes. A blocker means the sheet points at something
that does not exist or cannot be generated as written; a warning is a continuity error a viewer would notice
unless a note explains it; a note is a heads-up.
"""

from __future__ import annotations

from typing import Any

from lib.film_company import vocab
from lib.film_company.shots import _get, index, is_cartoon, load_json, resolve_shots

OPPOSITE = {("left_to_right", "right_to_left"), ("right_to_left", "left_to_right")}
FLIP_DIR = {("left", "right"), ("right", "left"), ("front_left", "front_right"), ("front_right", "front_left"),
            ("back_left", "back_right"), ("back_right", "back_left")}


def _finding(severity: str, rule: str, shots: list[str], message: str, fix: str) -> dict[str, Any]:
    return {"severity": severity, "rule": rule, "shots": shots, "message": message, "fix": fix}


def _noted(shot: dict[str, Any]) -> bool:
    return bool((shot.get("continuity") or {}).get("notes"))


def check_continuity(bible: Any, shot_specs: Any) -> dict[str, Any]:
    bible = load_json(bible)
    specs = load_json(shot_specs)
    scenes = index(specs.get("scenes"))
    cast = index(bible.get("cast"))
    locs = index(bible.get("locations"))
    props = index(bible.get("props"))
    lenses = set((bible.get("look") or {}).get("camera_package", {}).get("lenses_mm") or [])
    fps = (bible.get("look") or {}).get("fps")
    f: list[dict[str, Any]] = []

    raw = specs.get("shots") or []
    ids = [s.get("id") for s in raw]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        f.append(_finding("blocker", "unique_ids", [dup], f"shot id {dup} is used twice", "give every shot its own id"))
    orders = [s.get("order") for s in raw if s.get("order") is not None]
    for dup in sorted({o for o in orders if orders.count(o) > 1}):
        f.append(_finding("blocker", "unique_order", [s["id"] for s in raw if s.get("order") == dup],
                          f"two shots share order {dup}", "renumber the story order"))

    for sc in scenes.values():
        if sc.get("location_id") not in locs:
            f.append(_finding("blocker", "known_location", [sc["id"]], f"scene {sc['id']} uses location "
                              f"{sc.get('location_id')!r}, which the bible does not have", "add it to bible.locations"))
        for cid, wset in (sc.get("wardrobe") or {}).items():
            sets = {w["id"] for w in (cast.get(cid) or {}).get("wardrobe_sets") or []}
            if cid not in cast:
                f.append(_finding("blocker", "known_cast", [sc["id"]], f"scene wardrobe names unknown cast {cid!r}", "add them to bible.cast"))
            elif wset not in sets:
                f.append(_finding("blocker", "known_wardrobe", [sc["id"]], f"{cid} has no wardrobe set {wset!r}",
                                  f"pick one of {sorted(sets)} or add it to the costume bible"))

    resolved = resolve_shots(bible, specs)["shots"]
    for s in resolved:
        sid = s.get("id")
        if s.get("scene_id") not in scenes:
            f.append(_finding("blocker", "known_scene", [sid], f"{sid} points at scene {s.get('scene_id')!r}, which is not on the sheet", "fix scene_id"))
        for ch in s["blocking"].get("characters") or []:
            cid = ch.get("cast_id")
            if cid not in cast:
                f.append(_finding("blocker", "known_cast", [sid], f"{sid} blocks unknown cast {cid!r}", "add them to bible.cast"))
                continue
            sets = {w["id"] for w in cast[cid].get("wardrobe_sets") or []}
            if ch.get("wardrobe_set") and ch["wardrobe_set"] not in sets:
                f.append(_finding("blocker", "known_wardrobe", [sid], f"{cid} has no wardrobe set {ch['wardrobe_set']!r}", f"use one of {sorted(sets)}"))
        in_shot = {c.get("cast_id") for c in s["blocking"].get("characters") or []}
        holders: dict[str, str] = {}
        for p in _get(s, "production_design.props", []) or []:
            pid = p.get("prop_id")
            if pid not in props:
                f.append(_finding("blocker", "known_prop", [sid], f"{sid} uses prop {pid!r}, which the bible does not have", "add it to bible.props"))
            holder = p.get("in_hand_of")
            if holder and holder not in in_shot:
                f.append(_finding("warning", "prop_in_hand", [sid], f"{pid} is in {holder}'s hands but {holder} is not blocked in {sid}",
                                  f"add {holder} to the blocking or clear in_hand_of"))
            if holder:
                holders[pid] = holder
        refs = s["_refs"]
        route = _get(s, "generation.route")
        r2v_limit = vocab.FLOW_R2V_REFS_BY_MODEL.get(_get(s, "generation.model") or "omni-1.2-flash", vocab.FLOW_MAX_R2V_REFS)
        if route == "flow_r2v" and len(refs["images"]) > r2v_limit:
            f.append(_finding("blocker", "reference_limit", [sid], f"{len(refs['images'])} references; Flow reference-to-video takes {r2v_limit}",
                              "keep the cast and hero prop references"))
        if len(refs["images"]) > vocab.FLOW_MAX_I2I_REFS:
            f.append(_finding("blocker", "reference_limit", [sid], f"{len(refs['images'])} references; Flow image-to-image takes {vocab.FLOW_MAX_I2I_REFS}", "trim references"))
        lens = _get(s, "camera.lens_mm")
        if lenses and lens and lens not in lenses:
            f.append(_finding("note", "lens_package", [sid], f"{lens}mm is not in the camera package {sorted(lenses)}", "use a package lens or add it to the bible"))
        sfps = _get(s, "camera.fps")
        if fps and sfps and sfps != fps and not _get(s, "edit.speed_ramp"):
            f.append(_finding("warning", "frame_rate", [sid], f"{sid} runs at {sfps} fps in a {fps} fps film with no speed ramp noted",
                              "note the slow-motion intent in edit.speed_ramp or match the project rate"))
        scene = scenes.get(s.get("scene_id"), {})
        if scene.get("time_of_day") and _get(s, "atmosphere.time_of_day") not in (scene.get("time_of_day"), None) \
                and (s.get("atmosphere") or {}).get("time_of_day") and not _noted(s):
            f.append(_finding("warning", "time_of_day", [sid], f"{sid} is set at {_get(s, 'atmosphere.time_of_day')} inside a {scene['time_of_day']} scene",
                              "match the scene or explain the time jump in continuity.notes"))
        if refs.get("people_visible") and not _get(s, "qc.face_gate", True):
            f.append(_finding("warning", "face_gate", [sid], f"{sid} shows a face with the face gate off", "the face gate always runs on frames with people"))
        if route in {"flow_keyframe_then_i2v", "flow_r2v", "generated_stepped", "drawn_keys"} and refs["cast"] and not refs["characters"] and not refs["images"]:
            f.append(_finding("warning", "identity_reference", [sid], f"{sid} has cast but no @Character or reference image, so the face will drift between shots",
                              "create the cast's Flow @Character or reference sheet in the bible stage"))

    # Shot-to-shot checks inside each scene.
    by_scene: dict[str, list[dict[str, Any]]] = {}
    for s in resolved:
        by_scene.setdefault(s.get("scene_id"), []).append(s)
    for sc_id, shots in by_scene.items():
        last_dir = None
        last_axis = None
        wardrobe_seen: dict[str, tuple[str, str]] = {}
        key_seen: tuple[str, str, int] | None = None
        for prev, cur in zip([None] + shots[:-1], shots):
            sid = cur.get("id")
            for ch in cur["blocking"].get("characters") or []:
                cid, w = ch.get("cast_id"), ch.get("wardrobe_set")
                if cid in wardrobe_seen and w and wardrobe_seen[cid][1] != w and not _noted(cur):
                    f.append(_finding("warning", "wardrobe_continuity", [wardrobe_seen[cid][0], sid],
                                      f"{cid} changes from {wardrobe_seen[cid][1]!r} to {w!r} inside scene {sc_id}",
                                      "keep the wardrobe, or note the change (time cut, she changed) in continuity.notes"))
                if w:
                    wardrobe_seen[cid] = (sid, w)
            d = _get(cur, "composition.screen_direction")
            if d in {"left_to_right", "right_to_left"}:
                if last_dir and (last_dir[1], d) in OPPOSITE and not _noted(cur):
                    f.append(_finding("warning", "screen_direction", [last_dir[0], sid],
                                      f"screen direction flips from {last_dir[1]} to {d} inside scene {sc_id}",
                                      "keep direction, show the turn on screen, or cut through a neutral shot"))
                last_dir = (sid, d)
            axis = _get(cur, "composition.axis_side")
            if axis:
                if last_axis and last_axis[1] != axis and not _noted(cur):
                    f.append(_finding("warning", "axis_180", [last_axis[0], sid], f"the camera crosses the 180-degree line between {last_axis[0]} and {sid}",
                                      "stay on one side of the line or cross on screen with a moving camera"))
                last_axis = (sid, axis)
            kd = _get(cur, "lighting.key.direction")
            kk = _get(cur, "lighting.key.color_temp_k")
            if kd and kk:
                if key_seen and (key_seen[1], kd) in FLIP_DIR and not _noted(cur):
                    f.append(_finding("warning", "light_direction", [key_seen[0], sid], f"the key light jumps from {key_seen[1]} to {kd} inside scene {sc_id}",
                                      "keep the motivated source on the same side"))
                if key_seen and abs(int(kk) - key_seen[2]) > 1500 and not _noted(cur):
                    f.append(_finding("warning", "color_temperature", [key_seen[0], sid], f"key colour temperature jumps {key_seen[2]}K to {kk}K inside one scene",
                                      "match within 1500K or note the light change"))
                key_seen = (sid, kd, int(kk))
            if prev is not None:
                same_size = _get(prev, "camera.shot_size") == _get(cur, "camera.shot_size")
                same_angle = _get(prev, "camera.angle") == _get(cur, "camera.angle")
                la, lb = _get(prev, "camera.lens_mm") or 0, _get(cur, "camera.lens_mm") or 0
                close_lens = la and lb and abs(la - lb) / max(la, lb) < 0.3
                if same_size and same_angle and close_lens and _get(cur, "edit.transition_in") in ("cut", "hard_cut") \
                        and _get(prev, "camera.shot_size") not in vocab.PEOPLE_FREE_SIZES:
                    f.append(_finding("warning", "jump_cut", [prev.get("id"), sid], f"{prev.get('id')} to {sid} cuts between the same size and angle",
                                      "change shot size or move the camera at least 30 degrees, or mark it a jump_cut"))

    if resolved:
        campaign = not is_cartoon(specs)  # an episode opens on a cold open and closes on a tag
        if campaign and resolved[0].get("beat") not in ("hook", None):
            f.append(_finding("note", "hook_first", [resolved[0]["id"]], "the film does not open on a hook beat", "open on the hook"))
        if campaign and resolved[-1].get("priority") != "end_card" and resolved[-1].get("beat") not in ("cta", "brand_outro"):
            f.append(_finding("note", "end_card_last", [resolved[-1]["id"]], "the film does not close on an end card or call to action",
                              "end on the product alone with the title and one call to action"))
        total = sum(float(s.get("duration_s") or 0) for s in resolved)
        cuts = (bible.get("deliverables") or {}).get("cutdowns_seconds") or []
        too_long = [c for c in cuts if c > total + 0.25]
        if too_long:
            f.append(_finding("note", "cutdown_length", [], f"the film runs {total:g}s, so the {too_long} s cutdowns cannot be cut from it",
                              "add shots, or drop those cutdowns from the deliverables"))

    order = {"blocker": 0, "warning": 1, "note": 2}
    f.sort(key=lambda x: order[x["severity"]])
    return {"version": "1.0", "passed": not any(x["severity"] == "blocker" for x in f),
            "checked_shots": len(resolved), "findings": f,
            "metadata": {"blockers": sum(x["severity"] == "blocker" for x in f),
                         "warnings": sum(x["severity"] == "warning" for x in f),
                         "notes": sum(x["severity"] == "note" for x in f)}}
