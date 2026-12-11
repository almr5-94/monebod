# Compose Director — Mobile App Builder Pipeline

## Goal

Assemble platform artifacts, asset kits, and signing-ready Xcode/Android bundles (`render_report`).

## Process

1. Verify `AppIcon.appiconset` and `mipmap-*` are wired cleanly into `ios/` and `android/` builds.
2. Package `ios/` Xcode workspace tarball + Android build outputs via `mobile_package_export`.
