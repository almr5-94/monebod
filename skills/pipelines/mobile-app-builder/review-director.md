# Review Director — Mobile App Builder Pipeline

## Goal

Perform final pre-release QA and visual review of app screens, icons, store screenshots, and signing readiness (`final_review`).

## Checklist

1. Confirm `mobile_qa_gate` passed (`analyze_passed == True`, `CHZPP8J8LH` present, `arabic_indic_count == 0`).
2. Inspect framed store screenshots and icon legibility across light/dark backgrounds.
3. Confirm superseded media assets were archived in `components/`.
