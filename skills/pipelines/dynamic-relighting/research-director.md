# Research Director — Dynamic Relighting Pipeline

## Goal

Audit the source photograph's dynamic range, existing shadows, and `dynamic_relight_engine` / WebGL2 capabilities into `research_brief`.

## Process

1. Check `dynamic_relight_engine`, FFmpeg, and Playwright/WebGL2 availability.
2. Identify high-contrast baked shadows in the original photograph that `albedo.png` extraction must delight/neutralize.
3. Map material roughness contrast boundaries so specular highlights only appear on glossy surfaces.
