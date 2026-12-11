# Review Director — Website Builder Pipeline

## Goal

Perform final human-facing visual, accessibility, and policy review of the built website (`print_review` / `final_review`).

## Checklist

1. Confirm `web_qa_gate` passed all checks (`arabic_indic_count == 0`, zero `vercel`, `0` console/page errors).
2. Inspect desktop and mobile viewport renders for spacing, contrast, and RTL mirroring.
3. Confirm superseded media assets were archived under `components/`.
