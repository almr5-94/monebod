# Brief Director — Mobile App Builder Pipeline

## Goal

Collect app purpose, target framework (`flutter` default or `expo`), target platforms (`android`, `ios`, `web`), Apple `DEVELOPMENT_TEAM` (`CHZPP8J8LH`), and localization (`ar` RTL + `ar-KW-u-nu-latn`) into `brief` / `print_brief`.

## Checklist

1. **Framework**: `flutter` (`/home/abood/flutter/bin/flutter`) or `expo` (React Native + TypeScript).
2. **Bundle / Package ID & Signing**: Reverse-DNS bundle ID (`com.example.app`), app display name, Apple `DEVELOPMENT_TEAM` (default `CHZPP8J8LH`).
3. **Languages & Numerals**: `languages[]`, RTL support, mandatory `ar-KW-u-nu-latn` Latin digits `0-9`.
4. **Master Icon & Brand**: `source_icon` (`1024x1024` master) or icon brief + palette tokens.
