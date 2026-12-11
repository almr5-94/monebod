"""Scroll-driven product scrollytelling pipeline ("Maison Crumb" / Goodbye Figma).

Implements §2.3 of the Nano Banana Web Relighting specification:
- 6-stage scroll choreography + fluid/thermal transitions (``pin: true, scrub: 0.6``)
  emitted as ``choreography.json`` and ``MaisonCrumbCompositor.ts``.
- FFmpeg ``minterpolate`` optical-flow WebP frame sequence build script
  (``scripts/build-crumb-sequence.sh``).
- Layered vector UI overlay SVG (``task: "svg_layering"``) with clean
  ``<g id="card-...">`` groups (``svg_path``) + Tailwind ``SpecCardStack.tsx``.
- Bounded ``ImageBitmap`` ring-buffer ``<canvas>`` scrubber
  (``scrubber_code_path``) with ``windowRadius`` in ``10..12`` (default ``10``)
  and explicit synchronous ``bmp.close()`` eviction to prevent mobile VRAM OOM.
"""

from __future__ import annotations

import html
import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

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
from tools.nanobanana.nanobanana_core import with_nanobanana_retry
from tools.scrollytelling.parallax_builder import to_latin_digits

NANOBANANA_MODEL = "gemini-nano-banana-3"
DEFAULT_WINDOW_RADIUS = 10
MIN_WINDOW_RADIUS = 10
MAX_WINDOW_RADIUS = 12

DEFAULT_SPEC_CARDS: list[dict[str, str]] = [
    {"id": "card-flour", "title": "FLOUR", "subtitle": "Stone-milled for depth", "stroke": "#8F2D1E"},
    {"id": "card-proof", "title": "PROOF", "subtitle": "36 hours for flavour", "stroke": "#C89D54"},
    {"id": "card-bake", "title": "BAKE", "subtitle": "Golden 210 for crunch", "stroke": "#8F2D1E"},
]

CRUMB_CHOREOGRAPHY_STAGES: list[dict[str, Any]] = [
    {
        "id": "stage_01_butter",
        "stage_index": 1,
        "title": "Fold the Butter",
        "pdf_page": 48,
        "progress": [0.00, 0.16],
        "eyebrow": "SLOW DOUGH · BAKED AT DAWN",
        "headline": "FOLD THE BUTTER.",
        "cta": "Order pastries ->",
        "motion": "Glass bowl with yolk; suspended butter descends; eggshell halves part across display type.",
    },
    {
        "id": "transition_01_02_flour_pour",
        "stage_index": 1.5,
        "title": "Flour Pour",
        "pdf_page": 34,
        "progress": [0.16, 0.28],
        "eyebrow": "TRANSITION",
        "headline": "FLOUR CASCADE",
        "cta": None,
        "motion": "Dense white flour column cascades from top edge into locked glass bowl.",
    },
    {
        "id": "stage_02_knead",
        "stage_index": 2,
        "title": "Knead to Order",
        "pdf_page": 39,
        "progress": [0.28, 0.44],
        "eyebrow": "KNEAD",
        "headline": "KNEAD TO ORDER.",
        "body": "Stone-milled flour, cold butter and a farm egg worked until the dough turns smooth, soft and alive.",
        "motion": "Smooth dough sphere rests in locked bowl with rising steam/flour mist.",
    },
    {
        "id": "stage_03_roll",
        "stage_index": 3,
        "title": "Roll the Layers",
        "pdf_page": 43,
        "progress": [0.44, 0.58],
        "eyebrow": "LAMINATE",
        "headline": "ROLL THE LAYERS.",
        "body": "A slab of butter folded in three times over, so every croissant carries eighty-one fine layers.",
        "motion": "Beechwood rolling pin sweeps across 81-layer laminated dough with shallow-DOF blur.",
    },
    {
        "id": "stage_04_oven_proof",
        "stage_index": 4,
        "title": "Oven Proofing",
        "pdf_page": 11,
        "progress": [0.58, 0.70],
        "eyebrow": "PROOF",
        "headline": "WARM PROOFING.",
        "motion": "Cross-dissolve from #F5F0E6 into #140B06 amber oven cavity; pale proofed croissant on tray.",
    },
    {
        "id": "stage_05_oven_bake",
        "stage_index": 5,
        "title": "Oven Bake & Lift",
        "pdf_page": 12,
        "progress": [0.70, 0.80],
        "eyebrow": "BAKE",
        "headline": "GOLDEN LIFT.",
        "motion": "Croissant expands 22%, browns via Maillard interpolation, and levitates with steam.",
    },
    {
        "id": "transition_05_06_plating",
        "stage_index": 5.5,
        "title": "Plating",
        "pdf_page": 37,
        "progress": [0.80, 0.88],
        "eyebrow": "TRANSITION",
        "headline": "PLATING",
        "motion": "Returns to #F5F0E6 studio; croissant lands on ceramic plate; contact shadow tightens 0.65 -> 1.0.",
    },
    {
        "id": "stage_06_finale",
        "stage_index": 6,
        "title": "Flakier Finale",
        "pdf_page": 25,
        "progress": [0.88, 1.00],
        "eyebrow": "FINALE",
        "headline": "MAKE TIME TASTE FLAKIER.",
        "body": "Better ingredients. Longer rests. A little more time. The difference you can taste in every bite.",
        "cta": "Find your bake ->",
        "motion": "Three floating spec cards fan in left (FLOUR, PROOF, BAKE).",
    },
]


def _normalize_cards(raw_cards: Optional[list[dict[str, Any]]]) -> list[dict[str, str]]:
    if not raw_cards:
        return [dict(c) for c in DEFAULT_SPEC_CARDS]
    normalized: list[dict[str, str]] = []
    for idx, card in enumerate(raw_cards):
        cid = str(card.get("id") or f"card-{idx + 1}").strip()
        if not cid.startswith("card-"):
            cid = f"card-{cid}"
        cid = re.sub(r"[^a-zA-Z0-9_-]+", "-", cid)
        normalized.append(
            {
                "id": cid,
                "title": to_latin_digits(str(card.get("title") or f"STEP {idx + 1}")),
                "subtitle": to_latin_digits(str(card.get("subtitle") or "")),
                "stroke": str(card.get("stroke") or ("#8F2D1E" if idx % 2 == 0 else "#C89D54")),
            }
        )
    return normalized


def _generate_svg_nanobanana(cards: list[dict[str, str]], model: str) -> str:
    """Invoke gemini-nano-banana-3 with task='svg_layering' for grouped vector cards."""
    client = get_genai_client()
    payload = {
        "task": "svg_layering",
        "canvas": {"width": 420, "height": 520, "viewBox": "0 0 420 520"},
        "palette": {
            "paper": "#FAF6EE",
            "ink": "#2D110A",
            "accentRed": "#8F2D1E",
            "accentGold": "#C89D54",
        },
        "layers": [
            {
                "id": c["id"],
                "title": c["title"],
                "subtitle": c["subtitle"],
                "stroke": "organic_curve",
            }
            for c in cards
        ],
        "rules": "Return standalone SVG with clean <g id='card-...'> groups and pure vector paths.",
    }

    def _call() -> Any:
        return client.models.generate_content(model=model, contents=[json.dumps(payload)])

    resp = with_nanobanana_retry(_call)
    text = getattr(resp, "text", None) or ""
    match = re.search(r"<svg[\s\S]*</svg>", text, flags=re.IGNORECASE)
    if not match:
        raise RuntimeError("Nano Banana 3 did not return a valid <svg> block.")
    svg_str = match.group(0)
    if "<g id=" not in svg_str:
        raise RuntimeError("Nano Banana 3 SVG output missing <g id=...> layer groups.")
    return svg_str


def build_layered_spec_svg(cards: list[dict[str, str]]) -> str:
    """Build deterministic grouped SVG vector overlays (<g id='card-...'>)."""
    width = 420
    card_h = 148
    gap = 20
    height = max(520, 32 + len(cards) * (card_h + gap))

    groups: list[str] = []
    for idx, card in enumerate(cards):
        cid = html.escape(card["id"], quote=True)
        ctitle = html.escape(card["title"])
        csub = html.escape(card["subtitle"])
        stroke = html.escape(card["stroke"], quote=True)
        x = 24 if idx % 2 == 0 else 84
        y = 24 + idx * (card_h + gap)
        rot = -2 if idx % 2 == 0 else 1.5
        cx = x + 150
        cy = y + 74

        groups.append(
            f'  <g id="{cid}" transform="rotate({rot} {cx} {cy})">\n'
            f'    <rect x="{x}" y="{y}" width="300" height="{card_h}" rx="4" '
            f'fill="#FAF6EE" fill-opacity="0.96" stroke="#2D110A" stroke-opacity="0.14" stroke-width="1.2" />\n'
            f'    <text x="{x + 22}" y="{y + 38}" font-family="Georgia, serif" font-size="14" '
            f'font-weight="700" letter-spacing="2.2" fill="#2D110A">{ctitle}</text>\n'
            f'    <path d="M {x + 22} {y + 64} Q {x + 112} {y + 48}, {x + 190} {y + 62} T {x + 278} {y + 56}" '
            f'fill="none" stroke="{stroke}" stroke-width="2" stroke-linecap="round" />\n'
            f'    <text x="{x + 22}" y="{y + 102}" font-family="Inter, system-ui, sans-serif" '
            f'font-size="13" fill="#2D110A" fill-opacity="0.78">{csub}</text>\n'
            f"  </g>"
        )

    groups_xml = "\n".join(groups)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="Maison Crumb specification cards">\n'
        f'  <title>Maison Crumb Layered Spec Cards</title>\n'
        f"{groups_xml}\n"
        f"</svg>\n"
    )


def build_compositor_ts(scroll_distance_px: int = 5400) -> str:
    """Return GSAP ScrollTrigger 6-stage pinned compositor TypeScript module."""
    return f"""// src/scrollytelling/MaisonCrumbCompositor.ts
import gsap from "gsap";
import {{ ScrollTrigger }} from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

export function mountMaisonCrumbCompositor(
  containerSelector: string,
  scrollDistancePx = {scroll_distance_px},
  onStageChange?: (stage: number) => void
): gsap.core.Timeline {{
  const root = document.querySelector<HTMLElement>(containerSelector);
  if (!root) throw new Error(`Missing container ${{containerSelector}}`);

  const dots = root.querySelectorAll<HTMLElement>("[data-step-dot]");
  let activeStage = 1;

  const tl = gsap.timeline({{
    defaults: {{ ease: "none" }},
    scrollTrigger: {{
      trigger: root,
      start: "top top",
      end: `+=${{scrollDistancePx}}`,
      pin: true,
      scrub: 0.6,
      anticipatePin: 1,
      onUpdate: ({{ progress }}) => {{
        const next = Math.min(6, Math.max(1, Math.floor(progress * 6) + 1));
        if (next !== activeStage) {{
          activeStage = next;
          dots.forEach((d, i) => (d.dataset.active = String(i + 1 === activeStage)));
          onStageChange?.(activeStage);
        }}
      }},
    }},
  }});

  // Stage 01: Fold the Butter -> Transition 01->02: Flour Pour
  tl.addLabel("s1", 0)
    .to(".crumb-butter", {{ y: 95, rotation: -6, scale: 0.92, duration: 0.14 }}, "s1")
    .to(".crumb-egg-left", {{ x: -110, y: -60, rotation: -24, opacity: 0, duration: 0.14 }}, "s1")
    .to(".crumb-egg-right", {{ x: 120, y: -50, rotation: 28, opacity: 0, duration: 0.14 }}, "s1")
    .to(".crumb-copy-01", {{ y: -40, opacity: 0, duration: 0.1 }}, "s1+=0.04")
    .to(".crumb-butter", {{ opacity: 0, scale: 0.6, duration: 0.05 }}, "s1+=0.12")
    .fromTo(".crumb-flour-stream", {{ yPercent: -100, opacity: 0 }}, {{ yPercent: 0, opacity: 1, duration: 0.08 }}, 0.16)
    .to(".crumb-flour-stream", {{ yPercent: 25, opacity: 0, duration: 0.06 }}, 0.24);

  // Stage 02: Knead to Order -> Stage 03: Roll the Layers
  tl.addLabel("s2", 0.28)
    .fromTo(".crumb-dough-ball", {{ scale: 0.84, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.08 }}, "s2")
    .fromTo(".crumb-steam-02", {{ y: 20, opacity: 0 }}, {{ y: -18, opacity: 0.85, duration: 0.12 }}, "s2")
    .fromTo(".crumb-copy-02", {{ y: 36, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.07 }}, "s2")
    .to([".crumb-glass-bowl", ".crumb-dough-ball", ".crumb-steam-02", ".crumb-copy-02"], {{ opacity: 0, y: -30, duration: 0.06 }}, "s2+=0.12")
    .addLabel("s3", 0.44)
    .fromTo(".crumb-board-dough", {{ y: 60, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.06 }}, "s3")
    .fromTo(".crumb-rolling-pin", {{ xPercent: -18, rotation: -3, opacity: 0 }}, {{ xPercent: 14, rotation: 2, opacity: 1, duration: 0.12 }}, "s3")
    .fromTo(".crumb-copy-03", {{ y: 28, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.06 }}, "s3")
    .to([".crumb-board-dough", ".crumb-rolling-pin", ".crumb-copy-03"], {{ opacity: 0, scale: 1.05, duration: 0.06 }}, "s3+=0.11");

  // Stage 04-05: Oven Proof & Bake -> Transition 05->06: Plating -> Stage 06: Flakier Finale
  tl.addLabel("oven", 0.58)
    .to(root, {{ backgroundColor: "#140B06", color: "#F5F0E6", duration: 0.06 }}, "oven")
    .fromTo(".crumb-oven-cavity", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.06 }}, "oven")
    .fromTo(".crumb-croissant-raw", {{ scale: 0.92, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.06 }}, "oven")
    .to(".crumb-croissant-raw", {{ opacity: 0, scale: 1.14, y: -18, duration: 0.1 }}, "oven+=0.08")
    .fromTo(".crumb-croissant-baked", {{ opacity: 0, scale: 0.96, y: 8 }}, {{ opacity: 1, scale: 1.12, y: -28, duration: 0.12 }}, "oven+=0.08")
    .to(".crumb-oven-cavity", {{ opacity: 0, duration: 0.06 }}, "oven+=0.20")
    .to(root, {{ backgroundColor: "#F5F0E6", color: "#2D110A", duration: 0.06 }}, "oven+=0.20")
    .addLabel("plate", 0.80)
    .fromTo(".crumb-plate-jam", {{ y: 55, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.06 }}, "plate")
    .to(".crumb-croissant-baked", {{ y: 6, scale: 1, duration: 0.08, ease: "power2.out" }}, "plate")
    .fromTo(".crumb-plate-shadow", {{ scale: 0.65, opacity: 0.2 }}, {{ scale: 1, opacity: 0.85, duration: 0.08 }}, "plate")
    .fromTo(".crumb-spec-card", {{ x: -32, y: 20, opacity: 0, rotation: -3 }}, {{ x: 0, y: 0, opacity: 1, rotation: 0, stagger: 0.025, duration: 0.08 }}, "plate+=0.06")
    .fromTo(".crumb-copy-06", {{ y: 24, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.07 }}, "plate+=0.06");

  return tl;
}}
"""


def build_scrubber_ts(default_window_radius: int = DEFAULT_WINDOW_RADIUS) -> str:
    """Return bounded ImageBitmap ring-buffer <canvas> scrubber with synchronous bmp.close()."""
    return f"""// src/scrollytelling/CanvasSequenceScrubber.ts
import gsap from "gsap";
import {{ ScrollTrigger }} from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

export interface SequenceScrubberOptions {{
  canvas: HTMLCanvasElement;
  trigger: HTMLElement;
  totalFrames: number;
  frameUrl: (index: number) => string;
  windowRadius?: number;
  scrollDistancePx?: number;
}}

export class CanvasSequenceScrubber {{
  private readonly ctx: CanvasRenderingContext2D;
  private readonly bitmaps = new Map<number, ImageBitmap>();
  private readonly inFlight = new Set<number>();
  private readonly windowRadius: number;
  private currentFrame = 1;
  private lastDrawn = -1;
  private st: ScrollTrigger | null = null;

  constructor(private readonly opts: SequenceScrubberOptions) {{
    const ctx = opts.canvas.getContext("2d", {{ alpha: false, desynchronized: true }});
    if (!ctx) throw new Error("2D canvas unavailable");
    this.ctx = ctx;
    const requested = opts.windowRadius ?? {default_window_radius};
    this.windowRadius = Math.min({MAX_WINDOW_RADIUS}, Math.max({MIN_WINDOW_RADIUS}, requested));

    this.resize();
    window.addEventListener("resize", this.resize, {{ passive: true }});
    this.st = ScrollTrigger.create({{
      trigger: opts.trigger,
      start: "top top",
      end: `+=${{opts.scrollDistancePx ?? 4200}}`,
      pin: true,
      scrub: true,
      onUpdate: ({{ progress }}) => {{
        const target = Math.min(
          opts.totalFrames,
          Math.max(1, Math.round(progress * (opts.totalFrames - 1)) + 1)
        );
        if (target !== this.currentFrame) {{
          this.currentFrame = target;
          this.prefetch(target);
          this.draw(target);
        }}
      }},
    }});
    this.prefetch(1);
  }}

  private resize = (): void => {{
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const {{ width, height }} = this.opts.canvas.getBoundingClientRect();
    this.opts.canvas.width = Math.max(1, Math.round(width * dpr));
    this.opts.canvas.height = Math.max(1, Math.round(height * dpr));
    this.lastDrawn = -1;
    this.draw(this.currentFrame);
  }};

  private prefetch(center: number): void {{
    const min = Math.max(1, center - this.windowRadius);
    const max = Math.min(this.opts.totalFrames, center + this.windowRadius);

    // Explicit synchronous GPU texture eviction via bmp.close()
    for (const [idx, bmp] of this.bitmaps.entries()) {{
      if (idx < min || idx > max) {{
        bmp.close();
        this.bitmaps.delete(idx);
      }}
    }}

    const order: number[] = [0];
    for (let d = 1; d <= this.windowRadius; d++) order.push(d, -d);
    for (const d of order) {{
      const idx = center + d;
      if (
        idx >= 1 &&
        idx <= this.opts.totalFrames &&
        !this.bitmaps.has(idx) &&
        !this.inFlight.has(idx)
      ) {{
        void this.decodeFrame(idx);
      }}
    }}
  }}

  private async decodeFrame(idx: number): Promise<void> {{
    this.inFlight.add(idx);
    try {{
      const res = await fetch(this.opts.frameUrl(idx));
      if (!res.ok) return;
      const bmp = await createImageBitmap(await res.blob());
      if (Math.abs(idx - this.currentFrame) > this.windowRadius) {{
        bmp.close();
        return;
      }}
      this.bitmaps.set(idx, bmp);
      if (idx === this.currentFrame) this.draw(idx);
    }} finally {{
      this.inFlight.delete(idx);
    }}
  }}

  private draw(target: number): void {{
    let idx = target;
    if (!this.bitmaps.has(idx)) {{
      let best = Infinity;
      for (const k of this.bitmaps.keys()) {{
        const dist = Math.abs(k - target);
        if (dist < best) {{
          best = dist;
          idx = k;
        }}
      }}
    }}
    const bmp = this.bitmaps.get(idx);
    if (!bmp || idx === this.lastDrawn) return;

    const {{ width: cw, height: ch }} = this.opts.canvas;
    const scale = Math.max(cw / bmp.width, ch / bmp.height);
    const dw = bmp.width * scale;
    const dh = bmp.height * scale;
    this.ctx.drawImage(bmp, (cw - dw) * 0.5, (ch - dh) * 0.5, dw, dh);
    this.lastDrawn = idx;
  }}

  public destroy(): void {{
    window.removeEventListener("resize", this.resize);
    this.st?.kill();
    this.bitmaps.forEach((bmp) => bmp.close());
    this.bitmaps.clear();
  }}
}}
"""


def build_ffmpeg_minterpolate_script(fps: int = 30, q_v: int = 78) -> str:
    """Return FFmpeg optical-flow minterpolate WebP frame sequence generator script."""
    return f"""#!/usr/bin/env bash
# Optical-flow minterpolate WebP frame sequence builder (Maison Crumb)
set -euo pipefail
mkdir -p public/sequences/crumb_bake
ffmpeg -y -framerate 2 -i assets/crumb_keyframes/kf_%02d.png \\
  -vf "minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,scale=1440:810:flags=lanczos" \\
  -c:v libwebp -lossless 0 -q:v {q_v} -method 6 public/sequences/crumb_bake/frame_%04d.webp
"""


def build_spec_card_stack_tsx(cards: list[dict[str, str]]) -> str:
    """Return Tailwind React component rendering the layered spec cards."""
    entries = []
    pos_classes = [
        "-rotate-2 translate-x-0",
        "rotate-1 translate-x-24 -mt-6",
        "-rotate-1 translate-x-4 mt-4",
    ]
    for idx, c in enumerate(cards):
        pos = pos_classes[idx % len(pos_classes)]
        entries.append(
            f'  {{ id: {json.dumps(c["id"])}, label: {json.dumps(c["title"])}, '
            f'detail: {json.dumps(c["subtitle"])}, pos: {json.dumps(pos)}, '
            f'stroke: {json.dumps(c["stroke"])} }}'
        )
    cards_literal = ",\n".join(entries)
    return f"""// src/components/SpecCardStack.tsx
import React from "react";

const SPEC_CARDS = [
{cards_literal}
];

export const SpecCardStack: React.FC = () => (
  <aside className="relative z-30 flex w-80 flex-col gap-3 select-none">
    {{SPEC_CARDS.map((c) => (
      <article
        key={{c.id}}
        className={{`crumb-spec-card ${{c.pos}} w-44 rounded-sm border border-[#2D110A]/10 bg-[#FAF6EE]/95 p-4 shadow-[0_14px_34px_rgba(45,17,10,0.09)] transition-transform duration-300 hover:scale-[1.03]`}}
      >
        <h3 className="font-serif text-xs font-semibold tracking-[0.14em] text-[#2D110A]">{{c.label}}</h3>
        <svg viewBox="0 0 120 14" className="my-2 h-3.5 w-full overflow-visible" aria-hidden="true">
          <path d="M 2 9 Q 42 2, 76 8 T 118 5" fill="none" stroke={{c.stroke}} strokeWidth="1.4" strokeLinecap="round" />
        </svg>
        <p className="font-sans text-[11px] leading-snug text-[#2D110A]/75">{{c.detail}}</p>
      </article>
    ))}}
  </aside>
);
"""


def _build_crumb_index_html(
    title: str,
    frame_count: int,
    window_radius: int,
    cards: list[dict[str, str]],
    locale: str = "en",
) -> str:
    is_rtl = locale.lower().startswith("ar")
    lang_attr = "ar-KW-u-nu-latn" if is_rtl else "en"
    dir_attr = ' dir="rtl"' if is_rtl else ""
    safe_title = html.escape(to_latin_digits(title))
    card_articles = "\n".join(
        f'          <article class="crumb-spec-card" id="{html.escape(c["id"])}">'
        f'<h3>{html.escape(c["title"])}</h3><p>{html.escape(c["subtitle"])}</p></article>'
        for c in cards
    )
    return f"""<!doctype html>
<html lang="{lang_attr}"{dir_attr}>
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{safe_title}</title>
  </head>
  <body data-frame-count="{frame_count}" data-window-radius="{window_radius}">
    <main id="crumb-stage">
      <canvas id="crumb-canvas" aria-label="{safe_title} sequence"></canvas>
      <aside class="crumb-cards">
{card_articles}
      </aside>
    </main>
    <script type="module" src="/src/main.ts"></script>
  </body>
</html>
"""


def _build_crumb_main_ts(frame_count: int, window_radius: int) -> str:
    return f"""import {{ CanvasSequenceScrubber }} from "./scrollytelling/CanvasSequenceScrubber";
import {{ mountMaisonCrumbCompositor }} from "./scrollytelling/MaisonCrumbCompositor";

const stage = document.querySelector<HTMLElement>("#crumb-stage");
const canvas = document.querySelector<HTMLCanvasElement>("#crumb-canvas");

if (stage && canvas && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {{
  mountMaisonCrumbCompositor("#crumb-stage");
  new CanvasSequenceScrubber({{
    canvas,
    trigger: stage,
    totalFrames: {frame_count},
    windowRadius: {window_radius},
    frameUrl: (idx) => `/sequences/crumb_bake/frame_${{String(idx).padStart(4, "0")}}.webp`,
  }});
}}
"""


class ScrollytellingSequenceBuilder(BaseTool):
    """Build 6-stage Maison Crumb scrollytelling choreography, FFmpeg optical-flow script, SVG cards, and ImageBitmap scrubber."""

    name = "crumb_scrollytelling"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "scrollytelling"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.HYBRID

    dependencies = ["python:PIL"]
    install_instructions = (
        "pip install pillow\n"
        "Optional: install ffmpeg (with libwebp) to execute scripts/build-crumb-sequence.sh; "
        "set GEMINI_API_KEY or GOOGLE_API_KEY to enable Nano Banana 3 svg_layering."
    )
    agent_skills = ["ffmpeg"]

    capabilities = [
        "6_stage_scroll_choreography",
        "ffmpeg_minterpolate_webp_sequence",
        "svg_layering_vector_overlay",
        "image_bitmap_ring_buffer_scrubber",
    ]
    supports = {
        "six_stage_choreography": True,
        "ffmpeg_minterpolate": True,
        "svg_layering": True,
        "image_bitmap_ring_buffer": True,
        "sync_bmp_close_eviction": True,
        "window_radius_10_to_12": True,
    }
    best_for = [
        "Scroll-scrubbed product transformation sequences with bounded ImageBitmap VRAM",
        "Layered <g id='card-...'> vector overlays replacing static Figma handoffs",
    ]
    not_good_for = [
        "Multi-plane background/foreground parallax landing pages (use parallax_site_builder)",
    ]

    input_schema = {
        "type": "object",
        "required": ["output_dir"],
        "properties": {
            "title": {"type": "string", "default": "Maison Crumb"},
            "output_dir": {"type": "string", "description": "Output directory for scrollytelling bundle."},
            "frame_count": {"type": "integer", "default": 180, "minimum": 1},
            "window_radius": {"type": "integer", "default": 10, "minimum": 10, "maximum": 12},
            "scroll_distance_px": {"type": "integer", "default": 5400, "minimum": 600},
            "fps": {"type": "integer", "default": 30, "minimum": 12, "maximum": 60},
            "locale": {"type": "string", "default": "en"},
            "cards": {"type": "array", "description": "Spec cards rendered into <g id='card-...'> SVG layers."},
            "use_nanobanana": {"type": "boolean", "default": False},
            "offline_fallback": {"type": "boolean", "default": False},
            "strict_nanobanana": {"type": "boolean", "default": False},
            "model": {"type": "string", "default": NANOBANANA_MODEL},
            "run_ffmpeg": {"type": "boolean", "default": False},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2,
        ram_mb=512,
        vram_mb=0,
        disk_mb=200,
        network_required=False,
    )
    idempotency_key_fields = ["title", "output_dir", "frame_count", "window_radius", "cards"]
    side_effects = [
        "writes choreography.json and MaisonCrumbCompositor.ts",
        "writes FFmpeg minterpolate script scripts/build-crumb-sequence.sh",
        "writes layered SVG overlay src/assets/crumb-spec-cards.svg and SpecCardStack.tsx",
        "writes CanvasSequenceScrubber.ts with ImageBitmap ring buffer and bmp.close()",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        raw_out = inputs.get("output_dir") or inputs.get("output_path")
        if not raw_out:
            return ToolResult(success=False, error="output_dir is required")

        output_dir = Path(raw_out)
        output_dir.mkdir(parents=True, exist_ok=True)

        title = str(inputs.get("title") or "Maison Crumb")
        locale = str(inputs.get("locale") or "en")
        frame_count = max(1, int(inputs.get("frame_count") or 180))
        req_radius = int(inputs.get("window_radius") or DEFAULT_WINDOW_RADIUS)
        window_radius = min(MAX_WINDOW_RADIUS, max(MIN_WINDOW_RADIUS, req_radius))
        scroll_distance_px = max(600, int(inputs.get("scroll_distance_px") or 5400))
        fps = max(12, min(60, int(inputs.get("fps") or 30)))
        cards = _normalize_cards(inputs.get("cards"))

        use_nanobanana = (
            bool(inputs.get("use_nanobanana", False))
            and not bool(inputs.get("offline_fallback", False))
            and has_google_credentials()
        )
        strict_nanobanana = bool(inputs.get("strict_nanobanana", False))
        model = str(inputs.get("model") or NANOBANANA_MODEL)

        used_nanobanana = False
        svg_content: str
        if use_nanobanana:
            try:
                svg_content = _generate_svg_nanobanana(cards, model=model)
                used_nanobanana = True
            except Exception as exc:
                if strict_nanobanana:
                    return ToolResult(success=False, error=f"Nano Banana 3 svg_layering failed: {exc}")
                svg_content = build_layered_spec_svg(cards)
        else:
            svg_content = build_layered_spec_svg(cards)

        src_dir = output_dir / "src"
        scrolly_dir = src_dir / "scrollytelling"
        assets_dir = src_dir / "assets"
        components_dir = src_dir / "components"
        scripts_dir = output_dir / "scripts"
        for d in (scrolly_dir, assets_dir, components_dir, scripts_dir):
            d.mkdir(parents=True, exist_ok=True)

        svg_path = assets_dir / "crumb-spec-cards.svg"
        svg_path.write_text(svg_content, encoding="utf-8")

        scrubber_code_path = scrolly_dir / "CanvasSequenceScrubber.ts"
        scrubber_code_path.write_text(build_scrubber_ts(window_radius), encoding="utf-8")

        compositor_path = scrolly_dir / "MaisonCrumbCompositor.ts"
        compositor_path.write_text(build_compositor_ts(scroll_distance_px), encoding="utf-8")

        card_tsx_path = components_dir / "SpecCardStack.tsx"
        card_tsx_path.write_text(build_spec_card_stack_tsx(cards), encoding="utf-8")

        ffmpeg_script_path = scripts_dir / "build-crumb-sequence.sh"
        ffmpeg_script_path.write_text(build_ffmpeg_minterpolate_script(fps=fps), encoding="utf-8")
        try:
            ffmpeg_script_path.chmod(0o755)
        except OSError:
            pass

        choreography_path = output_dir / "choreography.json"
        choreography_payload = {
            "title": to_latin_digits(title),
            "frame_count": frame_count,
            "window_radius": window_radius,
            "max_active_bitmaps": 2 * window_radius + 1,
            "scroll_distance_px": scroll_distance_px,
            "fps": fps,
            "stages": CRUMB_CHOREOGRAPHY_STAGES,
            "cards": cards,
        }
        choreography_path.write_text(json.dumps(choreography_payload, indent=2), encoding="utf-8")

        html_path = output_dir / "index.html"
        html_path.write_text(
            _build_crumb_index_html(title, frame_count, window_radius, cards, locale=locale),
            encoding="utf-8",
        )

        main_ts_path = src_dir / "main.ts"
        main_ts_path.write_text(_build_crumb_main_ts(frame_count, window_radius), encoding="utf-8")

        ffmpeg_ran = False
        if bool(inputs.get("run_ffmpeg", False)):
            keyframes_dir = output_dir / "assets" / "crumb_keyframes"
            if keyframes_dir.is_dir() and any(keyframes_dir.glob("kf_*.png")):
                proc = subprocess.run(
                    ["bash", str(ffmpeg_script_path)],
                    cwd=output_dir,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if proc.returncode != 0:
                    return ToolResult(
                        success=False,
                        error=f"FFmpeg minterpolate script failed: {proc.stderr.strip()}",
                    )
                ffmpeg_ran = True

        artifacts = [
            str(svg_path),
            str(scrubber_code_path),
            str(compositor_path),
            str(card_tsx_path),
            str(ffmpeg_script_path),
            str(choreography_path),
            str(html_path),
            str(main_ts_path),
        ]

        elapsed = time.time() - started
        return ToolResult(
            success=True,
            data={
                "output_dir": str(output_dir),
                "svg_path": str(svg_path),
                "scrubber_code_path": str(scrubber_code_path),
                "compositor_path": str(compositor_path),
                "ffmpeg_script_path": str(ffmpeg_script_path),
                "choreography_path": str(choreography_path),
                "html_path": str(html_path),
                "choreography": CRUMB_CHOREOGRAPHY_STAGES,
                "stage_count": 6,
                "window_radius": window_radius,
                "max_active_bitmaps": 2 * window_radius + 1,
                "frame_count": frame_count,
                "cards": cards,
                "ffmpeg_ran": ffmpeg_ran,
            },
            artifacts=artifacts,
            cost_usd=0.04 if used_nanobanana else 0.0,
            duration_seconds=round(elapsed, 2),
            model=model if used_nanobanana else "deterministic-crumb-scrollytelling",
        )
