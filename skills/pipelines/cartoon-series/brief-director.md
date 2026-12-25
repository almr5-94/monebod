# Brief Director - Cartoon Series Pipeline

## Goal

Turn the owner's idea into a `brief` that says what the show is, who watches it, how long an episode runs and in which
languages.

## Process

1. Restate the idea in one paragraph. Ask only for what blocks the brief: audience age, languages, episode length.
   State an assumption for anything else and mark it as one.
2. If the owner gives a reference clip, read it with `scene_detect` and `frame_sampler`. Take pace, shot length and
   structure from it. Never take its characters, names, drawings or jokes. The clip stays out of the repo.
3. Check the idea is the owner's own. A request to remake an existing show becomes a new world with the same mood.
4. Create the show: `cartoon_series_create` with a short id such as `night-kiosk`. Episodes are named after it, so agree
   on it now.

## Fields

`brief`: `title`, `hook` (the show in one line), `key_points`, `tone`, `style` (words only; the pack comes next),
`target_audience`, `target_platform`, `target_duration_seconds` (one episode), `metadata.languages`,
`metadata.age_band`, `metadata.episodes_per_season`, `metadata.never` (what the show never does).

## Checkpoint

No gate. Validate, review, write `completed`, and show the owner the paragraph so a wrong assumption is caught here.
