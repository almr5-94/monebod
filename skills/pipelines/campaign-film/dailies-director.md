# Dailies Director - Campaign Film Pipeline

## Purpose

Review the dailies like a script supervisor and a director in the screening room: check every
accepted take against its shot spec and against the takes it cuts with. Find continuity breaks
before the edit, not after. Output: `continuity_report`.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `script-supervisor` — axis, screen direction, eyelines, wardrobe, prop state, hands.
- `director` — performance and story read.
- `cinematographer` — light direction, Kelvin, lens feel against the scene baseline.
- `qc-engineer` — `must_show` / `must_not_show` and the face gate on every take.

## Inputs

`asset_manifest`, `shot_specs` (required); `production_bible`, `production_office` (optional).
Schema: `schemas/artifacts/continuity_report.schema.json`.

## Workflow

1. **Sample every take.** `frame_sampler` at the first, middle and last frame of each accepted
   take (more for long moves); `scene_detect` to catch unwanted cuts inside a generated clip.
2. **Run `continuity_check`** on the shot list with the sampled frames: wardrobe set, prop state,
   prop hand (`in_hand_of`), eyeline, `screen_direction`, `axis_side`, light direction and
   `color_temp_k` within each scene.
3. **Visual read.** `visual_qa` on every take: does it show everything in `qc.must_show` and
   nothing in `qc.must_not_show` (real logos, readable invented text that went wrong, extra
   limbs, wrong product)?
4. **Face gate.** Every sampled frame with a person goes through `run_face_gate` again.
5. **Audio on supplied footage.** `audio_probe` on any take that carries sound.
6. **Findings.** One finding per problem: `severity` (`blocker`, `warning`, `note`), `rule`,
   `shots`, `message`, `fix` (re-shoot with a new seed, Runway Aleph edit, trim, or accept with a
   note).
7. **Send-back.** Blockers go back to the shoot director as a send-back with shot ids. A re-shoot
   that is a new paid call needs a new quote and a new yes.

## Fields Filled

`continuity_report`: `version`, `passed`, `checked_shots` (equals the number of shots),
`findings[]` (`severity`, `rule`, `shots`, `message`, `fix`), `metadata.sampled_frames`,
`metadata.send_backs`.

## Tools, In Order

1. `frame_sampler`, `scene_detect` — sample every take.
2. `continuity_check` — rule-based continuity.
3. `visual_qa` — must-show / must-not-show.
4. `run_face_gate` — every frame with a person.
5. `audio_probe` — takes with sound.

## Self-Review Checklist

- [ ] Every shot checked; `checked_shots` matches the shot count.
- [ ] Every cut pair checked for wardrobe, prop state, hand, eyeline and direction.
- [ ] Every blocker names the shot, the rule and the fix.
- [ ] No face-gate failure is waved through.

## Checkpoint

`human_approval_default: false`. Validate, review, checkpoint `completed`. If blockers remain
after the send-back budget, present them to the owner instead of passing.

## Hand-Off

`continuity_report` goes to the edit director with the accepted takes.
