# Layout Director — Dynamic Relighting Pipeline

## Goal

Define the relighting viewport, pointer/azimuth controls, and optional G-buffer inspection split-screen in `layout_plan`.

## Specifications

- Full-bleed aspect-matched WebGL2 canvas preserving exact pixel registration across all 4 G-buffer textures.
- Optional collapsible HUD drawer for spotlight azimuth (`0°–360°`), elevation, cone width, intensity, and G-buffer debug view (`albedo | normal | depth | roughness | lit`), rendered with Latin digits `0-9`.
