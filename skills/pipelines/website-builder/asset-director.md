# Asset Director — Website Builder Pipeline

## Goal

Generate and prepare local fonts, compressed AVIF/WebP hero imagery, PWA icons, and CSS/Tailwind design tokens into `asset_manifest`.

## Process

1. Archive superseded logos, hero images, or icons under `components/` (never delete media).
2. Run `web_design_bridge` to emit CSS custom properties and Tailwind design tokens from `styles/*.yaml` / `maison/houses/*.yaml`.
3. Compress raster media into WebP/AVIF (`4:4:4` for RGBA layers via `rgba_asset_auditor`), bundle fonts locally, and generate `manifest.webmanifest` icons if PWA.
