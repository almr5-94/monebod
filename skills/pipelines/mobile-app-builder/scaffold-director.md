# Scaffold Director — Mobile App Builder Pipeline

## Goal

Create the Flutter or Expo project via `mobile_scaffold`, inject `DEVELOPMENT_TEAM = CHZPP8J8LH;`, and install `ar-KW-u-nu-latn` Latin-digit formatters.

## Process

1. Run `mobile_scaffold` (`framework="flutter"` default via `/home/abood/flutter/bin/flutter create --platforms=android,ios,web`, or `framework="expo"`).
2. Verify `ios/Runner.xcodeproj/project.pbxproj` contains `DEVELOPMENT_TEAM = CHZPP8J8LH;` (or configured team ID).
3. Verify `lib/utils/formatters.dart` (or `src/utils/formatters.ts`) pins `ar-KW-u-nu-latn` so all numeric/date/currency output renders `0-9`.
4. Confirm zero `vercel` references in web/PWA config.
