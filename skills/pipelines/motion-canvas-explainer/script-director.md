# Script Director — Motion Canvas Explainer Pipeline

## Goal

Write concise, voice-synced narration (`script`) annotated with named `waitUntil()` timeline cue markers and editorial subtitle spans (`*italic*` emphasis).

## Guidelines

- Tag every major visual beat with an explicit cue ID (e.g., `scale_circle`, `attention_engage`, `cards_fan_in`) so `yield* waitUntil('cue')` aligns cleanly to the `.wav` waveform.
- Keep on-screen text restrained and punchy (`// 01 - hook`, short display callouts, Latin numerals `0-9`).
- Format editorial captions for `EditorialSubtitle` (`*italic*` spans in warm accent tone) without screen clutter.
