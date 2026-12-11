# Layout Director — Website Builder Pipeline

## Goal

Define responsive page grids, semantic landmarks, RTL mirroring rules, and Core Web Vitals dimensions in `layout_plan`.

## Specifications

- Use CSS logical properties (`inset-inline-start`, `margin-inline`, `text-align: start`) so `dir="rtl"` mirrors cleanly without layout overrides.
- Assign explicit `width` and `height` attributes on all hero/card images (`CLS = 0.000`).
- Define mobile (`375px`), tablet (`768px`), and desktop (`1440px`) breakpoints with clean safe areas.
