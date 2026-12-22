# Deliverables Director - Campaign Film Pipeline

## Purpose

Make the whole campaign from the approved master: every cutdown, every platform version, caption
versions, and key art. Each cutdown is re-edited to tell the story in its length — not a trim of
the first N seconds. Output: `deliverables_plan` plus the files.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `deliverables-manager` — the deliverables matrix and every encode.
- `trailer-editor` — cutdown edits.
- `motion-graphics-designer` — safe areas, captions, end cards per platform.
- `key-art-designer` — key art, with `creative-director` signing it off.
- `distribution-and-ads` — platform specs and what each version must carry.

## Inputs

`render_report`, `production_bible` (required); `edit_decisions`, `shot_specs`, `mix_report`
(optional). Schema: `schemas/artifacts/deliverables_plan.schema.json`.

## Workflow

1. **Matrix.** Run `deliverables_planner` on the bible `deliverables` (masters, `cutdowns_seconds`,
   `platforms`, `caption_languages`, `dub_languages`) and the hero `edit_decisions`: one entry per
   file with `id`, `platform`, `aspect_ratio`, duration, shots kept, trims, reframes and safe
   areas.
2. **Cutdowns.** For each length, pick the shots from `script.metadata.cutdown_keepers`, re-cut with
   `video_trimmer` and `video_compose`, and always end on the call to action.
3. **Reframes.** `auto_reframe` for 9:16, 1:1 and 4:5 from the 16:9 master (or the reverse). Check
   that the subject and every line of text stay inside the platform safe area; re-place titles
   rather than cropping them.
4. **Captions.** `subtitle_gen` per caption language; burned or sidecar per platform. Latin digits
   in every language.
5. **Encode.** `ffmpeg_mastering` to each platform's codec, bitrate and loudness.
6. **Key art.** From hero frames: pull stills, extend or recompose with `google_flow_image`
   (`nano3`, `i2i` with the hero frame and cast references; 0 credits, elected first), crop per
   size with `image_crop`, set the title and CTA in the bible typography with `page_render`. Face
   gate every person. No numbered feature slogans; outcomes only.
7. **Bundle.** `export_bundle` collects every file with the plan.

## Fields Filled

`deliverables_plan`: `version`, `deliverables[]` — each with `id`, `platform`, `aspect_ratio`, and
`duration_s`, `path`, `source` (master or cutdown), `shots`, `trims`, `reframe`, `safe_area`,
`captions`, `codec`, `loudness_lufs`; `metadata.key_art[]` (path, size, source frame),
`metadata.bundle_path`.

## Tools, In Order

1. `deliverables_planner` — the matrix.
2. `video_trimmer`, `video_compose` — cutdowns.
3. `auto_reframe` — aspect versions.
4. `subtitle_gen` — captions.
5. `ffmpeg_mastering` — platform encodes.
6. `google_flow_image` (`nano3`), `image_crop`, `page_render` — key art.
7. `run_face_gate` — every still or frame with a person.
8. `export_bundle` — package.

## Self-Review Checklist

- [ ] Every bible deliverable has an entry and a file.
- [ ] Every cutdown tells the story and ends on the CTA.
- [ ] Every reframe keeps subject and text in the safe area.
- [ ] Captions in every caption language, Latin digits.
- [ ] Key art from hero frames, bible typography, face-gated, no numbered slogans.

## Checkpoint

`human_approval_default: false`. Validate, review, checkpoint `completed`; the owner sees every
file at the QC gate.

## Hand-Off

`deliverables_plan` and the files go to the QC director.
