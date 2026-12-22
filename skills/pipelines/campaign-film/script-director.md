# Script Director - Campaign Film Pipeline

## Purpose

Write the hero film's script: beats, dialogue, voiceover, supers and the call to action, timed to
the target duration and the bible's voice pace. The cutdowns are planned from it later; write the
hero so its strongest beats can stand alone.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `screenwriter` — the words.
- `director` — beats, performance intent, what stays unsaid.
- `distribution-and-ads` — the call to action and the lines each cutdown must keep.
- `legal-and-clearances` — every claim is a genuine buyer fact or is cut.

## Inputs

`proposal_packet`, `production_bible` (required); `brief`, `research_brief` (optional).
Schema: `schemas/artifacts/script.schema.json`.

## Workflow

1. **Beat map.** One section per beat in `production_bible.look.color_script` order (hook, setup,
   turn, reveal, payoff, cta ...). Each section names its story purpose in `label`.
2. **Words.** Dialogue belongs to a `cast_id` from the bible; VO follows `voice_direction`. Keep
   lines sparse — a campaign film earns its words. Supers are short and in the brand voice.
3. **Timing.** Set `start_seconds` / `end_seconds` contiguously. Words per section must fit the
   bible `voice.pace_wpm`. The total lands within 10 percent of `brief.target_duration_seconds`.
4. **Scratch read (free).** After the owner elects it, read the script with `piper_tts` (local,
   free) — or `tts_selector` with a free provider — and measure each section. Use `transcriber` to
   check the read matches the text. Adjust until timings hold.
5. **Claims and copy.** No numbered feature or architecture slogans. No claim without a source in
   `research_brief` or the owner's word. Every number uses Latin digits, Arabic lines included.
6. **Cutdown keepers.** Mark in `metadata.cutdown_keepers` which sections each planned cutdown
   length must keep.

## Fields Filled

`script`: `version`, `title`, `total_duration_seconds`, `voice_performance` (`performance_intent`,
`pacing_profile`, `energy_curve`, `pause_policy`), `sections[]` (`id`, `label`, `text`,
`start_seconds`, `end_seconds`, `speaker_directions`, `delivery_cues`, `pronunciation_guides`,
`source_ref`), `metadata.beats`, `metadata.supers`, `metadata.cutdown_keepers`,
`metadata.scratch_read_path`.

## Tools, In Order

1. `piper_tts` (free, local) or `tts_selector` with an elected provider — scratch read.
2. `transcriber` — verify the scratch read against the text.

## Self-Review Checklist

- [ ] Every section maps to one color-script beat and one story purpose.
- [ ] Sections are contiguous; total within 10 percent of the target.
- [ ] The scratch read proves the timing.
- [ ] Every claim is a buyer fact or cut; no numbered slogans; Latin digits.
- [ ] Every speaking line belongs to a bible cast member.

## Checkpoint

`human_approval_default: true`. Validate, review, checkpoint `awaiting_human`, present the script
with timings and the scratch read — then end your turn.

## Hand-Off

`script` goes to the storyboard director.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After review passes:
checkpoint with `status="awaiting_human"`, present the summary (the Backlot board renders
the artifact), and **END YOUR TURN**. Do not start the next stage in the same response.
Approval is per-gate — an earlier "go ahead" does not cover this gate.
