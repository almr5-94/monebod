# Render Director — Mobile App Builder Pipeline

## Goal

Verify store screenshot renders, adaptive icon previews, and optional Flutter Web preview frames (`print_render`).

## Checks

- All iOS (`1024`, `180`, `120`) and Android (`192`, `144`, `96`, `72`, `48`) icon PNGs match exact pixel dimensions.
- Framed App Store & Play Store screenshots show crisp typography, clean safe areas, and Latin digits `0-9`.
