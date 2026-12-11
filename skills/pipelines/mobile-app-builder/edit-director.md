# Edit Director — Mobile App Builder Pipeline

## Goal

Implement app screens, navigation, state management, theme tokens, and localized `formatters.dart` / `.ts` bindings (`edit_decisions`).

## Key Rules

- Pass all formatted numbers, currencies, timers, and dates through `formatters.dart` / `formatters.ts` (`ar-KW-u-nu-latn` / ASCII `0-9`).
- Place generated icons from `mobile_asset_kit` into `ios/Runner/Assets.xcassets/AppIcon.appiconset/` and `android/app/src/main/res/mipmap-*/`.
- Write targeted widget/unit tests covering changed modules only.
