---
name: google-flow
description: |
  How Google Flow works when Monebod drives it through `gflow-cli` and the `google-flow` MCP: Nano Banana 3 stills
  (t2i, 14-reference i2i, RGBA layers, layered SVG, 2k/4k upscale), Omni 1.2 Flash and Veo 3.1 Lite video (t2v,
  start+end-frame i2v, reference-to-video, edit, extend, chain, 1080p/4k upscale), @Character identities,
  Agent-Mode instruction cards, movie.toml scenes, TTS, and credit-free assemble/transcribe/captions. Read before
  writing any Flow prompt or calling google_flow_image, google_flow_video, google_flow_studio or a gflow_* MCP tool.
allowed-tools: Bash, Read, Write
---

# Google Flow — the technology (Layer 3)

Monebod's own conventions for Flow (the dual-provider pairing with the Runway MCP, elections, provenance) live in
`skills/core/google-flow.md`. This file is how the technology behaves, so prompts and parameters land first time.

## Models and their limits

| Need | Model | Limits that matter |
|---|---|---|
| Any still | Nano Banana 3 (`nano3`, wire `BELUGA_THINKING_MED`) — the only image model Monebod allows | `count` 1-4; 14 aspects (`16:9 9:16 1:1 4:3 3:4 8:1 4:1 21:9 3:2 5:4 1:8 1:4 2:3 4:5`); i2i up to 14 references; `thinking_level` low/medium/high; 0 credits |
| Video, best control | `omni-1.2-flash` | 3-15 s whole seconds; 360p/720p; i2v with start frame (+ end frame up to 10 s); reference-to-video up to 7 refs or @Characters; edit with up to 5 refs |
| Video, cheapest, native audio | `veo-lite` / `veo-lite-lp` | 4, 6 or 8 s; reference-to-video up to 3 refs; renders speech, foley and ambience from the prompt |
| Retired — never | `omni-flash`, `veo-fast`, `veo-quality` | removed 2026-12-07 |

Video aspects are `16:9` and `9:16` only. Make other masters (4:5, 1:1, 2.39:1) by generating the nearer of the two
and cropping in finishing. Upscale an approved take to 1080p for 0 credits, or 4k on an Ultra plan.

## How a shot is best made

1. **Keyframe first.** Generate the start frame as a Nano Banana 3 still (free), with the cast's reference sheet,
   the location plate and the hero prop as i2i references. Approve the frame before any video credit is spent.
2. **Animate the approved frame** with i2v. Give an end frame when the shot must land on an exact composition
   (product reveals, match cuts). Without an end frame the model invents the ending.
3. **Reference-to-video** when identity across many angles matters more than one exact composition: pass the
   @Character plus up to 6 more references on Omni (2 more on Veo Lite).
4. **Extend** (3-10 s per link, motion and audio carried over) instead of asking one generation for a long shot.
   `video chain` seeds each link from the last frame of the one before.
5. **Edit** a take (Omni, up to 5 refs) to fix one element rather than regenerating the whole shot.

## Prompting

- One shot per prompt, written as the camera sees it. Order that works: shot size and angle, lens and aperture,
  subject and action, composition, setting and props (with their state), light (direction, quality, colour
  temperature, contrast), atmosphere, film look. Monebod's shot compiler (`film_shot_compiler`) writes them in
  exactly this order from the atomic shot sheet.
- Name real physical light: "key from frame right, soft, 3800K, 3:1 key to fill", not "nice lighting".
- Lens words change the image: focal length (24mm stretches space, 85-100mm compresses and flatters), f-stop and
  depth of field, diffusion filters, anamorphic. Camera bodies and film stocks set texture and colour response.
- Video prompts lead with the camera move and its speed, then the action over time. Keep the wardrobe, props and
  light "exactly as in the start frame" so the model does not redesign them.
- Veo Lite renders sound: describe the foley and ambience, quote a short spoken line, and say "no music" when the
  score is added in the edit.
- Faces: ask for two natural eyes with visible pupils and correct hands; still check every frame with the face gate.
- Never ask for on-screen text. Titles and captions are set in finishing, where they stay sharp and editable.
- Never name a real person, a protected brand or a living artist's style; `prepare_flow_call` lints prompts.

## Consistency tools

- `@Character` entities (`gflow_character_create` from local reference images, 0 credits) keep a face and
  wardrobe across stills and video; tag `@Name` in the prompt and pass the id in `character_ids`.
- Agent-Mode instruction cards (`gflow_instructions_add` / `apply`) attach the bible's look and never-list to the
  Flow project so every generation inherits them.
- Seeds: log the seed of every approved take; a rejected face is a new seed, not a retouch.

## Credits and safety

- Read `gflow_auth_status`, `gflow_get_credits` and `gflow_list_models` first (0 credits).
- Stills, layers, SVG, 1080p upscale, assemble, transcribe and captions cost 0 Flow credits; video generation,
  edit, extend and 4k upscale cost credits (see `config/google_flow_costs.yaml`).
- Pass `max_credits` on every paid call so a mistaken request cannot overspend.
- Download every result into `projects/<id>/assets/` and record the Flow media id beside the file; recover lost
  media with `gflow_download_media`.
