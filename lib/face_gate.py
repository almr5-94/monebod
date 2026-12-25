"""Face gate: every image that shows a person is checked before it reaches a page.

Two modes:
  * ``cartoon`` -- the original hand-drawn family gate (scripts/style_refs/generate_scene.face_is_whole):
    two eyes with real pupils, one simple mouth, no teeth.
  * ``photo`` -- photographs, realistic paintings and generations: natural eyes looking one way,
    no warped or doubled features, hands with the right fingers, natural teeth (teeth are allowed),
    no missing or extra limbs.
``auto`` asks the vision model which one the picture is.

Drawn casts that are not built like people use a ``face_profile`` (two_eyes, dot_eyes, one_eye, many_eyes,
faceless, masked; ``natural`` is the two modes above). A profile never switches the gate off: it changes the
question to "is this face built the way this character's model sheet builds it". A failed image is never deleted: the
caller moves it to components/ and records why.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Callable

from lib import local_models as lm

# (question, the answer that PASSES)
# Small vision models answer "no" to most positive questions ("two normal eyes?") even on a
# sound face, so every check asks about the DEFECT, and eyes are also counted (see eye_count).
PHOTO_CHECKS: list[tuple[str, str, bool]] = [
    ("eyes", "Do the eyes of any person in this picture look wrong: missing, extra, misplaced, or mismatched? "
             "Answer yes or no.", False),
    ("warping", "Is any face in this picture warped, melted, smeared, doubled, or unnaturally asymmetric? "
                "Answer yes or no.", False),
    ("hands", "Look at every visible hand. Is any hand deformed: extra fingers, missing fingers, fused fingers, "
              "or fingers bent the wrong way? If no hands are visible, answer no. Answer yes or no.", False),
    ("teeth", "If teeth are visible, are any of them malformed: merged into one strip, too many, or misplaced? "
              "If no teeth are visible, answer no. Answer yes or no.", False),
    ("limbs", "Is any arm, leg or body part missing, duplicated, or bent in an impossible way? Answer yes or no.", False),
]


def _vision_copy(image: Path, longest: int = 1600) -> Path:
    """A JPEG copy no larger than ``longest`` px: the vision server rejects (HTTP 400) full-size print files."""
    from PIL import Image

    with Image.open(image) as im:
        if max(im.size) <= longest and im.format == "JPEG":
            return image
        out = Path(tempfile.gettempdir()) / f"facegate-{image.stem}-{abs(hash(str(image))) % 10**8}.jpg"
        im = im.convert("RGB")
        im.thumbnail((longest, longest))
        im.save(out, quality=90)
        return out


def _default_ask(p: Path, q: str) -> str:
    return lm.see(p, q)


def has_person(image: Path, ask: Callable[[Path, str], str]) -> bool:
    return lm.yes(ask(image, "Is there a person, a human face, or a human figure in this picture? Answer yes or no."))


def kind_of(image: Path, ask: Callable[[Path, str], str]) -> str:
    a = ask(image, "Is this picture a photograph or a realistic painting (answer: photo), or a cartoon, "
                   "flat illustration or simple drawing (answer: cartoon)? Answer with one word.").lower()
    return "cartoon" if "cartoon" in a or "drawing" in a or "illustration" in a else "photo"


def _num(ans: str) -> int | None:
    import re

    m = re.search(r"\d+", ans)
    return int(m.group(0)) if m else None


def eye_boxes(image: Path) -> list[list[float]]:
    """Ground every visible eye (qwen2.5-VL grounding), boxes in ORIGINAL image pixels."""
    import json
    import re

    from PIL import Image

    w, h = Image.open(image).size
    scale = max(w, h) / 1344 if max(w, h) > 1344 else 1.0  # lm.see sends the image at <= 1344 px
    ans = lm.see(image, 'Find each person\'s eyes. Output JSON [{"bbox_2d": [x1, y1, x2, y2], "label": "eye"}] '
                        "for every visible eye, and nothing else.", max_tokens=400)
    m = re.search(r"\[.*\]", ans, re.S)
    try:
        boxes = [b["bbox_2d"] for b in json.loads(m.group(0))] if m else []
    except (ValueError, KeyError, TypeError):
        boxes = []
    return [[v * scale for v in b] for b in boxes if isinstance(b, list) and len(b) == 4]


def zoom_on(image: Path, boxes: list[list[float]], out_dir: Path) -> Path:
    """Crop around the grounded eyes (wide enough to show whole faces) so counting is done up close."""
    from PIL import Image

    im = Image.open(image).convert("RGB")
    x1, y1 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x2, y2 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    span = max(x2 - x1, y2 - y1, 0.12 * max(im.size))
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2 + 0.3 * span
    half = 1.6 * span
    box = (max(0, cx - half), max(0, cy - half * 1.1), min(im.width, cx + half), min(im.height, cy + half * 1.1))
    out = out_dir / f".facegate-{image.stem}.jpg"
    im.crop(tuple(round(v) for v in box)).save(out, quality=92)
    return out


def eye_count(image: Path, ask: Callable[[Path, str], str], grounded: list[list[float]] | None = None) -> dict[str, Any]:
    """Count faces and eyes up close: more than two per face fails; fewer passes only for a profile."""
    faces = _num(ask(image, "How many human faces are in this picture? Answer with one number.")) or 0
    target = image
    if grounded:
        import tempfile

        target = zoom_on(image, grounded, Path(tempfile.gettempdir()))
    eyes = _num(ask(target, "How many human eyes can you see in this picture in total? Answer with one number."))
    out: dict[str, Any] = {"faces": faces, "eyes": eyes, "grounded": len(grounded or []), "ok": True}
    if target != image:
        target.unlink(missing_ok=True)  # keep-media-ok: temporary zoomed crop of an image that stays on disk
    if not faces or eyes is None:
        return out  # nothing countable (a figure from behind, a tiny figure): the yes/no checks decide
    if eyes > 2 * faces:
        out.update(ok=False, why="extra eyes")
    elif eyes < 2 * faces:
        profile = lm.yes(ask(image, "Is any face in this picture turned into full side profile, so that only "
                                    "one of its eyes could be seen? Answer yes or no."))
        out["profile"] = profile
        if not profile:
            out.update(ok=False, why="missing eye")
    return out


# profile -> eyes one character shows (None: the caller must say, from the model sheet)
PROFILE_EYES: dict[str, int | None] = {"two_eyes": 2, "dot_eyes": 2, "one_eye": 1, "many_eyes": None,
                                       "faceless": 0, "masked": None}
FACE_PROFILES: tuple[str, ...] = ("natural", *PROFILE_EYES)

_COUNT_EYES = ("Count the eyes drawn on this cartoon character's face. A plain dot can be an eye. "
               "Answer with one number only.")
_COUNT_EYES_MANY = ("Count all the eyes drawn on the cartoon characters in this picture, adding every character "
                    "together. A plain dot can be an eye, and a closed eyelid counts as an eye. Answer with one number only.")
_SHEET_NOTE = ("The LEFT half is the character's model sheet; the RIGHT half is a new drawing of the same character. ")


def _beside_sheet(sheet: Path, image: Path) -> Path:
    """The model sheet and the frame side by side: the local vision model takes one picture at a time."""
    from PIL import Image

    side = 672
    canvas = Image.new("RGB", (2 * side, side), (255, 255, 255))
    for i, p in enumerate((sheet, image)):
        with Image.open(p) as im:
            im = im.convert("RGBA")
            im.thumbnail((side - 16, side - 16))
            canvas.paste(im, (i * side + (side - im.width) // 2, (side - im.height) // 2), im)
    out = Path(tempfile.mkdtemp(prefix="facegate-")) / "pair.jpg"
    canvas.save(out, quality=92)
    return out


def _profile_gate(image: Path, profile: str, ask: Callable[[Path, str], str], sheet: Path | None,
                  expected_eyes: int | None, characters: int) -> dict[str, Any]:
    per_character = PROFILE_EYES[profile]
    expected = expected_eyes if expected_eyes is not None else (
        None if per_character is None else per_character * characters)
    if expected is None:
        raise ValueError(f"face_profile {profile!r} needs expected_eyes, read from the character's model sheet")
    checks: dict[str, Any] = {}
    seen = _num(ask(image, _COUNT_EYES if characters == 1 else _COUNT_EYES_MANY))
    checks["eye_count"] = {"answer": seen, "expected": expected, "ok": seen == expected}
    if profile == "faceless":
        a = ask(image, "Does the head of this drawn figure have any facial features such as eyes, a nose or a mouth? "
                       "Answer yes or no.")
        checks["unwanted_face"] = {"answer": a[:80], "ok": not lm.yes(a)}
    elif profile != "masked" and characters == 1:
        mouths = _num(ask(image, "Count the mouths drawn on this cartoon character's face. Answer with one number only."))
        checks["mouth_count"] = {"answer": mouths, "expected": "0 or 1", "ok": mouths is not None and mouths <= 1}
    if profile in {"two_eyes", "one_eye", "many_eyes"} and expected:
        a = ask(image, "Is any open eye drawn on this character missing its dark pupil? Answer yes or no.")
        checks["pupils"] = {"answer": a[:80], "ok": not lm.yes(a)}
    a = ask(image, "Is any part of this drawn face smeared, doubled or half drawn? Answer yes or no.")
    checks["whole"] = {"answer": a[:80], "ok": not lm.yes(a)}
    if sheet:
        pair = _beside_sheet(sheet, image)
        a = ask(pair, _SHEET_NOTE + "Does the character on the right have a different number of eyes, or eyes drawn in "
                      "a different way, from the character on the left? Ignore pose and expression. Answer yes or no.")
        checks["matches_sheet"] = {"answer": a[:80], "ok": not lm.yes(a)}
    failed = [k for k, c in checks.items() if not c["ok"]]
    return {"pass": not failed, "mode": "profile", "face_profile": profile, "person": True, "checks": checks,
            "failed": failed, "image": str(image)}


def run_face_gate(image: str | Path, mode: str = "auto", ask: Callable[[Path, str], str] | None = None, *,
                  face_profile: str | None = None, reference_image: str | Path | None = None,
                  expected_eyes: int | None = None, characters: int = 1) -> dict[str, Any]:
    """Return {"pass", "mode", "person", "checks": {name: {"answer", "ok"}}, "failed": [...]}.

    ``face_profile`` (see FACE_PROFILES) judges a drawn cast by its own design; ``expected_eyes`` is the total the
    frame should show (a character in side view may show fewer than its sheet), ``characters`` how many are in it.
    """
    image = Path(image)
    ask = ask or _default_ask
    if face_profile and face_profile not in FACE_PROFILES:
        raise ValueError(f"unknown face_profile {face_profile!r}; use one of {', '.join(FACE_PROFILES)}")
    if characters < 1 or (expected_eyes is not None and expected_eyes < 0):
        raise ValueError("characters must be at least 1 and expected_eyes cannot be negative")
    if face_profile and face_profile != "natural":
        return _profile_gate(image, face_profile, ask, Path(reference_image) if reference_image else None,
                             expected_eyes, characters)
    if not has_person(image, ask):
        return {"pass": True, "mode": mode, "person": False, "checks": {}, "failed": [], "image": str(image)}
    if mode == "auto":
        mode = kind_of(image, ask)
    if mode == "cartoon":
        from scripts.style_refs.generate_scene import face_is_whole

        ok = face_is_whole(_vision_copy(image))
        return {"pass": ok, "mode": "cartoon", "person": True, "checks": {"face_is_whole": {"ok": ok}},
                "failed": [] if ok else ["face_is_whole"], "image": str(image)}
    checks, failed = {}, []
    try:
        grounded = eye_boxes(image) if ask is _default_ask else []
    except lm.LocalModelUnavailable:
        grounded = []
    ec = eye_count(image, ask, grounded)
    checks["eye_count"] = ec
    if not ec["ok"]:
        failed.append("eye_count")
    for name, q, want in PHOTO_CHECKS:
        ans = ask(image, q)
        ok = lm.yes(ans) == want
        checks[name] = {"answer": ans[:80], "ok": ok}
        if not ok:
            failed.append(name)
    return {"pass": not failed, "mode": "photo", "person": True, "checks": checks, "failed": failed,
            "image": str(image), "model": lm.detect().get("vision")}
