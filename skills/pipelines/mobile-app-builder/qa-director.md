# QA Director — Mobile App Builder Pipeline

## Goal

Run `mobile_qa_gate` to certify static analysis, Apple Team ID injection, icon matrix completeness, and zero Arabic-Indic digits.

## Mandatory Gates

1. `flutter analyze` passes (`analyze_passed == True`) with zero errors (or `tsc --noEmit` for Expo).
2. `ios/Runner.xcodeproj/project.pbxproj` contains `DEVELOPMENT_TEAM = CHZPP8J8LH;`.
3. Every required iOS and Android icon resolution exists with exact dimensions.
4. Source and UI strings contain zero Arabic-Indic digits (`U+0660..U+0669`, `U+06F0..U+06F9`) and zero `vercel` references.
