# Executive Producer — Website & PWA Builder Pipeline

## When to Use

Run the `website-builder` pipeline when building production websites, landing pages, editorial microsites, or PWAs using **Vite + React + TypeScript**, **Next.js App Router** (self-hosted/static export), **Astro**, or **PWA** (`manifest.webmanifest` + Service Worker).

Read `skills/core/website-and-mobile-engineering.md` before executing any stage.

## Stage Flow

| Stage | Director | Core Tools | Gate |
|---|---|---|---|
| `brief` / `idea` | `brief-director` / `idea-director` | — | Confirm stack (`vite_react`, `nextjs`, `astro`, `pwa`), languages (`rtl`), and self-host target |
| `research` / `proposal` / `concept` | `research-director` / `proposal-director` / `concept-director` | `web_design_bridge` | Map `styles/*.yaml` or `maison/houses/*.yaml` tokens, zero-Vercel hosting plan |
| `layout` / `scene_plan` | `layout-director` / `scene-director` | `web_design_bridge` | Approve responsive grid, RTL/LTR logical CSS, `ar-KW-u-nu-latn` formatter contract |
| `assets` | `asset-director` | `web_design_bridge`, `nanobanana_core`, `rgba_asset_auditor` | Local vendored fonts, compressed AVIF/WebP hero media, `src/utils/formatters.ts` |
| `scaffold` / `edit` | `scaffold-director` / `edit-director` | `web_scaffold` | Scaffold project & pages with zero `vercel.json` / `@vercel/*` and `dir="rtl"` if Arabic |
| `build` / `render` / `compose` | `build-director` / `render-director` / `compose-director` | `web_qa_gate` | Compile TypeScript (`tsc --noEmit`) and production `dist/` bundle |
| `qa` / `review` | `qa-director` / `review-director` | `web_qa_gate` | Zero `vercel` strings, `arabic_indic_count == 0`, `rtl_verified`, 0 Playwright console errors |
| `publish` | `publish-director` | `web_package_deploy`, `export_bundle` | Self-hosted `dist/` tarball + Docker/nginx/systemd config + SHA-256 manifest |

## Governance Rules

- **ZERO VERCEL**: Strictly forbidden from creating `vercel.json`, `@vercel/*` deps, or Vercel deploy scripts.
- **Latin Digits `0-9` Only**: Pin `ar-KW-u-nu-latn` in `src/utils/formatters.ts` so Arabic/RTL UIs never render Arabic-Indic (`U+0660..U+0669` or `U+06F0..U+06F9`) numerals.
- **Keep-Media**: Archive superseded logos, hero images, or builds in `components/` (never delete media).
- **Local Fonts**: Bundle fonts locally (zero `fonts.googleapis.com` CDN requests in offline/self-hosted builds).
