# Layout Director — Mobile App Builder Pipeline

## Goal

Define screen wireframes, safe-area padding (`SafeArea` / notch insets), RTL directional mirroring, and store screenshot framing in `layout_plan`.

## Specifications

- Respect iOS Dynamic Island / notch and Android gesture navigation safe areas on every screen.
- Use `EdgeInsetsDirectional` / `AlignmentDirectional` in Flutter (or logical `start`/`end` in Expo) so `ar` RTL layouts mirror cleanly.
- Ensure every number, badge, and price uses Latin digits `0-9`.
