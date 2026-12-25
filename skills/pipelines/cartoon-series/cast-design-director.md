# Cast Design Director - Cartoon Series Pipeline

## Goal

`character_design` and a model sheet for every lead, in the show's own style.

## Process

1. Draft each character with `character_spec_generator` from the bible's `silhouette`, `face_profile` and `costumes`. Use
   the bible's cast ids unchanged.
2. Present every image tool, free and local ones included (`image_selector`, `google_flow_image`, `qwen_image_local`),
   and wait for the owner's pick. Log it. Flow needs a quote and a yes first.
3. Make a model sheet per lead: every head angle the pack lists, the main expressions, the costumes. Cut backgrounds with
   `bg_remove`.
4. Fill each lead in solid black and put them side by side. If two could be confused, change the drawing.
5. Check each sheet with `style_gate` and `run_face_gate` with the character's `face_profile`. A failed sheet is redrawn;
   the old one moves to `components/`.

## Checkpoint

Gated. Write `awaiting_human` with the sheets, the black silhouettes and the gate results. END YOUR TURN.
