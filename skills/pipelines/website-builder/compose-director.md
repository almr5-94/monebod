# Compose Director — Website Builder Pipeline

## Goal

Assemble the complete production web build and self-hosted packaging artifacts (`render_report`).

## Process

1. Integrate all routes, `web_design_bridge` tokens, PWA manifest/SW (if enabled), and localized copy.
2. Run production build to produce clean `dist/` assets and verify zero broken relative paths.
