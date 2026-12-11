# Layout Director — Parallax & Scrollytelling Pipeline

## Goal

Specify exact CSS z-index layering, bleed guards, CLS `0.000` dimensions, and safe zones in `layout_plan`.

## Invariants

- `.p-stage` locked to `100vh` with `contain: layout style paint`; every `<img>` carries explicit `width="2560" height="1440"` for `CLS = 0.000`.
- `.p-layer` oversized to `inset: -8% -4%; width: 108%; height: 116%;` so parallax travel never exposes white seams.
- `L2_TYPOGRAPHY` sits at `z-index: 20` strictly between `L1` (`15`) and `L3` (`30`).
- Thumbnails enforce `1280x720` with `hook_rect` strictly outside YouTube bottom-right timestamp box (`!(x2 > 0.84 && y2 > 0.84)`).
