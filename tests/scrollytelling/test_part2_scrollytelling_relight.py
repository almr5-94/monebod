"""Part 2 verification suite: Web Experience Studio runtimes and Part 2 Python builders.

Covers:
1. `runtime_studios/web_experience_studio/` TypeScript/GLSL runtime modules:
   - `parallaxEngine.ts` (5-plane Z-order, single-rAF GSAP+Lenis sync, Latin digits / ar-KW-u-nu-latn)
   - `ringBufferScrubber.ts` (`ImageBitmap` sliding window with synchronous `bmp.close()` eviction)
   - `deferredRelight.ts` & `relight_preview.html` (WebGL2 compilation of Cook-Torrance + `computeShadow()`)
2. Part 2 Python tool contracts (discovered dynamically from `tools/`):
   - `ParallaxSiteBuilder` (Z-order + RGBA WebP alpha survival)
   - `ScrollytellingSequenceBuilder` (`<g id=`, `ImageBitmap`, `bmp.close()`)
   - `DynamicRelightEngine` (4 non-constant G-buffers + `D_GGX`/`computeShadow`)
   - `MultimodalThumbgen` (`<= 2MB`, `1280x720`, YouTube danger-zone negative control)
"""

from __future__ import annotations

import importlib
import inspect
import json
import os
import pkgutil
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image, ImageDraw

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

RUNTIME_DIR = PROJECT_ROOT / "runtime_studios" / "web_experience_studio"
TSC_BIN = PROJECT_ROOT / "studio-ui" / "node_modules" / ".bin" / "tsc"
TS_NODE_MODULE = PROJECT_ROOT / "studio-ui" / "node_modules" / "typescript"

ARABIC_INDIC_RE = re.compile(r"[\u0660-\u0669\u06F0-\u06F9]")


def _resolve_tool_class(tool_name: str, class_name: str) -> type[Any]:
    """Locate a Part 2 builder class via ToolRegistry or by walking `tools/`."""
    from tools.tool_registry import ToolRegistry

    reg = ToolRegistry()
    try:
        reg.discover("tools")
    except Exception:
        pass

    inst = reg.get(tool_name)
    if inst is not None and type(inst).__name__ == class_name:
        return type(inst)

    tools_dir = PROJECT_ROOT / "tools"
    if tools_dir.is_dir():
        for mod_info in pkgutil.walk_packages([str(tools_dir)], prefix="tools."):
            try:
                mod = importlib.import_module(mod_info.name)
            except Exception:
                continue
            cls = getattr(mod, class_name, None)
            if inspect.isclass(cls):
                return cls

    pytest.fail(
        f"Required builder class '{class_name}' (tool '{tool_name}') was not found under tools/. "
        "Ensure the Part 2 Python tool modules have landed before running builder contract tests."
    )


def _transpile_ts_to_js(ts_path: Path) -> str:
    """Transpile a single TypeScript file to browser-runnable ES module JS using repo TypeScript."""
    if not TS_NODE_MODULE.is_dir():
        pytest.skip("studio-ui/node_modules/typescript not available for TS transpilation")
    script = (
        "const fs=require('fs');"
        f"const ts=require({json.dumps(str(TS_NODE_MODULE))});"
        f"const src=fs.readFileSync({json.dumps(str(ts_path))},'utf8');"
        "const out=ts.transpileModule(src,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ES2022}});"
        "process.stdout.write(out.outputText);"
    )
    proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return proc.stdout


def _make_rgba_layer(path: Path, size: tuple[int, int], fill: tuple[int, int, int, int]) -> Path:
    """Create an RGBA PNG containing both transparent background and opaque foreground pixels."""
    w, h = size
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle((w // 4, h // 4, (3 * w) // 4, (3 * h) // 4), fill=fill)
    img.save(path, format="PNG")
    return path


def _make_synthetic_bedroom_photo(path: Path, size: tuple[int, int] = (320, 180)) -> Path:
    """Create a non-constant RGB photo fixture for relighting extraction."""
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w]
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    arr[..., 0] = ((xx / max(1, w - 1)) * 180 + 30).astype(np.uint8)
    arr[..., 1] = ((yy / max(1, h - 1)) * 120 + 25).astype(np.uint8)
    arr[..., 2] = (((xx + yy) / max(1, w + h - 2)) * 90 + 20).astype(np.uint8)
    Image.fromarray(arr, mode="RGB").save(path, format="PNG")
    return path


# ---------------------------------------------------------------------------
# 1. Runtime Studio Tests (`runtime_studios/web_experience_studio/`)
# ---------------------------------------------------------------------------


def test_runtime_studio_files_typecheck_and_policy() -> None:
    """Verify required runtime studio files exist, pass `tsc --noEmit`, and obey policy rules."""
    required = [
        "tsconfig.json",
        "parallaxEngine.ts",
        "ringBufferScrubber.ts",
        "deferredRelight.ts",
        "relight_preview.html",
        "index.ts",
    ]
    for name in required:
        fp = RUNTIME_DIR / name
        assert fp.is_file(), f"Missing runtime studio artifact: {fp}"
        text = fp.read_text(encoding="utf-8")
        assert "vercel" not in text.lower(), f"Forbidden Vercel reference in {name}"
        assert not ARABIC_INDIC_RE.search(text), f"Forbidden Arabic-Indic digits in {name}"

    parallax_src = (RUNTIME_DIR / "parallaxEngine.ts").read_text(encoding="utf-8")
    assert "ar-KW-u-nu-latn" in parallax_src
    assert "L0_BACKDROP" in parallax_src and "zIndex: 10" in parallax_src
    assert "L1_MIDGROUND" in parallax_src and "zIndex: 15" in parallax_src
    assert "L2_TYPOGRAPHY" in parallax_src and "zIndex: 20" in parallax_src
    assert "L3_HERO_PRODUCT" in parallax_src and "zIndex: 30" in parallax_src
    assert "L4_VIGNETTE" in parallax_src and "zIndex: 40" in parallax_src
    assert "lenis.raf" in parallax_src and "lagSmoothing(0)" in parallax_src

    if TSC_BIN.is_file():
        res = subprocess.run(
            [str(TSC_BIN), "-p", str(RUNTIME_DIR / "tsconfig.json"), "--noEmit"],
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0, f"tsc --noEmit failed:\n{res.stdout}\n{res.stderr}"


def test_parallax_engine_browser_z_order_clamping_and_latin_digits() -> None:
    """Execute `parallaxEngine.ts` in Chromium and verify Z-order, travel clamp, single-rAF, and 0-9 formatting."""
    from playwright.sync_api import sync_playwright

    parallax_js = _transpile_ts_to_js(RUNTIME_DIR / "parallaxEngine.ts")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda err: errors.append(str(err)))

        page.set_content(
            """
            <section class="p-scene">
              <div class="p-stage">
                <div class="p-layer p-layer--l0" data-plane="L0_BACKDROP" data-depth="0.15"></div>
                <div class="p-layer p-layer--l1" data-plane="L1_MIDGROUND" data-depth="0.35"></div>
                <div class="p-layer p-layer--l2" data-plane="L2_TYPOGRAPHY" data-depth="0.55">BRIO</div>
                <div class="p-layer p-layer--l3" data-plane="L3_HERO_PRODUCT" data-depth="0.85"></div>
                <div class="p-layer p-layer--l4" data-plane="L4_VIGNETTE" data-depth="1.25"></div>
              </div>
            </section>
            """
        )
        page.add_script_tag(
            type="module",
            content=parallax_js
            + "\nwindow.__ParallaxMod = { ParallaxEngine, assertPlaneZOrder, computeClampedTravelVh, formatParallaxMetric };",
        )

        res = page.evaluate(
            """() => {
                const { ParallaxEngine, assertPlaneZOrder, computeClampedTravelVh, formatParallaxMetric } = window.__ParallaxMod;
                let lagSetting = null;
                let tickerFn = null;
                let lenisRafCalls = 0;
                const fakeGsap = {
                    ticker: {
                        lagSmoothing: (v) => { lagSetting = v; },
                        add: (cb) => { tickerFn = cb; },
                        remove: () => { tickerFn = null; },
                    },
                };
                const fakeLenis = {
                    on: () => {},
                    raf: (_ms) => { lenisRafCalls += 1; },
                };

                const engine = new ParallaxEngine({ gsap: fakeGsap, lenis: fakeLenis });
                if (tickerFn) tickerFn(0.016);
                const layers = engine.getLayers().map((l) => ({
                    plane: l.plane,
                    zIndex: l.zIndex,
                    travelVh: l.travelVh,
                    transform: l.element.style.transform,
                }));
                engine.destroy();

                let zOrderRejected = false;
                try {
                    assertPlaneZOrder({ L2_TYPOGRAPHY: 35, L3_HERO_PRODUCT: 30 });
                } catch (_err) {
                    zOrderRejected = true;
                }

                const arNum = formatParallaxMetric(2026.5, "ar");
                return {
                    lagSetting,
                    lenisRafCalls,
                    layers,
                    clampedExtreme: computeClampedTravelVh(2.5),
                    zOrderValid: assertPlaneZOrder({}),
                    zOrderRejected,
                    arNum,
                };
            }"""
        )
        browser.close()

    assert not errors, f"Browser runtime errors: {errors}"
    assert res["lagSetting"] == 0
    assert res["lenisRafCalls"] == 1
    assert res["zOrderValid"] is True
    assert res["zOrderRejected"] is True
    assert abs(res["clampedExtreme"]) <= 7.5
    z_values = [layer["zIndex"] for layer in res["layers"]]
    assert z_values == [10, 15, 20, 30, 40]
    assert all(abs(layer["travelVh"]) <= 7.5 for layer in res["layers"])
    assert not ARABIC_INDIC_RE.search(res["arNum"]), f"Expected Latin 0-9 digits, got {res['arNum']!r}"


def test_ring_buffer_scrubber_evicts_and_closes_image_bitmaps() -> None:
    """Execute `ringBufferScrubber.ts` in Chromium and assert `bmp.close()` caps active bitmaps."""
    from playwright.sync_api import sync_playwright

    scrubber_js = _transpile_ts_to_js(RUNTIME_DIR / "ringBufferScrubber.ts")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda err: errors.append(str(err)))

        page.set_content("<canvas id='c' width='320' height='180'></canvas>")
        page.add_script_tag(type="module", content=scrubber_js + "\nwindow.__ScrubberCls = RingBufferScrubber;")

        result = page.evaluate(
            """async () => {
                const canvas = document.getElementById('c');
                let created = 0;
                let closed = 0;
                let peakActive = 0;
                let live = 0;

                const scrubber = new window.__ScrubberCls({
                    canvas,
                    totalFrames: 60,
                    windowRadius: 4,
                    frameUrl: (i) => `frame_${i}.webp`,
                    decodeFrameFn: async (_url, idx) => {
                        const off = document.createElement('canvas');
                        off.width = 16;
                        off.height = 16;
                        const bmp = await createImageBitmap(off);
                        created += 1;
                        live += 1;
                        peakActive = Math.max(peakActive, live);
                        const origClose = bmp.close.bind(bmp);
                        let didClose = false;
                        bmp.close = () => {
                            if (!didClose) {
                                didClose = true;
                                closed += 1;
                                live -= 1;
                            }
                            return origClose();
                        };
                        return bmp;
                    },
                });

                await scrubber.flushPendingDecodes();
                const statsStart = scrubber.getStats();

                scrubber.scrubToFrame(30);
                await scrubber.flushPendingDecodes();
                const statsMid = scrubber.getStats();

                scrubber.scrubToProgress(1.0);
                await scrubber.flushPendingDecodes();
                const statsEnd = scrubber.getStats();

                scrubber.destroy();
                const statsDestroyed = scrubber.getStats();

                return { created, closed, live, peakActive, statsStart, statsMid, statsEnd, statsDestroyed };
            }"""
        )
        browser.close()

    assert not errors, f"Browser runtime errors: {errors}"
    assert result["created"] > 9, "Expected multiple frame decodes across scroll scrub"
    assert result["closed"] == result["created"], "All created ImageBitmaps must be closed by destroy()"
    assert result["live"] == 0, "Zero ImageBitmaps may remain unclosed after destroy()"
    assert result["statsMid"]["activeCount"] <= result["statsMid"]["capacity"]
    assert result["statsEnd"]["activeCount"] <= result["statsEnd"]["capacity"]
    assert result["statsEnd"]["totalClosed"] > 0, "Scrolling past windowRadius must invoke bmp.close()"
    assert result["statsDestroyed"]["activeCount"] == 0


def test_relight_preview_compiles_cook_torrance_and_compute_shadow_in_webgl2() -> None:
    """Load `relight_preview.html` in headless WebGL2 Chromium and verify shader compilation & sweep."""
    from playwright.sync_api import sync_playwright

    html_path = RUNTIME_DIR / "relight_preview.html"
    html_src = html_path.read_text(encoding="utf-8")
    for symbol in ("D_GGX", "G_Smith", "F_Schlick", "acesFilm", "computeShadow"):
        assert symbol in html_src, f"Missing shader symbol {symbol} in relight_preview.html"

    deferred_ts = (RUNTIME_DIR / "deferredRelight.ts").read_text(encoding="utf-8")
    for symbol in ("D_GGX", "G_Smith", "F_Schlick", "acesFilm", "computeShadow"):
        assert symbol in deferred_ts, f"Missing shader symbol {symbol} in deferredRelight.ts"

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl"],
        )
        page = browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda err: errors.append(str(err)))

        page.goto(html_path.resolve().as_uri())
        page.wait_for_function(
            "() => Boolean(window.__RELIGHT_DEBUG__ && window.__RELIGHT_DEBUG__.linked)",
            timeout=8000,
        )
        initial = page.evaluate(
            """() => ({
                webgl2Supported: window.__RELIGHT_DEBUG__.webgl2Supported,
                compiled: window.__RELIGHT_DEBUG__.compiled,
                linked: window.__RELIGHT_DEBUG__.linked,
                vertexLog: window.__RELIGHT_DEBUG__.vertexLog,
                fragmentLog: window.__RELIGHT_DEBUG__.fragmentLog,
                programLog: window.__RELIGHT_DEBUG__.programLog,
                digest: window.__RELIGHT_DEBUG__.getFrameDigest(),
            })"""
        )
        page.evaluate("() => window.__RELIGHT_DEBUG__.setLightPosition(0.20, 0.75, 0.78)")
        swept = page.evaluate("() => window.__RELIGHT_DEBUG__.getFrameDigest()")
        browser.close()

    assert not errors, f"Page errors during WebGL2 relight preview: {errors}"
    assert initial["webgl2Supported"] is True
    assert initial["compiled"] is True, f"Shader compile failed: {initial['vertexLog']} {initial['fragmentLog']}"
    assert initial["linked"] is True, f"Program link failed: {initial['programLog']}"
    assert initial["digest"]["nonZeroCount"] > 10_000, "Rendered WebGL2 framebuffer appears blank"
    assert abs(swept["meanLuma"] - initial["digest"]["meanLuma"]) > 1.0, (
        "Moving spotlight did not measurably change relit framebuffer luminance"
    )


# ---------------------------------------------------------------------------
# 2. Part 2 Python Builder Contract Tests (`tools/`)
# ---------------------------------------------------------------------------


def test_parallax_site_builder_z_order_and_rgba_webp_alpha_survival(tmp_path: Path) -> None:
    """Verify `ParallaxSiteBuilder` enforces L0..L4 Z-order and preserves RGBA WebP alpha."""
    builder_cls = _resolve_tool_class("parallax_site_builder", "ParallaxSiteBuilder")
    builder = builder_cls()

    l0 = _make_rgba_layer(tmp_path / "L0_sky.png", (256, 144), (17, 87, 166, 255))
    l1 = _make_rgba_layer(tmp_path / "L1_terrace.png", (256, 144), (240, 235, 220, 255))
    l3 = _make_rgba_layer(tmp_path / "L3_hero.png", (256, 144), (231, 240, 26, 200))
    l4 = _make_rgba_layer(tmp_path / "L4_vignette.png", (256, 144), (45, 130, 50, 180))

    out_dir = tmp_path / "site_out"
    result = builder.execute(
        {
            "title": "BRIO Olive Oil",
            "output_dir": str(out_dir),
            "scenes": [
                {
                    "id": "scene_01_hero",
                    "label": "Hero",
                    "layers": [
                        {"id": "L0_sky", "plane": "L0_BACKDROP", "z_index": 10, "data_depth": 0.15, "path": str(l0)},
                        {"id": "L1_terrace", "plane": "L1_MIDGROUND", "z_index": 15, "data_depth": 0.35, "path": str(l1)},
                        {"id": "L3_hero", "plane": "L3_HERO_PRODUCT", "z_index": 30, "data_depth": 0.85, "path": str(l3)},
                        {"id": "L4_vignette", "plane": "L4_VIGNETTE", "z_index": 40, "data_depth": 1.25, "path": str(l4)},
                    ],
                    "typography": [{"text": "BRIO", "z_index": 20}],
                }
            ],
        }
    )
    assert result.success, f"ParallaxSiteBuilder failed: {result.error}"

    html_files = list(out_dir.rglob("*.html"))
    css_files = list(out_dir.rglob("*.css"))
    combined = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in html_files + css_files)
    assert "z-index: 10" in combined or "z-index:10" in combined
    assert "z-index: 20" in combined or "z-index:20" in combined
    assert "z-index: 30" in combined or "z-index:30" in combined
    assert "z-index: 40" in combined or "z-index:40" in combined

    webp_files = list(out_dir.rglob("*.webp"))
    assert webp_files, "ParallaxSiteBuilder did not emit any .webp layer files"
    alpha_webps = [p for p in webp_files if any(k in p.stem for k in ("L1", "L3", "L4"))]
    assert alpha_webps, "Expected compressed .webp files for foreground/midground RGBA layers"
    for wp in alpha_webps:
        with Image.open(wp) as im:
            assert im.mode == "RGBA", f"Alpha channel dropped on {wp.name} (mode={im.mode})"
            alpha = np.asarray(im)[..., 3]
            assert int(alpha.min()) == 0 and int(alpha.max()) > 0, (
                f"Expected transparent and opaque alpha survival in {wp.name}"
            )


def test_scrollytelling_sequence_builder_svg_groups_and_image_bitmap_close(tmp_path: Path) -> None:
    """Verify `ScrollytellingSequenceBuilder` emits `<g id=` SVG layers and `ImageBitmap` + `bmp.close()`."""
    builder_cls = _resolve_tool_class("crumb_scrollytelling", "ScrollytellingSequenceBuilder")
    builder = builder_cls()

    out_dir = tmp_path / "crumb_out"
    result = builder.execute(
        {
            "title": "Maison Crumb",
            "output_dir": str(out_dir),
            "frame_count": 12,
            "cards": [
                {"id": "card-flour", "title": "FLOUR", "subtitle": "Stone-milled for depth"},
                {"id": "card-proof", "title": "PROOF", "subtitle": "36 hours for flavour"},
                {"id": "card-bake", "title": "BAKE", "subtitle": "Golden 210 for crunch"},
            ],
        }
    )
    assert result.success, f"ScrollytellingSequenceBuilder failed: {result.error}"

    svg_files = list(out_dir.rglob("*.svg"))
    assert svg_files, "Expected layered SVG output from ScrollytellingSequenceBuilder"
    svg_text = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in svg_files)
    assert "<g id=" in svg_text, "Layered SVG output missing '<g id=' groups"

    code_files = list(out_dir.rglob("*.ts")) + list(out_dir.rglob("*.js")) + list(out_dir.rglob("*.html"))
    code_text = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in code_files)
    assert "ImageBitmap" in code_text, "Scrubber output missing ImageBitmap ring buffer"
    assert "bmp.close()" in code_text or ".close()" in code_text, "Scrubber output missing bmp.close()"


def test_dynamic_relight_engine_gbuffers_and_shader_symbols(tmp_path: Path) -> None:
    """Verify `DynamicRelightEngine` extracts 4 non-constant G-buffers and emits `D_GGX` + `computeShadow`."""
    engine_cls = _resolve_tool_class("dynamic_relight_engine", "DynamicRelightEngine")
    engine = engine_cls()

    src_img = _make_synthetic_bedroom_photo(tmp_path / "bedroom.png")
    out_dir = tmp_path / "relight_out"
    result = engine.execute(
        {
            "input_path": str(src_img),
            "output_dir": str(out_dir),
            "offline_fallback": True,
        }
    )
    assert result.success, f"DynamicRelightEngine failed: {result.error}"

    gbuffer_names = ("albedo", "normal", "depth", "roughness")
    found_buffers: dict[str, Path] = {}
    for name in gbuffer_names:
        matches = [p for p in out_dir.rglob("*.png") if name in p.stem.lower()]
        assert matches, f"Missing G-buffer PNG for {name}"
        found_buffers[name] = matches[0]

    for name, path in found_buffers.items():
        with Image.open(path) as im:
            arr = np.asarray(im, dtype=np.float32)
            assert float(arr.std()) > 1.0, f"G-buffer {name} is constant/flat (std={arr.std():.3f})"

    shader_files = (
        list(out_dir.rglob("*.glsl"))
        + list(out_dir.rglob("*.frag"))
        + list(out_dir.rglob("*.ts"))
        + list(out_dir.rglob("*.html"))
    )
    shader_text = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in shader_files)
    assert "D_GGX" in shader_text, "Relight shader missing D_GGX Cook-Torrance NDF"
    assert "computeShadow" in shader_text, "Relight shader missing computeShadow()"


def test_multimodal_thumbgen_dimensions_size_and_danger_zone_negative_control(tmp_path: Path) -> None:
    """Verify `MultimodalThumbgen` outputs 1280x720 <= 2MB and rejects bottom-right danger-zone hooks."""
    thumb_cls = _resolve_tool_class("multimodal_thumbgen", "MultimodalThumbgen")
    thumbgen = thumb_cls()

    style_ref = _make_synthetic_bedroom_photo(tmp_path / "style_ref.png", (320, 180))
    layout_sketch = _make_synthetic_bedroom_photo(tmp_path / "layout_sketch.png", (320, 180))
    out_dir = tmp_path / "thumbs_ok"

    ok_res = thumbgen.execute(
        {
            "style_ref": str(style_ref),
            "layout_sketch": str(layout_sketch),
            "title": "How Precision Changed Everything",
            "hook_text": "the masterplan",
            "hook_rect": [0.15, 0.72, 0.70, 0.90],
            "output_dir": str(out_dir),
            "variants": 1,
        }
    )
    assert ok_res.success, f"MultimodalThumbgen failed on valid safe-zone request: {ok_res.error}"

    outputs = list(out_dir.rglob("*.jpg")) + list(out_dir.rglob("*.jpeg")) + list(out_dir.rglob("*.webp")) + list(out_dir.rglob("*.png"))
    assert outputs, "MultimodalThumbgen produced no thumbnail image"
    for img_path in outputs:
        assert img_path.stat().st_size <= 2 * 1024 * 1024, f"{img_path.name} exceeded 2MB YouTube cap"
        with Image.open(img_path) as im:
            assert im.size == (1280, 720), f"Expected 1280x720 thumbnail, got {im.size}"

    # Negative control: hook_rect enters YouTube bottom-right timestamp danger zone (x > 0.84, y > 0.84)
    bad_dir = tmp_path / "thumbs_danger"
    bad_res = thumbgen.execute(
        {
            "style_ref": str(style_ref),
            "layout_sketch": str(layout_sketch),
            "title": "Danger Zone Overlap Test",
            "hook_text": "blocked badge",
            "hook_rect": [0.75, 0.80, 0.96, 0.96],
            "output_dir": str(bad_dir),
            "variants": 1,
        }
    )
    assert not bad_res.success, "MultimodalThumbgen MUST reject hook_rect overlapping YouTube bottom-right danger zone"
