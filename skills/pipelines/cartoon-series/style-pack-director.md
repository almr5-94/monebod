# Style Pack Director - Cartoon Series Pipeline

## Goal

One strict `style_pack` for the show, and one render runtime, both picked by the owner from things they have seen.

## Process

1. `cartoon_style_packs` lists the packs. Choose at least 3 that suit the brief and are truly different from each other.
2. Show each as frames of the same moment, not as words. Run every frame through `style_gate`. A result marked
   incomplete is not a pass.
3. Before making a frame, present every image tool available (`image_selector` lists them, local ones included) and wait
   for the owner's pick. Images made with Google Flow need a quote and a yes first.
4. Write the owner's changes as overrides (`key`, `value`, `who`, `at`, `why`) and save with
   `cartoon_style_resolve` and `project_id` set to the show. It returns the sha256 the bible must carry.
5. Choose the runtime.

## Render Runtime

Read `skills/meta/animation-runtime-selector.md`. Ask `video_compose` which engines this machine has, then present both
`remotion` and `hyperframes` to the owner, each with one line on what it gives this show and one on what it costs. Name
`ffmpeg` as well when the pack needs only cuts of finished frames. Recommend one and wait.

Log the answer in `decision_log` with category `render_runtime_selection` and every runtime in `options_considered`,
including why the others were not taken. It becomes `format.render_runtime` in the bible. Every episode uses it; nobody
switches it later without a new decision by the owner.

## Checkpoint

Gated. Write `awaiting_human` with the frames, the pack's name and sha256, and the runtime question. END YOUR TURN.
