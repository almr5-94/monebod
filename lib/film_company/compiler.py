"""Compile a resolved shot into the exact requests each generator needs.

Nothing here spends anything. The output is the argument set for ``prepare_flow_call`` /
``prepare_runway_call`` (which quote and lint), so the human elects every paid call as Rule Zero requires.

Prompt order is fixed so two runs of the same sheet give the same words: shot and lens, subject and
performance, composition, setting and design, light, atmosphere, look, then the constraints. The video prompt
leads with camera movement and action over time, and asks for natural sound only (the score is added in post).
"""

from __future__ import annotations

from typing import Any, Optional

from lib.film_company import vocab
from lib.film_company.shots import _get, index, load_json, resolve_shots

FACE_CONSTRAINT = "every face has two natural eyes with clearly visible pupils, anatomically correct hands"
ALWAYS_AVOID = ["on-screen text or captions", "watermarks", "logos other than the product's own",
                "distorted faces or hands", "extra fingers", "plastic-looking skin"]


# What any drawn style still bans. "Natural eyes" and "plastic-looking skin" are photographic asks and stay out.
DRAWN_AVOID = ["on-screen text or captions", "watermarks", "logos other than the product's own"]


def _face_line(shot: dict[str, Any], bible: dict[str, Any], style_pack: Optional[dict[str, Any]]) -> str:
    """The face wording: today's for films, the character's own face profile for a cartoon show."""
    if not style_pack:
        return FACE_CONSTRAINT
    default = (style_pack.get("eyes") or {}).get("profile", "two_eyes")
    cast = index(bible.get("cast"))
    ids = [ch.get("cast_id") for ch in (shot.get("blocking") or {}).get("characters") or []]
    profiles = {i: (cast.get(i) or {}).get("face_profile") or default for i in ids} or {"": default}
    unknown = sorted({p for p in profiles.values() if p != "natural" and p not in vocab.FACE_PROFILE_WORDS})
    if unknown:
        raise ValueError(f"unknown face profile {', '.join(unknown)}; use natural, {', '.join(vocab.FACE_PROFILE_WORDS)}")
    words = {i: FACE_CONSTRAINT if p == "natural" else vocab.FACE_PROFILE_WORDS[p] for i, p in profiles.items()}
    if len(set(words.values())) == 1:
        return next(iter(words.values()))
    return _join([f"{(cast.get(i) or {}).get('name', i)}: {w}" for i, w in words.items()], "; ")


def _join(parts: list[str], sep: str = ", ") -> str:
    return sep.join(p for p in (str(x).strip() for x in parts if x) if p)


def _sentence(parts: list[str]) -> str:
    s = _join(parts)
    return (s[0].upper() + s[1:] + ".") if s else ""


def _camera_block(shot: dict[str, Any]) -> str:
    cam = shot.get("camera", {})
    redundant = cam.get("angle") == "eye_level" and cam.get("height") == "eye"
    parts = [vocab.SHOT_SIZE.get(cam.get("shot_size", ""), ""), vocab.ANGLE.get(cam.get("angle", ""), ""),
             "" if redundant else vocab.HEIGHT.get(cam.get("height", ""), "")]
    if cam.get("lens_mm"):
        parts.append(vocab.lens_character(float(cam["lens_mm"])))
    if cam.get("aperture_f"):
        parts.append(f"f/{float(cam['aperture_f']):g}")
    parts.append(vocab.DOF.get(cam.get("depth_of_field", ""), ""))
    focus = cam.get("focus") or {}
    if focus.get("subject"):
        parts.append(f"focus on {focus['subject']}")
    if cam.get("anamorphic"):
        parts.append("anamorphic lens with oval bokeh and gentle horizontal flares")
    if cam.get("filtration"):
        parts.append(f"{cam['filtration']} diffusion")
    return _sentence(parts)


def _subject_block(shot: dict[str, Any], bible: dict[str, Any]) -> str:
    cast = index(bible.get("cast"))
    sentences = []
    for ch in shot.get("blocking", {}).get("characters") or []:
        member = cast.get(ch.get("cast_id"), {})
        ap = member.get("appearance") or {}
        who = _join([member.get("name") or ch.get("cast_id", ""), member.get("role"),
                     member.get("age_range") and f"aged {member['age_range']}"])
        look = _join([ap.get("face"), ap.get("hair") and f"hair {ap['hair']}", ap.get("skin") and f"skin {ap['skin']}",
                      ap.get("build") and f"{ap['build']} build", *(ap.get("distinguishing") or []),
                      ap.get("makeup") and f"makeup: {ap['makeup']}"])
        ward = {w["id"]: w for w in member.get("wardrobe_sets") or []}.get(ch.get("wardrobe_set", ""), {})
        wearing = _join(ward.get("items") or [])
        if ward.get("condition"):
            wearing = _join([wearing, ward["condition"]])
        acting = _join([ch.get("action"), ch.get("hands") and f"hands {ch['hands']}",
                        ch.get("eyeline") and f"looking at {ch['eyeline']}",
                        ch.get("emotion") and f"feeling {ch['emotion']}",
                        ch.get("micro_expression"), ch.get("position")])
        intensity = ch.get("intensity")
        if intensity:
            acting = _join([acting, ["barely there", "understated", "natural", "heightened", "full out"][int(intensity) - 1]
                            + " performance"])
        perf = member.get("performance") or {}
        sentences.append(_sentence([who, look, wearing and f"wearing {wearing}", acting,
                                    *(perf.get("mannerisms") or [])[:1]]))
    if not sentences and shot.get("description"):
        return ""
    return " ".join(s for s in sentences if s)


def _composition_block(shot: dict[str, Any]) -> str:
    comp = shot.get("composition", {})
    return _sentence([vocab.COMPOSITION.get(comp.get("rule", ""), ""),
                      comp.get("subject_position") and f"subject placed {comp['subject_position']}",
                      comp.get("foreground") and f"foreground: {comp['foreground']}",
                      comp.get("midground") and f"midground: {comp['midground']}",
                      comp.get("background") and f"background: {comp['background']}",
                      comp.get("headroom") and f"headroom {comp['headroom']}",
                      comp.get("lead_room") and f"lead room {comp['lead_room']}",
                      vocab.SCREEN_DIR.get(comp.get("screen_direction", ""), "") if comp.get("screen_direction") != "neutral" else ""])


def _setting_block(shot: dict[str, Any], bible: dict[str, Any]) -> str:
    loc = index(bible.get("locations")).get(shot.get("_refs", {}).get("location_id") or "", {})
    props = index(bible.get("props"))
    pd = shot.get("production_design", {})
    prop_words = []
    for p in pd.get("props") or []:
        meta = props.get(p.get("prop_id"), {})
        desc = meta.get("description") or meta.get("name") or p.get("prop_id")
        prop_words.append(_join([desc, p.get("state")], ", ") + (f" in {p['in_hand_of']}'s hands" if p.get("in_hand_of") else ""))
    palette = pd.get("palette_override") or []
    return _sentence([loc.get("description"), *(pd.get("set_dressing") or [])[:4], *prop_words,
                      palette and "colour accents " + _join([vocab.color_name(h) for h in palette], " and "),
                      pd.get("signage_text") and "signage left blank"])


def _light_block(shot: dict[str, Any]) -> str:
    li = shot.get("lighting", {})
    key = li.get("key") or {}
    rim = li.get("rim") or {}
    return _sentence([vocab.LIGHT_SETUP.get(li.get("setup", ""), ""), vocab.KEY_DIR.get(key.get("direction", ""), ""),
                      vocab.QUALITY.get(key.get("quality", ""), ""),
                      key.get("color_temp_k") and vocab.kelvin_words(int(key["color_temp_k"])),
                      li.get("fill_ratio") and vocab.fill_ratio_words(li["fill_ratio"]),
                      rim.get("on") and _join(["rim light", rim.get("color_temp_k") and vocab.kelvin_words(int(rim["color_temp_k"])),
                                               rim.get("color")], " "),
                      li.get("practicals") and "practicals: " + _join(li["practicals"]),
                      li.get("motivated_by") and f"light motivated by {li['motivated_by']}",
                      li.get("negative_fill") and "negative fill deepening one side"])


def _atmosphere_block(shot: dict[str, Any]) -> str:
    a = shot.get("atmosphere", {})
    tod = a.get("time_of_day", "")
    return _sentence([vocab.TOD.get(tod, "") if tod != "interior" else "",
                      vocab.WEATHER.get(a.get("weather", ""), ""), vocab.HAZE.get(a.get("haze", ""), ""),
                      a.get("particles"), a.get("wind") and f"wind {a['wind']}", a.get("season")])


def _look_block(bible: dict[str, Any], shot: dict[str, Any]) -> str:
    look = bible.get("look", {})
    pkg = look.get("camera_package") or {}
    grain = look.get("grain") or {}
    palette = look.get("palette") or []
    grade = shot.get("grade") or {}
    return _sentence([pkg.get("body") and f"shot on {pkg['body']}", pkg.get("lens_family") and f"{pkg['lens_family']} glass",
                      look.get("film_emulation") and f"{look['film_emulation']} film look",
                      grain.get("amount") and f"{grain.get('size', 'fine')} film grain",
                      look.get("halation") and "gentle halation on highlights",
                      look.get("contrast") and f"{look['contrast']} contrast",
                      palette and "palette of " + _join([vocab.color_name(h) for h in palette], ", "),
                      grade.get("look_note"), *(look.get("texture_keywords") or [])])


def _avoid(bible: dict[str, Any], shot: dict[str, Any], style_pack: Optional[dict[str, Any]] = None) -> list[str]:
    avoid = DRAWN_AVOID + list((style_pack.get("prompt") or {}).get("avoid") or []) if style_pack else list(ALWAYS_AVOID)
    avoid += (bible.get("look") or {}).get("never") or []
    avoid += (bible.get("brand") or {}).get("never") or []
    avoid += (bible.get("rules") or {}).get("never") or []
    avoid += (shot.get("generation") or {}).get("negative") or []
    avoid += (shot.get("qc") or {}).get("must_not_show") or []
    return list(dict.fromkeys(a for a in avoid if a))


def _motion_block(shot: dict[str, Any], bible: Optional[dict[str, Any]] = None) -> str:
    cam = shot.get("camera", {})
    mv = cam.get("movement") or {}
    mtype = mv.get("type", "static")
    move = vocab.MOVE.get(mtype, mtype)
    if mtype != "static":
        move = _join([move, vocab.SPEED.get(mv.get("speed", ""), ""), mv.get("path"),
                      mv.get("start") and f"from {mv['start']}", mv.get("end") and f"to {mv['end']}",
                      mv.get("motivation") and f"motivated by {mv['motivation']}"], " ")
    names = {m["id"]: m.get("name", m["id"]) for m in (bible or {}).get("cast") or [] if "id" in m}
    actions = [_join([names.get(c.get("cast_id"), c.get("cast_id")), c.get("action")], " ")
               for c in shot.get("blocking", {}).get("characters") or []]
    parts = [move, *actions]
    if cam.get("shutter_angle"):
        parts.append(vocab.shutter_character(float(cam["shutter_angle"])))
    edit = shot.get("edit") or {}
    if edit.get("speed_ramp"):
        parts.append(f"speed ramp: {edit['speed_ramp']}")
    return _sentence(parts)


def _sound_block(shot: dict[str, Any]) -> str:
    snd = shot.get("sound") or {}
    lines = []
    if snd.get("dialogue"):
        lines.append(f'spoken line: "{snd["dialogue"]}"')
    lines += [f"sound of {f}" for f in snd.get("foley") or []]
    lines += [f"{s['cue']}" for s in snd.get("sfx") or [] if s.get("cue")]
    if snd.get("ambience"):
        lines.append(f"ambience: {snd['ambience']}")
    lines.append("natural sound only, no music")
    return "Audio: " + _join(lines, "; ") + "."


def _flow_video_model(shot: dict[str, Any]) -> str:
    model = (shot.get("generation") or {}).get("model") or ""
    if model in vocab.FLOW_VIDEO_DURATIONS:
        return model
    return "omni-1.2-flash"


def _fit_duration(seconds: float, allowed: tuple[int, ...]) -> tuple[int, list[str]]:
    """Smallest allowed take that covers the shot (the editor trims), else the longest plus an extend note."""
    notes = []
    for d in allowed:
        if d >= seconds:
            return d, notes
    notes.append(f"shot runs {seconds:g}s, longer than the longest take ({allowed[-1]}s): plan a video extend or split")
    return allowed[-1], notes


def _video_aspect(aspect: str) -> tuple[str, list[str]]:
    if aspect in vocab.FLOW_VIDEO_ASPECTS:
        return aspect, []
    w, h = (float(x) for x in aspect.split(":"))
    target = "16:9" if w >= h else "9:16"
    return target, [f"Flow video renders only 16:9 or 9:16: generating {target} and cropping to {aspect} in finishing"]


def compile_shot(shot: dict[str, Any], bible: dict[str, Any], *, stage: str = "shoot",
                 aspect: Optional[str] = None, style_pack: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """One resolved shot -> prompts, Flow requests, Runway alternates, warnings."""
    aspect = aspect or (bible.get("look") or {}).get("aspect_ratio", "16:9")
    refs = shot.get("_refs") or {}
    people = refs.get("people_visible", False)
    avoid = _avoid(bible, shot, style_pack)
    blocks = {
        "camera": _camera_block(shot),
        "subject": _subject_block(shot, bible) or _sentence([shot.get("description", "")]),
        "composition": _composition_block(shot),
        "setting": _setting_block(shot, bible),
        "light": _light_block(shot),
        "atmosphere": _atmosphere_block(shot),
        "look": _look_block(bible, shot),
    }
    constraints = _sentence(([_face_line(shot, bible, style_pack)] if people else []) + ["no on-screen text; titles are added in finishing"])
    avoid_line = "Avoid: " + _join(avoid, "; ") + "."
    scene_line = _sentence([shot.get("description", "")])
    keyframe_prompt = " ".join(x for x in [scene_line, *blocks.values(), constraints, avoid_line] if x)
    motion = _motion_block(shot, bible)
    sound = _sound_block(shot)
    continuity_anchor = _sentence(["keep wardrobe, props and light exactly as in the start frame"])
    video_prompt = " ".join(x for x in [scene_line, motion, blocks["subject"], blocks["light"], blocks["atmosphere"],
                                        continuity_anchor, sound, avoid_line] if x)

    gen = shot.get("generation") or {}
    route = gen.get("route", "flow_keyframe_then_i2v")
    if route not in vocab.ROUTES:
        raise ValueError(f"shot {shot.get('id')}: unknown generation.route {route!r}; use one of {', '.join(vocab.ROUTES)}")
    duration = float(shot.get("duration_s") or 4)
    warnings: list[str] = []
    images = list(refs.get("images") or [])
    characters = list(refs.get("characters") or [])
    requests: list[dict[str, Any]] = []
    alternates: list[dict[str, Any]] = []

    def flow(purpose: str, operation: str, prompt: str, *, model: str = "nano3", seconds: int = 0,
             asp: str = aspect, ref_images: Optional[list[str]] = None, after: Optional[str] = None) -> dict[str, Any]:
        args = {"stage": stage, "prompt": prompt, "operation": operation, "model": model, "count": 1,
                "aspect": asp, "duration": seconds, "resolution": vocab.FLOW_VIDEO_RESOLUTION,
                "reference_images": ref_images or [], "character_ids": characters}
        req = {"provider": "google_flow", "purpose": purpose, "prepare": "prepare_flow_call", "args": args}
        if after:
            req["needs"] = after
        return req

    def runway(purpose: str, model: str, prompt: str, *, seconds: float = 0, asp: str = aspect,
               ref_images: Optional[list[str]] = None) -> dict[str, Any]:
        ratio = (vocab.RUNWAY_VIDEO_RATIO if seconds else vocab.RUNWAY_IMAGE_RATIO).get(asp, "1920:1080")
        args = {"stage": stage, "prompt": prompt, "model": model, "count": 1, "ratio": ratio,
                "resolution": "1080p", "seconds": seconds, "reference_images": ref_images or []}
        return {"provider": "runway_mcp", "purpose": purpose, "prepare": "prepare_runway_call", "args": args}

    key_op = "i2i" if images else "t2i"
    if len(images) > vocab.FLOW_MAX_I2I_REFS:
        warnings.append(f"{len(images)} reference images; Flow image-to-image takes {vocab.FLOW_MAX_I2I_REFS}: "
                        "keep the cast and hero prop, drop the rest")
        images = images[:vocab.FLOW_MAX_I2I_REFS]

    if route in {"flow_keyframe_then_i2v", "flow_r2v", "flow_t2v", "generated_stepped"}:
        vasp, notes = _video_aspect(aspect)
        warnings += notes
        model = _flow_video_model(shot)
        take, notes = _fit_duration(duration, vocab.FLOW_VIDEO_DURATIONS[model])
        warnings += notes
        if route == "generated_stepped":
            step = _get(shot, "animation.step.body")
            warnings.append("step the finished clip to the style's drawing rate before it is judged"
                            + (f": every drawing holds {step} frames" if step else "; the shot has no animation.step.body yet"))
        if route in {"flow_keyframe_then_i2v", "generated_stepped"}:
            requests.append(flow("keyframe", key_op, keyframe_prompt, asp=vasp, ref_images=images))
            end = [gen["end_frame"]] if gen.get("end_frame") else []
            start = [gen["keyframe"]] if gen.get("keyframe") else ["<keyframe from the request above>"]
            if end and model == "omni-1.2-flash" and take > 10:
                warnings.append("Omni interpolates start to end frame for at most 10 s: the take is capped at 10 s")
                take = 10
            requests.append(flow("video", "i2v", video_prompt, model=model, seconds=take, asp=vasp,
                                 ref_images=start + end, after="keyframe"))
        elif route == "flow_r2v":
            r2v_refs = images
            limit = vocab.FLOW_R2V_REFS_BY_MODEL.get(model, vocab.FLOW_MAX_R2V_REFS)
            if len(r2v_refs) > limit:
                warnings.append(f"{len(r2v_refs)} references; Flow reference-to-video on {model} takes {limit}")
                r2v_refs = r2v_refs[:limit]
            requests.append(flow("video", "r2v", video_prompt + " " + blocks["setting"] + " " + blocks["look"],
                                 model=model, seconds=take, asp=vasp, ref_images=r2v_refs))
        else:
            requests.append(flow("video", "t2v", keyframe_prompt + " " + motion + " " + sound, model=model,
                                 seconds=take, asp=vasp))
        rtake, _ = _fit_duration(duration, vocab.RUNWAY_VIDEO_DURATIONS["gen4_turbo"])
        alternates.append(runway("video", "gen4_turbo", video_prompt, seconds=rtake, ref_images=images[:3]))
    elif route == "drawn_keys":
        keys = int(_get(shot, "animation.key_drawings") or 0)
        if not keys:
            keys = 2
            warnings.append("animation.key_drawings is not set: priced as 2 key drawings")
        for n in range(1, keys + 1):
            requests.append(flow(f"key drawing {n} of {keys}", key_op, keyframe_prompt, ref_images=images))
            alternates.append(runway(f"key drawing {n} of {keys}", "gen4_image", keyframe_prompt, ref_images=images[:3]))
    elif route == "flow_image_only":
        requests.append(flow("still", key_op, keyframe_prompt, ref_images=images))
        alternates.append(runway("still", "gen4_image", keyframe_prompt, ref_images=images[:3]))
    elif route in {"runway_gen45", "runway_seedance", "runway_multishot"}:
        rtake, notes = _fit_duration(duration, vocab.RUNWAY_VIDEO_DURATIONS["gen4_turbo"])
        warnings += notes
        model = gen.get("model") or "gen4_turbo"
        requests.append(flow("keyframe", key_op, keyframe_prompt, ref_images=images))
        requests.append(runway("video", model, video_prompt, seconds=rtake,
                               ref_images=["<keyframe from the request above>"] + images[:2]))
        if model not in vocab.RUNWAY_VIDEO_DURATIONS:
            warnings.append(f"Runway model {model!r} has no price in config/runway_costs.yaml: confirm credits with "
                            "the Runway connector before electing it")
        vasp, _ = _video_aspect(aspect)
        ftake, _ = _fit_duration(duration, vocab.FLOW_VIDEO_DURATIONS["omni-1.2-flash"])
        alternates.append(flow("video", "i2v", video_prompt, model="omni-1.2-flash", seconds=ftake, asp=vasp,
                               ref_images=["<keyframe>"]))
    elif route == "runway_aleph_edit":
        rtake, notes = _fit_duration(duration, vocab.RUNWAY_VIDEO_DURATIONS["gen4_aleph"])
        warnings += notes
        requests.append(runway("edit", "gen4_aleph", video_prompt, seconds=rtake, ref_images=images[:1]))
    elif route in {"stock_footage", "archive"}:
        query = gen.get("stock_query") or _join([shot.get("description", ""), (shot.get("atmosphere") or {}).get("time_of_day", "")], " ")
        requests.append({"provider": "free", "purpose": "stock", "prepare": "search_free_images",
                         "args": {"query": query, "source": "pexels", "count": 5}, "free": True})
    else:  # 3d_render, motion_graphics, supplied_footage, puppets, toon 3D, stop motion, rotoscope: made in-house, no generator call
        requests.append({"provider": "in_house", "purpose": route, "prepare": None, "free": True,
                         "args": {"brief": keyframe_prompt}})

    if people and not (shot.get("qc") or {}).get("face_gate", True):
        warnings.append("people are visible but qc.face_gate is off: the face gate is always on, it runs anyway")

    if any((r.get("args") or {}).get("duration") for r in requests if r.get("provider") == "google_flow"):
        warnings.append("Flow video renders at 720p: upscale the approved take to 1080p (0 credits) or 4k in finishing")
    return {
        "shot_id": shot.get("id"),
        "order": shot.get("order"),
        "route": route,
        "duration_s": duration,
        "aspect": aspect,
        "blocks": {**blocks, "motion": motion, "sound": sound, "constraints": constraints, "avoid": avoid},
        "prompts": {"keyframe": keyframe_prompt, "video": video_prompt},
        "references": {"images": images, "characters": characters},
        "requests": requests,
        "alternates": alternates,
        "face_gate": bool(people),
        "warnings": warnings,
        "atomic_gaps": (shot.get("_report") or {}).get("atomic_gaps", []),
        "directed_share": (shot.get("_report") or {}).get("directed_share"),
    }


def compile_sheet(bible: Any, shot_specs: Any, *, stage: str = "shoot", aspect: Optional[str] = None,
                  shot_ids: Optional[list[str]] = None, style_pack: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    bible = load_json(bible)
    resolved = resolve_shots(bible, shot_specs, style_pack)
    shots = [s for s in resolved["shots"] if not shot_ids or s.get("id") in shot_ids]
    compiled = [compile_shot(s, bible, stage=stage, aspect=aspect, style_pack=style_pack) for s in shots]
    return {"shots": compiled, "summary": resolved["summary"],
            "providers": sorted({r["provider"] for c in compiled for r in c["requests"]})}


def get(shot: dict[str, Any], path: str, default: Any = None) -> Any:  # small re-export for callers
    return _get(shot, path, default)
