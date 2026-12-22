# Bible Director - Campaign Film Pipeline

## Purpose

Write the production bible: the one shared truth every later department reads. Brand, story,
look, cast, locations, props, sound, deliverables, rules and budget ceilings are fixed here once,
so every shot can inherit them instead of re-describing them. Cast, location and prop reference
sheets are made here, free, with Nano Banana 3.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `director` — story, theme, tone, performance rules.
- `casting-director` — invented cast, appearance, voice, performance; likeness safety.
- `costume-designer` — wardrobe sets, hair, makeup, condition.
- `cinematographer` — look: aspect, fps, camera package, lenses, defaults, grain, contrast.
- `colorist` — palette and the beat-by-beat color script.
- `production-designer` — locations, light baselines, set dressing, props and their states.
- `sound-designer` and `composer` — sound palette, ambience bed, music direction, loudness targets.
- `motion-graphics-designer` — typography (display, body, Arabic) and Latin-digit pinning.
- `deliverables-manager` — masters, cutdowns, platforms, caption and dub languages.
- `producer` — Flow credit, Runway credit and USD ceilings.
- `legal-and-clearances` — every cast member, logo and reference is cleared.

## Inputs

`proposal_packet` (required); `brief`, `research_brief`, `decision_log` (optional).
Schema: `schemas/artifacts/production_bible.schema.json`. Worked example:
`tests/fixtures/film_company/bible.json`.

## Workflow

1. **Brand.** `brand.name`, `voice`, `values`, `logo_path` (owner file only), `palette[]` (`hex`),
   `typography` (`display`, `body`, `arabic`), `never[]`.
2. **Story.** `story.logline` (one sentence), `theme`, `audience`, `message`, `cta`, `tone[]`,
   `languages[]`, `method_references[]` (methods, never titles to copy).
3. **Look.** `look.aspect_ratio` and `look.fps` (required), `resolution`, `camera_package`
   (`body`, `sensor`, `lenses_mm[]`, `lens_family`, `filtration`, `anamorphic`), `film_emulation`,
   `grain`, `halation`, `contrast`, `lut`, `palette[]`, `color_script[]` (`beat`, `dominant`,
   `accent`, `mood` for every beat the script will use), `texture_keywords[]`,
   `default_lens_mm`, `default_aperture_f`, `default_shutter_angle`, `never[]`.
4. **Cast.** For every person on screen: `id`, `name`, `role`, `age_range`, `origin`
   (`invented`, `licensed_talent` or `owner_supplied` — never a real public figure), `appearance`
   (`face`, `hair`, `skin`, `build`, `height`, `distinguishing`, `makeup`), `wardrobe_sets[]`
   (`id`, `items`, `colors`, `condition`), `voice` (`provider_tool`, `voice_id`, `language`,
   `accent`, `pace_wpm`, `timbre`), `performance` (`energy`, `mannerisms`, `never`).
5. **Cast reference sheets (free).** For each cast member, after the owner elects it:
   `google_flow_image` with `nano3` `t2i` for a front, three-quarter and profile sheet on neutral
   ground (0 credits). Run `run_face_gate` on every sheet; a failure is re-seeded. Then create the
   Flow entity with `google_flow_studio` (`@Character` / `gflow_character_create`) from the passing
   sheets and store `flow_character_id`. Store sheet paths in `reference_images[]`. Rejected sheets
   move to `components/`.
6. **Locations.** `id`, `name`, `description`, `interior`, `times_of_day[]`, `light_baseline`
   (`key_direction`, `color_temp_k`, `quality`, `practicals`, `motivation`), `set_dressing[]`,
   `props[]`, `ambience`, `geography`, and a `nano3` location plate in `reference_images[]`.
7. **Props.** `id`, `name`, `description`, `hero`, `states[]` (every state the story needs, e.g.
   `closed`, `open`, `steaming`), `reference_images[]`. Owner product shots are the reference for
   any real product; use `bg_remove` and `image_crop` for clean cutouts.
8. **Sound.** `sound.palette[]`, `ambience_bed`, `music_direction` (`genre`, `bpm_min`, `bpm_max`,
   `instrumentation`, `mood_arc`, `vocals`, `source_order`), `voice_direction`,
   `loudness_target_lufs`, `true_peak_max_db`.
9. **Deliverables.** `deliverables.masters[]` (`aspect_ratio`, `resolution`, `fps`, `codec`),
   `cutdowns_seconds[]`, `platforms[]`, `caption_languages[]`, `dub_languages[]`.
10. **Rules.** `rules.must[]` and `rules.never[]` — include Latin digits only, no imitation, no
    numbered slogans, the face gate.
11. **Production.** `production.budget_flow_credits`, `budget_runway_credits`, `budget_usd`,
    `deadline`, `owner_approvals[]`.

## Tools, In Order

1. `frame_sampler` — pull reference stills from owner footage, if any. Free.
2. `google_flow_image` (`nano3`, `t2i` / `i2i` with up to 14 refs) — cast sheets, location plates,
   prop sheets. 0 credits; elected first.
3. `run_face_gate` — every image with a person.
4. `google_flow_studio` — `@Character` entities for cast consistency.
5. `bg_remove`, `image_crop` — prop cutouts and clean references.

## Self-Review Checklist

- [ ] Every cast member is invented, licensed or owner-supplied, has passing face-gated sheets and a `flow_character_id`.
- [ ] Look fixes aspect, fps, default lens, aperture, shutter angle and a color script beat for every story beat.
- [ ] Every location has a light baseline; every hero prop has every state it appears in.
- [ ] Deliverables list every master, cutdown, platform and caption language from the brief.
- [ ] Arabic typography is set and Latin digits are pinned (`ar-KW-u-nu-latn`).
- [ ] Budget ceilings are set in Flow credits, Runway credits and USD.

## Checkpoint

`human_approval_default: true`. Validate, review, checkpoint `awaiting_human`, present the cast
sheets, location plates, color script and ceilings — then end your turn.

## Hand-Off

`production_bible` goes to the script and storyboard directors. Every later artifact points back
to it (`shot_specs.bible`).

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After review passes:
checkpoint with `status="awaiting_human"`, present the summary (the Backlot board renders
the artifact), and **END YOUR TURN**. Do not start the next stage in the same response.
Approval is per-gate — an earlier "go ahead" does not cover this gate.
