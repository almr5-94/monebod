# Script Director — Beat-Synced Music Video Pipeline

## Goal

Synchronize transcribed lyrics, voice-brief intent, and kinetic typography cues with musical timestamps (`script`).

## Process

1. Extract exact word-level timestamps (`word`, `start_sec`, `end_sec`, `prob`) via `beat_shotlist_planner` / `openai-whisper`.
2. Map hook phrases and chorus callouts (`LOSS`, status sticky notes, title credits) onto downbeats and onset spikes.
3. Keep on-screen text sparse and high-contrast against cel paper or exposure-sheet grid backgrounds.
