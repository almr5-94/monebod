# Edit Director — Website Builder Pipeline

## Goal

Implement page components, design tokens, localized copy, and `formatters.ts` bindings across all routes (`edit_decisions`).

## Key Rules

- Route all numeric, currency, date, and counter displays through `src/utils/formatters.ts` (`ar-KW-u-nu-latn` / ASCII `0-9`).
- Never introduce `fonts.googleapis.com` links or `@vercel/*` dependencies.
- Keep components modular, accessible (semantic HTML, keyboard focus, contrast), and responsive.
