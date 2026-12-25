# Rig Library Director - Cartoon Series Pipeline

## Goal

Every lead rig, main plate and recurring prop, stored once in the show's library so episodes reuse them.

## Process

1. **Look before you make.** `series_library` `find` by kind, state or head angle. An item that fits is used, not redrawn.
2. Build rigs with `svg_rig_builder` and `pose_library_builder` from the approved sheets. Render each joint at both limits
   with `character_rig_renderer`. A gap or a detached part goes back.
3. Build plates for each place in the bible and props in each state the bible lists. Check them with `style_gate`.
4. Add each one with `series_library` `add`:
   - `id`: the cast, place or prop id from the bible (`dana`, `plate-counter-day`, `umbrella-red`)
   - `kind`: `rig`, `plate`, `prop`, `sound` or `music`
   - `source`: the file, or the folder when a rig has several files
   - `licence`: required. `own work` for drawings made here
   - `states`, `head_angles`, `origin` (the tool and job), `note`
5. A new file under an existing id becomes its next version. A file already stored returns the item that has it, with
   `already_here`.
6. Finish with `verify` and `stats`.

## Artifacts

`rig_plan` and `pose_library` as the character pipeline writes them. In `asset_manifest`, a rig is type `animation` and a
plate or prop is type `image`, with `subtype` `rig`, `plate` or `prop`, `scene_id` `series`, and `path` the library path.

## Not built yet

- `background_plate_builder`: layered plates. Until then a plate is one image from the tool the owner picked.

## Checkpoint

No gate. Validate, review, write `completed`, and show the owner a contact sheet of the library.
