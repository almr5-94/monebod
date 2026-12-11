# Build Director — Mobile App Builder Pipeline

## Goal

Execute static analysis (`flutter analyze` / `tsc --noEmit`) and platform builds (`flutter build web`, `flutter build apk`/`appbundle`) (`render_report`).

## Process

1. Run `/home/abood/flutter/bin/flutter analyze` (must return `analyze_passed: True`) or `npx tsc --noEmit` for Expo.
2. Run targeted unit/widget tests for changed screens only (never run unrelated full suites if huge).
3. Build Android `.apk`/`.aab` (and Flutter Web if requested — zero Vercel) and stage the `ios/` Xcode workspace.
