# Website & Mobile App Engineering (Layer 2 Master Guide)

This is the **Monebod** Layer 2 master guide for shipping production websites, PWAs, Flutter cross-platform mobile apps, and Expo/React Native mobile apps — enforcing Monebod's design-token bridge, localization, and deployment policies.

## 1. Mandatory Platform Rules (Zero Exceptions)

1. **Zero Vercel**: **NEVER** generate `vercel.json`, `@vercel/*` packages, Vercel Edge/Serverless adapters, or Vercel deployment instructions anywhere in scaffolds, build configs, or docs. Target local/self-hosted static `dist/` tarballs, Docker, nginx, or systemd services.
2. **Latin Digits `0-9` Only**: Even in Arabic (`ar`) or RTL interfaces, **NEVER** emit Arabic-Indic (`U+0660..U+0669`) or Extended Arabic-Indic (`U+06F0..U+06F9`) digits. Always pin `ar-KW-u-nu-latn` (and `en-US` / `Intl.NumberFormat('ar-KW-u-nu-latn', ...)`) in formatters for numbers, prices, dates, timers, and stats.
3. **Arabic / RTL Directionality**: Set `dir="rtl"` and `lang="ar"` on `<html>` (or scoped containers) when Arabic is enabled, paired with logical CSS properties (`margin-inline-start`, `padding-inline-end`) and local vendored fonts (zero external `fonts.googleapis.com` CDN links in offline/bundled builds).
4. **Keep-Media Rule**: Never delete existing icons, screenshots, splashes, or hero assets — archive superseded files under `components/`.

## 2. Website & PWA Builder Stack

### Supported Frameworks (`web_scaffold`)
- **Vite + React + TypeScript** (default interactive web apps, landing pages, scrollytelling microsites)
- **Next.js App Router** (static/Node self-hosted output — `output: 'export'` or standalone server, never Vercel)
- **Astro** (content-first editorial sites and marketing pages)
- **PWA** (Service Worker + `manifest.webmanifest` + offline asset caching)

### Design Token Bridge (`web_design_bridge`)
- Maps Monebod `styles/*.yaml` playbooks and `maison/houses/*.yaml` house palettes directly into CSS custom properties (`--color-bg`, `--color-fg`, `--color-accent`, `--font-display`, `--font-body`, `--radius-*`) and Tailwind v4 `@theme` / `tailwind.config` tokens.
- Generates `src/utils/formatters.ts` exporting `formatNumber`, `formatCurrency`, `formatDate`, and `toLatinDigits` pinned to `ar-KW-u-nu-latn` and `0-9`.

### Web QA & Self-Hosted Packaging (`web_qa_gate`, `web_package_deploy`)
`web_qa_gate` verifies before delivery:
- TypeScript typecheck (`tsc --noEmit`) and production bundle build (`npm run build`).
- Zero `vercel` strings across all project files and manifests.
- Zero Arabic-Indic digits (`[\u0660-\u0669\u06F0-\u06F9]`) in rendered DOM and source text (`arabic_indic_count == 0`).
- `dir="rtl"` and logical layout checks when RTL is enabled, plus zero console/page errors in headless Playwright inspection.
- `web_package_deploy` emits a reproducible static `dist/` tarball plus local `nginx.conf` / `Dockerfile` / `systemd` unit.

## 3. Mobile App Builder Stack

### Flutter (Default Cross-Platform Engine via `mobile_scaffold`)
- Scaffold with `/home/abood/flutter/bin/flutter create --platforms=android,ios,web` (or deterministic offline template fallback).
- Inject `DEVELOPMENT_TEAM = CHZPP8J8LH;` (or project-configured Apple Team ID) into `ios/Runner.xcodeproj/project.pbxproj` for Release/Debug signing readiness.
- Generate `lib/utils/formatters.dart` pinning `ar-KW-u-nu-latn` / ASCII `0-9` normalization so Arabic locales never render Eastern Arabic numerals.
- Run `/home/abood/flutter/bin/flutter analyze` (`analyze_passed == True`) and `flutter test` on changed modules.

### Expo / React Native (`framework="expo"`)
- Scaffold TypeScript Expo Router / React Navigation project (`app.json`, `tsconfig.json`, `src/utils/formatters.ts` with `ar-KW-u-nu-latn`).
- Enforce zero Vercel / EAS-web-Vercel references.

### Mobile Asset Kit (`mobile_asset_kit`)
From a single `1024x1024` master `source_icon`:
- **iOS `AppIcon.appiconset`** + `Contents.json`: `1024x1024` (`ios_1024`), `180x180`, `120x120`, `167x167`, `152x152`.
- **Android adaptive `mipmap-*`**: `192x192` (`xxxhdpi`), `144x144` (`xxhdpi`), `96x96` (`xhdpi`), `72x72` (`hdpi`), `48x48` (`mdpi`).
- **Splash & Store Screenshots**: Framed App Store & Play Store screenshots with safe-area padding and Latin numerals.

### Mobile QA & Export (`mobile_qa_gate`, `mobile_package_export`)
- Runs `flutter analyze` (or `tsc --noEmit` for Expo), checks `DEVELOPMENT_TEAM`, validates icon dimensions, and verifies zero Arabic-Indic digits.
- Exports Android `.apk`/`.aab` build manifest + clean `ios/` Xcode workspace archive ready for macOS signing and TestFlight/App Store upload.

## 4. Monebod Tools

- `web_scaffold`, `web_design_bridge`, `web_qa_gate`, `web_package_deploy`
- `mobile_scaffold`, `mobile_asset_kit`, `mobile_qa_gate`, `mobile_package_export`
- `export_bundle` — Omnimedia SHA-256 checksum packaging across web tarballs, Android APK/AAB, iOS Xcode tarballs, video, and print assets.
