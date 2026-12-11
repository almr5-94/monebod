# Asset Director — Mobile App Builder Pipeline

## Goal

Generate and slice all iOS `AppIcon.appiconset`, Android adaptive `mipmap-*`, splash screens, and framed store screenshots via `mobile_asset_kit` into `asset_manifest`.

## Process

1. Archive any prior icons, splashes, or screenshots in `components/` (never delete media).
2. Generate or verify the `1024x1024` master `source_icon` (`nanobanana_core` / `rgba_asset_auditor` if generated).
3. Run `mobile_asset_kit` to emit:
   - iOS `AppIcon.appiconset` (`1024x1024` `ios_1024`, `180x180`, `120x120`, `Contents.json`).
   - Android `mipmap-*` (`192x192` `xxxhdpi`, `144x144` `xxhdpi`, `96x96` `xhdpi`, `72x72` `hdpi`, `48x48` `mdpi`).
   - Splash screen + Play/App Store framed screenshots.
