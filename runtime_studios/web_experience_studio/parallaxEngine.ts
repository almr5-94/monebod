/**
 * Multi-plane RGBA parallax engine for editorial scrollytelling (BRIO architecture).
 *
 * Enforces deterministic 5-plane optical occlusion (L0..L4), single-rAF synchronization
 * when paired with GSAP ScrollTrigger + Lenis, oversize bleed clamping to prevent
 * edge seams, `prefers-reduced-motion` support, and Latin digits (0-9) pinned to
 * `ar-KW-u-nu-latn` for Arabic/RTL locales.
 */

export type ParallaxPlaneId =
  | "L0_BACKDROP"
  | "L1_MIDGROUND"
  | "L2_TYPOGRAPHY"
  | "L3_HERO_PRODUCT"
  | "L4_VIGNETTE";

export interface ParallaxPlaneSpec {
  readonly id: ParallaxPlaneId;
  readonly zIndex: number;
  readonly defaultDepth: number;
  readonly pointerEvents: "none" | "auto";
}

export const PARALLAX_PLANE_DEFAULTS: Record<ParallaxPlaneId, ParallaxPlaneSpec> = {
  L0_BACKDROP: { id: "L0_BACKDROP", zIndex: 10, defaultDepth: 0.15, pointerEvents: "none" },
  L1_MIDGROUND: { id: "L1_MIDGROUND", zIndex: 15, defaultDepth: 0.35, pointerEvents: "none" },
  L2_TYPOGRAPHY: { id: "L2_TYPOGRAPHY", zIndex: 20, defaultDepth: 0.55, pointerEvents: "auto" },
  L3_HERO_PRODUCT: { id: "L3_HERO_PRODUCT", zIndex: 30, defaultDepth: 0.85, pointerEvents: "none" },
  L4_VIGNETTE: { id: "L4_VIGNETTE", zIndex: 40, defaultDepth: 1.25, pointerEvents: "none" },
};

export const MAX_PARALLAX_TRAVEL_VH = 7.5;
export const RTL_LATIN_LOCALE = "ar-KW-u-nu-latn";

const ARABIC_INDIC_MAP: Record<string, string> = {
  "\u0660": "0", "\u0661": "1", "\u0662": "2", "\u0663": "3", "\u0664": "4",
  "\u0665": "5", "\u0666": "6", "\u0667": "7", "\u0668": "8", "\u0669": "9",
  "\u06F0": "0", "\u06F1": "1", "\u06F2": "2", "\u06F3": "3", "\u06F4": "4",
  "\u06F5": "5", "\u06F6": "6", "\u06F7": "7", "\u06F8": "8", "\u06F9": "9",
};

/** Normalize any Arabic-Indic numerals to ASCII 0-9. */
export function toLatinDigits(value: string): string {
  return value.replace(/[\u0660-\u0669\u06F0-\u06F9]/g, (ch) => ARABIC_INDIC_MAP[ch] ?? ch);
}

/** Format numbers using `ar-KW-u-nu-latn` (or `en-US`) while guaranteeing Latin 0-9 digits. */
export function formatParallaxMetric(
  value: number,
  locale: "en" | "ar" = "en",
  options?: Intl.NumberFormatOptions
): string {
  const tag = locale === "ar" ? RTL_LATIN_LOCALE : "en-US";
  const formatted = new Intl.NumberFormat(tag, {
    numberingSystem: "latn",
    ...options,
  }).format(value);
  return toLatinDigits(formatted);
}

export interface GsapLike {
  registerPlugin?: (...plugins: unknown[]) => void;
  ticker: {
    add: (cb: (timeSec: number) => void) => void;
    remove?: (cb: (timeSec: number) => void) => void;
    lagSmoothing: (threshold: number) => void;
  };
  fromTo?: (target: unknown, fromVars: Record<string, unknown>, toVars: Record<string, unknown>) => unknown;
}

export interface ScrollTriggerLike {
  update: () => void;
}

export interface LenisLike {
  raf: (timeMs: number) => void;
  on: (event: "scroll", cb: () => void) => void;
  destroy?: () => void;
}

export interface ParallaxLayerState {
  element: HTMLElement;
  plane: ParallaxPlaneId | null;
  depth: number;
  zIndex: number;
  travelVh: number;
}

export interface ParallaxEngineOptions {
  root?: ParentNode;
  sceneSelector?: string;
  layerSelector?: string;
  maxTravelVh?: number;
  gsap?: GsapLike;
  scrollTrigger?: ScrollTriggerLike;
  lenis?: LenisLike;
}

/** Clamp layer travel in vh units to stay inside the -8%/-4% oversize bleed. */
export function computeClampedTravelVh(depth: number, maxTravelVh = MAX_PARALLAX_TRAVEL_VH): number {
  const raw = (depth - 0.5) * 18;
  return Math.max(-maxTravelVh, Math.min(maxTravelVh, raw));
}

/** Validate strictly increasing z-index order across L0..L4 planes. */
export function assertPlaneZOrder(zIndices: Partial<Record<ParallaxPlaneId, number>>): boolean {
  const order: ParallaxPlaneId[] = [
    "L0_BACKDROP",
    "L1_MIDGROUND",
    "L2_TYPOGRAPHY",
    "L3_HERO_PRODUCT",
    "L4_VIGNETTE",
  ];
  let prev = -Infinity;
  for (const key of order) {
    const z = zIndices[key] ?? PARALLAX_PLANE_DEFAULTS[key].zIndex;
    if (z <= prev) {
      throw new Error(`Parallax z-index order violation at ${key}: ${z} <= ${prev}`);
    }
    prev = z;
  }
  return true;
}

/**
 * Runtime multi-plane parallax controller.
 * Drives transforms exclusively via `translate3d()` and supports single-rAF GSAP+Lenis sync.
 */
export class ParallaxEngine {
  private readonly root: ParentNode;
  private readonly sceneSelector: string;
  private readonly layerSelector: string;
  private readonly maxTravelVh: number;
  private readonly layers: ParallaxLayerState[] = [];
  private readonly reducedMotion: boolean;
  private rafId = 0;
  private tickerCb: ((timeSec: number) => void) | null = null;
  private gsapRef: GsapLike | null = null;
  private lenisRef: LenisLike | null = null;
  private destroyed = false;

  constructor(options: ParallaxEngineOptions = {}) {
    this.root = options.root ?? document;
    this.sceneSelector = options.sceneSelector ?? ".p-scene";
    this.layerSelector = options.layerSelector ?? ".p-layer[data-depth]";
    this.maxTravelVh = options.maxTravelVh ?? MAX_PARALLAX_TRAVEL_VH;
    this.reducedMotion =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    this.collectLayers();

    if (!this.reducedMotion) {
      if (options.gsap && options.lenis) {
        this.bindGsapLenis(options.gsap, options.lenis, options.scrollTrigger);
      } else {
        this.startNativeScrollLoop();
      }
    }
  }

  private collectLayers(): void {
    const scenes = Array.from(this.root.querySelectorAll<HTMLElement>(this.sceneSelector));
    const containers: ParentNode[] = scenes.length > 0 ? scenes : [this.root];

    for (const scene of containers) {
      const nodes = Array.from(scene.querySelectorAll<HTMLElement>(this.layerSelector));
      for (const el of nodes) {
        const planeAttr = el.dataset.plane as ParallaxPlaneId | undefined;
        const planeSpec = planeAttr && planeAttr in PARALLAX_PLANE_DEFAULTS
          ? PARALLAX_PLANE_DEFAULTS[planeAttr]
          : null;
        const depth = Number(el.dataset.depth ?? planeSpec?.defaultDepth ?? 0.5);
        const zIndex = Number(el.style.zIndex || planeSpec?.zIndex || 10);
        const travelVh = computeClampedTravelVh(depth, this.maxTravelVh);

        if (planeSpec) {
          el.style.zIndex = String(zIndex);
          el.style.pointerEvents = planeSpec.pointerEvents;
        }
        el.style.willChange = this.reducedMotion ? "auto" : "transform";

        this.layers.push({
          element: el,
          plane: planeSpec?.id ?? null,
          depth,
          zIndex,
          travelVh,
        });
      }
    }
  }

  /**
   * Bind Lenis to GSAP's ticker inside a single rAF loop (`lagSmoothing(0)`),
   * eliminating 1-frame scroll jitter between smooth wheel and ScrollTrigger.
   */
  public bindGsapLenis(gsap: GsapLike, lenis: LenisLike, scrollTrigger?: ScrollTriggerLike): void {
    this.gsapRef = gsap;
    this.lenisRef = lenis;
    if (scrollTrigger) {
      lenis.on("scroll", () => scrollTrigger.update());
    }
    gsap.ticker.lagSmoothing(0);
    this.tickerCb = (timeSec: number) => {
      lenis.raf(timeSec * 1000);
      this.updateTransforms();
    };
    gsap.ticker.add(this.tickerCb);
  }

  private startNativeScrollLoop(): void {
    const tick = () => {
      if (this.destroyed) return;
      this.updateTransforms();
      this.rafId = requestAnimationFrame(tick);
    };
    this.rafId = requestAnimationFrame(tick);
  }

  /** Update GPU-composited `translate3d` offsets from current scene viewport progress. */
  public updateTransforms(): void {
    if (this.reducedMotion) return;
    const vh = typeof window !== "undefined" ? window.innerHeight || 1 : 1;

    for (const layer of this.layers) {
      const scene = layer.element.closest<HTMLElement>(this.sceneSelector);
      const rect = (scene ?? layer.element).getBoundingClientRect();
      const total = Math.max(1, rect.height + vh);
      const progress = Math.max(0, Math.min(1, (vh - rect.top) / total));
      const yVh = (progress * 2 - 1) * layer.travelVh;
      layer.element.style.transform = `translate3d(0, ${yVh.toFixed(3)}vh, 0)`;
    }
  }

  public getLayers(): readonly ParallaxLayerState[] {
    return this.layers;
  }

  public destroy(): void {
    this.destroyed = true;
    if (this.rafId) {
      cancelAnimationFrame(this.rafId);
      this.rafId = 0;
    }
    if (this.gsapRef && this.tickerCb && this.gsapRef.ticker.remove) {
      this.gsapRef.ticker.remove(this.tickerCb);
    }
    this.lenisRef?.destroy?.();
    this.layers.length = 0;
  }
}

/** Return baseline CSS enforcing CLS=0.000, z-index layering, and bleed margins. */
export function getParallaxBaseCss(): string {
  return `
.p-scene { position: relative; height: 165vh; width: 100%; contain: layout style paint; }
.p-stage { position: sticky; top: 0; height: 100vh; width: 100%; overflow: hidden; isolation: isolate; }
.p-layer { position: absolute; inset: -8% -4%; width: 108%; height: 116%; pointer-events: none; will-change: transform; transform: translate3d(0,0,0); }
.p-layer img { width: 100%; height: 100%; object-fit: cover; display: block; }
.p-layer--l0 { z-index: 10; }
.p-layer--l1 { z-index: 15; }
.p-layer--l2 { z-index: 20; pointer-events: auto; }
.p-layer--l3 { z-index: 30; }
.p-layer--l4 { z-index: 40; }
@media (prefers-reduced-motion: reduce) { .p-layer { transform: none !important; will-change: auto; } }
`.trim();
}
