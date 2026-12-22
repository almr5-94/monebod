# Development Director - Campaign Film Pipeline

## Purpose

Develop the campaign idea and lock the production plan: concepts, the chosen concept, taste
profile, render runtime, music plan, provider plan and the cost estimate. This is the owner's first
approval gate. Nothing is generated for money here.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `creative-director` — concepts and the campaign idea; writes the `taste_profile` with `skills/meta/taste-direction.md`.
- `director` — the film's point of view for each concept.
- `composer` — the music plan.
- `producer` — the first cost estimate.
- `distribution-and-ads` — how each concept lives across the deliverables.
- `legal-and-clearances` — imitation and claims check on every concept.

## Inputs

`brief`, `research_brief` (required); `video_analysis_brief`, `source_media_review` (optional).
Schema: `schemas/artifacts/proposal_packet.schema.json`, `schemas/artifacts/decision_log.schema.json`.

## Workflow

1. **Concepts.** Write at least 3 concepts with different emotional arcs. Each has a title, hook,
   narrative structure, visual approach, target duration, why it works, and the research angle it
   is grounded in. Describe how the hero film, the cutdowns and key art come out of it.
2. **Taste profile.** With `skills/meta/taste-direction.md`, write the `taste_profile` dials and
   anti-patterns for the leading concept.
3. **Concept frames (optional, free).** One mood frame per concept with `google_flow_image`
   (`nano3`, `t2i`, 0 credits) after the owner elects it. Face-gate any frame with a person.
4. **Runtime selection — present both.** Read `skills/meta/animation-runtime-selector.md` and
   `skills/core/hyperframes.md`. Present both composition runtimes to the owner with
   brief-specific reasons: `render_runtime="remotion"` (video-led film, one React pass) and
   `render_runtime="hyperframes"` (kinetic titles, HTML/GSAP-led end cards and key-art motion);
   add `ffmpeg` when the film is a plain concat. Do not write `render_runtime` before the owner
   picks. Log a `render_runtime_selection` decision with every runtime considered — a
   single-option entry is a CRITICAL reviewer finding.
5. **Music plan — in order.** Check `registry.get_by_capability("music_library")` and
   `music_library/` first, then `registry.get_by_capability("music_search")` (`pixabay_music`,
   `freesound_music`), then `registry.get_by_capability("music_generation")` (paid). Present the
   options with licences and costs; record the choice in `production_plan.music_source`.
6. **Provider plan — dual.** Plan which shot families go to Google Flow (Nano Banana 3 keyframes,
   `omni-1.2-flash` or `veo-lite` video, `@Character` cast) and which to Runway MCP (Gen-4.5,
   Aleph edits, multishot). Offer only models that `gflow_list_models` and Runway `whoami` return.
   Lead with free routes (stock, archive, motion graphics) wherever they can honestly serve.
7. **Cost estimate.** Per-line estimate in Flow credits, Runway credits and USD, with the free
   lines shown at 0 so the saving is visible. Final numbers come at production_office.
8. **Elections.** Ask one capability at a time (image, video, voice, music, runtime). Record every
   election in `decision_log`: `category`, `subject`, every option in `options_considered` with
   `rejected_because`, `selected`, `reason` in the owner's words, `user_approved: true`.
9. **Clearance.** Every concept passes `legal-and-clearances`: no real likeness, no real brand identity,
   no recreation of an existing film or ad, no numbered feature slogans in any line of copy.

## Fields Filled

- `proposal_packet`: `concept_options[]`, `selected_concept` (`concept_id`, `rationale`,
  `modifications`), `production_plan` (`pipeline: campaign-film`, `playbook`, `stages`,
  `delivery_promise`, `renderer_family`, `render_runtime`, `composition_mode`, `art_direction`,
  `taste_profile`, `music_source`, `voice_selection`, `provider_rankings`, `decision_log_ref`),
  `cost_estimate` (`total_estimated_usd`, `line_items`, `budget_verdict`, `savings_options`),
  `approval` (`status`, `user_notes`, `approved_budget_usd`), `metadata.flow_credits_estimate`,
  `metadata.runway_credits_estimate`, `metadata.deliverables_map`.
- `decision_log`: one entry per election.

## Tools, In Order

1. Registry and connector reads (free): `provider_menu_summary`, `gflow_auth_status`,
   `gflow_get_credits`, `gflow_list_models`, Runway `whoami`.
2. `google_flow_image` (`nano3`, `t2i`) — optional concept frames, 0 credits, after election.
3. `run_face_gate` on any frame with a person.

## Self-Review Checklist

- [ ] At least 3 concepts with different arcs, each grounded in research.
- [ ] Both runtimes presented; `render_runtime_selection` logged with all options.
- [ ] Music source order followed; choice recorded.
- [ ] Provider plan uses BOTH Google Flow and Runway MCP; Flow images are `nano3` only.
- [ ] Cost estimate separates Flow credits, Runway credits and USD.
- [ ] No imitation, no numbered slogans, Latin digits everywhere.

## Checkpoint

`human_approval_default: true`. Validate, review, checkpoint `awaiting_human`, present the
concepts, the recommended one and why, the runtime choice, the music plan and the estimate —
then end your turn.

## Hand-Off

The approved `proposal_packet` and `decision_log` go to the bible director.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After review passes:
checkpoint with `status="awaiting_human"`, present the summary (the Backlot board renders
the artifact), and **END YOUR TURN**. Do not start the next stage in the same response.
Approval is per-gate — an earlier "go ahead" does not cover this gate.
