# Review Director — Parallax & Scrollytelling Pipeline

## Goal

Verify visual quality, alpha fidelity, scroll smoothness, memory safety, and policy compliance before publishing (`print_review` / `final_review`).

## QA Gates

1. **Alpha & Seam Check**: Zero grey/white haloing on `L1`/`L3`/`L4`, zero white gaps at `.p-scene` boundaries (`inset: -8% -4%`).
2. **VRAM & Scrubber Check**: `ImageBitmap` ring buffer evicts with `bmp.close()` and caps active bitmaps (`windowRadius <= 12`).
3. **Core Web Vitals**: `CLS = 0.000`, `LCP <= 1.8 s`, `INP <= 100 ms`.
4. **Thumbnail Safe Zone**: Hook text and focal subject clear of YouTube bottom-right timestamp (`x2 > 0.84 && y2 > 0.84`).
5. **Policy Checks**: Zero `vercel` strings, zero Arabic-Indic digits (`0-9` / `ar-KW-u-nu-latn` only), prior media archived in `components/`.
