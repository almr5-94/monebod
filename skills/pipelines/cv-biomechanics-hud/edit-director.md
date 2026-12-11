# Edit Director — CV Biomechanics HUD Pipeline

## Goal

Compute Savitzky-Golay velocity, segment reps into phases (`idle -> dip -> press -> lockout -> lower`), and evaluate the 9-check 100-point rubric into `edit_decisions`.

## Deterministic Rubric Checks

- `dip`: torso vertical `<= 8°`, knee dip depth `118°..142°` (`-8` pts outside window).
- `lockout`: median elbow `>= 172°` (`-0.8` pts/deg deficit, min `-2`), arm vertical `<= 8°`, bar over midfoot `<= 4 cm`, low back arch `<= 15 mm`, lean-back `<= 7°`.
- `lower`: rack forearm `<= 12°`, lowering time `>= 0.45 s` (`-3` pts if uncontrolled drop).
- Verify clean lifts strictly outscore flawed lifts (`clean_score > flawed_score`).
