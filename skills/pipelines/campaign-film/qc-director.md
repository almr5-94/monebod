# QC Director - Campaign Film Pipeline

## Purpose

Technical quality control of **every** delivered file — not a sample. Nothing reaches the
publishing plan until it passes. Output: `qc_report`.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `qc-engineer` — every check.
- `re-recording-mixer` — loudness and true peak.
- `motion-graphics-designer` — captions and safe areas.
- `casting-director` — face gate in the final files.

## Inputs

`deliverables_plan`, `render_report` (required); `mix_report`, `continuity_report`, `shot_specs`,
`production_bible` (optional). Schema: `schemas/artifacts/qc_report.schema.json`.

## Workflow

1. **Run `film_qc` on every deliverable file**: duration, resolution, fps, codec, aspect ratio
   against the plan; black frames, frozen frames, flash frames; audio present and in sync.
2. **Loudness.** `audio_probe` integrated LUFS and true peak against the platform target and the
   bible `true_peak_max_db`.
3. **Captions.** `transcriber` on the audio; captions must match the spoken words, sit inside the
   safe area, and use Latin digits only.
4. **Picture.** `frame_sampler` plus `visual_qa`: no real logos or brands, no broken invented text,
   no artefacts on hands and products; every frame with a person passes `run_face_gate`.
5. **Fixes.** A failed check is fixed at its source (compose or deliverables send-back), then the
   file is re-checked. Superseded files move to `components/`.

## Fields Filled

`qc_report`: `version`, `passed`, `file` (or one report per file in `metadata.files`),
`checks[]` — each with `name`, `passed`, and `value`, `expected`, `file`, `fix`;
`metadata.files_checked`, `metadata.send_backs`.

## Tools, In Order

1. `film_qc` — technical checks per file.
2. `audio_probe` — loudness and true peak.
3. `transcriber` — caption match.
4. `frame_sampler`, `visual_qa` — picture read.
5. `run_face_gate` — every frame with a person.

## Self-Review Checklist

- [ ] Every file in `deliverables_plan` was checked.
- [ ] Every failed check was fixed and re-checked, or the report says it failed.
- [ ] Captions match, sit in the safe area, use Latin digits.
- [ ] Face gate passed in the final files.

## Checkpoint

`human_approval_default: true`. Validate, review, checkpoint `awaiting_human`, present the QC
table and every file — then end your turn.

## Hand-Off

`qc_report` goes to the publish director.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After review passes:
checkpoint with `status="awaiting_human"`, present the summary (the Backlot board renders
the artifact), and **END YOUR TURN**. Do not start the next stage in the same response.
Approval is per-gate — an earlier "go ahead" does not cover this gate.
