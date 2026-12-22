# Compose Director - Campaign Film Pipeline

## Purpose

Finish the hero film: VFX cleanup, grade, titles, the mix laid in, and the master render. This is
the picture-and-sound finish, not a generic export. Output: `render_report` and `final_review`.

## Departments

Load each card from `skills/studio/departments/<id>.md` (ids as listed in `skills/studio/roster.yaml`):

- `vfx-supervisor` — cleanup and composites listed in `shot_specs` (`vfx.needs`, `cleanup`, `composite`).
- `colorist` — grade against the bible look and color script.
- `motion-graphics-designer` — supers, captions, lower thirds, end card, typography, safe areas.
- `deliverables-manager` — master spec and render.
- `qc-engineer` — the first technical probe.

## Inputs

`edit_decisions`, `mix_report`, `asset_manifest` (required); `shot_specs`, `production_bible`,
`proposal_packet` (optional). Schemas: `schemas/artifacts/render_report.schema.json`,
`schemas/artifacts/final_review.schema.json`.

## Runtime Routing (MANDATORY first step)

Read `edit_decisions.render_runtime` and compare it with
`proposal_packet.production_plan.render_runtime`:

- **`render_runtime="remotion"`** — video-led film in one React pass through `video_compose`.
- **`render_runtime="hyperframes"`** — kinetic titles, HTML/GSAP-led end cards and key-art motion
  through `hyperframes_compose`. See `skills/core/hyperframes.md`; `hyperframes check` must pass
  before render.
- **`render_runtime="ffmpeg"`** — plain concat with no composition.

A silent runtime swap is a CRITICAL governance violation. If the locked runtime fails, stop and
present the failure and the options to the owner. Pass `proposal_packet` to
`video_compose.execute()` so its `runtime_swap_detected` check runs.

## Workflow

1. **VFX.** For each shot with `vfx.cleanup` or `vfx.composite`: prefer local fixes; a Runway MCP
   Aleph edit or a Flow `video_edit` is a paid call — quote, owner yes, `record_election`, then
   run. The fixed take is a new version; the old one moves to `components/`.
2. **Grade.** `color_grade` per scene against `production_bible.look` (LUT, contrast, film
   emulation, grain) and each shot's `grade` notes and color-script beat. Skin tones hold across
   cuts.
3. **Titles.** Supers and captions in the bible typography, inside the safe area, Latin digits
   (`ar-KW-u-nu-latn` for any Arabic formatting). `subtitle_gen` for caption files. No numbered
   feature slogans on screen.
4. **Render.** `video_compose` (or `hyperframes_compose`) with the mix from `mix_report`;
   `video_stitch` / `video_trimmer` where needed; `ffmpeg_mastering` for the master encode to the
   bible master spec (`aspect_ratio`, `resolution`, `fps`, `codec`). `upscale` for stills; Flow
   video upscales (1080p / 4k) through `google_flow_video` are paid and elected first.
5. **Probe.** ffprobe the master: duration, resolution, fps, codec, audio codec; loudness matches
   `mix_report`.
6. **Final review.** Fill `final_review` (technical probe, visual spot-check, audio spot-check,
   promise preservation, subtitle check) and run `run_face_gate` on sampled frames with people.
   Only `status: pass` goes to the owner.

## Fields Filled

- `render_report`: `version`, `outputs[]` (`path`, `format`, `codec`, `audio_codec`,
  `resolution`, `fps`, `duration_seconds`, `file_size_bytes`, `platform_target`),
  `render_time_seconds`, `warnings`, `verification_notes`, `render_grammar`, `decision_log_ref`,
  `final_review_ref`.
- `final_review`: `version`, `output_path`, `status`, `checks` (`technical_probe`,
  `visual_spotcheck`, `audio_spotcheck`, `promise_preservation`, `subtitle_check`),
  `issues_found`, `recommended_action`.

## Tools, In Order

1. `color_grade` — grade.
2. `subtitle_gen` — caption files.
3. `video_compose` (required) or `hyperframes_compose` — composition per `render_runtime`.
4. `audio_mixer` — final lay-in if the mix needs a pass against picture.
5. `video_stitch`, `video_trimmer` — assembly helpers.
6. `ffmpeg_mastering` — master encode.
7. `upscale` / `google_flow_video` upscale (paid, elected) — only when the master needs it.

## Self-Review Checklist

- [ ] `render_runtime` matches the proposal.
- [ ] Every VFX need in `shot_specs` is done.
- [ ] Grade follows the color script; skin tones hold.
- [ ] Titles in safe area, bible typography, Latin digits, no numbered slogans.
- [ ] Master probed and matches the bible master spec.
- [ ] `final_review.status` is pass; face gate passed on sampled frames.

## Checkpoint

`human_approval_default: true`. Validate, review, checkpoint `awaiting_human`, present the master
with the probe and the final review — then end your turn.

## Hand-Off

`render_report` and the master go to the deliverables director.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After review passes:
checkpoint with `status="awaiting_human"`, present the summary (the Backlot board renders
the artifact), and **END YOUR TURN**. Do not start the next stage in the same response.
Approval is per-gate — an earlier "go ahead" does not cover this gate.
