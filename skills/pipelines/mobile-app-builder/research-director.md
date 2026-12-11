# Research Director — Mobile App Builder Pipeline

## Goal

Verify local Flutter/Dart SDK, Android/iOS build toolchains, Expo CLI, and `mobile_scaffold` / `mobile_asset_kit` availability (`research_brief`).

## Process

1. Probe `/home/abood/flutter/bin/flutter --version` (or Node/Expo CLI) and confirm `mobile_scaffold`, `mobile_asset_kit`, `mobile_qa_gate`, `mobile_package_export`.
2. Inspect brand tokens (`styles/*.yaml` or `maison/houses/*.yaml`) and any `source_icon` (`user_assets`).
3. Confirm iOS Xcode tarball handoff path (Linux builds Android APK/AAB + Flutter Web directly and exports `ios/` Xcode project configured with `DEVELOPMENT_TEAM = CHZPP8J8LH;` for Mac signing).
