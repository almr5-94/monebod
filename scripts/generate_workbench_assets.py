#!/usr/bin/env python3
"""Generate authentic starter assets for Monebod Studio workbenches using live Nano Banana 3."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageOps

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
load_dotenv(REPO / ".env", override=False)

from tools.games.sprite_hop import SpriteSheetBuilder  # noqa: E402
from tools.nanobanana.live_surface_text import LiveSurfaceTextEdit  # noqa: E402
from tools.nanobanana.nanobanana_core import NanoBananaCore  # noqa: E402
from tools.relighting.dynamic_relight import DynamicRelightEngine  # noqa: E402
from tools.scrollytelling.thumbgen import MultimodalThumbgen  # noqa: E402

WB_DIR = REPO / "backlot" / "samples" / "workbench"


def _fit_resize(path: Path, size: tuple[int, int]) -> None:
    with Image.open(path) as im:
        fitted = ImageOps.fit(im.convert("RGBA" if "A" in im.getbands() else "RGB"), size, method=Image.Resampling.LANCZOS)
        fitted.save(path, format="PNG")


def _build_layout_sketch(dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (640, 360), (245, 245, 248))
    d = ImageDraw.Draw(im)
    d.line([(0, 48), (640, 48)], fill=(30, 30, 35), width=3)
    d.rectangle([68, 56, 198, 224], outline=(35, 35, 42), width=3)
    d.ellipse([104, 86, 162, 144], outline=(35, 35, 42), width=3)
    d.rectangle([235, 48, 405, 248], outline=(210, 120, 20), width=4)
    d.ellipse([282, 82, 358, 158], outline=(210, 120, 20), width=4)
    d.rectangle([442, 56, 572, 224], outline=(35, 35, 42), width=3)
    d.ellipse([478, 86, 536, 144], outline=(35, 35, 42), width=3)
    d.rectangle([96, 266, 544, 324], fill=(22, 24, 30), outline=(217, 30, 42), width=3)
    im.save(dst, format="PNG")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    nb = NanoBananaCore()
    sh = SpriteSheetBuilder()
    lst = LiveSurfaceTextEdit()
    tg = MultimodalThumbgen()
    rl = DynamicRelightEngine()

    # 1. Sprite Hop presets (Porcelain Hermit Crab + Clockwork Owl)
    sp_dir = WB_DIR / "sprite_hop"
    sp_dir.mkdir(parents=True, exist_ok=True)
    crab_ref = sp_dir / "ref_porcelain_crab.png"
    if args.force or not crab_ref.is_file():
        print("Generating Porcelain Crab reference sprite via live Nano Banana 3...")
        r = nb.execute({
            "prompt": "2D side-scroller game character sprite of a charming porcelain teacup hermit crab with delicate cobalt blue floral ceramic glaze, bright coral-orange crab legs and pincer, facing right, isolated centered character",
            "api_surface": "interactions",
            "background": "transparent",
            "aspect_ratio": "1:1",
            "image_size": "1K",
            "thinking_level": "minimal",
            "output_path": str(crab_ref),
        })
        assert r.success, f"crab ref failed: {r.error}"
        _fit_resize(crab_ref, (512, 512))

    if args.force or not (sp_dir / "sheet.png").is_file():
        print("Generating 4-pose Porcelain Crab sprite sheet via SpriteSheetBuilder + Nano Banana 3...")
        sr = sh.execute({
            "reference_image": str(crab_ref),
            "view": "platformer",
            "action": "Jump",
            "output_dir": str(sp_dir),
        })
        assert sr.success, f"crab sheet failed: {sr.error}"
        print("  crab mode:", sr.data.get("mode"))

    owl_dir = sp_dir / "owl"
    owl_dir.mkdir(parents=True, exist_ok=True)
    owl_ref = sp_dir / "ref_clockwork_owl.png"
    if args.force or not owl_ref.is_file():
        print("Generating Clockwork Owl reference sprite via live Nano Banana 3...")
        r = nb.execute({
            "prompt": "2D side-scroller game character sprite of an adorable stylized brass clockwork mechanical owl wearing brass aviator goggles, warm teal accents, facing right, isolated centered character",
            "api_surface": "interactions",
            "background": "transparent",
            "aspect_ratio": "1:1",
            "image_size": "1K",
            "thinking_level": "minimal",
            "output_path": str(owl_ref),
        })
        assert r.success, f"owl ref failed: {r.error}"
        _fit_resize(owl_ref, (512, 512))

    if args.force or not (owl_dir / "sheet.png").is_file():
        print("Generating 4-pose Clockwork Owl sprite sheet via SpriteSheetBuilder + Nano Banana 3...")
        sr2 = sh.execute({
            "reference_image": str(owl_ref),
            "view": "platformer",
            "action": "Hover",
            "output_dir": str(owl_dir),
        })
        assert sr2.success, f"owl sheet failed: {sr2.error}"
        print("  owl mode:", sr2.data.get("mode"))

    # 2. Curved Specular Surface Text photos + real Nano Banana 3 demo inpaint
    ct_dir = WB_DIR / "curved_text"
    ct_dir.mkdir(parents=True, exist_ok=True)
    canister = ct_dir / "canister_steel.png"
    if args.force or not canister.is_file():
        print("Generating macro steel canister photograph via live Nano Banana 3...")
        r = nb.execute({
            "prompt": "Studio macro product photograph of a sleek brushed stainless steel cylindrical luxury cleanser canister standing upright in center on dark midnight blue wet slate pedestal with tiny water droplets and white soap foam beads near bottom base, crisp directional specular highlight strip, completely blank plain brushed metal front surface with zero text, zero label, zero lettering",
            "api_surface": "generate_content",
            "aspect_ratio": "16:9",
            "image_size": "1K",
            "thinking_level": "minimal",
            "output_path": str(canister),
        })
        assert r.success, f"canister failed: {r.error}"
        _fit_resize(canister, (960, 540))

    amber = ct_dir / "amber_glass_bottle.png"
    if args.force or not amber.is_file():
        print("Generating macro amber apothecary bottle via live Nano Banana 3...")
        r = nb.execute({
            "prompt": "Studio macro product photograph of a cylindrical amber glass apothecary botanical bottle standing upright centered on charcoal basalt stone with fine mist condensation droplets and warm golden rim light, completely plain glossy glass body with blank unprinted front area, zero text, zero label, zero logo",
            "api_surface": "generate_content",
            "aspect_ratio": "16:9",
            "image_size": "1K",
            "thinking_level": "minimal",
            "output_path": str(amber),
        })
        assert r.success, f"amber failed: {r.error}"
        _fit_resize(amber, (960, 540))

    inpaint_demo = ct_dir / "canister_inpainted_demo.png"
    mask_demo = ct_dir / "canister_mask_demo.png"
    if args.force or not inpaint_demo.is_file():
        print("Running live LiveSurfaceText inpaint ('MONEBOD') on canister_steel.png...")
        lr = lst.execute({
            "operation": "inpaint_text",
            "base_image_path": str(canister),
            "save_mask_path": str(mask_demo),
            "output_path": str(inpaint_demo),
            "quad": {
                "points": [
                    {"x": 0.41, "y": 0.26},
                    {"x": 0.59, "y": 0.26},
                    {"x": 0.59, "y": 0.84},
                    {"x": 0.41, "y": 0.84},
                ],
                "dilation_px": 14,
            },
            "text": "MONEBOD",
            "font_family": "Bold Condensed Helvetica Neue",
            "hex_color": "#F5F7FA",
            "surface_hint": "brushed stainless steel cylindrical canister with condensation droplets",
            "thinking_level": "minimal",
            "use_api": True,
        })
        assert lr.success, f"live surface text demo failed: {lr.error}"
        print("  surface_text mode:", lr.data.get("mode"))

    # 3. Halftone reveal hero key art
    ht_dir = WB_DIR / "halftone"
    ht_dir.mkdir(parents=True, exist_ok=True)
    keyart = ht_dir / "nb3_keyart.png"
    if args.force or not keyart.is_file():
        print("Generating 16:9 cinema studio key art via live Nano Banana 3...")
        r = nb.execute({
            "prompt": "Architectural studio still-life photograph of a matte obsidian & brushed brass cinema anamorphic lens next to an optical glass triangular prism refracting subtle warm amber and cyan light caustic rays onto a dark basalt table, dramatic chiaroscuro, zero text",
            "api_surface": "generate_content",
            "aspect_ratio": "16:9",
            "image_size": "1K",
            "thinking_level": "minimal",
            "output_path": str(keyart),
        })
        assert r.success, f"keyart failed: {r.error}"
        _fit_resize(keyart, (960, 540))

    # 4. Multimodal YouTube thumbnail @img1 + @img2 -> real variants
    th_dir = WB_DIR / "thumbnail"
    th_dir.mkdir(parents=True, exist_ok=True)
    style_ref = th_dir / "style_ref.png"
    sketch_ref = th_dir / "layout_sketch.png"
    if args.force or not style_ref.is_file():
        print("Generating @img1 editorial lighting style reference via live Nano Banana 3...")
        r = nb.execute({
            "prompt": "Moody high-craft studio portrait lighting reference of an industrial designer holding a brass timepiece in a dark workshop, rich amber tungsten rim light against deep charcoal backdrop, filmic grain, zero text",
            "api_surface": "generate_content",
            "aspect_ratio": "16:9",
            "image_size": "1K",
            "thinking_level": "minimal",
            "output_path": str(style_ref),
        })
        assert r.success, f"style_ref failed: {r.error}"
        _fit_resize(style_ref, (640, 360))
    if args.force or not sketch_ref.is_file():
        _build_layout_sketch(sketch_ref)

    if args.force or not (th_dir / "variant_1.jpg").is_file():
        print("Generating multimodal @img1+@img2 thumbnails via MultimodalThumbgen + Nano Banana 3...")
        tr = tg.execute({
            "style_ref": str(style_ref),
            "layout_sketch": str(sketch_ref),
            "title": "How Craftsmanship Built an Icon",
            "hook_text": "the masterplan",
            "variants": 2,
            "accent_color": "#D91E2A",
            "output_dir": str(th_dir),
            "debug_safe_zones": True,
            "use_nanobanana": True,
        })
        assert tr.success, f"thumbgen failed: {tr.error}"
        print("  thumbgen mode:", tr.data.get("mode"), "variants:", len(tr.data.get("thumbnails") or []))

    # 5. Dynamic PBR Relighting photos + G-buffer extraction
    rl_dir = WB_DIR / "relight"
    guitar_src = rl_dir / "atelier_guitar" / "source.png"
    guitar_src.parent.mkdir(parents=True, exist_ok=True)
    if args.force or not guitar_src.is_file():
        print("Generating Atelier Acoustic Guitar photo via live Nano Banana 3...")
        r = nb.execute({
            "prompt": "Front-facing interior workshop photograph of an aged sunburst hollow-body acoustic guitar standing next to a textured dark terracotta brick wall and a framed vintage mechanical schematic print, neutral flat diffused lighting ready for PBR relighting, razor sharp wood grain and brick relief, zero text",
            "api_surface": "generate_content",
            "aspect_ratio": "16:9",
            "image_size": "1K",
            "thinking_level": "minimal",
            "output_path": str(guitar_src),
        })
        assert r.success, f"guitar failed: {r.error}"
        _fit_resize(guitar_src, (896, 504))
    if args.force or not (rl_dir / "atelier_guitar" / "gbuffers" / "normal.png").is_file():
        res_g = rl.execute({
            "input_path": str(guitar_src),
            "output_dir": str(rl_dir / "atelier_guitar"),
            "offline_fallback": True,
        })
        assert res_g.success, res_g.error

    bust_src = rl_dir / "marble_alcove" / "source.png"
    bust_src.parent.mkdir(parents=True, exist_ok=True)
    if args.force or not bust_src.is_file():
        print("Generating Marble Bust Alcove photo via live Nano Banana 3...")
        r = nb.execute({
            "prompt": "Front-facing architectural photograph of a sculpted Carrara white marble classical bust standing on a plinth inside a fluted warm travertine stone wall niche, even flat ambient studio lighting ready for deferred PBR relighting, rich carved chisel relief, zero text",
            "api_surface": "generate_content",
            "aspect_ratio": "16:9",
            "image_size": "1K",
            "thinking_level": "minimal",
            "output_path": str(bust_src),
        })
        assert r.success, f"bust failed: {r.error}"
        _fit_resize(bust_src, (896, 504))
    if args.force or not (rl_dir / "marble_alcove" / "gbuffers" / "normal.png").is_file():
        res_b = rl.execute({
            "input_path": str(bust_src),
            "output_dir": str(rl_dir / "marble_alcove"),
            "offline_fallback": True,
        })
        assert res_b.success, res_b.error

    # 6. Print & QA real spread pages
    pr_dir = WB_DIR / "print"
    pr_dir.mkdir(parents=True, exist_ok=True)
    print_copies = [
        (REPO / "projects/editorial-smoke/qa/pages/page-1.png", pr_dir / "editorial_p1.webp"),
        (REPO / "projects/editorial-smoke/qa/pages/page-2.png", pr_dir / "editorial_p2.webp"),
        (REPO / "projects/editorial-smoke/qa/pages/page-3.png", pr_dir / "editorial_p3.webp"),
        (REPO / "projects/editorial-smoke/qa/pages/page-4.png", pr_dir / "editorial_p4.webp"),
        (REPO / "projects/maison-water/qa/pages/page-03.png", pr_dir / "maison_p3.webp"),
        (REPO / "projects/maison-water/qa/pages/page-04.png", pr_dir / "maison_p4.webp"),
        (REPO / "projects/maison-sundial/qa/pages/page-1.png", pr_dir / "sundial_p1.webp"),
        (REPO / "projects/maison-sundial/qa/critic/critic-sheet.jpg", pr_dir / "sundial_critic.webp"),
        (REPO / "projects/print-demo-images/renders/launch_f01_x_post.jpg", pr_dir / "social_carousel_src.jpg"),
    ]
    for src, dst in print_copies:
        if src.is_file() and (args.force or not dst.is_file()):
            with Image.open(src) as im:
                if dst.suffix == ".webp":
                    im.convert("RGB").save(dst, "WEBP", quality=86, method=4)
                else:
                    shutil.copy2(src, dst)

    total_mb = sum(f.stat().st_size for f in WB_DIR.rglob("*") if f.is_file()) / (1024 * 1024)
    print(f"Workbench starter assets ready in {WB_DIR} ({total_mb:.2f} MiB)")


if __name__ == "__main__":
    main()
