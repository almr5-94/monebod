# Layout Director — Sprite & 2D Game Pipeline

## Goal

Define the spatial atlas grid, canvas preview stage, or Phaser 3 viewport geometry in `layout_plan`.

## Specifications

- **Sprite Sheet Grid**: `1024x256` RGBA8888 (`4` equal `256x256` cells: `x = 0, 256, 512, 768`), unified global `scale = (256 - 32) / maxDim`, grounded at `FOOT_Y = 242`, centered horizontally, `14px` vertical offset on jump frame.
- **Interactive Sprite Tester**: Scenery-free `720x380` HTML5 `<canvas>` with `Studio` / `Checker` / `Dark` backdrop switch, tucked `Examples` drawer, and `2–24 FPS` slider.
- **Phaser 3 RPG Canvas**: Top-down/isometric viewport with `[E]` interaction prompt HUD and Latin-digit (`0-9`) counters.
