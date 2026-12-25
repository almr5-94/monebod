"""The style gate on drawn frames of three packs, and on frames with one planted fault each."""

from pathlib import Path

import cv2
import numpy as np
import pytest

from lib import local_models as lm
from lib.cartoon import gate, style
from tools.cartoon.style_gate import StyleGate

FRAMES = Path(__file__).resolve().parents[1] / "fixtures" / "style_gate"
IDS = ["adult-mixed-grotesque", "adult-paper-topical", "four_panel_pop_v1"]
POP = "four_panel_pop_v1"


def _good(path, question):
    """A vision model that finds the pop frames right on all three questions."""
    return "A" if "contour line" in question or "top row" in question else "C"


def _failed(image, pack):
    return {k: r for k, r in gate.judge(gate.measure(image, pack), pack).items() if not r["ok"]}


@pytest.fixture
def pop():
    return style.load_pack(POP)


@pytest.fixture
def frame(tmp_path):
    def make(change):
        im = cv2.imread(str(FRAMES / f"{POP}_2.webp"))
        out = tmp_path / "planted.png"
        cv2.imwrite(str(out), change(im))
        return out
    return make


@pytest.mark.parametrize("judge", IDS)
@pytest.mark.parametrize("owner", IDS)
def test_each_pack_accepts_its_own_frames_and_refuses_the_others(judge, owner):
    pack = style.load_pack(judge)
    for n in (2, 3):
        failed = _failed(FRAMES / f"{owner}_{n}.webp", pack)
        assert bool(failed) == (judge != owner), (n, failed)


def test_wrong_size(frame, pop):
    f = _failed(frame(lambda im: cv2.resize(im, (1280, 720), interpolation=cv2.INTER_AREA)), pop)
    assert f["frame_size"]["why"] == "the frame is 1280x720, the pack asks for 1920x1080"


def test_a_colour_outside_the_palette(frame, pop):
    def plant(im):
        im[:400] = (20, 110, 30)
        return im
    why = _failed(frame(plant), pop)["palette_share"]["why"]
    assert "%" in why and "the limit is 85%" in why


def test_an_outline_too_thick(frame, pop):
    def plant(im):
        dark = (np.abs(im.astype(int) - (80, 35, 42)).sum(-1) < 40).astype(np.uint8)
        im[cv2.dilate(dark, np.ones((9, 9), np.uint8)) > 0] = (80, 35, 42)
        return im
    assert "px at 1080" in _failed(frame(plant), pop)["line"]["why"]


def test_outline_missing(frame, pop):
    assert "no #2A2350 outline was found" in _failed(frame(lambda im: im * 0 + 255), pop)["line"]["why"]


def test_shading_all_over_a_flat_style(frame, pop):
    pop["extras"]["gate"]["gradient_share"] = [0.0, 0.1]
    ramp = np.linspace(0.8, 1, 1080)[:, None, None]
    assert "smooth gradient" in _failed(frame(lambda im: (im * ramp).astype(np.uint8)), pop)["gradient_share"]["why"]


def test_too_many_colours(frame, pop):
    pop["palette_rule"]["max_per_frame"] = 3
    assert "separate colours, the limit is 3" in _failed(FRAMES / f"{POP}_2.webp", pop)["flat_colors"]["why"]


@pytest.mark.parametrize("width", [3, 5, 8])
def test_line_thickness_is_measured_within_a_pixel(tmp_path, pop, width):
    im = np.full((4320, 7680, 3), (201, 243, 255), np.uint8)
    for x in range(8):
        cv2.ellipse(im, (700 + x * 800, 1800), (300, 1200), 25, 0, 360, (80, 35, 42), width * 4)
    out = tmp_path / "lines.png"
    cv2.imwrite(str(out), cv2.resize(im, (1920, 1080), interpolation=cv2.INTER_AREA))
    assert abs(gate.measure(out, pop)["line_px"] - width) <= 1


def test_one_thick_prop_does_not_change_the_outline_width(pop):
    """Frame 2 draws its figures at 5 px and has a ladder with much thicker legs."""
    assert abs(gate.measure(FRAMES / f"{POP}_2.webp", pop)["line_px"] - 5) <= 1.5


def _look(pop, ask, sheets=True):
    img = FRAMES / f"{POP}_2.webp"
    return gate.gate_image(img, pop, model_sheets=[img] if sheets else None, ask=ask)


def test_a_frame_passes_only_when_both_halves_ran(pop):
    assert _look(pop, _good)["status"] == "passed"
    r = _look(pop, _good, sheets=False)
    assert r["status"] == "incomplete" and not r["passed"] and "no model sheet" in r["incomplete"][0]


def test_one_bad_look_is_forgiven_and_two_are_not(pop):
    one = _look(pop, lambda p, q: "B" if "top row" in q else _good(p, q))
    assert one["status"] == "passed" and one["looked_at"]["model_sheet"]["ok"] is False
    two = _look(pop, lambda p, q: "B")
    assert two["status"] == "failed"
    assert any(f["rule"] == "look_model_sheet" and "'other characters'" in f["why"] for f in two["failed"])


def test_an_outline_seen_in_one_close_up_counts(pop):
    answers = iter("BA")
    r = _look(pop, lambda p, q: next(answers) if "contour line" in q else _good(p, q))
    assert r["looked_at"]["line"]["ok"] is True


def test_no_vision_model_is_incomplete_never_a_pass(pop):
    def gone(p, q):
        raise lm.LocalModelUnavailable("off")
    r = _look(pop, gone)
    assert not r["passed"]
    assert r["incomplete"] == ["No local vision model is running, so only the measured half ran"]


def test_tool_reports_a_failed_frame_as_a_result():
    r = StyleGate().execute({"images": [str(FRAMES / "adult-paper-topical_2.webp")], "pack": POP, "measured_only": True})
    assert r.success and r.data["passed"] is False and r.data["counts"]["failed"] == 1
    assert all(f["rule"] and f["why"] for f in r.data["results"][0]["failed"])


def test_tool_refuses_bad_input():
    run = StyleGate().execute
    assert "cannot read the picture" in run({"images": ["/nope.png"], "pack": POP, "measured_only": True}).error
    r = run({"images": ["x.png"], "pack": POP, "model_sheet": {"a": "a.png"}, "cast_ids": ["b"]})
    assert r.error == "No model sheet for b"
