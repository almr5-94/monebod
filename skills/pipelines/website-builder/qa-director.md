# QA Director — Website Builder Pipeline

## Goal

Run `web_qa_gate` automated verification to certify type safety, build health, zero-Vercel compliance, RTL correctness, and zero Arabic-Indic digits.

## Mandatory Gates

1. `tsc --noEmit` and production build pass cleanly.
2. `vercel` reference scan returns `0` matches across source, config, and `dist/`.
3. Arabic-Indic digit scan (`U+0660..U+0669`, `U+06F0..U+06F9`) returns `arabic_indic_count == 0` across all rendered DOM text and source files.
4. `rtl_verified == True` when Arabic/RTL is active (`dir="rtl"` on root, logical layout intact).
5. Headless Playwright check reports `0` console errors and `0` page errors.
