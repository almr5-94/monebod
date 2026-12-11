# Publish Director — Mobile App Builder Pipeline

## Goal

Export the iOS Xcode workspace tarball (ready for macOS signing), Android `.apk`/`.aab` bundle manifest, store asset kit, and SHA-256 `bundle_manifest.json` (`publish_log`).

## Process

1. Invoke `mobile_package_export` and `export_bundle` to generate SHA-256 checksums for the iOS tarball, Android APK/AAB, and asset kit.
2. Provide concise macOS Xcode Archive / TestFlight and Play Console upload instructions.
3. Checkpoint `publish` as `completed`.
