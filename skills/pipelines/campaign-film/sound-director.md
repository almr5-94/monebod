# Sound Director - Campaign Film Pipeline

## Purpose

Build the film's sound: dialogue and voiceover, foley, sfx, ambience and music, mixed to the
bible's loudness targets, delivered as stems plus a full mix. Output: `mix_report`.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `sound-designer` and `re-recording-mixer` — dialogue edit, foley, sfx, ambience, mix, loudness.
- `composer` — music source order, cue placement, hit points, licences.
- `casting-director` — the voice for each cast member, from the bible.
- `legal-and-clearances` — every music and sound licence.

## Inputs

`edit_decisions`, `shot_specs` (required); `script`, `production_bible`, `asset_manifest`
(optional). Schema: `schemas/artifacts/mix_report.schema.json`.

## Workflow

1. **Spotting.** From `shot_specs` build the list per shot: `sound.dialogue`, `vo_line`,
   `ambience`, `foley[]`, `sfx[]` (`cue`, `at_s`), `music_cue` (`cue_id`, `mood`, `hit_point_s`),
   mapped to edit time through `edit_decisions.metadata.shot_map`.
2. **Voice.** Voice per the bible `cast[].voice` and `voice_direction`. Free first: `piper_tts`.
   Paid voices (`tts_selector` providers, Google Flow `voice tts` through `google_flow_studio`)
   need a quote, the owner's yes and `record_election`. Never clone or imitate a real person's
   voice. `transcriber` checks every line against the script.
3. **Music — in order.** `music_library` first (the owner's tracks), then `pixabay_music`, then
   `freesound_music`; paid generation (`music_gen` and other `music_generation` tools) only after
   an owner yes. Follow the bible `music_direction` (genre, BPM range, instrumentation, mood arc,
   vocals). Record `source` and `licence` for every cue.
4. **Foley, sfx, ambience.** `freesound_music` for effects and beds, with licences recorded.
5. **Clean and mix.** `audio_enhance` on dialogue and VO. `audio_mixer` builds the stems
   (`dialogue` or `voiceover`, `music`, `sfx`, `foley`, `ambience`) and the full `mix`, with music
   ducking under speech.
6. **Measure.** `audio_probe` each stem and the mix: integrated LUFS and true peak. Meet
   `production_bible.sound.loudness_target_lufs` within 1 LU and stay at or below
   `true_peak_max_db`.

## Fields Filled

`mix_report`: `version`, `stems[]` (`name`, `path`, `integrated_lufs`, `true_peak_db`),
`music_cues[]` (`cue_id`, `source`, `licence`, `in_s`, `out_s`), `target_lufs`, `measured_lufs`,
`true_peak_db`, `metadata.spotting`, `metadata.voice_elections`.

## Tools, In Order

1. `music_library` → `pixabay_music` → `freesound_music` → (`music_gen`, paid, after yes).
2. `piper_tts` (free) → `tts_selector` / `google_flow_studio` voice (paid, after yes).
3. `transcriber` — line check.
4. `audio_enhance` — clean speech.
5. `audio_mixer` — stems and mix (required).
6. `audio_probe` — loudness and true peak.

## Self-Review Checklist

- [ ] Every spotted sound from `shot_specs` is in a stem.
- [ ] Music source order followed; every cue has source and licence.
- [ ] Hit points land within 2 frames.
- [ ] Measured LUFS and true peak meet the bible targets.
- [ ] No real person's voice imitated; every paid voice or track elected.

## Checkpoint

`human_approval_default: false`. Validate, review, checkpoint `completed`; play the owner the mix
with the compose gate.

## Hand-Off

`mix_report` and the stems go to the compose director.
