"""The style gate: does this frame belong to this show?

It measures first and looks second. Measured, from the pixels: frame size, share of the picture inside the pack's
palette, number of flat colours, thickness of the drawn line, share of smooth gradient. Looked at, by the local vision
model: line character, shape language, and the figures against their model sheet.

A frame fails on any measured rule, or on two of the three looked-at questions. Every failure names its rule with the
number and the limit. A half that could not run makes the result incomplete, which is never a pass.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Callable, Optional

from lib import local_models as lm

# Limits a pack may replace under extras.gate.
PALETTE_SHARE_MIN = 0.85
LINE_SHARE_MAX = 0.004        # packs without a drawn line: share of the picture that is thin dark line
LINE_SHARE_MIN = 0.0008       # packs with one: enough of it to measure
LINE_PX_SLACK = (0.55, 1.6)   # drawn line thickness against line.px_at_1080 (or its range)
FLAT_COLOR_MIN_SHARE = 0.002  # smaller patches are anti-aliasing
GRADIENT_SHARE = {"flat": (0.0, 0.2), "two_tone": (0.0, 0.25), "material": (0.0, 0.5), "soft": (0.0, 0.9),
                  "painted": (0.0, 1.0)}
LINE_NEAR = 14.0
LINE_EDGE = 32.0
THIN_PX = 14.0                # at 1080 lines: wider dark shapes are fills, not lines
LOOK_FAILS = 2
CLOSE_UPS = (280, 620)        # sides, in pixels, of the squares shown to the vision model


def _hex_lab(colors: list[str]):
    import cv2
    import numpy as np

    rgb = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in colors], np.float32)[None] / 255
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)[0]


def _nearest(lab, palette):
    """Distance from each pixel to its nearest palette colour."""
    import numpy as np

    return np.min([np.sqrt(((lab - c) ** 2).sum(-1)) for c in palette], axis=0)


def _to_blend(lab, a, b):
    """Distance from each pixel to the straight blend between two approved colours."""
    import numpy as np

    run = b - a
    t = np.clip(((lab - a) @ run) / max(float(run @ run), 1e-6), 0, 1)
    return np.sqrt(((lab - (a + t[..., None] * run)) ** 2).sum(-1))


def _line_width(mask) -> tuple[float, float]:
    """(typical thickness of the thin strokes in the mask, their share of the picture)."""
    import cv2
    import numpy as np

    dist = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
    ridge = (dist >= cv2.dilate(dist, np.ones((3, 3), np.uint8)) - 1e-6) & (dist > 0)
    thin = ridge & (dist * 2 <= THIN_PX)
    if not thin.any():
        return 0.0, 0.0
    fill = cv2.dilate((dist * 2 > THIN_PX).astype(np.uint8), np.ones((int(THIN_PX) + 3,) * 2, np.uint8))
    share = float((mask & (fill == 0)).mean())
    kept = thin & (fill == 0)  # on lines drawn 2 to 10 px wide this reads within about a pixel
    if not kept.any():
        return 0.0, share
    # The middle half of the readings: one thick prop or a few hair ticks do not move the outline's width.
    half = np.sort(dist[kept])
    half = half[len(half) // 4: max(len(half) - len(half) // 4, 1)]
    return float(half.mean() * 2 + 0.2), share


def measure(image: str | Path, pack: dict[str, Any]) -> dict[str, float]:
    """The five numbers, from pixels only."""
    import cv2
    import numpy as np

    raw = cv2.imread(str(image), cv2.IMREAD_COLOR)
    if raw is None:
        raise ValueError(f"cannot read the picture {image}")
    h, w = raw.shape[:2]
    full = cv2.resize(raw, (round(w * 1080 / h), 1080), interpolation=cv2.INTER_AREA if h > 1080 else cv2.INTER_LINEAR)
    lab_full = cv2.cvtColor(full.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    small = cv2.medianBlur(full, 5)[::2, ::2]  # the median removes grain and anti-aliased edges
    lab = cv2.cvtColor(small.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)

    tolerance = float(pack["palette_rule"].get("tolerance", 6))
    colors = _hex_lab(pack["palette_rule"]["colors"])
    best = _nearest(lab, colors)
    for a, b in ((pack.get("extras") or {}).get("gate") or {}).get("gradients") or []:
        best = np.minimum(best, _to_blend(lab, *_hex_lab([a, b])))

    # Flat colours: merge what lies within the tolerance, largest patch first.
    q = np.round(lab / 4).astype(np.int32).reshape(-1, 3)
    keys, counts = np.unique(q, axis=0, return_counts=True)
    order = np.argsort(-counts)
    centres: list[list[Any]] = []
    for k, n in zip(keys[order] * 4.0, counts[order]):
        for c in centres:
            if np.linalg.norm(c[0] - k) <= max(tolerance, 6) * 1.5:
                c[1] += n
                break
        else:
            if n >= 20:
                centres.append([k, n])
    flat = sum(1 for _, n in centres if n / len(q) >= FLAT_COLOR_MIN_SHARE)

    line = pack["line"]
    if line["kind"] == "none" or not line.get("color"):
        dark = lab_full[..., 0] < 28
    else:
        away = np.sqrt(((lab_full - _hex_lab([line["color"]])[0]) ** 2).sum(-1))
        core = (away < LINE_NEAR).astype(np.uint8)  # grown by the half-covered pixels along its edge
        dark = (core > 0) | ((cv2.dilate(core, np.ones((3, 3), np.uint8)) > 0) & (away < LINE_EDGE))
    px, share = _line_width(dark)

    # Smooth gradient: a slow colour change over 24 px, neither nothing nor an edge.
    soft = cv2.GaussianBlur(cv2.cvtColor(full[::2, ::2].astype(np.float32) / 255, cv2.COLOR_BGR2LAB), (0, 0), 5)
    dx = np.linalg.norm(soft[:-12, 12:] - soft[:-12, :-12], axis=-1)
    dy = np.linalg.norm(soft[12:, :-12] - soft[:-12, :-12], axis=-1)
    change = np.maximum(dx, dy)
    return {"width": w, "height": h, "palette_share": round(float((best <= tolerance).mean()), 4), "flat_colors": flat,
            "line_px": round(px, 2), "line_share": round(share, 5),
            "gradient_share": round(float(((change > 0.7) & (change < 6)).mean()), 4)}


def _rule(value: Any, limit: str, ok: bool, why: str) -> dict[str, Any]:
    out = {"value": value, "limit": limit, "ok": bool(ok)}
    if not ok:
        out["why"] = why
    return out


def judge(m: dict[str, float], pack: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Each measured rule: value, limit, ok, and why when it fails."""
    own = (pack.get("extras") or {}).get("gate") or {}
    canvas, line = pack["canvas"], pack["line"]
    rules = {}
    size = f"{canvas['width']}x{canvas['height']}"
    got = f"{int(m['width'])}x{int(m['height'])}"
    rules["frame_size"] = _rule(got, size, got == size, f"the frame is {got}, the pack asks for {size}")
    low = own.get("palette_share_min", PALETTE_SHARE_MIN)
    rules["palette_share"] = _rule(m["palette_share"], f"at least {low}", m["palette_share"] >= low,
                                   f"{m['palette_share']:.0%} of the picture is in the palette, the limit is {low:.0%}")
    top = pack["palette_rule"].get("max_per_frame", 64)
    rules["flat_colors"] = _rule(m["flat_colors"], f"at most {top}", m["flat_colors"] <= top,
                                 f"{m['flat_colors']} separate colours, the limit is {top}")
    if line["kind"] == "none":
        cap = own.get("line_share_max", LINE_SHARE_MAX)
        rules["line"] = _rule(m["line_share"], f"thin dark line at most {cap}", m["line_share"] <= cap,
                              f"thin dark line covers {m['line_share']:.2%}, the limit is {cap:.2%}: this style has no outline")
    elif line.get("px_at_1080"):
        band = ((pack.get("extras") or {}).get("line") or {})
        band = band.get("px") if isinstance(band, dict) else None
        lo, hi = own.get("line_px") or [round((band[0] if band else line["px_at_1080"]) * LINE_PX_SLACK[0], 1),
                                        round((band[1] if band else line["px_at_1080"]) * LINE_PX_SLACK[1], 1)]
        if m["line_share"] < LINE_SHARE_MIN:
            rules["line"] = _rule(m["line_share"], f"{lo} to {hi} px", False,
                                  f"no {line.get('color', 'dark')} outline was found, the pack draws one of {lo} to {hi} px")
        else:
            rules["line"] = _rule(m["line_px"], f"{lo} to {hi} px", lo <= m["line_px"] <= hi,
                                  f"the outline is {m['line_px']} px at 1080, the limit is {lo} to {hi} px")
    lo, hi = own.get("gradient_share") or GRADIENT_SHARE[pack["palette_rule"]["shading"]]
    rules["gradient_share"] = _rule(m["gradient_share"], f"{lo} to {hi}", lo <= m["gradient_share"] <= hi,
                                    f"{m['gradient_share']:.0%} of the picture is smooth gradient, the limit is "
                                    f"{lo:.0%} to {hi:.0%}")
    return rules


# ---------------------------------------------------------------- looking

# Small local models say "no" to almost any yes/no question about style, but choose well between plain descriptions.
_LINE_Q = ("This is a close-up of a cartoon. Is there a dark contour line drawn around the colour shapes? A: yes, dark "
           "lines go around the shapes. B: no, the colour shapes meet the background directly, with no line. "
           "Answer with one letter.")
SHAPES = {  # a pack names its own under extras.gate.shapes; add a line here when a new batch of styles needs one
    "cut_geometric": "straight-edged geometric pieces, triangles and rectangles",
    "noodle_limbs": "plain lumpy bodies with thin noodle arms and legs, the face directly on the body",
    "big_round_head": "a very large round head with hair on a tiny body",
}
_CAST_Q = ("The top row shows the approved cast of a cartoon. Is any character in the big picture below one of them? "
           "Answer A if yes, B if they are other characters. Answer with one letter.")


def _temp(name: str) -> Path:
    return Path(tempfile.mkdtemp(prefix="stylegate-")) / name


def _close_up(image: Path, side: int) -> Path:
    """The busiest square of the frame, enlarged: outlines are too thin to see in the whole picture."""
    import cv2
    import numpy as np

    im = cv2.imread(str(image))
    side = min(side, *im.shape[:2])
    edges = cv2.Canny(cv2.GaussianBlur(im, (0, 0), 1.5), 60, 140).astype(np.float32)
    busy = cv2.boxFilter(edges, -1, (side, side), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)
    busy = busy[:im.shape[0] - side + 1, :im.shape[1] - side + 1]
    y, x = np.unravel_index(busy.argmax(), busy.shape)
    out = _temp("close.png")
    cv2.imwrite(str(out), cv2.resize(im[y:y + side, x:x + side], (840, 840), interpolation=cv2.INTER_CUBIC))
    return out


def _cast_strip(sheets: list[Path], frame: Path) -> Path:
    """Model sheets on top, the frame below, in one picture: the local model takes one picture at a time."""
    from PIL import Image

    width, top, below = 1000, 320, 565
    canvas = Image.new("RGB", (width, top + below), (255, 255, 255))
    each = width // len(sheets)
    for i, p in enumerate([*sheets, frame]):
        box = (width, below) if p is frame else (each - 10, top - 10)
        with Image.open(p) as im:
            im = im.convert("RGB")
            im.thumbnail(box)
            at = ((width - im.width) // 2, top) if p is frame else (i * each + (each - im.width) // 2, 0)
            canvas.paste(im, at)
    out = _temp("strip.jpg")
    canvas.save(out, quality=92)
    return out


def _letter(answer: str) -> str:
    return answer.strip().strip("*\"'( ").upper()[:1]


def look(image: Path, pack: dict[str, Any], sheets: list[Path], ask: Callable[[Path, str], str]) -> dict[str, dict[str, Any]]:
    """The three questions: line character, shape language, and the figures against their model sheets."""
    own = (pack.get("extras") or {}).get("gate") or {}
    out: dict[str, dict[str, Any]] = {}

    def put(name: str, got: str, question: str, want: str, meaning: dict[str, str]) -> None:
        out[name] = {"question": question, "answer": meaning.get(got, got), "wanted": meaning[want], "ok": got == want}

    # An outline seen in either close-up is an outline: the model misses thin lines more often than it invents them.
    seen = next((a for side in CLOSE_UPS if (a := _letter(ask(_close_up(image, side), _LINE_Q))) == "A"), "B")
    put("line", seen, _LINE_Q, "B" if pack["line"]["kind"] == "none" else "A",
        {"A": "outlined", "B": "no outline"})
    shape = own.get("shapes")
    if shape in SHAPES:
        letters = {"ABCDEFGHIJ"[i]: k for i, k in enumerate(SHAPES)}
        question = ("Which describes the cartoon figures best? " + " ".join(f"{a}: {SHAPES[k]}." for a, k in letters.items())
                    + " Answer with one letter.")
        put("shapes", _letter(ask(image, question)), question, next(a for a, k in letters.items() if k == shape), letters)
    else:
        out["shapes"] = {"ok": None, "why": f"the pack names no known shape language under extras.gate.shapes ({shape!r})"}
    if sheets:
        put("model_sheet", _letter(ask(_cast_strip(sheets, image), _CAST_Q)), _CAST_Q, "A", {"A": "same cast", "B": "other characters"})
    else:
        out["model_sheet"] = {"ok": None, "why": "no model sheet was given"}
    return out


def gate_image(image: str | Path, pack: dict[str, Any], *, model_sheets: Optional[list[str | Path]] = None,
               measured_only: bool = False, ask: Optional[Callable[[Path, str], str]] = None) -> dict[str, Any]:
    image = Path(image)
    rules = judge(measure(image, pack), pack)
    failed = [{"rule": k, "why": r["why"]} for k, r in rules.items() if not r["ok"]]
    looked: dict[str, Any] = {}
    incomplete: list[str] = []
    if measured_only:
        incomplete.append("only the measured half was asked for")
    else:
        try:
            looked = look(image, pack, [Path(p) for p in model_sheets or []], ask or (lambda p, q: lm.see(p, q, max_tokens=5)))
            incomplete += [f"{k}: {v['why']}" for k, v in looked.items() if v["ok"] is None]
        except lm.LocalModelUnavailable:
            incomplete.append("No local vision model is running, so only the measured half ran")
        bad = [k for k, v in looked.items() if v["ok"] is False]
        if len(bad) >= LOOK_FAILS:
            failed += [{"rule": f"look_{k}", "why": f"the vision model saw {looked[k]['answer']!r}, the pack wants "
                                                    f"{looked[k]['wanted']!r}"} for k in bad]
    status = "failed" if failed else "incomplete" if incomplete else "passed"
    return {"image": str(image), "status": status, "passed": status == "passed", "measured": rules, "looked_at": looked,
            "failed": failed, "incomplete": incomplete}
