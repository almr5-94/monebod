# Research Director — Parallax & Scrollytelling Pipeline

## Goal

Audit reference sites, compression targets, and Core Web Vitals budgets (`LCP <= 1.8s`, `CLS = 0.000`, `INP <= 100ms`, mobile VRAM `<= 160 MB`) into `research_brief`.

## Process

1. Inspect `parallax_site_builder`, `crumb_scrollytelling`, `multimodal_thumbgen`, `cwebp`, and `sharp` availability.
2. Benchmark target hero transfer payload (`<= 650 KB`) using `4:2:0` AVIF for `L0_BACKDROP` and `4:4:4` AVIF / `cwebp -alpha_q 95` for `L1/L3/L4`.
3. For scrollytelling sequences, plan frame count and ring-buffer `windowRadius = 10` (`21` active `ImageBitmap`s) to keep iOS Safari stable.
