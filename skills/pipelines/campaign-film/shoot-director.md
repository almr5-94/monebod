# Shoot Director - Campaign Film Pipeline

## Purpose

Shoot the film: run the call sheets day by day and produce an accepted take for every shot, with
its provenance recorded beside it. Only calls the owner elected at production_office run here.
Keyframe first, motion second — a generated clip always starts from an approved frame.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `generation-operator` — runs Google Flow and Runway MCP calls.
- `director` — accepts or rejects each take on performance and story.
- `cinematographer` — checks camera, lens feel, light against the spec.
- `script-supervisor` — logs takes, seeds and matches as they land.
- `casting-director` — face gate and likeness check on every take with a person.
- `production-designer`, `costume-designer` — prop state and wardrobe per take.
- `producer` — tracks spend against the elected lines.

## Inputs

`shot_specs` (resolved, compiled, with `generation.election_id`), `production_office`,
`production_bible` (required); `decision_log` (optional).
Schema: `schemas/artifacts/asset_manifest.schema.json`.

## Before the first call

- Every paid shot has an `election_id`. A shot without one does not run; go back to the office.
- Read the Layer 3 skill for every tool before using it (`agent_skills` on the tool; vendored in
  `.agents/skills/`).
- Confirm `gflow_auth_status`, `gflow_get_credits` and Runway `whoami` (free reads).
- Announce each call in one line before running it: what runs, inputs, cost, output path.

## Workflow — per shot, in call-sheet order

1. **Free routes first.** `stock_footage`: search with `pexels_video` / `pixabay_video` (or
   `pexels_image`) using `generation.stock_query`; `supplied_footage`: trim the owner's clip with
   `video_trimmer`. Record licence and original URL.
2. **Keyframe.** Start from the approved storyboard frame (`generation.keyframe`). When the frame
   needs to be production grade, regenerate it with `google_flow_image`, `nano3`, `i2i` with up to
   14 references: the cast sheets and `@Character` entity, the location plate, the prop references
   in the shot's state. Add an end frame (`generation.end_frame`) the same way when the move needs
   one. Run `run_face_gate` on every frame with a person before it is used.
3. **Motion.** Run the compiled request on its elected route:
   - `flow_keyframe_then_i2v` — `google_flow_video` `i2v` with the start frame (and end frame),
     model `omni-1.2-flash` (3-15 s) or `veo-lite`.
   - `flow_r2v` — `google_flow_video` `r2v` with up to 7 references (`@Character`, location, prop).
   - `flow_t2v` — only for shots with no person or product continuity.
   - `runway_gen45` — Runway MCP Gen-4.5 from the keyframe.
   - `runway_aleph_edit` — Runway MCP Aleph `edit_video` on an existing take (relight, remove,
     restyle), for fixes rather than fresh shots.
   - `runway_multishot` / `runway_seedance` — as elected.
   Cast consistency comes from `@Character` entities (`google_flow_studio`) and the bible
   references, never from repeating adjectives.
4. **Face gate on the clip.** Sample the take with `frame_sampler` and run `run_face_gate` (or
   `face_gate_project`) on every sampled frame with a person. A failure is a rejected seed:
   re-seed, then adjust the prompt. Never retouch a face and call it a pass.
5. **Accept or reject.** The `director` checks the take against the shot spec (performance,
   action, eyeline, movement, light). Accepted takes go to
   `projects/<project-id>/assets/video/<shot_id>_t<n>.mp4`. Rejected takes **move** to
   `projects/<project-id>/assets/video/components/` with a reason — never deleted, never
   overwritten; a retake gets the next version number.
6. **Provenance beside the clip.** Write `<clip>.source.json` next to every clip: tool, provider,
   media id or job id, model, seed, prompt, references, election id, cost. Mirror it in
   `asset_manifest`.
7. **Finishing helpers.** `bg_remove` for product cutouts, `upscale` for stills that need it.
   Flow video upscales (1080p / 4k) are paid: quote, yes, record first.
8. **Spend.** After each paid call, reconcile against the elected line. A take beyond the elected
   count is a new quote and a new yes.

## Fields Filled

`asset_manifest.assets[]`: `id`, `type` (`video`, `image`), `path`, `source_tool`, `scene_id`,
`prompt`, `seed`, `model`, `cost_usd`, `duration_seconds`, `resolution`, `format`, `provider`,
`license`, `original_url`, `generation_summary`, plus `metadata` per asset: `shot_id`, `take`,
`media_id` or `job_id`, `election_id`, `flow_credits`, `runway_credits`, `face_gate`,
`accepted`, `rejected_reason`. `asset_manifest.total_cost_usd`; `asset_manifest.metadata.spend`
(Flow credits, Runway credits). Also `shot_specs` shots' `generation.seed`.

## Tools, In Order

1. `pexels_video`, `pixabay_video`, `pexels_image`, `video_trimmer` — free routes.
2. `film_shot_compiler` — the compiled request for the shot.
3. `google_flow_studio` — `@Character` entities.
4. `google_flow_image` (`nano3`, `i2i`, up to 14 refs) — keyframes and end frames.
5. `run_face_gate` — every frame with a person.
6. `google_flow_video` (`i2v` start+end, `r2v` up to 7 refs; `omni-1.2-flash` or `veo-lite`) and
   the Runway MCP connector (Gen-4.5, Aleph edit) — elected calls only.
7. `frame_sampler` + `run_face_gate` — every take.
8. `bg_remove`, `upscale` — finishing.

## Self-Review Checklist

- [ ] Every shot has an accepted take; every take started from an approved keyframe.
- [ ] Every paid call carried its `election_id`; none ran without one.
- [ ] Every frame with a person passed the face gate.
- [ ] Every clip has `<clip>.source.json` with tool, media or job id, model, seed.
- [ ] Every rejected take is in `components/` with a reason.
- [ ] Spend is within the elected lines.

## Checkpoint

`human_approval_default: false` — every paid call was already approved at production_office.
Validate, review, checkpoint `completed`, and show the owner the contact sheet (one frame per
accepted take) with the spend snapshot.

## Hand-Off

`asset_manifest` goes to the dailies director.
