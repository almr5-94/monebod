# Publish Director - Cartoon Series Pipeline

## Goal

Hand over the finished show setup. This stage posts nothing; posting is the owner's own press.

## Process

1. Run `series_library` `verify`. A missing or changed file is fixed before anything is packed.
2. Pack the pilot scene, the model sheets and a one-page show summary with `export_bundle`. Take the summary from
   `cartoon_series_status`.
3. Write one `publish_log` entry per file with `status` `draft`.
4. Tell the owner how episode 1 starts: a project of its own, linked with `cartoon_series_link_episode`.

Signed consent records and voice files stay in the show's folder and never go in the bundle.

## Checkpoint

Gated. Write `awaiting_human` with the bundle path and the summary. END YOUR TURN.
