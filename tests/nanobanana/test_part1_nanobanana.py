"""Comprehensive Part 1 Nano Banana 3 tests.

Covers:
1. NanoBananaCore (offline deterministic RGBA, 8K gs:// guard, retry policy, archival, mocked APIs)
2. RgbaAssetAuditor (4-channel check, diffusion haze rejection & cleanup, border leak, caBX C2PA)
3. LiveSurfaceTextEdit (strict {0, 255} dilated binary mask, immutable BASE_IMAGE_0 preservation)
4. SpriteSheetBuilder (1024x256 RGBA sheet, FOOT_Y=242 / 14px jump lift, TexturePacker JSON atlas)
5. ImageTo2DRpg (manifest perception, RGBA cutouts, clean background, Phaser 3 water/bridge processCallback)
6. Playwright WebGL2 halftone_preview.html & sprite_tester.html verification
"""

from __future__ import annotations

import base64
import io
import json
import struct
import zlib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw

from tools.games.image_to_2d_rpg import ImageTo2DRpg
from tools.games.sprite_hop import CELL_SIZE, FOOT_Y, JUMP_LIFT_PX, SpriteSheetBuilder
from tools.nanobanana.live_surface_text import LiveSurfaceTextEdit, build_strict_binary_mask
from tools.nanobanana.nanobanana_core import (
    NanoBananaCore,
    archive_to_components,
    validate_8k_gcs_uri,
    with_nanobanana_retry,
)
from tools.nanobanana.rgba_qa import (
    C2PA_CHUNK_TYPE,
    PNG_SIGNATURE,
    RgbaAssetAuditor,
    check_png_c2pa,
    preserve_c2pa_save,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
STUDIO_DIR = REPO_ROOT / "runtime_studios" / "sprite_game_studio"


def _make_png_chunk(chunk_type: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + chunk_type + payload + struct.pack(">I", crc)


def _inject_cabx_chunk(png_bytes: bytes, payload: bytes = b"jumb-c2pa-test-claim") -> bytes:
    assert png_bytes[:8] == PNG_SIGNATURE
    ihdr_len = struct.unpack(">I", png_bytes[8:12])[0]
    ihdr_end = 8 + 12 + ihdr_len
    cabx = _make_png_chunk(b"caBX", payload)
    return png_bytes[:ihdr_end] + cabx + png_bytes[ihdr_end:]


def _pil_to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_clean_sprite_image(size: int = 256) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad = size // 4
    draw.ellipse([pad, pad, size - pad, size - pad], fill=(45, 130, 220, 255))
    return img


def _make_rpg_test_scene(path: Path, width: int = 320, height: int = 240) -> Path:
    img = Image.new("RGB", (width, height), (52, 138, 66))  # meadow grass
    draw = ImageDraw.Draw(img)
    # Horizontal river band across middle
    draw.rectangle([0, 96, width, 136], fill=(32, 108, 198))
    # Wooden bridge spanning the river
    draw.rectangle([136, 90, 184, 142], fill=(148, 98, 48))
    # Player character (bright warm sprite above bridge)
    draw.ellipse([146, 36, 174, 74], fill=(235, 78, 56))
    # Tree / bush obstacle
    draw.ellipse([36, 34, 82, 82], fill=(24, 74, 34))
    # Rock obstacle
    draw.ellipse([236, 162, 276, 196], fill=(128, 132, 140))
    img.save(path, format="PNG")
    return path


# ---------------------------------------------------------------------------
# 1. NanoBananaCore
# ---------------------------------------------------------------------------


def test_nanobanana_core_offline_rgba_and_determinism(tmp_path: Path):
    tool = NanoBananaCore()
    assert tool.name == "nanobanana_core"

    out1 = tmp_path / "sprite1.png"
    out2 = tmp_path / "sprite2.png"

    res1 = tool.execute(
        {
            "prompt": "Porcelain teacup hermit crab sprite",
            "background": "transparent",
            "image_size": "1K",
            "aspect_ratio": "1:1",
            "thinking_level": "minimal",
            "offline_fallback": True,
            "seed": 42,
            "output_path": str(out1),
        }
    )
    res2 = tool.execute(
        {
            "prompt": "Porcelain teacup hermit crab sprite",
            "background": "transparent",
            "image_size": "1K",
            "aspect_ratio": "1:1",
            "thinking_level": "minimal",
            "offline_fallback": True,
            "seed": 42,
            "output_path": str(out2),
        }
    )

    assert res1.success and res2.success
    assert res1.data["mode"] == "offline_deterministic"
    assert res1.data["width"] == 1024
    assert res1.data["height"] == 1024
    assert res1.data["channels"] == 4
    assert out1.read_bytes() == out2.read_bytes()

    audit_res = RgbaAssetAuditor().execute({"operation": "audit", "input_path": str(out1)})
    assert audit_res.success, audit_res.error
    assert audit_res.data["passed"] is True


def test_nanobanana_core_8k_gcs_guard_and_archival(tmp_path: Path):
    tool = NanoBananaCore()

    with pytest.raises(ValueError, match="gs://"):
        validate_8k_gcs_uri("8K", None)

    fail_res = tool.execute(
        {
            "prompt": "8K hero key art",
            "image_size": "8K",
            "offline_fallback": True,
            "output_path": str(tmp_path / "fail_8k.png"),
        }
    )
    assert not fail_res.success
    assert "gs://" in (fail_res.error or "")

    out_ok = tmp_path / "hero_8k.png"
    out_ok.write_bytes(b"prior-placeholder")
    ok_res = tool.execute(
        {
            "prompt": "8K hero key art",
            "image_size": "8K",
            "output_gcs_uri": "gs://nb3-8k-outputs/renders/hero_8k_",
            "offline_fallback": True,
            "output_path": str(out_ok),
        }
    )
    assert ok_res.success
    assert ok_res.data["output_gcs_uri"] == "gs://nb3-8k-outputs/renders/hero_8k_"
    archived = list((tmp_path / "components").glob("hero_8k.*.png"))
    assert len(archived) == 1
    assert archived[0].read_bytes() == b"prior-placeholder"


def test_nanobanana_core_retry_policy_and_mocked_surfaces(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    sleeps: list[float] = []
    attempts = {"n": 0}

    class RetryableError(RuntimeError):
        def __init__(self, status: int):
            super().__init__(f"HTTP {status}")
            self.status = status

    def flaky():
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise RetryableError(429)
        return "ok"

    assert with_nanobanana_retry(flaky, max_retries=4, base_ms=100, sleep_fn=sleeps.append, rng=lambda: 0.5) == "ok"
    assert attempts["n"] == 3
    assert len(sleeps) == 2

    class FatalError(RuntimeError):
        status = 403

    with pytest.raises(FatalError):
        with_nanobanana_retry(lambda: (_ for _ in ()).throw(FatalError()), sleep_fn=sleeps.append)

    # Mocked google-genai Interactions & generateContent paths
    sample_png = _pil_to_png_bytes(_make_clean_sprite_image(128))
    b64_sample = base64.b64encode(sample_png).decode("ascii")

    captured: dict[str, object] = {}

    class FakeInteractions:
        def create(self, **kwargs):
            captured["interactions"] = kwargs
            return SimpleNamespace(outputs=[SimpleNamespace(type="image", data=b64_sample)])

    class FakeModels:
        def generate_content(self, **kwargs):
            captured["generate_content"] = kwargs
            part = SimpleNamespace(inline_data=SimpleNamespace(data=sample_png))
            return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])

    fake_client = SimpleNamespace(interactions=FakeInteractions(), models=FakeModels())
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")

    tool = NanoBananaCore()
    inter_out = tmp_path / "api_inter.png"
    res_inter = tool.execute(
        {
            "prompt": "Isolated crab sprite",
            "api_surface": "interactions",
            "background": "transparent",
            "output_path": str(inter_out),
            "_client": fake_client,
        }
    )
    assert res_inter.success
    assert res_inter.data["mode"] == "api_interactions"
    assert captured["interactions"]["response_format"] == {"background": "transparent", "mime_type": "image/png"}

    base_p = tmp_path / "base.png"
    mask_p = tmp_path / "mask.png"
    Image.new("RGBA", (64, 64), (10, 20, 30, 255)).save(base_p)
    Image.new("L", (64, 64), 255).save(mask_p)

    gc_out = tmp_path / "api_gc.png"
    res_gc = tool.execute(
        {
            "prompt": "Replace text with SOAP",
            "api_surface": "generate_content",
            "base_image_path": str(base_p),
            "mask_path": str(mask_p),
            "background": "opaque",
            "output_path": str(gc_out),
            "_client": fake_client,
        }
    )
    assert res_gc.success
    assert res_gc.data["mode"] == "api_generate_content"
    assert len(captured["generate_content"]["contents"]) == 3

    # Dimension mismatch guard
    bad_mask = tmp_path / "bad_mask.png"
    Image.new("L", (32, 32), 255).save(bad_mask)
    mismatch = tool.execute(
        {
            "prompt": "Edit",
            "base_image_path": str(base_p),
            "mask_path": str(bad_mask),
            "offline_fallback": True,
        }
    )
    assert not mismatch.success
    assert "do not match" in (mismatch.error or "")


# ---------------------------------------------------------------------------
# 2. RgbaAssetAuditor (haze rejection + caBX C2PA)
# ---------------------------------------------------------------------------


def test_rgba_asset_auditor_haze_rejection_cleanup_and_cabx(tmp_path: Path):
    auditor = RgbaAssetAuditor()

    # 2a. Reject RGB (non-RGBA) PNG
    rgb_path = tmp_path / "opaque.png"
    Image.new("RGB", (64, 64), (120, 140, 160)).save(rgb_path)
    rgb_res = auditor.execute({"operation": "audit", "input_path": str(rgb_path)})
    assert not rgb_res.success
    assert rgb_res.data["has_alpha"] is False

    # 2b. Reject diffusion haze (alpha in 1..11 covering >3% of canvas), then clean it
    haze_arr = np.zeros((100, 100, 4), dtype=np.uint8)
    haze_arr[:, :, 3] = 8  # low-alpha diffusion haze across canvas
    haze_arr[30:70, 30:70, :3] = [200, 120, 40]
    haze_arr[30:70, 30:70, 3] = 255
    haze_png = _inject_cabx_chunk(_pil_to_png_bytes(Image.fromarray(haze_arr, mode="RGBA")))
    haze_path = tmp_path / "hazy_sprite.png"
    haze_path.write_bytes(haze_png)

    # Verify caBX chunk detection
    c2pa_res = auditor.execute({"operation": "check_c2pa", "input_path": str(haze_path)})
    assert c2pa_res.success
    assert c2pa_res.data["has_c2pa"] is True
    assert c2pa_res.data["c2pa_chunk_count"] == 1
    assert any(c["type"] == C2PA_CHUNK_TYPE for c in c2pa_res.data["chunks"])

    # Haze audit fails without clean=True
    fail_audit = auditor.execute({"operation": "audit", "input_path": str(haze_path), "clean": False})
    assert not fail_audit.success
    assert fail_audit.data["haze_ratio"] > 0.03

    # Clean audit strips alpha < 12 -> 0, passes, and preserves caBX in saved output
    cleaned_path = tmp_path / "cleaned_sprite.png"
    clean_audit = auditor.execute(
        {
            "operation": "audit",
            "input_path": str(haze_path),
            "output_path": str(cleaned_path),
            "clean": True,
        }
    )
    assert clean_audit.success, clean_audit.error
    assert clean_audit.data["passed"] is True
    assert clean_audit.data["haze_ratio"] == 0.0
    assert clean_audit.data["haze_stripped_pixels"] > 0
    assert check_png_c2pa(cleaned_path.read_bytes())["has_c2pa"] is True

    # 2c. Reject border leak (>8 perimeter pixels)
    clip_arr = np.zeros((64, 64, 4), dtype=np.uint8)
    clip_arr[0, :20, :] = [255, 255, 255, 255]
    clip_arr[16:48, 16:48, :] = [80, 160, 220, 255]
    clip_path = tmp_path / "clipped.png"
    Image.fromarray(clip_arr, mode="RGBA").save(clip_path)
    clip_res = auditor.execute({"operation": "audit", "input_path": str(clip_path)})
    assert not clip_res.success
    assert clip_res.data["border_leak_pixels"] == 20

    # 2d. Direct preserve_c2pa_save check
    resaved_path = tmp_path / "resaved.png"
    preserve_c2pa_save(_make_clean_sprite_image(64), resaved_path, source_png_bytes=haze_png)
    assert check_png_c2pa(resaved_path.read_bytes())["has_c2pa"] is True


# ---------------------------------------------------------------------------
# 3. LiveSurfaceTextEdit ({0, 255} binary mask + immutable BASE_IMAGE_0)
# ---------------------------------------------------------------------------


def test_live_surface_text_strict_binary_mask_and_immutable_base(tmp_path: Path):
    tool = LiveSurfaceTextEdit()
    quad = [
        {"x": 0.41, "y": 0.24},
        {"x": 0.56, "y": 0.22},
        {"x": 0.62, "y": 0.80},
        {"x": 0.46, "y": 0.82},
    ]

    # Create BASE_IMAGE_0 with embedded caBX C2PA chunk
    base_arr = np.zeros((256, 256, 3), dtype=np.uint8)
    base_arr[:, :, 0] = 35
    base_arr[:, :, 1] = 85
    base_arr[:, :, 2] = 165
    base_bytes = _inject_cabx_chunk(_pil_to_png_bytes(Image.fromarray(base_arr, mode="RGB")))
    base_path = tmp_path / "soda_can_base.png"
    base_path.write_bytes(base_bytes)

    # Compare dilated vs un-dilated mask and verify strict {0, 255} values
    _, arr_nodil, _ = build_strict_binary_mask(256, 256, quad, dilation_px=0.0)
    mask_path = tmp_path / "soda_mask.png"
    mask_res = tool.execute(
        {
            "operation": "generate_mask",
            "base_image_path": str(base_path),
            "quad": quad,
            "dilation_px": 14,
            "output_path": str(mask_path),
        }
    )
    assert mask_res.success, mask_res.error
    assert set(mask_res.data["unique_pixel_values"]).issubset({0, 255})
    assert mask_res.data["unique_pixel_values"] == [0, 255]

    with Image.open(mask_path) as m_img:
        assert m_img.size == (256, 256)
        assert m_img.mode == "L"
        mask_arr = np.array(m_img, dtype=np.uint8)
    assert set(np.unique(mask_arr).tolist()) == {0, 255}
    assert np.count_nonzero(mask_arr == 255) > np.count_nonzero(arr_nodil == 255)

    # Iterative live edits S| -> SOD -> SOAP anchored strictly to immutable BASE_IMAGE_0
    unmasked = mask_arr == 0
    prev_out = None
    for idx, (txt, caret) in enumerate([("S", True), ("SOD", False), ("SOAP", False)]):
        out_path = tmp_path / f"edit_{idx}.png"
        res = tool.execute(
            {
                "operation": "inpaint_text",
                "base_image_path": str(base_path),
                "mask_path": str(mask_path),
                "text": txt,
                "show_caret": caret,
                "font_family": "Bold Condensed Helvetica Neue",
                "hex_color": "#F5F7FA",
                "offline_fallback": True,
                "output_path": str(out_path),
            }
        )
        assert res.success, res.error
        assert res.data["unmasked_pixels_preserved"] is True
        assert res.data["literal_text"] == (f"{txt}|" if caret else txt)
        assert check_png_c2pa(out_path.read_bytes())["has_c2pa"] is True

        with Image.open(out_path) as out_img:
            out_arr = np.array(out_img.convert("RGB"), dtype=np.uint8)
        assert np.array_equal(out_arr[unmasked], base_arr[unmasked])
        if prev_out is not None:
            assert not np.array_equal(out_arr[~unmasked], prev_out[~unmasked])
        prev_out = out_arr


# ---------------------------------------------------------------------------
# 4. SpriteSheetBuilder (1024x256 RGBA + TexturePacker JSON)
# ---------------------------------------------------------------------------


def test_sprite_sheet_builder_1024x256_and_texturepacker_json(tmp_path: Path):
    ref_path = tmp_path / "teacup_crab.png"
    _make_clean_sprite_image(256).save(ref_path)

    builder = SpriteSheetBuilder()
    out_dir = tmp_path / "crab_sprites"
    res = builder.execute(
        {
            "reference_image": str(ref_path),
            "view": "platformer",
            "action": "Jump",
            "output_dir": str(out_dir),
            "offline_fallback": True,
        }
    )
    assert res.success, res.error
    assert res.data["mode"] == "offline_fallback"

    sheet_path = Path(res.data["sheet_path"])
    atlas_path = Path(res.data["atlas_path"])
    assert sheet_path.is_file()
    assert atlas_path.is_file()
    assert len(res.data["frame_paths"]) == 4

    with Image.open(sheet_path) as sheet:
        assert sheet.size == (1024, 256)
        assert sheet.mode == "RGBA"
        sheet_arr = np.array(sheet, dtype=np.uint8)

    # Audit full 1024x256 RGBA sheet
    sheet_audit = RgbaAssetAuditor().execute({"operation": "audit", "input_path": str(sheet_path)})
    assert sheet_audit.success, sheet_audit.error
    assert sheet_audit.data["channels"] == 4

    # Validate TexturePacker JSON Hash schema and invariants
    atlas = json.loads(atlas_path.read_text(encoding="utf-8"))
    assert atlas["meta"]["format"] == "RGBA8888"
    assert atlas["meta"]["size"] == {"w": 1024, "h": 256}
    assert atlas["meta"]["view"] == "platformer"
    assert atlas["meta"]["actionName"] == "Jump"
    assert atlas["animations"]["idle"] == ["idle.png"]
    assert atlas["animations"]["walk"] == ["walk_1.png", "idle.png", "walk_2.png", "idle.png"]
    assert atlas["animations"]["action"] == ["action.png"]

    expected_keys = ["idle.png", "walk_1.png", "walk_2.png", "action.png"]
    for idx, key in enumerate(expected_keys):
        entry = atlas["frames"][key]
        assert entry["frame"] == {"x": idx * CELL_SIZE, "y": 0, "w": CELL_SIZE, "h": CELL_SIZE}
        assert entry["sourceSize"] == {"w": CELL_SIZE, "h": CELL_SIZE}
        assert entry["pivot"] == {"x": 0.5, "y": pytest.approx(FOOT_Y / CELL_SIZE)}

        cell_alpha = sheet_arr[:, idx * CELL_SIZE : (idx + 1) * CELL_SIZE, 3]
        ys = np.where(cell_alpha > 0)[0]
        assert len(ys) > 0
        bottom_y = int(ys.max()) + 1
        if key == "action.png":
            assert bottom_y <= FOOT_Y - JUMP_LIFT_PX + 1
        else:
            assert abs(bottom_y - FOOT_Y) <= 2

    # Also verify isometric and top-down views produce valid sheets
    for view_name, act_name in [("isometric", "Dash"), ("top-down", "Flap")]:
        v_res = builder.execute(
            {
                "reference_image": str(ref_path),
                "view": view_name,
                "action": act_name,
                "output_dir": str(tmp_path / f"out_{view_name}"),
                "offline_fallback": True,
            }
        )
        assert v_res.success, v_res.error
        assert v_res.data["atlas"]["meta"]["view"] == view_name


# ---------------------------------------------------------------------------
# 5. ImageTo2DRpg (manifest, cutouts, clean plate, Phaser 3 processCallback)
# ---------------------------------------------------------------------------


def test_image_to_2d_rpg_pipeline_and_phaser_process_callback(tmp_path: Path):
    src_scene = _make_rpg_test_scene(tmp_path / "rpg_illustration.png")
    out_dir = tmp_path / "rpg_build"

    entities = [
        {"id": "PLAYER", "label": "Hero", "role": "player", "box2d": [150, 450, 310, 545]},
        {"id": "BRIDGE", "label": "Wood Bridge", "role": "bridge", "box2d": [375, 425, 592, 575]},
        {"id": "RIVER_NORTH", "label": "River", "role": "water", "box2d": [400, 0, 566, 1000]},
        {"id": "TREE_05", "label": "Oak Tree", "role": "obstacle", "box2d": [140, 112, 342, 256], "ySortLayer": True},
        {
            "id": "LANTERN",
            "label": "Lantern",
            "role": "interactive",
            "box2d": [650, 720, 820, 860],
            "ySortLayer": True,
            "interactionText": "Warm amber lantern.",
        },
    ]

    tool = ImageTo2DRpg()
    res = tool.execute(
        {
            "source_image": str(src_scene),
            "output_dir": str(out_dir),
            "entities": entities,
            "offline_fallback": True,
        }
    )
    assert res.success, res.error
    assert res.data["mode"] == "offline_fallback"

    manifest = json.loads(Path(res.data["manifest_path"]).read_text(encoding="utf-8"))
    assert manifest["imageWidth"] == 320
    assert manifest["imageHeight"] == 240
    assert manifest["backgroundAsset"] == "assets/background_clean.png"
    assert Path(res.data["background_path"]).is_file()

    # Check bottom-30% foot-anchor collider2d on tall entities (PLAYER, TREE_05, LANTERN)
    by_id = {e["id"]: e for e in manifest["entities"]}
    player_box = by_id["PLAYER"]["box2d"]
    player_col = by_id["PLAYER"]["collider2d"]
    assert player_col[0] > player_box[0]
    assert player_col[2] == player_box[2]

    # Check RGBA cutout files exist and have 4 channels
    for ent_id in ("PLAYER", "BRIDGE", "TREE_05", "LANTERN"):
        cutout = Path(res.data["sprite_paths"][ent_id])
        assert cutout.is_file()
        with Image.open(cutout) as c_img:
            assert c_img.mode == "RGBA"

    # Verify Phaser 3 runtime code & water/bridge processCallback
    scene_ts = Path(res.data["scene_ts_path"]).read_text(encoding="utf-8")
    scene_js = Path(res.data["scene_js_path"]).read_text(encoding="utf-8")
    main_ts = Path(res.data["main_ts_path"]).read_text(encoding="utf-8")
    index_html = Path(res.data["index_html_path"]).read_text(encoding="utf-8")

    for code in (scene_ts, scene_js):
        assert "bridgeZones" in code
        assert "setOrigin(0.5, 1)" in code
        assert "setDepth(this.player.y)" in code
        assert "Phaser.Geom.Rectangle.ContainsPoint(b, foot)" in code
        assert "return !this.bridgeZones.some" in code

    assert "gravity: { x: 0, y: 0 }" in main_ts
    assert "SceneFromImage" in index_html

    # Also test automatic offline CV entity perception (without pre-annotated entities)
    auto_dir = tmp_path / "rpg_auto"
    auto_res = tool.execute(
        {
            "source_image": str(src_scene),
            "output_dir": str(auto_dir),
            "offline_fallback": True,
        }
    )
    assert auto_res.success, auto_res.error
    assert len(auto_res.data["manifest"]["entities"]) >= 1


# ---------------------------------------------------------------------------
# 6. Playwright WebGL2 halftone_preview.html & sprite_tester.html
# ---------------------------------------------------------------------------


def test_halftone_shaders_and_playwright_webgl2():
    from playwright.sync_api import sync_playwright

    vert_src = (STUDIO_DIR / "halftoneReveal.vert.glsl").read_text(encoding="utf-8")
    frag_src = (STUDIO_DIR / "halftoneReveal.frag.glsl").read_text(encoding="utf-8")
    assert "#version 300 es" in vert_src
    assert "POS[gl_VertexID]" in vert_src
    assert "#version 300 es" in frag_src
    assert "fbm(" in frag_src
    assert "0.036" in frag_src
    assert "roundedMask(" in frag_src
    assert "uReveal" in frag_src

    halftone_html = STUDIO_DIR / "halftone_preview.html"
    sprite_html = STUDIO_DIR / "sprite_tester.html"
    assert halftone_html.is_file()
    assert sprite_html.is_file()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True,
            args=[
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-webgl",
                "--ignore-gpu-blocklist",
            ],
        )
        try:
            # Verify WebGL2 halftone reveal shader compilation and gl.readPixels non-blank output
            page = browser.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto(halftone_html.as_uri(), wait_until="load")
            page.wait_for_timeout(250)

            assert errors == []
            assert page.evaluate("window.__halftoneCompiled") is True
            assert page.evaluate("window.__halftoneNonBlank") is True
            stats = page.evaluate("window.__halftoneStats")
            assert stats["nonZeroPixels"] > 100
            assert stats["maxChannel"] > 32

            # Exercise interactive phase transitions
            page.click("button[data-phase='revealing']")
            page.wait_for_timeout(120)
            assert page.locator("#phase-pill").inner_text() == "phase: revealing"

            # Verify 720x380 interactive Sprite Hop tester
            s_page = browser.new_page()
            s_errors: list[str] = []
            s_page.on("pageerror", lambda err: s_errors.append(str(err)))
            s_page.goto(sprite_html.as_uri(), wait_until="load")
            s_page.wait_for_timeout(200)

            assert s_errors == []
            dims = s_page.evaluate(
                "() => { const c = document.getElementById('sprite-stage-canvas'); return [c.width, c.height]; }"
            )
            assert dims == [720, 380]
            assert s_page.locator("#frame-strip button").count() == 4
            assert s_page.locator("#fps-slider").get_attribute("min") == "2"
            assert s_page.locator("#fps-slider").get_attribute("max") == "24"

            for mode in ("checker", "dark", "studio"):
                s_page.click(f"button[data-backdrop='{mode}']")
            s_page.click("#walk-btn")
            s_page.wait_for_timeout(120)
            s_page.click("#jump-btn")
            s_page.wait_for_timeout(120)
            s_page.click("#crisp-toggle")
        finally:
            browser.close()
