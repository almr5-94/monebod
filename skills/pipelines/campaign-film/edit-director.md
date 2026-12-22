# Edit Director - Campaign Film Pipeline

## Purpose

Cut the hero film from the accepted takes, following each shot's edit direction (transition,
cut point, pace) and the script's timing. The hero edit is the source for every cutdown later, so
cut it clean and label every decision.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `editorial` — the cut.
- `director` — performance selects and the shape of the reveal.
- `music` — the temp or chosen track for cutting to.
- `script_supervisor` — matches across cuts.

## Inputs

`shot_specs`, `asset_manifest`, `continuity_report` (required); `script`, `production_bible`,
`proposal_packet` (optional). Schema: `schemas/artifacts/edit_decisions.schema.json`.

## Workflow

1. **Assemble.** Lay accepted takes in `shots[].order`. Each cut gets `source` (the asset path),
   `in_seconds`, `out_seconds`, and `reason` naming the shot id.
2. **Cut on the spec.** Cut where `edit.cut_on` says (action, beat, look, sound, line, movement,
   stillness), with `edit.transition_in` / `transition_out` and `edit.pace`. A change from the
   spec is allowed when it plays better; write why in `reason`.
3. **Rhythm.** `audio_energy` on the music for beat points; music cue `hit_point_s` lands on its
   shot. `scene_detect` and `frame_sampler` to pick clean in and out frames inside long takes.
   `video_trimmer` for precise trims.
4. **Hero room.** Hero shots and the payoff hold; do not compress the reveal.
5. **Overlays and supers.** Place `text.supertitle`, `caption`, `lower_third` and `legal` from
   `shot_specs` as overlays with start and end times. Latin digits.
6. **Runtime lock.** `edit_decisions.render_runtime` is copied from
   `proposal_packet.production_plan.render_runtime`. A silent swap is a CRITICAL violation; a
   needed change goes back to the owner.
7. **Runtime check.** Total runtime matches `script.total_duration_seconds` within one second.

## Fields Filled

`edit_decisions`: `version`, `cuts[]` (`id`, `source`, `in_seconds`, `out_seconds`, `speed`,
`transition_in`, `transition_out`, `transition_duration`, `reason`), `overlays[]`, `transitions[]`,
`music` (`asset_id`, `volume`, `ducking`, `fade_in_seconds`, `fade_out_seconds`), `subtitles`,
`renderer_family`, `render_runtime`, `composition_mode`, `metadata.shot_map` (cut id → shot id).

## Tools, In Order

1. `frame_sampler`, `scene_detect` — pick in and out frames.
2. `audio_energy` — beat points on the music.
3. `video_trimmer` — precise trims.

## Self-Review Checklist

- [ ] Every cut maps to a shot id and an asset that exists.
- [ ] Cuts follow `edit.cut_on` and transitions, or the reason says why not.
- [ ] Runtime within one second of the script; no gaps.
- [ ] `render_runtime` unchanged from the proposal.
- [ ] Supers and captions use Latin digits and carry no numbered slogans.

## Checkpoint

`human_approval_default: true`. Validate, review, checkpoint `awaiting_human`, present the
picture lock (a low-res preview when available) and any change from the storyboard — then end
your turn.

## Hand-Off

`edit_decisions` goes to the sound director.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After review passes:
checkpoint with `status="awaiting_human"`, present the summary (the Backlot board renders
the artifact), and **END YOUR TURN**. Do not start the next stage in the same response.
Approval is per-gate — an earlier "go ahead" does not cover this gate.
