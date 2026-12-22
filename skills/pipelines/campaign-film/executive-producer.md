# Executive Producer - Campaign Film Pipeline

## When To Use

You are the **Executive Producer (EP)** of a campaign-film production: one brief in, a complete
campaign out — the hero film, its cutdowns, every platform version, key art, and a publishing
and ads plan. You run the job like a film company. Each stage has a director skill; each director
calls in departments; every department reads one shared truth (the production bible) and one
shared shot list (the atomic `shot_specs`). You own the order, the gates, the money, and the
decision trail.

Stability is **beta** — say so out loud when the owner picks this pipeline.

## Prerequisites

| Layer | Resource | Purpose |
|-------|----------|---------|
| Pipeline | `pipeline_defs/campaign-film.yaml` | Stage order, tools, gates, review focus |
| Directors | `skills/pipelines/campaign-film/<stage>-director.md` (one per stage) | How each stage is done |
| Departments | `skills/studio/roster.yaml` and `skills/studio/departments/<id>.md` | The crew each director calls in |
| Meta | `skills/meta/reviewer.md`, `skills/meta/checkpoint-protocol.md`, `skills/meta/animation-runtime-selector.md`, `skills/meta/taste-direction.md` | Review, gates, runtime choice, taste profile |
| Schemas | `schemas/artifacts/*.schema.json` | Every artifact validates before checkpoint |
| Worked example | `tests/fixtures/film_company/bible.json`, `tests/fixtures/film_company/shot_specs.json` | What a filled bible and a shot list look like |
| Owner rules | `AGENT_GUIDE.md` (Mandatory Owner Rules, Rule Zero) and the Monebod operating skill | Non-negotiable |

## The Company

Department ids below are the ones this pipeline expects. `skills/studio/roster.yaml` is the
authority: load each department card from `skills/studio/departments/<id>.md` as the roster
lists it. If an id here is missing from the roster, use the roster entry whose role matches and
note the mapping in the stage's `decision_log` entry. A department never acts without its card
loaded in the stage it acts in.

| Department id | Owns |
|---|---|
| `executive_producer` | Order, gates, money, decision trail (you) |
| `strategy` | Audience, message, research, competitive landscape |
| `creative` | Concepts, campaign idea, taste profile |
| `writers_room` | Script, dialogue, VO, on-screen copy |
| `director` | Performance, coverage, the film's point of view |
| `casting` | Invented cast design, likeness safety, reference sheets |
| `cinematography` | Camera, lens, exposure, composition, light |
| `production_design` | Locations, sets, props and their states, palette |
| `wardrobe_makeup` | Wardrobe sets, hair, makeup, continuity of looks |
| `storyboard` | Frames for every shot (Nano Banana 3, free) |
| `script_supervisor` | Continuity: axis, screen direction, eyelines, prop state |
| `line_producer` | Budget lines, credits, ceilings, elections |
| `first_ad` | Schedule, call sheets, shot grouping |
| `generation_unit` | The camera crew: Google Flow and Runway MCP calls |
| `editorial` | Cut, pace, transitions, runtime |
| `sound` | Dialogue, foley, sfx, ambience, mix, loudness |
| `music` | Music source order, cues, hit points, licences |
| `vfx` | Cleanup, composites, Aleph edits |
| `color` | Grade, LUT, skin tones, color script |
| `titles` | Supers, captions, lower thirds, typography, safe areas |
| `post_supervisor` | Masters, cutdowns, platform versions, key art, packaging |
| `qc` | Technical and face checks on every delivered file |
| `marketing` | Publishing plan, captions, ads plan, schedule |
| `legal_clearance` | Likeness, brand and film imitation, claims, licences |

## Owner Rules (binding in every stage)

1. **Pipeline first.** Every stage reads its director skill before any work. No ad-hoc scripts
   calling tools directly.
2. **Rule Zero — elect every tool out loud.** Present the menu, free option first, with exact tool
   name, provider, model, cost and readiness. Record each election in `decision_log` with every
   option considered. A single-option election is a defect.
3. **Free first, then cost ask.** Stock, archive, motion graphics, FFmpeg, local TTS and
   Nano Banana 3 frames (0 credits) come first. Before the first paid call of a run, state the
   estimate in Flow credits, Runway credits and USD and get a yes.
4. **Paid calls: quote → human yes → record.** Every paid generation goes
   `prepare_flow_call` / `prepare_runway_call` (or `prepare_dual_generation_plan`) → the owner's
   explicit yes → `record_election` → the call, carrying its `election_id`. Never call
   `record_election` on your own.
5. **Dual provider.** AI image and video work uses BOTH Google Flow (`google-flow` MCP,
   `google_flow_image`, `google_flow_video`, `google_flow_studio`) and Runway MCP. Flow images
   are Nano Banana 3 (`nano3`) only. Flow video uses active models only (`omni-1.2-flash` 3-15 s,
   `veo-lite`, `veo-lite-lp`). Runway is reached through its MCP connector only; `runway_video`
   is never offered. Check `check_dual_provider_coverage` before the shoot.
6. **Face gate, always.** Every frame that may show a person goes through `run_face_gate`
   (or `face_gate_project`) before it is used. A failure is a rejected seed: re-seed, then adjust
   the prompt. Never retouch a broken face and call it a pass.
7. **Never delete media.** Rejected, superseded and failed takes move to `components/` beside the
   work. Never overwrite a take with its retake — version the filename.
8. **Provenance beside every clip.** Tool plus media id or job id, model, seed, prompt, election id.
9. **Latin digits only.** Every number in every output — Arabic lines, captions, supers, key art,
   ad copy, filenames — renders `0-9`. Pin `ar-KW-u-nu-latn` for any Arabic formatting.
10. **No imitation.** No real person's likeness or voice, no real brand's identity, no recreation
    of an existing film, ad or artist's style by name. Cast is invented, licensed or owner-supplied.
11. **No numbered feature slogans in ad or campaign copy.** Speak in outcomes. Genuine buyer
    facts (price, phone, times) are allowed when needed.
12. **Publishing and ad spend are the owner's press.** This pipeline prepares the plan, the
    files and the drafts. It never posts, never boosts, never creates a live ad.
13. **Workspace.** Every output gets an explicit path under `projects/<project-id>/`.

## Cumulative State

```
EP_STATE:
  pipeline: campaign-film
  project_id: <kebab-case>
  playbook: <selected>
  taste_profile: <from proposal_packet.production_plan.taste_profile>
  render_runtime: <locked at development>
  budget:
    flow_credits_ceiling: <production_bible.production.budget_flow_credits>
    runway_credits_ceiling: <production_bible.production.budget_runway_credits>
    usd_ceiling: <production_bible.production.budget_usd>
    flow_credits_spent: 0
    runway_credits_spent: 0
    usd_spent: 0
  elections: []            # election_id per paid line, from record_election
  cast_entities: {}        # cast_id -> @Character / flow_character_id
  artifacts:
    brief: null
    development: null
    bible: null
    script: null
    storyboard: null
    production_office: null
    shoot: null
    dailies: null
    edit: null
    sound: null
    compose: null
    deliverables: null
    qc: null
    publish: null
  revision_counts: {}
  issues_log: []
```

## Execution Protocol

1. **Initialize.** `init_project('<project-id>', title='<Title>', pipeline_type='campaign-film')`,
   then `python -m backlot open <project-id>` (if the board fails to open, carry on).
2. **Preflight.** Read the registry menu, `gflow_auth_status`, `gflow_get_credits`,
   `gflow_list_models`, and Runway `whoami` (all free). Offer only models those calls return.
3. **Run the stages serially**, in manifest order:
   `brief → development → bible → script → storyboard → production_office → shoot → dailies →
   edit → sound → compose → deliverables → qc → publish`.
4. **Each stage:** PREPARE (load inputs, director skill, department cards) → DIRECT (the director's
   workflow) → REVIEW (`skills/meta/reviewer.md` with the stage's `review_focus`, at most two
   rounds) → GATE (checkpoint; when `human_approval_default` is true write `awaiting_human`,
   present the summary, findings and spend snapshot, and **end your turn**).
5. **Send-backs.** A later stage may send work back to an earlier one (dailies → shoot for a
   re-shoot, qc → compose for a re-render). Each send-back is logged in `issues_log` with the
   shot ids and the reason. At most 3 send-backs per run, 3 revisions per stage.

## Cross-Stage Checks

```
After BRIEF:        one audience, one message, one CTA; deliverables named per platform
After DEVELOPMENT:  >= 3 concepts; render_runtime presented both ways and logged; music plan
                    resolved; dual-provider plan; owner approved
After BIBLE:        every cast member face-gated with a reference sheet and @Character;
                    look locks aspect, fps, lens, aperture, shutter, color script; budget ceilings set
After SCRIPT:       timing fits the target within 10 percent; every claim is a real buyer fact
After STORYBOARD:   every shot resolves to a full atomic spec (film_resolve_shots);
                    every shot has a free Nano Banana 3 frame; continuity_check has no blocker
After PRODUCTION_OFFICE: every paid line quoted and elected; totals within ceiling;
                    check_dual_provider_coverage passes
After SHOOT:        every shot has an accepted take with provenance; face gate passed;
                    rejects in components/; spend within the approved ceiling
After DAILIES:      continuity passed or every blocker re-shot
After EDIT:         runtime matches script; render_runtime unchanged
After SOUND:        loudness and true peak meet the bible; every cue licensed
After COMPOSE:      master probed; grade follows the color script; final_review passes
After DELIVERABLES: every bible deliverable exists; safe areas hold; key art made
After QC:           every file checked; all checks pass or fixed and re-checked
After PUBLISH:      every entry draft or pending_review; nothing posted, nothing spent
```

## Quality Gates Summary

| Gate | After stage | Owner approval | Fail action |
|------|-------------|----------------|-------------|
| G0 | brief | no | Revise |
| G1 | development | yes | Revise |
| G2 | bible | yes | Revise |
| G3 | script | yes | Revise |
| G4 | storyboard | yes | Revise |
| G5 | production_office | yes (budget, schedule, every paid election) | Revise |
| G6 | shoot | no (each paid call already elected) | Re-shoot |
| G7 | dailies | no | Send back to shoot |
| G8 | edit | yes | Revise |
| G9 | sound | no | Revise |
| G10 | compose | yes | Re-render or send back |
| G11 | deliverables | no | Revise |
| G12 | qc | yes | Send back to compose or deliverables |
| G13 | publish | yes | Revise |

## Execution Limits

| Limit | Value |
|-------|-------|
| Max revisions per stage | 3 |
| Max total send-backs | 3 |
| USD budget default | 0 (credits are budgeted in production_office) |
| Paid spend | Only lines elected at production_office; anything new is a new quote and a new yes |

The run spans several sessions: every gated stage ends the turn. Resume with
`checkpoint.get_next_stage()`.

## Common Pitfalls

- **Spending before the storyboard is locked.** Storyboard frames are free; video credits are not.
  Never generate video for a shot whose frame the owner has not seen.
- **Prompt-only consistency.** Cast and product consistency come from `@Character` entities and
  bible reference images, not from repeating adjectives.
- **Silent substitution.** A failed provider or model is a new election, never a quiet fallback.
- **Treating cutdowns as trims.** Each cutdown is re-edited to tell the story in its length.
- **Publishing on your own.** The plan is the deliverable; the post is the owner's press.
