# Production Office Director - Campaign Film Pipeline

## Purpose

Run the production office: turn the compiled shot list into a line budget, a shoot schedule and
call sheets, and put **every paid call** to the owner before the shoot. This is where the money is
approved. Nothing is generated here.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `producer` — budget lines, totals, ceilings, elections.
- `assistant-director` — schedule days, shot grouping, call sheets.
- `generation-operator` — confirms each compiled request is runnable on the elected provider.
- `executive-producer` — decides what to cut or re-route when the budget overruns.

## Inputs

`shot_specs`, `production_bible` (required); `proposal_packet`, `script` (optional).
Schema: `schemas/artifacts/production_office.schema.json`.

## Workflow

1. **Compile.** Run `film_compile_shots` (via `film_shot_compiler`) on the approved shot list so
   every shot has its exact request.
2. **Budget lines.** Run the `production_office` tool to draft one line per shot and operation:
   `shot_id`, `department`, `item`, `provider`, `model`, `operation`, `count`, `flow_credits`,
   `runway_credits`, `usd`, `free`. Free routes (stock, archive, motion graphics, Nano Banana 3
   frames) are lines at 0 with `free: true` so the saving is visible.
3. **Quote every paid line.** For each paid Flow line call `prepare_flow_call` (operation, model,
   count, aspect, duration, references, `character_ids`); for each Runway line call
   `prepare_runway_call` with a model that Runway `whoami` returns. When a model has no price in
   the quote table (`config/runway_costs.yaml`), stop and tell the owner — never guess a credit
   cost. For a mixed set use `prepare_dual_generation_plan`. Store each `quote_id`.
4. **Totals and ceiling.** Fill `budget.totals` and compare to the bible ceilings
   (`production.budget_flow_credits`, `budget_runway_credits`, `budget_usd`). Set
   `within_ceiling`. On an overrun, propose cuts or re-routes (stock instead of generation, fewer
   takes, shorter durations) and put the choice to the owner.
5. **Dual coverage.** Run `check_dual_provider_coverage`; the plan must use BOTH Google Flow and
   Runway MCP.
6. **Schedule.** Group shots into days by location, then cast, then time of day; each day says
   `why_grouped`. Generation dependencies come first: keyframes before i2v, `@Character` entities
   before any cast shot.
7. **Call sheets.** One per day: `location`, `time_of_day`, `cast[]` with wardrobe set, `props[]`
   with state, `shots[]` in order, `notes[]` (seeds to reuse, references to load, face gate on).
8. **Elections needed.** List each capability still to elect in `elections_needed[]`
   (`capability`, `shots`, `options`, `why`).
9. **Owner approval.** Present the budget, the schedule and every quote's `ask_human` line. Ask one
   capability at a time; the free option is always first. Only on the owner's explicit yes, call
   `record_election` for that quote and write the returned `election_id` into the matching
   `shot_specs` shots (`generation.election_id`) and the `decision_log`. A blanket "do it all"
   counts only when recorded as a `decision_log` entry with `category: "approval_policy"` and an
   explicit scope.

## Fields Filled

`production_office`: `version`, `budget` (`lines[]`, `totals` — `flow_credits`,
`runway_credits`, `usd`, `free_items`, `paid_items` — `ceiling`, `within_ceiling`),
`schedule.days[]` (`day`, `label`, `shots`, `location_id`, `cast`, `why_grouped`),
`call_sheets[]` (`day`, `location`, `time_of_day`, `cast`, `props`, `shots`, `notes`),
`elections_needed[]`, `metadata.quotes` (quote ids per line). Also `shot_specs` shots'
`generation.election_id` and the `decision_log`.

## Tools, In Order

1. `film_shot_compiler` (`film_compile_shots`) — exact requests.
2. `production_office` — budget lines, schedule, call sheets.
3. `prepare_flow_call` / `prepare_runway_call` / `prepare_dual_generation_plan` — quotes; spend nothing.
4. `check_dual_provider_coverage` — both providers present.
5. `record_election` — only after the owner's yes, one per quote.

## Self-Review Checklist

- [ ] Every generated shot has a budget line; every paid line has a quote id.
- [ ] Free routes are used wherever they serve and shown at 0.
- [ ] Totals within ceiling, or the overrun is an owner decision.
- [ ] Both providers covered.
- [ ] Every shot appears in exactly one day and one call sheet.
- [ ] Every paid line has an `election_id` from `record_election` before the shoot starts.

## Checkpoint

`human_approval_default: true`. Validate, review, checkpoint `awaiting_human`, present budget,
schedule, call sheets and the open elections — then end your turn.

## Hand-Off

`production_office` and the elected `shot_specs` go to the shoot director. Any later change to a
paid call (model, count, duration, resolution) is a new quote and a new yes.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After review passes:
checkpoint with `status="awaiting_human"`, present the summary (the Backlot board renders
the artifact), and **END YOUR TURN**. Do not start the next stage in the same response.
Approval is per-gate — an earlier "go ahead" does not cover this gate.
