# Storyboard Director - Campaign Film Pipeline

## Purpose

Break the script into scenes and shots and direct **every shot to the atomic detail**: story,
camera, lens, composition, blocking, performance, light, atmosphere, design, VFX, sound, edit,
grade, text, generation route, continuity and QC. Then draw every shot as a storyboard frame with
Nano Banana 3 — free, 0 credits — so the owner sees the whole film before a single video credit
is spent. The output is `shot_specs`, the contract the office budgets, the shoot executes and the
edit cuts.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `director` — coverage, performance, the point of view of every shot.
- `cinematographer` — camera, lens, exposure, composition, light.
- `production-designer` — set dressing, props and their state per shot.
- `costume-designer` — wardrobe set per cast member per scene.
- `script-supervisor` — axis, screen direction, eyelines, prop state, matches.
- `sound-designer` and `composer` — dialogue, foley, sfx, ambience, music cues per shot.
- `editor` — transitions, cut points, pace per shot.
- `colorist` — per-shot grade notes against the color script.
- `motion-graphics-designer` — supers, captions, lower thirds, legal lines per shot.
- `vfx-supervisor` — needs, cleanup, composites per shot.
- `storyboard-artist` — the frames.
- `generation-operator` — the generation route and references per shot.

## Inputs

`script`, `production_bible` (required); `proposal_packet` (optional).
Schema: `schemas/artifacts/shot_specs.schema.json`. Worked example:
`tests/fixtures/film_company/shot_specs.json`.

## Inheritance — write once, resolve always

A field left unset on a shot is **inherited**, never guessed:

1. the shot's own value, else
2. the scene's `defaults` (any shot field, set once for every shot in the scene) and the scene's
   `wardrobe` map (`cast_id` → wardrobe set), `time_of_day`, `weather`, else
3. the bible: `look.default_lens_mm`, `look.default_aperture_f`, `look.default_shutter_angle`,
   `look.fps`, the location's `light_baseline` and `ambience`, the cast member's `appearance`,
   `voice` and `performance`, the prop's reference images.

Run the `film_resolve_shots` MCP tool on the draft: it returns every shot fully resolved and lists
any field still unset after inheritance. A shot is not done until its resolved spec has no gap.
Then run `film_compile_shots`: it turns each resolved shot into the exact Google Flow or Runway
request (operation, model, prompt, references, `@Character` ids, aspect, duration, seed) that the
production office will quote and the shoot will run. Both tools are backed by
`film_shot_compiler`.

## The atomic shot spec — every shot carries all of it

Scene level (`scenes[]`): `id`, `name`, `location_id` (must exist in the bible), `time_of_day`,
`weather`, `story_purpose`, `cast[]`, `wardrobe`, `defaults`.

Shot level (`shots[]`) — every top-level field, in this order:

- `id` — stable shot id (`s01`, `s02` ...), never renumbered after approval.
- `scene_id` — the scene it belongs to.
- `order` — position in the hero edit.
- `beat` — `hook`, `setup`, `problem`, `turn`, `reveal`, `proof`, `payoff`, `product`, `cta`,
  `brand_outro`, `montage` or `breath`; matches the script section and the color script.
- `priority` — `hero`, `support`, `cutaway`, `insert` or `end_card`. Hero shots get the budget.
- `story_purpose` — one sentence: why this shot exists. A shot without a purpose is cut.
- `duration_s` — seconds; the shots sum to `script.total_duration_seconds`.
- `description` — what the viewer sees, in one plain sentence.
- `camera` —
  - `shot_size` (`extreme_wide` ... `extreme_close_up`, `insert`, `over_the_shoulder`, `pov`,
    `two_shot`, `group`), `angle` (`eye_level`, `low`, `high`, `dutch`, `overhead`, `worms_eye`,
    `birds_eye`, `shoulder_level`, `hip_level`), `height` (`ground` ... `aerial`);
  - `movement`: `type` (`static`, `pan`, `tilt`, `dolly_in`, `dolly_out`, `truck_left`,
    `truck_right`, `pedestal_up`, `crane_up`, `handheld`, `steadicam`, `gimbal`, `orbit`,
    `push_in`, `pull_out`, `whip_pan`, `rack_focus`, `drone`, `dolly_zoom`, `tracking` ...),
    `speed` (`imperceptible`, `slow`, `medium`, `fast`, `snap`), `path`, `start`, `end`,
    `motivation`;
  - `lens_mm`, `aperture_f`, `focus` (`subject`, `rack_to`), `depth_of_field` (`shallow`,
    `medium`, `deep`), `shutter_angle`, `fps`, `iso`, `filtration`, `anamorphic`.
- `composition` — `rule` (`rule_of_thirds`, `centered`, `symmetry`, `leading_lines`,
  `negative_space`, `frame_within_frame`, `golden_ratio`, `diagonal`, `layered_depth`),
  `subject_position`, `headroom`, `lead_room`, `foreground`, `midground`, `background`,
  `screen_direction` (`left_to_right`, `right_to_left`, `toward_camera`, `away_from_camera`,
  `neutral`), `axis_side` (`A` or `B`).
- `blocking` — `characters[]`, each with `cast_id` (from the bible), `wardrobe_set`, `position`,
  `action`, `eyeline`, `emotion`, `micro_expression`, `intensity` (integer), `dialogue`, `hands`;
  plus `extras` and `animals`.
- `lighting` — `setup` (`high_key`, `low_key`, `natural`, `practical`, `silhouette`, `rembrandt`,
  `butterfly`, `split`, `loop`, `broad`, `short`, `chiaroscuro`, `overcast_soft`, `golden_hour`,
  `blue_hour`, `night_neon`); `key` (`direction`, `quality` `hard`/`soft`/`diffused`/`bounced`,
  `color_temp_k` in Kelvin, `intensity`); `fill_ratio` (e.g. `3:1`); `rim` (`on`,
  `color_temp_k`, `color`); `practicals[]`; `motivated_by`; `contrast`; `negative_fill`.
- `atmosphere` — `time_of_day`, `weather`, `haze` (`none`, `light`, `medium`, `heavy`),
  `particles`, `wind`, `season`.
- `production_design` — `set_dressing[]`, `props[]` each with `prop_id` (from the bible), `state`
  (one of the prop's bible states) and `in_hand_of` (a `cast_id`), `palette_override[]`,
  `signage_text` (Latin digits, invented names only).
- `vfx` — `needs[]`, `cleanup[]`, `composite`.
- `sound` — `dialogue`, `vo_line`, `ambience`, `foley[]`, `sfx[]` (each `cue` and `at_s`),
  `music_cue` (`cue_id`, `mood`, `hit_point_s`).
- `edit` — `transition_in` and `transition_out` (`cut`, `hard_cut`, `match_cut`, `graphic_match`,
  `j_cut`, `l_cut`, `dissolve`, `fade_in`, `fade_out`, `dip_to_black`, `whip`, `smash_cut`,
  `jump_cut`, `cross_cut`, `invisible_cut`, `none`), `cut_on` (`action`, `beat`, `look`, `sound`,
  `line`, `movement`, `stillness`), `pace` (`held`, `measured`, `brisk`, `rapid`), `speed_ramp`,
  `notes`.
- `grade` — `lut`, `look_note`, `exposure`, `saturation`, `temperature_shift`, checked against the
  bible color script for the shot's beat.
- `text` — `supertitle`, `caption`, `lower_third`, `legal`. Latin digits. No numbered feature
  slogans.
- `generation` — `route` (`flow_keyframe_then_i2v`, `flow_r2v`, `flow_t2v`, `flow_image_only`,
  `runway_gen45`, `runway_seedance`, `runway_aleph_edit`, `runway_multishot`, `stock_footage`,
  `archive`, `3d_render`, `motion_graphics`, `supplied_footage`), `model`, `keyframe` (the
  storyboard frame path), `end_frame`, `references[]` (`@Character` names and bible image paths),
  `seed`, `negative[]`, `election_id` (filled at production_office), `stock_query`.
- `animation` — only for a shot that is drawn or puppeteered inside the film: its lane and why, step (frames each
  drawing holds), plates, characters with poses, props, holds and silences. It takes the place of lens, aperture,
  shutter and Kelvin on that shot, and goes with the routes `puppet_rig`, `drawn_keys`, `generated_stepped`,
  `toon_3d`, `stop_motion` and `rotoscope`. Leave it out of a photographed shot.
- `continuity` — `follows` (the shot it cuts from), `matches[]` (what must match: wardrobe, prop
  state, hand, eyeline, light), `notes`.
- `qc` — `face_gate` (true on every shot that may show a person), `must_show[]`,
  `must_not_show[]`.

## Workflow

1. **Scenes.** Group script sections into scenes by location and time. Fill scene `defaults`
   for everything every shot in the scene shares (pace, light setup, haze, lens family).
2. **Coverage.** For each section, the `director` and `cinematographer` decide coverage: which
   sizes, which angles, where the hero frame is. Prefer fewer, stronger shots.
3. **Write every shot** with every field above, or leave it deliberately unset so it inherits.
   Free routes first: `stock_footage`, `archive`, `motion_graphics` and `supplied_footage`
   wherever they honestly serve; generated routes where only generation can.
4. **Continuity pass.** `script-supervisor` sets `axis_side`, `screen_direction`, `follows` and
   `matches` across every cut pair. Crossing the axis is allowed only with a motivated note.
5. **Resolve.** Run `film_resolve_shots`; fix every gap it lists.
6. **Check.** Run `continuity_check` on the resolved shot list; fix every blocker.
7. **Storyboard frames — free.** After the owner elects it, draw each shot's frame with
   `google_flow_image`, `nano3` (0 credits): `i2i` with up to 14 references — the cast sheets and
   `@Character` entities from `google_flow_studio`, the location plate, the prop references — and
   the compiled prompt for that shot. Save to `projects/<project-id>/assets/storyboard/<shot_id>_v<n>.png`
   and set `generation.keyframe`. Run `run_face_gate` on every frame with a person. Rejected
   frames move to `components/`. No video credit is spent in this stage.
8. **Compile.** Run `film_compile_shots`; every generated shot must come back with a request.
9. **Animatic (free).** Run `animatic` (`film_animatic` on MCP, `monebod film animatic <id>` on
   the CLI) with the scratch read as `audio_path`. Every shot holds for its own duration; drawn
   frames move the way the camera moves, undrawn shots show a slate card, and a band names the
   shot, size, lens, move, running time and next cut. It writes `renders/animatic.mp4`; an earlier
   one moves to `components/`. Show it to the owner with the shot sheet: pace is cheapest to fix
   here, before any video credit. Use `frame_sampler` to pull stills from any owner footage.

## Tools, In Order

1. `film_shot_compiler` via `film_resolve_shots` — resolve inheritance, list gaps.
2. `continuity_check` — axis, screen direction, wardrobe, prop state.
3. `google_flow_studio` — confirm `@Character` entities.
4. `google_flow_image` (`nano3`, `i2i`, up to 14 references) — storyboard frames, 0 credits.
5. `run_face_gate` — every frame with a person.
6. `film_shot_compiler` via `film_compile_shots` — exact Flow / Runway requests.
7. `animatic` — the storyboard on the scratch read, at the cut's timing, 0 credits.
8. `frame_sampler` — stills from owner footage when used.

## Self-Review Checklist

- [ ] Every shot has every top-level field set or deliberately inherited, and resolves with no gap.
- [ ] Every shot has a `story_purpose` and a `beat`; durations sum to the script.
- [ ] Every `cast_id`, `prop_id`, `location_id` and wardrobe set exists in the bible.
- [ ] Screen direction and axis hold across every cut, or the crossing is noted.
- [ ] Every person shot has `qc.face_gate: true`; every frame passed the face gate.
- [ ] Every shot has a `nano3` storyboard frame at 0 credits; no video credit spent.
- [ ] `film_compile_shots` returns a request for every generated shot.
- [ ] Text fields use Latin digits and carry no numbered slogans; no real brand on signage.

## Checkpoint

`human_approval_default: true`. Validate, review, checkpoint `awaiting_human`, present the
storyboard (every frame in order with its duration and route) — then end your turn.

## Hand-Off

`shot_specs` (resolved and compiled) goes to the production office director.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After review passes:
checkpoint with `status="awaiting_human"`, present the summary (the Backlot board renders
the artifact), and **END YOUR TURN**. Do not start the next stage in the same response.
Approval is per-gate — an earlier "go ahead" does not cover this gate.
