/**
 * High-FPS `<canvas>` image-sequence scrubber with a bounded `ImageBitmap` ring buffer.
 *
 * Keeps at most `2 * windowRadius + 1` decoded `ImageBitmap` objects live in VRAM
 * (default `windowRadius = 10` -> max 21 bitmaps) and synchronously invokes `bmp.close()`
 * on every evicted bitmap, late out-of-window decode, and teardown so mobile Safari
 * never hits OOM crashes during fast scroll scrubbing.
 */

export interface RingBufferScrubberOptions {
  canvas: HTMLCanvasElement;
  totalFrames: number;
  frameUrl: (index: number) => string;
  trigger?: HTMLElement;
  windowRadius?: number;
  scrollDistancePx?: number;
  decodeFrameFn?: (url: string, index: number) => Promise<ImageBitmap | null>;
  onFrameChange?: (frameIndex: number) => void;
}

export interface RingBufferStats {
  activeCount: number;
  capacity: number;
  windowRadius: number;
  currentFrame: number;
  lastDrawn: number;
  totalDecoded: number;
  totalClosed: number;
}

/**
 * Bounded `ImageBitmap` sliding-window scrubber for scroll-driven product sequences.
 */
export class RingBufferScrubber {
  private readonly ctx: CanvasRenderingContext2D;
  private readonly bitmaps = new Map<number, ImageBitmap>();
  private readonly inFlight = new Set<number>();
  private readonly windowRadius: number;
  private readonly scrollDistancePx: number;
  private currentFrame = 1;
  private lastDrawn = -1;
  private totalDecoded = 0;
  private totalClosed = 0;
  private destroyed = false;
  private pendingScrollRaf = 0;

  constructor(private readonly opts: RingBufferScrubberOptions) {
    if (opts.totalFrames < 1) {
      throw new Error(`totalFrames must be >= 1, got ${opts.totalFrames}`);
    }
    const ctx = opts.canvas.getContext("2d", { alpha: false, desynchronized: true });
    if (!ctx) {
      throw new Error("2D canvas context unavailable");
    }
    this.ctx = ctx;
    this.windowRadius = Math.max(1, opts.windowRadius ?? 10);
    this.scrollDistancePx = Math.max(1, opts.scrollDistancePx ?? 4200);

    this.resize();
    if (typeof window !== "undefined") {
      window.addEventListener("resize", this.resize, { passive: true });
      if (opts.trigger) {
        window.addEventListener("scroll", this.onScroll, { passive: true });
      }
    }
    this.prefetch(1);
  }

  /** Map normalized scroll progress [0, 1] to 1-based frame index and scrub immediately. */
  public scrubToProgress(progress: number): number {
    const clamped = Math.max(0, Math.min(1, progress));
    const target = Math.min(
      this.opts.totalFrames,
      Math.max(1, Math.round(clamped * (this.opts.totalFrames - 1)) + 1)
    );
    this.scrubToFrame(target);
    return target;
  }

  /** Scrub directly to a 1-based frame index, evicting out-of-window bitmaps via `bmp.close()`. */
  public scrubToFrame(frameIndex: number): void {
    if (this.destroyed) return;
    const target = Math.min(this.opts.totalFrames, Math.max(1, Math.round(frameIndex)));
    if (target !== this.currentFrame) {
      this.currentFrame = target;
      this.opts.onFrameChange?.(target);
    }
    this.prefetch(target);
    this.draw(target);
  }

  private onScroll = (): void => {
    if (this.destroyed || this.pendingScrollRaf || !this.opts.trigger) return;
    this.pendingScrollRaf = requestAnimationFrame(() => {
      this.pendingScrollRaf = 0;
      if (!this.opts.trigger) return;
      const rect = this.opts.trigger.getBoundingClientRect();
      const progress = Math.max(0, Math.min(1, -rect.top / this.scrollDistancePx));
      this.scrubToProgress(progress);
    });
  };

  public resize = (): void => {
    const dpr = typeof window !== "undefined" ? Math.min(window.devicePixelRatio || 1, 2) : 1;
    const rect = this.opts.canvas.getBoundingClientRect();
    const width = rect.width || this.opts.canvas.width || 1280;
    const height = rect.height || this.opts.canvas.height || 720;
    this.opts.canvas.width = Math.round(width * dpr);
    this.opts.canvas.height = Math.round(height * dpr);
    this.lastDrawn = -1;
    this.draw(this.currentFrame);
  };

  /** Evict frames outside `[center - R, center + R]` with `bmp.close()` and decode missing ones. */
  public prefetch(center: number): void {
    if (this.destroyed) return;
    const min = Math.max(1, center - this.windowRadius);
    const max = Math.min(this.opts.totalFrames, center + this.windowRadius);

    for (const [idx, bmp] of this.bitmaps.entries()) {
      if (idx < min || idx > max) {
        bmp.close();
        this.bitmaps.delete(idx);
        this.totalClosed += 1;
      }
    }

    const order: number[] = [0];
    for (let d = 1; d <= this.windowRadius; d += 1) {
      order.push(d, -d);
    }
    for (const d of order) {
      const idx = center + d;
      if (
        idx >= 1 &&
        idx <= this.opts.totalFrames &&
        !this.bitmaps.has(idx) &&
        !this.inFlight.has(idx)
      ) {
        void this.decodeFrame(idx);
      }
    }
  }

  private async decodeFrame(idx: number): Promise<void> {
    this.inFlight.add(idx);
    try {
      const url = this.opts.frameUrl(idx);
      let bmp: ImageBitmap | null = null;
      if (this.opts.decodeFrameFn) {
        bmp = await this.opts.decodeFrameFn(url, idx);
      } else {
        const res = await fetch(url);
        if (!res.ok) return;
        bmp = await createImageBitmap(await res.blob());
      }
      if (!bmp) return;

      if (this.destroyed || Math.abs(idx - this.currentFrame) > this.windowRadius) {
        bmp.close();
        this.totalClosed += 1;
        return;
      }

      const existing = this.bitmaps.get(idx);
      if (existing) {
        existing.close();
        this.totalClosed += 1;
      }
      this.bitmaps.set(idx, bmp);
      this.totalDecoded += 1;
      if (idx === this.currentFrame) {
        this.draw(idx);
      }
    } finally {
      this.inFlight.delete(idx);
    }
  }

  private draw(target: number): void {
    let idx = target;
    if (!this.bitmaps.has(idx)) {
      let best = Infinity;
      for (const k of this.bitmaps.keys()) {
        const dist = Math.abs(k - target);
        if (dist < best) {
          best = dist;
          idx = k;
        }
      }
    }

    const bmp = this.bitmaps.get(idx);
    if (!bmp || idx === this.lastDrawn) return;

    const { width: cw, height: ch } = this.opts.canvas;
    const scale = Math.max(cw / Math.max(1, bmp.width), ch / Math.max(1, bmp.height));
    const dw = bmp.width * scale;
    const dh = bmp.height * scale;
    this.ctx.drawImage(bmp, (cw - dw) * 0.5, (ch - dh) * 0.5, dw, dh);
    this.lastDrawn = idx;
  }

  public getStats(): RingBufferStats {
    return {
      activeCount: this.bitmaps.size,
      capacity: this.windowRadius * 2 + 1,
      windowRadius: this.windowRadius,
      currentFrame: this.currentFrame,
      lastDrawn: this.lastDrawn,
      totalDecoded: this.totalDecoded,
      totalClosed: this.totalClosed,
    };
  }

  /** Wait for all currently in-flight frame decodes to settle (useful in deterministic tests). */
  public async flushPendingDecodes(): Promise<void> {
    while (this.inFlight.size > 0) {
      await new Promise((resolve) => setTimeout(resolve, 10));
    }
  }

  public destroy(): void {
    this.destroyed = true;
    if (this.pendingScrollRaf) {
      cancelAnimationFrame(this.pendingScrollRaf);
      this.pendingScrollRaf = 0;
    }
    if (typeof window !== "undefined") {
      window.removeEventListener("resize", this.resize);
      window.removeEventListener("scroll", this.onScroll);
    }
    for (const bmp of this.bitmaps.values()) {
      bmp.close();
      this.totalClosed += 1;
    }
    this.bitmaps.clear();
  }
}

export { RingBufferScrubber as CanvasSequenceScrubber };
