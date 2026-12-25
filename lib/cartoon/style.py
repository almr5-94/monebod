"""Style packs: a drawing style as a strict file the rest of the studio obeys.

A pack lives in ``style_packs/<id>.yaml`` and validates against ``schemas/artifacts/style_pack.schema.json``.
Style notes are usually written in short form ("on twos", "12 to 25 s"). ``import_short_form`` turns one into a strict
pack and returns every value it had to read into; what the note does not say must be supplied as a decision with a
reason. After import only the strict file is read.

``resolve`` applies a show's overrides. An override may change a pack value, never add a key, and records who, when
and why. The same pack and overrides always give the same sha256.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Optional

import yaml
from jsonschema import Draft202012Validator

from lib.paths import REPO_ROOT
from schemas.artifacts import load_schema

PACKS_DIR = REPO_ROOT / "style_packs"
LANES = ("PUPPET", "DRAWN", "GENERATED", "SOLID", "CRAFT", "FOOTAGE")

# Words the style notes use for the face check -> the one profile the build knows.
FACE_WORDS = {
    "cartoon": "two_eyes", "cartoon_natural": "two_eyes", "cartoon_swap": "two_eyes",
    "dot_eye": "dot_eyes", "cartoon_dot_eyes": "dot_eyes",
    "off": "faceless", "off_for_character": "faceless", "off_for_design_mood": "faceless",
    "off_below_5_percent": "faceless",
    "off_when_masked": "masked", "covered_faces": "masked", "masked_elders": "masked",
    "photo": "natural", "live_footage_of_people": "natural",
}
PER_CHARACTER = {"cartoon_per_character", "per_shot", "per_layer"}
EXEMPTIONS = {"exempt_ids", "off_in_listed_ranges", "off_except_avatar", "portrait_only", "leads_only",
              "off_with_reason"}
STEP_WORDS = {"ones": 1, "twos": 2, "threes": 3, "fours": 4, "fives": 5, "sixes": 6, "eights": 8, "static": 0,
              "none": 0}
ANGLES = ["front", "three_quarter", "side", "back", "three_quarter_back", "top"]
CAMERA_WORDS = [("lock", "static"), ("static", "static"), ("snap zoom", "snap_zoom"), ("push", "push_in"),
                ("pull", "pull_out"), ("pan", "pan"), ("tilt", "tilt"), ("shake", "shake"), ("drift", "drift")]
TRANSITION_WORDS = [("cut", "cut"), ("wipe", "wipe"), ("dissolve", "dissolve"), ("fade", "fade"), ("iris", "iris")]

# extras a tool reads today, and which one (style_gate also reads the thickness range in extras.line.px). Everything else under extras is carried but does nothing yet.
EXTRAS_READ_BY = {"gate": "style_gate"}


class PackError(ValueError):
    """The pack or the note cannot be used; the message names the key to fix."""


# ---------------------------------------------------------------- the strict file

def _where(path: list[Any]) -> str:
    return ".".join(str(p) for p in path)


def problems(pack: dict[str, Any]) -> list[str]:
    """Everything wrong with a strict pack, one plain sentence each, naming the key."""
    name = pack.get("id") or "(no id)"
    out: list[str] = []
    for err in sorted(Draft202012Validator(load_schema("style_pack")).iter_errors(pack), key=lambda e: str(e.path)):
        at = _where(list(err.absolute_path))
        if err.validator == "required":
            key = next(k for k in err.validator_value if k not in err.instance)
            out.append(f"Pack {name}: key {at + '.' if at else ''}{key} is missing")
        elif err.validator == "additionalProperties":
            for key in sorted(set(err.instance) - set(err.schema.get("properties", {}))):
                out.append(f"{at + '.' if at else ''}{key} is not a pack key")
        else:
            out.append(f"Pack {name}: {at}: {err.message}")
    if out:
        return out
    qc = pack["qc_profile"]
    if qc["freeze_ok_s"] < pack["hold_max_s"]:
        out.append(f"Pack {name}: qc_profile.freeze_ok_s must be at least hold_max_s "
                   f"({qc['freeze_ok_s']} is below {pack['hold_max_s']})")
    if qc["face_gate"] != pack["eyes"]["profile"]:
        out.append(f"Pack {name}: qc_profile.face_gate must equal eyes.profile "
                   f"({qc['face_gate']!r} is not {pack['eyes']['profile']!r}); a cast member who differs is set in the "
                   "series bible")
    s = pack["shot_seconds"]
    if not s["min"] <= s["typical"] <= s["max"]:
        out.append(f"Pack {name}: shot_seconds must run min <= typical <= max")
    if pack["episode_minutes"]["min"] > pack["episode_minutes"]["max"]:
        out.append(f"Pack {name}: episode_minutes.min is above episode_minutes.max")
    bad = [c for c in pack["palette_rule"]["colors"] if not re.fullmatch(r"#[0-9A-Fa-f]{6}", c)]
    if bad:
        out.append(f"Pack {name}: palette_rule.colors must be #RRGGBB, not {bad[0]!r}")
    if not pack["palette_rule"]["colors"]:
        out.append(f"Pack {name}: palette_rule.colors is empty")
    return out


def check(pack: dict[str, Any]) -> dict[str, Any]:
    found = problems(pack)
    if found:
        raise PackError("; ".join(found))
    return pack


def _read_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise PackError(f"{path.name} is not a style pack")
    return data


def load_pack(pack: str | Path | dict[str, Any]) -> dict[str, Any]:
    """A strict pack by id, by path, or already in hand; validated."""
    if isinstance(pack, dict):
        return check(copy.deepcopy(pack))
    text = str(pack)
    if re.fullmatch(r"[A-Za-z0-9_-]+", text):
        path = PACKS_DIR / f"{text}.yaml"
        if not path.exists():
            raise PackError(f"No style pack {text!r}; the packs are {', '.join(list_ids()) or 'none yet'}")
    else:
        path = Path(text)
        if not path.exists():
            raise PackError(f"No style pack file at {path}")
    return check(_read_yaml(path))


def list_ids() -> list[str]:
    return sorted(p.stem for p in PACKS_DIR.glob("*.yaml"))


def unread_extras(pack: dict[str, Any]) -> list[str]:
    extras = pack.get("extras") or {}
    line = extras.get("line")
    read = set(EXTRAS_READ_BY) | ({"line"} if isinstance(line, dict) and "px" in line else set())
    return sorted(k for k in extras if k not in read)


def list_packs() -> list[dict[str, Any]]:
    out = []
    for pid in list_ids():
        p = load_pack(pid)
        out.append({"id": pid, "title": p["title"], "status": p["status"], "lane": p["lane"],
                    "fallback_lane": p["fallback_lane"], "face_profile": p["eyes"]["profile"],
                    "episode_minutes": p["episode_minutes"], "unread_extras": unread_extras(p)})
    return out


def pack_sha256(pack: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(pack, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


# ---------------------------------------------------------------- a show's overrides

def _is_pack_key(pack: dict[str, Any], parts: list[str]) -> bool:
    if parts[0] == "extras":  # free-form in the schema, so only what the pack already has may change
        node: Any = pack
        for p in parts:
            if not isinstance(node, dict) or p not in node:
                return False
            node = node[p]
        return len(parts) > 1
    schema: Any = load_schema("style_pack")
    for p in parts:
        schema = (schema.get("properties") or {}).get(p)
        if schema is None:
            return False
    return True


def resolve(pack: str | Path | dict[str, Any], overrides: Optional[list[dict[str, Any]]] = None) -> dict[str, Any]:
    """The pack a show works from: base values, the show's overrides on top, a version and a sha256."""
    base = load_pack(pack)
    out = copy.deepcopy(base)
    log = list(out.get("changelog") or [])
    applied = []
    for i, o in enumerate(overrides or [], 1):
        missing = [k for k in ("key", "value", "who", "at", "why") if k not in o or o[k] in ("", None)]
        if missing:
            raise PackError(f"Override {i} ({o.get('key', 'no key')}): {', '.join(missing)} is missing")
        parts = str(o["key"]).split(".")
        if parts[0] in {"id", "version", "changelog", "metadata"} or not _is_pack_key(base, parts):
            raise PackError(f"{o['key']} is not a pack key a show may override")
        node = out
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        old = node.get(parts[-1])
        node[parts[-1]] = copy.deepcopy(o["value"])
        text = [v if isinstance(v, str) else json.dumps(v, ensure_ascii=False) for v in (old, o["value"])]
        log.append({"at": str(o["at"]), "key": o["key"], "old": text[0], "new": text[1],
                    "why": f"{o['who']}: {o['why']}"})
        applied.append({k: o[k] for k in ("key", "value", "who", "at", "why")} | {"old": old})
    if log:
        out["changelog"] = log
    check(out)
    sha = pack_sha256(out)
    return {"pack": out, "pack_id": out["id"], "base_sha256": pack_sha256(base), "sha256": sha,
            "version": f"{out['id']}@{sha[:12]}", "overrides": applied, "unread_extras": unread_extras(out)}


# ---------------------------------------------------------------- the short form

class _Import:
    def __init__(self, note: dict[str, Any], decisions: dict[str, Any]):
        self.note, self.decisions = note, decisions
        self.used: set[str] = set()
        self.read: list[dict[str, Any]] = []
        self.open: list[str] = []
        self.pack: dict[str, Any] = {"version": "1.0"}
        self.extras: dict[str, Any] = {}

    def put(self, key: str, value: Any, came_from: Any = None, how: str = "") -> None:
        """Set a pack value; ``how`` says what was read into the note, and is reported."""
        if key in self.decisions:
            return
        node = self.pack
        *head, last = key.split(".")
        for p in head:
            node = node.setdefault(p, {})
        node[last] = value
        if how:
            self.read.append({"key": key, "note": came_from, "value": value, "how": how})

    def ask(self, key: str, why: str) -> None:
        if key not in self.decisions:
            self.open.append(f"{key}: {why}")

    def extra(self, key: str, value: Any) -> None:
        self.extras[key] = value

    def take(self, key: str) -> Any:
        self.used.add(key)
        return self.note.get(key)


def _slug(v: Any) -> str:
    return re.sub(r"[\s-]+", "_", str(v).strip().lower())


def _numbers(v: Any) -> list[float]:
    return [float(n) if "." in n else int(n) for n in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", str(v))]


def _words(text: Any, table: list[tuple[str, str]]) -> list[str]:
    """Named moves in the order written; a clause that starts with "no" is a ban, not a permission."""
    found: list[str] = []
    for clause in re.split(r"[,;]", str(text).lower().replace("_", " ")):
        if re.match(r"\s*no\b", clause):
            continue
        for word, value in table:
            if re.search(rf"\b{word}", clause) and value not in found:
                found.append(value)
                break
    return found


def _step(im: _Import) -> None:
    step = im.take("step")
    if not isinstance(step, dict):
        step = {"all": step} if step else {}
    rest = dict(step)
    body_key = next((k for k in ("body", "all", "regulars", "characters") if k in rest), None)
    if body_key is None:
        im.ask("step.body", "the note gives no step for the body")
        body = None
    else:
        body = STEP_WORDS.get(_slug(rest.pop(body_key)))
        if body is None:
            im.ask("step.body", f"cannot read {step[body_key]!r} as a number of frames")
            rest[body_key] = step[body_key]
        else:
            im.put("step.body", body, step[body_key], f"{step[body_key]!r} under {body_key!r}")
    if "mouth" in rest and _slug(rest["mouth"]) in STEP_WORDS:
        raw = rest.pop("mouth")
        im.put("step.mouth", STEP_WORDS[_slug(raw)], raw, "step word to frames")
    elif body is not None:
        im.put("step.mouth", body, None, "the note gives no mouth step, so it follows the body")
    else:
        im.ask("step.mouth", "the note gives no step for the mouth")
    for k in ("effects", "camera", "background"):
        if k in rest and _slug(rest[k]) in STEP_WORDS:
            raw = rest.pop(k)
            im.put(f"step.{k}", STEP_WORDS[_slug(raw)], raw, "step word to frames")
    if rest:
        im.extra("step", rest)


def _line(im: _Import) -> None:
    raw = im.take("line")
    if isinstance(raw, dict):
        rest = dict(raw)
        px = rest.pop("px", None)
        if isinstance(px, list) and px:
            im.put("line.px_at_1080", sum(px) / len(px), px, "middle of the range; the range stays in extras.line")
            rest["px"] = px
        elif px is not None:
            im.put("line.px_at_1080", px)
        if "kind" in rest:
            im.put("line.kind", rest.pop("kind"))
        else:
            im.ask("line.kind", "none, clean, rough, ink, pixel or carved")
        if rest:
            im.extra("line", rest)
    elif raw is not None and re.match(r"\s*none\b", str(raw), re.I):
        im.put("line.kind", "none", raw, "no drawn line")
        im.extra("line", raw) if _slug(raw) != "none" else None
    elif raw is not None:
        n = _numbers(re.sub(r"at \d+p", "", str(raw)))
        if n:
            im.put("line.px_at_1080", sum(n[:2]) / len(n[:2]), raw, "number of pixels in the text")
        words = [("rough", "rough"), ("wobbl", "rough"), ("pencil", "rough"), ("ink", "ink"), ("pixel", "pixel"),
                 ("carved", "carved"), ("even", "clean"), ("clean", "clean")]
        kind = _words(raw, words)
        if kind:
            im.put("line.kind", kind[0], raw, "line words")
        else:
            im.ask("line.kind", "none, clean, rough, ink, pixel or carved")
        im.extra("line", raw)
    else:
        im.ask("line.kind", "the note does not describe the line")


def _face(im: _Import, word: Any) -> None:
    if isinstance(word, bool):
        raise PackError('qc_profile.face_gate was read as true/false: put the word in quotation marks, "off"')
    w = _slug(word)
    if w in PER_CHARACTER:
        im.ask("eyes.profile", f"{word!r} means each character sheet says; name the profile most of the cast has")
    elif w in EXEMPTIONS:
        im.ask("eyes.profile", f"{word!r} is an exemption, not a profile; name the normal profile")
        im.ask("extras.face_exempt", "list the exempt cast ids or frame ranges, each with a reason")
    elif w in FACE_WORDS or w in set(FACE_WORDS.values()) | {"one_eye", "many_eyes"}:
        profile = FACE_WORDS.get(w, w)
        im.put("eyes.profile", profile, word, "face word to profile")
    else:
        im.ask("eyes.profile", f"cannot read {word!r} as a face profile")


def import_short_form(note: dict[str, Any], decisions: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Turn a short-form style note into a strict pack.

    ``decisions``: {"palette_rule.colors": {"value": [...], "why": "..."}} for what the note leaves open.
    Returns {"pack", "interpreted": [{key, note, value, how}], "unread_extras"}; raises PackError listing every
    question the note leaves open.
    """
    decisions = decisions or {}
    for key, d in decisions.items():
        if not isinstance(d, dict) or "value" not in d or not d.get("why"):
            raise PackError(f"Decision {key} needs a value and a why")
    im = _Import(note, decisions)

    for key in ("id", "lane", "fallback_lane", "reuse_target", "hold_max_s"):
        v = im.take(key)
        im.put(key, v) if v is not None else im.ask(key, "the note does not say")
    title = im.take("title")
    im.put("title", title) if title else im.ask("title", "a plain name for people to read")
    im.put("status", im.take("status") or "draft", None, "" if note.get("status") else "every imported pack starts as a draft")

    raw = im.take("canvas")
    size = re.search(r"(\d+)\s*x\s*(\d+)", str(raw))
    if size:
        im.put("canvas.width", int(size[1]))
        im.put("canvas.height", int(size[2]))
    else:
        im.ask("canvas.width", "no WIDTHxHEIGHT in the note")
    fps = re.search(r"(\d+(?:\.\d+)?)\s*fps", str(raw))
    im.put("canvas.fps", float(fps[1]) if "." in fps[1] else int(fps[1])) if fps else im.ask(
        "canvas.fps", "the note gives no frame rate")
    rest = re.sub(r"^\s*\d+\s*x\s*\d+\s*(at\s*[\d.]+\s*fps)?[,\s]*", "", str(raw))
    if rest:
        im.extra("canvas", rest)

    _step(im)
    _line(im)

    raw = im.take("palette_rule")
    if raw is not None:
        im.extra("palette_rule", raw)
    im.ask("palette_rule.colors", "the note names no colours; list them as #RRGGBB")
    im.ask("palette_rule.shading", "flat, two_tone, soft, painted or material")

    qc = dict(im.take("qc_profile") or {})
    raw = im.take("eyes")
    if raw is not None:
        im.extra("eyes", raw)
    if "face_gate" in qc:
        _face(im, qc.pop("face_gate"))
    else:
        im.ask("eyes.profile", "the note does not say how faces are checked")
    for k in ("freeze_ok_s", "silence_ok_s"):
        im.put(f"qc_profile.{k}", qc.pop(k)) if k in qc else im.ask(f"qc_profile.{k}", "the note does not say")
    flash = _numbers(str(qc.get("flash_limit", "")).replace("_", " "))
    if flash:
        raw = qc.pop("flash_limit")
        im.put("qc_profile.flash_limit", int(flash[0]), raw, "" if raw == flash[0] else "flashes per second")
    else:
        im.ask("qc_profile.flash_limit", "flashes per second, 0 to 3")
    if qc:
        im.extra("qc_profile", qc)

    raw = im.take("mouth_set")
    n = _numbers(raw)
    if n:
        im.put("mouth_set", int(n[0]), raw, "" if raw == n[0] else "first number in the text")
        if raw != n[0]:
            im.extra("mouth_set", raw)
    else:
        im.ask("mouth_set", "how many mouth shapes")
    raw = im.take("head_angles")
    if isinstance(raw, list):
        im.put("head_angles", raw)
    elif isinstance(raw, int) and 1 <= raw <= len(ANGLES):
        im.put("head_angles", ANGLES[:raw], raw, f"{raw} angles taken in the usual order")
    else:
        im.ask("head_angles", "which head angles are drawn")

    raw = im.take("background")
    if raw is not None:
        im.put("background.kind", str(raw))
        layers = re.search(r"(?:(\d+)\s*to\s*)?(\d+)\s*layers", str(raw))
        if layers:
            im.put("background.depth_layers", int(layers[2]), raw, "the most layers the note allows")
    else:
        im.ask("background.kind", "the note does not describe backgrounds")

    s = dict(im.take("shot_seconds") or {})
    typical = next((k for k in ("typical", "median", "average") if k in s), None)
    if typical:
        im.put("shot_seconds.typical", s[typical], typical, "" if typical == "typical" else f"{typical} used as typical")
        s.pop(typical)
    else:
        im.ask("shot_seconds.typical", "the usual length of a shot")
    for k in ("min", "max"):
        im.put(f"shot_seconds.{k}", s.pop(k)) if k in s else im.ask(f"shot_seconds.{k}", "the note does not say")
    if s:
        im.extra("shot_seconds", s)

    for key, table, target in (("camera", CAMERA_WORDS, "camera.allowed"),
                               ("transitions", TRANSITION_WORDS, "transitions")):
        raw = im.take(key)
        found = _words(raw, table) if isinstance(raw, str) else raw
        if found:
            im.put(target, found, raw, "words in the text" if isinstance(raw, str) else "")
            if isinstance(raw, str):
                im.extra(key, raw)
        else:
            im.ask(target, "the note does not say")

    raw = im.take("dialogue_wpm")
    n = _numbers(raw)
    if n:
        im.put("dialogue_wpm", int(n[0]), raw, "" if raw == n[0] else "first number in the text")
        if raw != n[0]:
            im.extra("dialogue_wpm", raw)
    else:
        im.ask("dialogue_wpm", "words per minute")
    raw = str(im.take("loudness") or "")
    lufs, peak = re.search(r"(-[\d.]+)\s*LUFS", raw), re.search(r"true peak\s*(-[\d.]+)", raw)
    im.put("loudness.lufs", float(lufs[1])) if lufs else im.ask("loudness.lufs", "the note does not say")
    im.put("loudness.true_peak_db", float(peak[1])) if peak else im.ask("loudness.true_peak_db", "the note does not say")
    raw = im.take("episode_minutes")
    n = raw.get("min") and [raw["min"], raw["max"]] if isinstance(raw, dict) else _numbers(raw)
    if n:
        im.put("episode_minutes.min", n[0], raw, "one length used as both ends" if len(n) == 1 else "")
        im.put("episode_minutes.max", n[-1])
    else:
        im.ask("episode_minutes.min", "the note does not say")

    prompt = im.take("prompt")
    if prompt:
        im.put("prompt", prompt)
    for key in note:
        if key not in im.used:
            im.extra(key, note[key])
    im.extras.update(note.get("extras") or {}) if isinstance(note.get("extras"), dict) else None
    im.extras.pop("extras", None)

    if im.open:
        raise PackError(f"Pack {note.get('id', '(no id)')} leaves {len(im.open)} question(s) open: " + "; ".join(im.open))
    pack = im.pack
    if im.extras:
        pack["extras"] = im.extras
    for key, d in decisions.items():
        node = pack
        *head, last = key.split(".")
        for p in head:
            node = node.setdefault(p, {})
        node[last] = copy.deepcopy(d["value"])
        im.read.append({"key": key, "note": None, "value": d["value"], "how": f"decided: {d['why']}"})
    pack["qc_profile"]["face_gate"] = pack["eyes"]["profile"]
    check(pack)
    return {"pack": pack, "interpreted": im.read, "unread_extras": unread_extras(pack)}


def dump_pack(pack: dict[str, Any]) -> str:
    order = list(load_schema("style_pack")["properties"])
    return yaml.safe_dump({k: pack[k] for k in order if k in pack}, sort_keys=False, allow_unicode=True, width=110)
