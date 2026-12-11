# Render Director — Website Builder Pipeline

## Goal

Execute the static/SSR build and capture rendered Playwright screenshots across desktop (`1440px`) and mobile (`375px`) viewports (`print_render`).

## Checks

- Zero build errors or unresolved asset imports.
- Zero `fonts.googleapis.com` or `vercel` strings in `dist/`.
- Screenshots verify crisp typography, RTL alignment (if Arabic), and Latin digits `0-9`.
