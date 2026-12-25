"""Resolve every shot to its full atomic spec.

A shot sheet only says what is special about a shot. Everything else comes from, in order of strength:

    shot  >  scene (+ scene.defaults)  >  location (light, ambience)  >  bible (look, cast wardrobe)
          >  style pack (cartoon shows only)  >  studio default

``resolve_shots`` returns each shot with every atomic field filled, a ``provenance`` map that names which layer
decided each field, the list of fields the studio had to default (so nothing is decided silently), and the
references (cast, location, props) the shot depends on.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Iterable, Optional

from lib.film_company import vocab

# Every decision a fully directed shot carries. A field absent from all layers is an "atomic gap".
ATOMIC_FIELDS: tuple[str, ...] = (
    "beat", "priority", "duration_s",
    "camera.shot_size", "camera.angle", "camera.height", "camera.movement.type", "camera.movement.speed",
    "camera.lens_mm", "camera.aperture_f", "camera.depth_of_field", "camera.shutter_angle", "camera.fps",
    "composition.rule", "composition.subject_position", "composition.screen_direction",
    "lighting.setup", "lighting.key.direction", "lighting.key.quality", "lighting.key.color_temp_k",
    "lighting.fill_ratio",
    "atmosphere.time_of_day", "atmosphere.weather", "atmosphere.haze",
    "sound.ambience",
    "edit.transition_in", "edit.transition_out", "edit.cut_on", "edit.pace",
    "grade.lut",
    "generation.route",
    "qc.face_gate",
)
# A drawn shot has no glass, shutter or Kelvin to decide; it has drawings, steps and plates instead.
PHOTOGRAPHIC_FIELDS: tuple[str, ...] = ("camera.lens_mm", "camera.aperture_f", "camera.depth_of_field",
                                        "camera.shutter_angle", "lighting.key.color_temp_k")
ANIMATION_FIELDS: tuple[str, ...] = ("animation.lane", "animation.lane_reason", "animation.step.body",
                                     "animation.step.mouth", "animation.plates")
CHARACTER_FIELDS: tuple[str, ...] = ("wardrobe_set", "action", "eyeline", "emotion", "intensity")

# What the studio assumes when nobody decided. Every one of these is reported back as "defaulted".
STUDIO_DEFAULTS: dict[str, Any] = {
    "beat": "montage",
    "priority": "support",
    "camera": {"shot_size": "medium", "angle": "eye_level", "height": "eye",
               "movement": {"type": "static", "speed": "slow"}, "lens_mm": 35, "aperture_f": 2.8,
               "shutter_angle": 180},
    "composition": {"rule": "rule_of_thirds", "subject_position": "center", "screen_direction": "neutral"},
    "lighting": {"setup": "natural", "key": {"direction": "front_left", "quality": "soft", "color_temp_k": 5600},
                 "fill_ratio": "3:1"},
    "atmosphere": {"time_of_day": "interior", "weather": "indoor", "haze": "none"},
    "edit": {"transition_in": "cut", "transition_out": "cut", "cut_on": "action", "pace": "measured"},
    "generation": {"route": "flow_keyframe_then_i2v"},
    "qc": {"face_gate": True},
}


def load_json(value: Any) -> dict[str, Any]:
    """Accept a dict, a JSON string or a path."""
    if isinstance(value, dict):
        return value
    if isinstance(value, (str, Path)):
        text = str(value)
        if text.lstrip().startswith("{"):
            return json.loads(text)
        return json.loads(Path(text).read_text(encoding="utf-8"))
    raise TypeError(f"expected a dict, JSON text or a path, got {type(value).__name__}")


def _flatten(d: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        path = f"{prefix}{k}"
        if isinstance(v, dict) and v and k not in {"wardrobe"}:
            out.update(_flatten(v, path + "."))
        else:
            out[path] = v
    return out


def _set(d: dict[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    for p in parts[:-1]:
        d = d.setdefault(p, {})
    d[parts[-1]] = copy.deepcopy(value)


def _get(d: dict[str, Any], path: str, default: Any = None) -> Any:
    for p in path.split("."):
        if not isinstance(d, dict) or p not in d:
            return default
        d = d[p]
    return d


def index(items: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {i["id"]: i for i in items or [] if isinstance(i, dict) and "id" in i}


def _bible_layer(bible: dict[str, Any]) -> dict[str, Any]:
    look = bible.get("look", {})
    layer: dict[str, Any] = {"camera": {}, "grade": {}}
    if look.get("default_lens_mm"):
        layer["camera"]["lens_mm"] = look["default_lens_mm"]
    if look.get("default_aperture_f"):
        layer["camera"]["aperture_f"] = look["default_aperture_f"]
    if look.get("default_shutter_angle"):
        layer["camera"]["shutter_angle"] = look["default_shutter_angle"]
    if look.get("fps"):
        layer["camera"]["fps"] = look["fps"]
    pkg = look.get("camera_package") or {}
    if pkg.get("filtration"):
        layer["camera"]["filtration"] = pkg["filtration"]
    if "anamorphic" in pkg:
        layer["camera"]["anamorphic"] = pkg["anamorphic"]
    if look.get("lut"):
        layer["grade"]["lut"] = look["lut"]
    return {k: v for k, v in layer.items() if v}


def is_cartoon(shot_specs: dict[str, Any]) -> bool:
    """A sheet is a cartoon when any shot is animated by plan or uses a story beat only episodes have."""
    return any(s.get("animation") or s.get("beat") in vocab.CARTOON_BEATS for s in shot_specs.get("shots") or [])


def _style_layer(style_pack: Optional[dict[str, Any]], animated: bool) -> dict[str, Any]:
    if not style_pack:
        return {}
    layer: dict[str, Any] = {}
    if (style_pack.get("canvas") or {}).get("fps"):
        layer["camera"] = {"fps": style_pack["canvas"]["fps"]}
    if animated and style_pack.get("step"):
        layer["animation"] = {"step": style_pack["step"]}
    return layer


def _location_layer(loc: Optional[dict[str, Any]]) -> dict[str, Any]:
    if not loc:
        return {}
    layer: dict[str, Any] = {}
    lb = loc.get("light_baseline") or {}
    key = {k: lb[k] for k, dst in (("key_direction", "direction"), ("quality", "quality"),
                                   ("color_temp_k", "color_temp_k")) if k in lb}
    if key:
        layer["lighting"] = {"key": {("direction" if k == "key_direction" else k): v for k, v in key.items()}}
    if lb.get("practicals"):
        layer.setdefault("lighting", {})["practicals"] = lb["practicals"]
    if lb.get("motivation"):
        layer.setdefault("lighting", {})["motivated_by"] = lb["motivation"]
    if loc.get("ambience"):
        layer["sound"] = {"ambience": loc["ambience"]}
    if loc.get("set_dressing"):
        layer["production_design"] = {"set_dressing": loc["set_dressing"]}
    if "interior" in loc and loc["interior"]:
        layer["atmosphere"] = {"weather": "indoor"}
    return layer


def _scene_layer(scene: dict[str, Any]) -> dict[str, Any]:
    layer: dict[str, Any] = {}
    atm = {k: scene[k] for k in ("time_of_day", "weather") if scene.get(k)}
    if atm:
        layer["atmosphere"] = atm
    defaults = scene.get("defaults") or {}
    for path, value in _flatten(defaults).items():
        _set(layer, path, value)
    return layer


def resolve_shot(shot: dict[str, Any], scene: dict[str, Any], bible: dict[str, Any],
                 style_pack: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    animated = bool(shot.get("animation"))
    cast = index(bible.get("cast"))
    locs = index(bible.get("locations"))
    props = index(bible.get("props"))
    loc = locs.get(scene.get("location_id", ""))

    shot_layer = {k: v for k, v in shot.items() if k not in {"id", "scene_id", "order", "description",
                                                              "story_purpose", "blocking"}}
    layers = [("studio_default", STUDIO_DEFAULTS), ("style_pack", _style_layer(style_pack, animated)), ("bible", _bible_layer(bible)), ("location", _location_layer(loc)),
              ("scene", _scene_layer(scene)), ("shot", shot_layer)]
    resolved: dict[str, Any] = {}
    provenance: dict[str, str] = {}
    for name, layer in layers:
        for path, value in _flatten(layer).items():
            if animated and name == "studio_default" and path in PHOTOGRAPHIC_FIELDS:
                continue  # a drawing never inherits an assumed lens
            _set(resolved, path, value)
            provenance[path] = name

    # Derived decisions the camera department would make from the others, marked "derived".
    if _get(resolved, "camera.aperture_f") and provenance.get("camera.depth_of_field") is None:
        _set(resolved, "camera.depth_of_field", vocab.dof_from_aperture(float(resolved["camera"]["aperture_f"])))
        provenance["camera.depth_of_field"] = "derived"

    # Blocking: each character inherits the scene's wardrobe for them.
    characters = []
    wardrobe = scene.get("wardrobe") or {}
    for ch in (shot.get("blocking") or {}).get("characters") or []:
        c = copy.deepcopy(ch)
        if not c.get("wardrobe_set") and wardrobe.get(c.get("cast_id")):
            c["wardrobe_set"] = wardrobe[c["cast_id"]]
            provenance[f"blocking.{c['cast_id']}.wardrobe_set"] = "scene"
        characters.append(c)
    blocking = copy.deepcopy(shot.get("blocking") or {})
    blocking["characters"] = characters
    resolved["blocking"] = blocking

    people = bool(characters) and resolved["camera"].get("shot_size") not in vocab.PEOPLE_FREE_SIZES
    if not characters and provenance.get("qc.face_gate") == "studio_default":
        resolved["qc"]["face_gate"] = False
        provenance["qc.face_gate"] = "derived"

    for key in ("id", "scene_id", "order", "description", "story_purpose"):
        if key in shot:
            resolved[key] = shot[key]

    # References this shot depends on (for the compiler and the call sheet).
    ref_images: list[str] = []
    characters_refs: list[str] = []
    cast_used = []
    for c in characters:
        member = cast.get(c.get("cast_id"))
        if not member:
            continue
        cast_used.append(member["id"])
        if member.get("flow_character_id"):
            characters_refs.append(member["flow_character_id"])
        ref_images.extend(member.get("reference_images") or [])
    if loc:
        ref_images.extend(loc.get("reference_images") or [])
    props_used = [p.get("prop_id") for p in _get(resolved, "production_design.props", []) or []]
    for pid in props_used:
        ref_images.extend((props.get(pid) or {}).get("reference_images") or [])
    for r in _get(resolved, "generation.references", []) or []:
        (characters_refs if str(r).startswith("@") else ref_images).append(r)
    resolved["_refs"] = {
        "location_id": scene.get("location_id"),
        "cast": cast_used,
        "props": [p for p in props_used if p],
        "images": list(dict.fromkeys(ref_images)),
        "characters": list(dict.fromkeys(characters_refs)),
        "people_visible": people,
    }

    fields = ATOMIC_FIELDS
    if animated:
        fields = tuple(f for f in ATOMIC_FIELDS if f not in PHOTOGRAPHIC_FIELDS) + ANIMATION_FIELDS
    gaps = [f for f in fields if _get(resolved, f) is None]
    if _get(resolved, "camera.movement.type") == "static" and "camera.movement.speed" in gaps:
        gaps.remove("camera.movement.speed")
    char_gaps = [f"blocking.{c.get('cast_id')}.{f}" for c in characters for f in CHARACTER_FIELDS
                 if c.get(f) in (None, "")]
    if not people:  # hands-only inserts: eyeline and emotion are not decisions for this shot
        char_gaps = [g for g in char_gaps if not g.endswith((".eyeline", ".emotion"))]
    defaulted = sorted(p for p, src in provenance.items() if src == "studio_default")
    total = len(fields) + len(characters) * len(CHARACTER_FIELDS)
    missing = len(gaps) + len(char_gaps)
    decided = total - missing - len([d for d in defaulted if d in fields])
    resolved["_report"] = {
        "provenance": provenance,
        "defaulted": defaulted,
        "atomic_gaps": gaps + char_gaps,
        "directed_share": round(max(decided, 0) / total, 3) if total else 1.0,
    }
    return resolved


def resolve_shots(bible: Any, shot_specs: Any, style_pack: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Resolve the whole sheet. Shots come back in story order."""
    bible = load_json(bible)
    specs = load_json(shot_specs)
    scenes = index(specs.get("scenes"))
    shots = sorted(specs.get("shots") or [], key=lambda s: (s.get("order", 10**6), s.get("id", "")))
    out = []
    for shot in shots:
        scene = scenes.get(shot.get("scene_id"), {"id": shot.get("scene_id"), "location_id": None})
        out.append(resolve_shot(shot, scene, bible, style_pack))
    shares = [s["_report"]["directed_share"] for s in out]
    return {
        "shots": out,
        "summary": {
            "shots": len(out),
            "total_duration_s": round(sum(float(s.get("duration_s") or 0) for s in out), 3),
            "directed_share": round(sum(shares) / len(shares), 3) if shares else 0.0,
            "atomic_gaps": {s["id"]: s["_report"]["atomic_gaps"] for s in out if s["_report"]["atomic_gaps"]},
            "defaulted": {s["id"]: s["_report"]["defaulted"] for s in out if s["_report"]["defaulted"]},
        },
    }
