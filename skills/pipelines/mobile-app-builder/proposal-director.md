# Proposal Director — Mobile App Builder Pipeline

## Goal

Lock the mobile framework, signing metadata, icon/splash pipeline, RTL/Latin-digit formatter contract, and export deliverables in `proposal_packet`.

## Decisions to Lock

- **Framework**: `flutter` (`--platforms=android,ios,web`) or `expo`.
- **iOS Signing**: `DEVELOPMENT_TEAM = CHZPP8J8LH;` injected into `ios/Runner.xcodeproj/project.pbxproj`.
- **Localization**: `lib/utils/formatters.dart` (or `src/utils/formatters.ts`) pinning `ar-KW-u-nu-latn` and ASCII `0-9`.
- **Asset Kit**: Full `AppIcon.appiconset` (`1024`, `180`, `120`) + Android `mipmap-*` (`192`, `144`, `96`, `72`, `48`) + splash + store screenshots.
