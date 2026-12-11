# Executive Producer — Mobile App Builder Pipeline

## When to Use

Run the `mobile-app-builder` pipeline when building cross-platform iOS, Android, and Web mobile apps with **Flutter** (default, `/home/abood/flutter/bin/flutter`) or **Expo / React Native**, including full iOS `AppIcon.appiconset` + Android `mipmap-*` asset kits, `DEVELOPMENT_TEAM = CHZPP8J8LH` Xcode configuration, and localized `ar-KW-u-nu-latn` Latin-digit formatting.

Read `skills/core/website-and-mobile-engineering.md` before executing any stage.

## Stage Flow

| Stage | Director | Core Tools | Gate |
|---|---|---|---|
| `brief` / `idea` | `brief-director` / `idea-director` | — | Lock framework (`flutter` default / `expo`), platforms (`android,ios,web`), `DEVELOPMENT_TEAM` (`CHZPP8J8LH`), RTL flag |
| `research` / `proposal` / `concept` | `research-director` / `proposal-director` / `concept-director` | `mobile_scaffold` | Verify Flutter/Dart SDK or Node/Expo, package dependencies, signing config |
| `layout` / `scene_plan` | `layout-director` / `scene-director` | — | Approve navigation graph, safe areas, RTL logical widgets, `formatters.dart` / `.ts` |
| `assets` | `asset-director` | `mobile_asset_kit`, `nanobanana_core`, `rgba_asset_auditor` | Render iOS `1024/180/120` + Android `192/144/96/72/48` icons, splash, store screenshots |
| `scaffold` / `edit` | `scaffold-director` / `edit-director` | `mobile_scaffold` | Create project, inject `DEVELOPMENT_TEAM = CHZPP8J8LH;`, wire `ar-KW-u-nu-latn` formatter |
| `build` / `render` / `compose` | `build-director` / `render-director` / `compose-director` | `mobile_qa_gate`, `mobile_package_export` | Run `flutter analyze` / `flutter build`, stage Android APK/AAB + iOS Xcode workspace |
| `qa` / `review` | `qa-director` / `review-director` | `mobile_qa_gate` | `analyze_passed == True`, `CHZPP8J8LH` verified, icon sizes verified, `arabic_indic_count == 0` |
| `publish` | `publish-director` | `mobile_package_export`, `export_bundle` | Export Android APK/AAB + iOS Xcode tarball + SHA-256 `bundle_manifest.json` |

## Governance Rules

- **Apple Team ID**: Always inject `DEVELOPMENT_TEAM = CHZPP8J8LH;` (or project override) in `ios/Runner.xcodeproj/project.pbxproj`.
- **Latin Digits `0-9` Only**: Pin `ar-KW-u-nu-latn` in `lib/utils/formatters.dart` / `src/utils/formatters.ts` — zero Arabic-Indic (`U+0660..U+0669` / `U+06F0..U+06F9`) numerals.
- **Zero Vercel**: Never emit `vercel.json` or `@vercel/*` in Flutter Web or Expo Web configs.
- **Keep-Media**: Archive superseded icons, splashes, or store screenshots in `components/` (never delete).
