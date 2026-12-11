"""Multi-plane RGBA parallax website builder (Vite + GSAP ScrollTrigger + Lenis).

Implements §2.1-2.2 and §2.6 of the Nano Banana Web Relighting specification:
- Deterministic 5-plane optical occlusion stack:
  - ``L0_BACKDROP`` (z-index 10, depth 0.12)
  - ``L1_MIDGROUND`` (z-index 15, depth 0.34)
  - ``L2_TYPOGRAPHY`` (z-index 20, depth 0.52 — sandwiched behind L3/L4)
  - ``L3_HERO_PRODUCT`` (z-index 30, depth 0.84)
  - ``L4_VIGNETTE`` (z-index 40, depth 1.25)
- Straight-alpha RGBA compression via ``cwebp -q 82 -alpha_q 95 -m 6 -mt -sharp_yuv``
  with Pillow WebP/AVIF fallback, guaranteeing alpha channel survival.
- Emits a complete Vite + GSAP ScrollTrigger + Lenis single-rAF site bundle
  (``gsap.ticker.lagSmoothing(0)``) with ``.p-layer`` ``-8% -4%`` bleed guard,
  explicit image dimensions for ``CLS=0.000``, ``prefers-reduced-motion``
  fallback, and Latin digits (0-9) pinned to ``ar-KW-u-nu-latn`` for Arabic/RTL.
"""

from __future__ import annotations

import html
import io
import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

import numpy as np
from PIL import Image, ImageDraw, features as pil_features

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)
from tools.google_credentials import get_genai_client, has_google_credentials
from tools.nanobanana.nanobanana_core import (
    _build_generate_content_config,
    _extract_image_bytes_from_generate_content,
    with_nanobanana_retry,
)

NANOBANANA_MODEL = "gemini-nano-banana-3"
MAX_PARALLAX_TRAVEL_VH = 7.5
RESPONSIVE_WIDTHS = (768, 1440, 2560)
DEFAULT_STAGE_SIZE = (2560, 1440)

ARABIC_INDIC_TRANS = str.maketrans(
    "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669"
    "\u06F0\u06F1\u06F2\u06F3\u06F4\u06F5\u06F6\u06F7\u06F8\u06F9",
    "01234567890123456789",
)

PARALLAX_PLANES: dict[str, dict[str, Any]] = {
    "L0_BACKDROP": {
        "z_index": 10,
        "data_depth": 0.12,
        "transparent": False,
        "css_class": "p-layer--l0",
        "role": "Sky gradient or studio backdrop",
    },
    "L1_MIDGROUND": {
        "z_index": 15,
        "data_depth": 0.34,
        "transparent": True,
        "css_class": "p-layer--l1",
        "role": "Architectural midground or foliage",
    },
    "L2_TYPOGRAPHY": {
        "z_index": 20,
        "data_depth": 0.52,
        "transparent": True,
        "css_class": "p-layer--l2",
        "role": "Semantic DOM headings sandwiched behind L3/L4 for optical occlusion",
    },
    "L3_HERO_PRODUCT": {
        "z_index": 30,
        "data_depth": 0.84,
        "transparent": True,
        "css_class": "p-layer--l3",
        "role": "Foreground hero product and translucent liquid splash",
    },
    "L4_VIGNETTE": {
        "z_index": 40,
        "data_depth": 1.25,
        "transparent": True,
        "css_class": "p-layer--l4",
        "role": "Shallow-DOF foreground framing vignette",
    },
}

PLANE_ORDER = (
    "L0_BACKDROP",
    "L1_MIDGROUND",
    "L2_TYPOGRAPHY",
    "L3_HERO_PRODUCT",
    "L4_VIGNETTE",
)


def to_latin_digits(text: str) -> str:
    """Normalize any Arabic-Indic numerals to ASCII Latin digits 0-9."""
    return text.translate(ARABIC_INDIC_TRANS)


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip()).strip("_")
    return cleaned or "scene"


def _plane_from_layer(layer: dict[str, Any]) -> str:
    explicit = str(layer.get("plane") or "").strip().upper()
    if explicit in PARALLAX_PLANES:
        return explicit
    lid = str(layer.get("id") or "").strip().upper()
    for plane_id in PLANE_ORDER:
        prefix = plane_id.split("_", 1)[0]
        if lid.startswith(prefix):
            return plane_id
    z_idx = layer.get("z_index")
    if isinstance(z_idx, (int, float)):
        if z_idx <= 12:
            return "L0_BACKDROP"
        if z_idx <= 17:
            return "L1_MIDGROUND"
        if z_idx <= 25:
            return "L2_TYPOGRAPHY"
        if z_idx <= 35:
            return "L3_HERO_PRODUCT"
        return "L4_VIGNETTE"
    return "L1_MIDGROUND"


def _synthesize_deterministic_layer(
    plane: str,
    size: tuple[int, int],
    seed_idx: int,
) -> Image.Image:
    """Create a deterministic placeholder layer preserving straight-alpha RGBA for L1/L3/L4."""
    w, h = size
    if plane == "L0_BACKDROP":
        yy, xx = np.mgrid[0:h, 0:w]
        arr = np.zeros((h, w, 3), dtype=np.uint8)
        arr[..., 0] = np.clip(11 + (yy / max(1, h - 1)) * 106, 0, 255).astype(np.uint8)
        arr[..., 1] = np.clip(87 + (yy / max(1, h - 1)) * 94, 0, 255).astype(np.uint8)
        arr[..., 2] = np.clip(166 + (xx / max(1, w - 1)) * 66, 0, 255).astype(np.uint8)
        return Image.fromarray(arr, mode="RGB")

    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    if plane == "L1_MIDGROUND":
        draw.rectangle((0, int(h * 0.62), w, h), fill=(238, 232, 218, 235))
        draw.rectangle((int(w * 0.1), int(h * 0.56), int(w * 0.9), int(h * 0.64)), fill=(214, 205, 188, 245))
    elif plane == "L3_HERO_PRODUCT":
        cx, cy = w // 2, int(h * 0.54)
        rx, ry = max(16, w // 8), max(24, h // 4)
        color = (231, 240, 26, 220) if seed_idx % 2 == 0 else (218, 62, 34, 220)
        draw.rounded_rectangle((cx - rx, cy - ry, cx + rx, cy + ry), radius=max(6, rx // 5), fill=color)
        draw.ellipse((cx - rx // 2, cy - ry - ry // 3, cx + rx + rx // 2, cy), fill=(210, 225, 40, 175))
    else:
        bw, bh = max(16, w // 5), max(16, h // 4)
        draw.ellipse((-bw // 3, h - bh, bw, h + bh // 3), fill=(45, 130, 50, 200))
        draw.ellipse((w - bw, h - bh, w + bw // 3, h + bh // 3), fill=(242, 205, 42, 200))
    return img


def _generate_layer_nanobanana(
    prompt: str,
    *,
    transparent: bool,
    model: str,
    anchor_bytes: Optional[bytes] = None,
) -> bytes:
    """Invoke gemini-nano-banana-3 to generate a single 16:9 parallax plane."""
    from google.genai import types

    client = get_genai_client()
    contents: list[Any] = []
    if anchor_bytes:
        contents.append(types.Part.from_bytes(data=anchor_bytes, mime_type="image/png"))
        contents.append(f"Preserve exact packaging motif and sun emblem from attached image. {prompt}")
    else:
        contents.append(prompt)

    cfg = _build_generate_content_config(
        types,
        thinking_level="LOW",
        image_size="2K",
        aspect_ratio="16:9",
        background="transparent" if transparent else "opaque",
        task=None,
        output_gcs_uri=None,
    )

    def _call() -> Any:
        return client.models.generate_content(model=model, contents=contents, config=cfg)

    resp = with_nanobanana_retry(_call)
    raw = _extract_image_bytes_from_generate_content(resp)
    if not raw:
        raise RuntimeError(f"Empty image payload from {model}")
    return raw


def _verify_rgba_alpha_intact(webp_path: Path) -> bool:
    """Return True if the compressed WebP opened as RGBA with non-degenerate alpha."""
    try:
        with Image.open(webp_path) as im:
            if im.mode != "RGBA":
                return False
            alpha = np.asarray(im)[..., 3]
            return int(alpha.min()) < int(alpha.max())
    except Exception:
        return False


def compress_layer_assets(
    src_img: Image.Image,
    out_dir: Path,
    layer_id: str,
    *,
    transparent: bool,
    widths: tuple[int, ...] = RESPONSIVE_WIDTHS,
    emit_avif: bool = True,
) -> dict[str, Any]:
    """Compress a raster layer to straight-alpha WebP via cwebp (with Pillow fallback) and optional AVIF."""
    out_dir.mkdir(parents=True, exist_ok=True)
    prepared = src_img.convert("RGBA") if transparent else src_img.convert("RGB")

    # Save canonical lossless PNG staging buffer for cwebp
    tmp_png = out_dir / f".{layer_id}_staging.png"
    prepared.save(tmp_png, format="PNG")

    cwebp_bin = shutil.which("cwebp")
    primary_webp = out_dir / f"{layer_id}.webp"
    encoder = "pillow_webp"

    try:
        if cwebp_bin:
            cmd = [
                cwebp_bin,
                "-q",
                "82",
                "-alpha_q",
                "95",
                "-m",
                "6",
                "-mt",
                "-sharp_yuv",
                str(tmp_png),
                "-o",
                str(primary_webp),
            ]
            proc = subprocess.run(cmd, capture_output=True, check=False)
            if proc.returncode == 0 and primary_webp.is_file():
                if not transparent or _verify_rgba_alpha_intact(primary_webp):
                    encoder = "cwebp"

        if encoder != "cwebp":
            prepared.save(primary_webp, format="WEBP", quality=82, method=6)
            encoder = "pillow_webp"

        # Responsive width variants (never upscale past source width)
        src_w, src_h = prepared.size
        variant_paths: dict[int, str] = {}
        avif_paths: dict[int, str] = {}
        avif_supported = emit_avif and bool(pil_features.check("avif"))

        for target_w in widths:
            eff_w = min(target_w, src_w)
            if eff_w in variant_paths:
                continue
            eff_h = max(1, round(src_h * (eff_w / max(1, src_w))))
            resized = (
                prepared
                if eff_w == src_w
                else prepared.resize((eff_w, eff_h), Image.Resampling.LANCZOS)
            )
            w_webp = out_dir / f"{layer_id}-{target_w}.webp"
            if cwebp_bin and eff_w == src_w and primary_webp.is_file() and encoder == "cwebp":
                shutil.copy2(primary_webp, w_webp)
            else:
                resized.save(w_webp, format="WEBP", quality=82, method=6)
            variant_paths[target_w] = str(w_webp)

            if avif_supported:
                w_avif = out_dir / f"{layer_id}-{target_w}.avif"
                try:
                    resized.save(
                        w_avif,
                        format="AVIF",
                        quality=66 if transparent else 72,
                        subsampling="4:4:4" if transparent else "4:2:0",
                    )
                    avif_paths[target_w] = str(w_avif)
                except Exception:
                    pass
    finally:
        if tmp_png.exists():
            tmp_png.unlink()

    with Image.open(primary_webp) as out_im:
        final_mode = out_im.mode
        final_size = out_im.size
        if final_mode == "RGBA":
            alpha_arr = np.asarray(out_im)[..., 3]
            alpha_range = [int(alpha_arr.min()), int(alpha_arr.max())]
        else:
            alpha_range = None

    return {
        "path": str(primary_webp),
        "encoder": encoder,
        "mode": final_mode,
        "width": final_size[0],
        "height": final_size[1],
        "bytes": primary_webp.stat().st_size,
        "alpha_range": alpha_range,
        "variants": variant_paths,
        "avif_variants": avif_paths,
    }


def _build_package_json(site_slug: str) -> str:
    pkg = {
        "name": site_slug,
        "private": True,
        "version": "0.1.0",
        "type": "module",
        "scripts": {
            "dev": "vite",
            "build": "tsc --noEmit && vite build",
            "preview": "vite preview",
        },
        "dependencies": {
            "gsap": "^3.12.5",
            "lenis": "^1.1.18",
        },
        "devDependencies": {
            "typescript": "^5.6.3",
            "vite": "^5.4.11",
        },
    }
    return json.dumps(pkg, indent=2) + "\n"


def _build_vite_config_ts() -> str:
    return """import { defineConfig } from "vite";

export default defineConfig({
  build: {
    target: "es2022",
    cssCodeSplit: true,
    assetsInlineLimit: 4096,
    rollupOptions: {
      output: {
        manualChunks: {
          motion: ["gsap", "lenis"],
        },
      },
    },
  },
  server: {
    headers: {
      "Cross-Origin-Opener-Policy": "same-origin",
      "Cross-Origin-Embedder-Policy": "require-corp",
    },
  },
});
"""


def _build_tsconfig_json() -> str:
    cfg = {
        "compilerOptions": {
            "target": "ES2022",
            "useDefineForClassFields": True,
            "module": "ESNext",
            "lib": ["ES2022", "DOM", "DOM.Iterable"],
            "skipLibCheck": True,
            "moduleResolution": "bundler",
            "allowImportingTsExtensions": True,
            "isolatedModules": True,
            "moduleDetection": "force",
            "noEmit": True,
            "strict": True,
        },
        "include": ["src"],
    }
    return json.dumps(cfg, indent=2) + "\n"


def _build_parallax_css() -> str:
    return """/* Multi-plane RGBA parallax engine styles (CLS=0.000 + -8% -4% bleed guard) */
:root {
  --bg: #1157a6;
  --accent: #e7f01a;
  --ink: #0f2547;
  --white: #ffffff;
}

*,
*::before,
*::after {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

html,
body {
  background: var(--bg);
  color: var(--white);
  font-family: "Inter", system-ui, -apple-system, sans-serif;
  overflow-x: clip;
}

.p-nav {
  position: fixed;
  inset: 0 0 auto 0;
  z-index: 100;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 1.25rem 2.5rem;
}

.p-logo {
  font-weight: 900;
  letter-spacing: -0.04em;
  font-size: 1.25rem;
  color: var(--white);
  text-decoration: none;
}

.p-nav nav {
  display: flex;
  gap: 1.5rem;
  font-size: 0.875rem;
}

.p-nav nav a {
  color: rgba(255, 255, 255, 0.92);
  text-decoration: none;
}

.p-scene {
  position: relative;
  height: 165vh;
  width: 100%;
  contain: layout style paint;
}

.p-scene--hero {
  height: 220vh;
}

.p-stage {
  position: sticky;
  top: 0;
  height: 100vh;
  width: 100%;
  overflow: hidden;
  isolation: isolate;
}

.p-layer {
  position: absolute;
  inset: -8% -4%;
  width: 108%;
  height: 116%;
  pointer-events: none;
  will-change: transform;
  transform: translate3d(0, 0, 0);
}

.p-layer img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

/* Deterministic 5-plane optical occlusion: L2 typography sits behind L3 & L4 */
.p-layer--l0 { z-index: 10; }
.p-layer--l1 { z-index: 15; }
.p-layer--l2 { z-index: 20; pointer-events: auto; }
.p-layer--l3 { z-index: 30; }
.p-layer--l4 { z-index: 40; }

.hero-wordmark-wrap {
  inset: 0;
  width: 100%;
  height: 100%;
  display: grid;
  place-items: start center;
  padding-top: 14vh;
  text-align: center;
}

.hero-wordmark {
  font-size: clamp(5rem, 18vw, 16rem);
  font-weight: 900;
  letter-spacing: -0.05em;
  line-height: 0.88;
  will-change: transform, opacity;
}

.editorial-copy {
  inset: 0;
  width: 100%;
  height: 100%;
  padding: 15vh 6vw;
  max-width: 40rem;
}

.editorial-copy h2 {
  font-size: clamp(2rem, 4vw, 3.5rem);
  font-weight: 800;
  line-height: 1.05;
  letter-spacing: -0.03em;
  margin-bottom: 1rem;
}

.editorial-copy p {
  font-size: 1.05rem;
  line-height: 1.55;
  max-width: 28rem;
}

@media (prefers-reduced-motion: reduce) {
  .p-layer {
    transform: none !important;
    will-change: auto;
  }
}
"""


def _build_main_ts(locale: str = "en") -> str:
    locale_tag = "ar-KW-u-nu-latn" if locale.lower().startswith("ar") else "en-US"
    return f"""import gsap from "gsap";
import {{ ScrollTrigger }} from "gsap/ScrollTrigger";
import Lenis from "lenis";

gsap.registerPlugin(ScrollTrigger);

export const MAX_PARALLAX_TRAVEL_VH = {MAX_PARALLAX_TRAVEL_VH};
export const RTL_LATIN_LOCALE = "ar-KW-u-nu-latn";
export const ACTIVE_LOCALE = "{locale_tag}";

const ARABIC_INDIC_MAP: Record<string, string> = {{
  "\\u0660": "0", "\\u0661": "1", "\\u0662": "2", "\\u0663": "3", "\\u0664": "4",
  "\\u0665": "5", "\\u0666": "6", "\\u0667": "7", "\\u0668": "8", "\\u0669": "9",
  "\\u06F0": "0", "\\u06F1": "1", "\\u06F2": "2", "\\u06F3": "3", "\\u06F4": "4",
  "\\u06F5": "5", "\\u06F6": "6", "\\u06F7": "7", "\\u06F8": "8", "\\u06F9": "9",
}};

export function toLatinDigits(value: string): string {{
  return value.replace(/[\\u0660-\\u0669\\u06F0-\\u06F9]/g, (ch) => ARABIC_INDIC_MAP[ch] ?? ch);
}}

export function formatMetric(value: number): string {{
  return toLatinDigits(new Intl.NumberFormat(ACTIVE_LOCALE, {{ numberingSystem: "latn" }}).format(value));
}}

export function computeClampedTravelVh(depth: number, maxTravelVh = MAX_PARALLAX_TRAVEL_VH): number {{
  const raw = (depth - 0.5) * 18;
  return Math.max(-maxTravelVh, Math.min(maxTravelVh, raw));
}}

if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {{
  const lenis = new Lenis({{
    duration: 1.15,
    easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
    smoothWheel: true,
    wheelMultiplier: 0.95,
  }});

  // Single-rAF synchronization: Lenis driven strictly inside GSAP ticker
  lenis.on("scroll", ScrollTrigger.update);
  gsap.ticker.add((time) => lenis.raf(time * 1000));
  gsap.ticker.lagSmoothing(0);

  gsap.utils.toArray<HTMLElement>(".p-scene").forEach((scene) => {{
    scene.querySelectorAll<HTMLElement>(".p-layer[data-depth]").forEach((layer) => {{
      const depth = Number(layer.dataset.depth ?? 0.52);
      const travelVh = computeClampedTravelVh(depth);
      gsap.fromTo(
        layer,
        {{ yPercent: -travelVh }},
        {{
          yPercent: travelVh,
          ease: "none",
          scrollTrigger: {{
            trigger: scene,
            start: "top bottom",
            end: "bottom top",
            scrub: true,
          }},
        }}
      );
    }});
  }});
}}
"""


def _build_compress_script() -> str:
    return """#!/usr/bin/env bash
set -euo pipefail
find assets/raw -name "*.png" | while read -r png; do
  out="public/layers/${png#assets/raw/}"
  mkdir -p "$(dirname "$out")"
  cwebp -q 82 -alpha_q 95 -m 6 -mt -sharp_yuv "$png" -o "${out%.png}.webp"
done
"""


def _build_index_html(
    title: str,
    scenes_rendered: list[dict[str, Any]],
    *,
    locale: str = "en",
) -> str:
    is_rtl = locale.lower().startswith("ar")
    lang_attr = "ar-KW-u-nu-latn" if is_rtl else "en"
    dir_attr = ' dir="rtl"' if is_rtl else ""
    safe_title = html.escape(to_latin_digits(title))

    nav_links = "\n".join(
        f'        <a href="#{html.escape(s["id"])}">{html.escape(to_latin_digits(s["label"]))}</a>'
        for s in scenes_rendered
    )

    section_blocks: list[str] = []
    for idx, scene in enumerate(scenes_rendered):
        sid = html.escape(scene["id"])
        scene_cls = "p-scene p-scene--hero" if idx == 0 else "p-scene"
        layer_html: list[str] = []

        # Emit layers sorted by z_index ascending so DOM order mirrors z-order
        layers_sorted = sorted(scene["layers"], key=lambda l: int(l["z_index"]))
        has_l2 = any(l["plane"] == "L2_TYPOGRAPHY" for l in layers_sorted)

        for layer in layers_sorted:
            plane = layer["plane"]
            css_cls = PARALLAX_PLANES[plane]["css_class"]
            z_idx = int(layer["z_index"])
            depth = float(layer["data_depth"])

            if plane == "L2_TYPOGRAPHY":
                typo_items = scene.get("typography") or []
                typo_markup = _render_typography_markup(typo_items, scene.get("label", ""), idx)
                layer_html.append(
                    f'          <div class="p-layer {css_cls} hero-wordmark-wrap" '
                    f'data-plane="L2_TYPOGRAPHY" data-depth="{depth:.2f}" style="z-index: {z_idx};">\n'
                    f'{typo_markup}\n'
                    f'          </div>'
                )
                continue

            w = int(layer["width"])
            h = int(layer["height"])
            rel_webp = html.escape(layer["public_webp"])
            avif_srcset = layer.get("public_avif_srcset")
            webp_srcset = layer.get("public_webp_srcset")
            alt_text = html.escape(to_latin_digits(str(layer.get("alt") or "")))
            fetch_attr = ' fetchpriority="high" decoding="async"' if idx == 0 else ' loading="lazy" decoding="async"'

            sources: list[str] = []
            if avif_srcset:
                sources.append(
                    f'            <source type="image/avif" srcset="{html.escape(avif_srcset)}" sizes="100vw" />'
                )
            if webp_srcset:
                sources.append(
                    f'            <source type="image/webp" srcset="{html.escape(webp_srcset)}" sizes="100vw" />'
                )
            sources.append(
                f'            <img src="{rel_webp}" alt="{alt_text}" width="{w}" height="{h}"{fetch_attr} />'
            )
            inner_sources = "\n".join(sources)
            layer_html.append(
                f'          <picture class="p-layer {css_cls}" data-plane="{plane}" '
                f'data-depth="{depth:.2f}" style="z-index: {z_idx};">\n'
                f"{inner_sources}\n"
                f"          </picture>"
            )

        if not has_l2:
            typo_items = scene.get("typography") or []
            typo_z = 20
            if typo_items and isinstance(typo_items[0].get("z_index"), (int, float)):
                typo_z = int(typo_items[0]["z_index"])
            typo_depth = PARALLAX_PLANES["L2_TYPOGRAPHY"]["data_depth"]
            typo_markup = _render_typography_markup(typo_items, scene.get("label", ""), idx)
            l2_block = (
                f'          <div class="p-layer p-layer--l2 hero-wordmark-wrap" '
                f'data-plane="L2_TYPOGRAPHY" data-depth="{typo_depth:.2f}" style="z-index: {typo_z};">\n'
                f'{typo_markup}\n'
                f'          </div>'
            )
            # Insert right before L3/L4 in DOM order as well as z-index: 20
            insert_at = len(layer_html)
            for pos, lyr in enumerate(layers_sorted):
                if int(lyr["z_index"]) > typo_z:
                    insert_at = pos
                    break
            layer_html.insert(insert_at, l2_block)

        joined_layers = "\n".join(layer_html)
        section_blocks.append(
            f'      <section id="{sid}" class="{scene_cls}" data-scene="{sid}">\n'
            f'        <div class="p-stage">\n'
            f"{joined_layers}\n"
            f"        </div>\n"
            f"      </section>"
        )

    sections_html = "\n\n".join(section_blocks)
    return f"""<!doctype html>
<html lang="{lang_attr}"{dir_attr}>
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{safe_title}</title>
    <link rel="stylesheet" href="/src/styles/parallax.css" />
  </head>
  <body>
    <header class="p-nav">
      <a class="p-logo" href="#{html.escape(scenes_rendered[0]["id"])}">{safe_title}</a>
      <nav aria-label="Primary">
{nav_links}
      </nav>
    </header>

    <main id="parallax-root">
{sections_html}
    </main>
    <script type="module" src="/src/main.ts"></script>
  </body>
</html>
"""


def _render_typography_markup(
    typography: list[dict[str, Any]],
    fallback_label: str,
    scene_idx: int,
) -> str:
    if not typography:
        text = html.escape(to_latin_digits(fallback_label or f"Scene {scene_idx + 1}"))
        tag = "h1" if scene_idx == 0 else "h2"
        cls = "hero-wordmark" if scene_idx == 0 else "editorial-heading"
        return f'            <{tag} class="{cls}">{text}</{tag}>'

    parts: list[str] = []
    for item_idx, item in enumerate(typography):
        text = html.escape(to_latin_digits(str(item.get("text") or "")))
        sub = item.get("subtitle") or item.get("body")
        if scene_idx == 0 and item_idx == 0:
            parts.append(f'            <h1 class="hero-wordmark">{text}</h1>')
        else:
            parts.append(f'            <h2 class="editorial-heading">{text}</h2>')
        if sub:
            parts.append(f'            <p>{html.escape(to_latin_digits(str(sub)))}</p>')
    return "\n".join(parts)


class ParallaxSiteBuilder(BaseTool):
    """Build a 5-plane RGBA parallax website with cwebp compression and Vite+GSAP+Lenis."""

    name = "parallax_site_builder"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "scrollytelling"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.HYBRID

    dependencies = ["python:PIL", "python:numpy"]
    install_instructions = (
        "pip install pillow numpy\n"
        "Optional: install cwebp for CLI alpha compression; set GEMINI_API_KEY "
        "or GOOGLE_API_KEY to enable Nano Banana 3 layer synthesis."
    )

    capabilities = [
        "5_plane_parallax",
        "rgba_alpha_compression",
        "vite_gsap_lenis_export",
        "optical_typography_occlusion",
        "reduced_motion_fallback",
    ]
    supports = {
        "five_plane_z_stack": True,
        "cwebp_straight_alpha": True,
        "pillow_webp_avif_fallback": True,
        "single_raf_gsap_lenis": True,
        "bleed_guard": "-8% -4%",
        "cls_zero": True,
        "prefers_reduced_motion": True,
        "arabic_rtl_latin_digits": True,
    }
    best_for = [
        "Full-bleed 5-plane parallax websites with optical typography occlusion behind foreground RGBA layers",
        "Vite + GSAP ScrollTrigger + Lenis single-rAF editorial landing pages",
    ]
    not_good_for = [
        "Timeline frame-by-frame <canvas> scrubbing (use crumb_scrollytelling instead)",
    ]

    input_schema = {
        "type": "object",
        "required": ["output_dir"],
        "properties": {
            "title": {"type": "string", "default": "BRIO Parallax Showcase"},
            "output_dir": {"type": "string", "description": "Directory for the generated Vite parallax site."},
            "locale": {"type": "string", "default": "en"},
            "scenes": {"type": "array", "description": "Scene definitions with layers and typography."},
            "use_nanobanana": {"type": "boolean", "default": False},
            "offline_fallback": {"type": "boolean", "default": False},
            "strict_nanobanana": {"type": "boolean", "default": False},
            "model": {"type": "string", "default": NANOBANANA_MODEL},
            "emit_avif": {"type": "boolean", "default": True},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2,
        ram_mb=1024,
        vram_mb=0,
        disk_mb=500,
        network_required=False,
    )
    idempotency_key_fields = ["title", "output_dir", "locale", "scenes"]
    side_effects = [
        "writes compressed .webp (and optional .avif) parallax plane assets under public/layers/",
        "writes Vite + GSAP ScrollTrigger + Lenis bundle (index.html, src/main.ts, src/styles/parallax.css, vite.config.ts, package.json)",
    ]

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        if bool(inputs.get("use_nanobanana")) and not bool(inputs.get("offline_fallback")) and has_google_credentials():
            scenes = inputs.get("scenes") or [1]
            return 0.04 * max(1, len(scenes)) * 4
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        raw_out = inputs.get("output_dir") or inputs.get("output_path")
        if not raw_out:
            return ToolResult(success=False, error="output_dir is required")

        output_dir = Path(raw_out)
        output_dir.mkdir(parents=True, exist_ok=True)
        title = str(inputs.get("title") or "BRIO Parallax Showcase")
        locale = str(inputs.get("locale") or "en")
        emit_avif = bool(inputs.get("emit_avif", True))
        use_nanobanana = (
            bool(inputs.get("use_nanobanana", False))
            and not bool(inputs.get("offline_fallback", False))
            and has_google_credentials()
        )
        strict_nanobanana = bool(inputs.get("strict_nanobanana", False))
        model = str(inputs.get("model") or NANOBANANA_MODEL)

        raw_scenes = inputs.get("scenes")
        if not raw_scenes:
            raw_scenes = [
                {
                    "id": "scene_01_hero",
                    "label": "Hero",
                    "layers": [
                        {"id": "L0_sky", "plane": "L0_BACKDROP"},
                        {"id": "L1_terrace", "plane": "L1_MIDGROUND"},
                        {"id": "L3_hero", "plane": "L3_HERO_PRODUCT"},
                        {"id": "L4_vignette", "plane": "L4_VIGNETTE"},
                    ],
                    "typography": [{"text": title, "z_index": 20}],
                }
            ]

        public_layers_root = output_dir / "public" / "layers"
        public_layers_root.mkdir(parents=True, exist_ok=True)

        compressed_webp: dict[str, dict[str, Any]] = {}
        scenes_rendered: list[dict[str, Any]] = []
        artifacts: list[str] = []
        anchor_bytes: Optional[bytes] = None
        used_nanobanana = False

        for s_idx, scene in enumerate(raw_scenes):
            scene_id = _slugify(str(scene.get("id") or f"scene_{s_idx + 1:02d}"))
            scene_label = str(scene.get("label") or scene_id)
            scene_dir = public_layers_root / scene_id
            scene_dir.mkdir(parents=True, exist_ok=True)

            raw_layers = scene.get("layers") or []
            typography = scene.get("typography") or []

            # Validate and normalize each layer against 5-plane optical occlusion stack
            z_by_plane: dict[str, int] = {}
            normalized_layers: list[dict[str, Any]] = []

            for l_idx, layer in enumerate(raw_layers):
                plane = _plane_from_layer(layer)
                defaults = PARALLAX_PLANES[plane]
                z_index = int(layer.get("z_index", defaults["z_index"]))
                data_depth = float(layer.get("data_depth", defaults["data_depth"]))
                layer_id = _slugify(str(layer.get("id") or f"{plane}_{l_idx}"))
                transparent = bool(layer.get("transparent", defaults["transparent"]))
                z_by_plane[plane] = z_index

                if plane == "L2_TYPOGRAPHY":
                    normalized_layers.append(
                        {
                            "id": layer_id,
                            "plane": plane,
                            "z_index": z_index,
                            "data_depth": data_depth,
                        }
                    )
                    continue

                src_path = layer.get("path")
                src_img: Optional[Image.Image] = None
                if src_path:
                    p = Path(src_path)
                    if not p.is_file():
                        return ToolResult(success=False, error=f"Layer image not found: {p}")
                    with Image.open(p) as opened:
                        src_img = opened.copy()
                elif use_nanobanana:
                    prompt = str(layer.get("prompt") or f"{title} {scene_label} {plane} layer")
                    try:
                        img_bytes = _generate_layer_nanobanana(
                            prompt,
                            transparent=transparent,
                            model=model,
                            anchor_bytes=anchor_bytes if layer.get("use_anchor_ref") else None,
                        )
                        used_nanobanana = True
                        if s_idx == 0 and plane == "L3_HERO_PRODUCT" and anchor_bytes is None:
                            anchor_bytes = img_bytes
                        with Image.open(io.BytesIO(img_bytes)) as opened:
                            src_img = opened.copy()
                    except Exception as exc:
                        if strict_nanobanana:
                            return ToolResult(success=False, error=f"Nano Banana 3 failed for {layer_id}: {exc}")
                        src_img = _synthesize_deterministic_layer(plane, DEFAULT_STAGE_SIZE, s_idx)
                else:
                    src_img = _synthesize_deterministic_layer(plane, DEFAULT_STAGE_SIZE, s_idx)

                comp = compress_layer_assets(
                    src_img,
                    scene_dir,
                    layer_id,
                    transparent=transparent,
                    emit_avif=emit_avif,
                )
                key = f"{scene_id}/{layer_id}"
                compressed_webp[key] = {
                    **comp,
                    "plane": plane,
                    "z_index": z_index,
                    "data_depth": data_depth,
                }
                compressed_webp.setdefault(plane, comp["path"])
                artifacts.append(comp["path"])
                for vp in comp["variants"].values():
                    if vp != comp["path"]:
                        artifacts.append(vp)
                for ap in comp["avif_variants"].values():
                    artifacts.append(ap)

                webp_srcset = ", ".join(
                    f"/layers/{scene_id}/{Path(p).name} {w}w" for w, p in sorted(comp["variants"].items())
                )
                avif_srcset = ", ".join(
                    f"/layers/{scene_id}/{Path(p).name} {w}w" for w, p in sorted(comp["avif_variants"].items())
                )
                normalized_layers.append(
                    {
                        "id": layer_id,
                        "plane": plane,
                        "z_index": z_index,
                        "data_depth": data_depth,
                        "width": comp["width"],
                        "height": comp["height"],
                        "public_webp": f"/layers/{scene_id}/{Path(comp['path']).name}",
                        "public_webp_srcset": webp_srcset,
                        "public_avif_srcset": avif_srcset,
                        "alt": layer.get("alt") or "",
                    }
                )

            if typography and "L2_TYPOGRAPHY" not in z_by_plane:
                t_z = typography[0].get("z_index", PARALLAX_PLANES["L2_TYPOGRAPHY"]["z_index"])
                z_by_plane["L2_TYPOGRAPHY"] = int(t_z)

            # Enforce optical occlusion invariant: L0 < L1 < L2 < L3 < L4
            present_order = [z_by_plane[p] for p in PLANE_ORDER if p in z_by_plane]
            if present_order != sorted(present_order) or len(present_order) != len(set(present_order)):
                return ToolResult(
                    success=False,
                    error=(
                        f"Invalid Z-order in scene '{scene_id}': {z_by_plane}. "
                        "Expected strict L0 < L1 < L2_TYPOGRAPHY < L3_HERO_PRODUCT < L4_VIGNETTE."
                    ),
                )

            scenes_rendered.append(
                {
                    "id": scene_id,
                    "label": scene_label,
                    "layers": normalized_layers,
                    "typography": typography,
                    "z_map": z_by_plane,
                }
            )

        # Write Vite + GSAP ScrollTrigger + Lenis bundle
        src_dir = output_dir / "src"
        styles_dir = src_dir / "styles"
        scripts_dir = output_dir / "scripts"
        styles_dir.mkdir(parents=True, exist_ok=True)
        scripts_dir.mkdir(parents=True, exist_ok=True)

        pkg_path = output_dir / "package.json"
        pkg_path.write_text(_build_package_json(_slugify(title).lower()), encoding="utf-8")

        vite_path = output_dir / "vite.config.ts"
        vite_path.write_text(_build_vite_config_ts(), encoding="utf-8")

        tsconfig_path = output_dir / "tsconfig.json"
        tsconfig_path.write_text(_build_tsconfig_json(), encoding="utf-8")

        css_path = styles_dir / "parallax.css"
        css_path.write_text(_build_parallax_css(), encoding="utf-8")

        main_ts_path = src_dir / "main.ts"
        main_ts_path.write_text(_build_main_ts(locale=locale), encoding="utf-8")

        html_path = output_dir / "index.html"
        html_path.write_text(
            _build_index_html(title, scenes_rendered, locale=locale),
            encoding="utf-8",
        )

        compress_sh_path = scripts_dir / "compress-layers.sh"
        compress_sh_path.write_text(_build_compress_script(), encoding="utf-8")

        manifest_path = output_dir / "parallax_manifest.json"
        manifest_payload = {
            "title": title,
            "locale": locale,
            "planes": PARALLAX_PLANES,
            "scenes": scenes_rendered,
            "compressed_webp": compressed_webp,
        }
        manifest_path.write_text(json.dumps(manifest_payload, indent=2), encoding="utf-8")

        artifacts.extend(
            [
                str(html_path),
                str(css_path),
                str(main_ts_path),
                str(vite_path),
                str(tsconfig_path),
                str(pkg_path),
                str(compress_sh_path),
                str(manifest_path),
            ]
        )

        first_scene_layers = list(scenes_rendered[0]["layers"]) if scenes_rendered else []
        present_planes = {item["plane"] for item in first_scene_layers}
        if scenes_rendered and "L2_TYPOGRAPHY" not in present_planes:
            t_z = int(scenes_rendered[0]["z_map"].get("L2_TYPOGRAPHY", PARALLAX_PLANES["L2_TYPOGRAPHY"]["z_index"]))
            first_scene_layers.append(
                {
                    "id": "L2_typography",
                    "plane": "L2_TYPOGRAPHY",
                    "z_index": t_z,
                    "data_depth": PARALLAX_PLANES["L2_TYPOGRAPHY"]["data_depth"],
                    "text": (scenes_rendered[0].get("typography") or [{}])[0].get("text", ""),
                }
            )
        ordered_layers = sorted(
            first_scene_layers,
            key=lambda item: PLANE_ORDER.index(item["plane"]) if item["plane"] in PLANE_ORDER else 99,
        )

        elapsed = time.time() - started
        return ToolResult(
            success=True,
            data={
                "output_dir": str(output_dir),
                "html_path": str(html_path),
                "css_path": str(css_path),
                "main_ts_path": str(main_ts_path),
                "vite_config_path": str(vite_path),
                "manifest_path": str(manifest_path),
                "planes": PARALLAX_PLANES,
                "layers": ordered_layers,
                "scenes": scenes_rendered,
                "compressed_webp": compressed_webp,
                "single_raf": True,
                "cls_target": "0.000",
                "reduced_motion_support": True,
            },
            artifacts=artifacts,
            cost_usd=0.0 if not used_nanobanana else 0.16,
            duration_seconds=round(elapsed, 2),
            model=model if used_nanobanana else "deterministic-cwebp-parallax",
        )
