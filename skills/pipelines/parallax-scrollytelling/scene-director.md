# Scene Director — Parallax & Scrollytelling Pipeline

## Goal

Produce `scene_plan` (`scrollytelling_spec`) mapping every scroll beat (`0.00..1.00`) to registered `2560x1440` planes, camera lock prompts, and transition physics.

## Specifications

- Every scene specifies `L0_BACKDROP`, `L1_MIDGROUND`, `L2_TYPOGRAPHY`, `L3_HERO_PRODUCT`, and `L4_VIGNETTE` contents and parallax travel (`<= 7.5vh`).
- Anchor multi-scene product geometry with persistent Scene 01 `L3` `inlineData` reference and `"locked tripod camera"` prompt constraint to eliminate `minterpolate` double-edge ghosting.
- Define `svg_layering` card IDs (`<g id="card-...">`) for spec callouts in Stage 06.
