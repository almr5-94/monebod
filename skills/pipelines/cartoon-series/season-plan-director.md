# Season Plan Director - Cartoon Series Pipeline

## Goal

`season_plan` for one season, and the ledger's starting facts.

## Process

1. Pick episodes from the ideas the owner liked. Each gets a `premise` that names who wants what and what stands in the
   way. List them in story order; the code (`s01e01`) is the story order.
2. For every episode list `assets_reused` (already in the library, or made for an earlier episode) and `assets_new`.
   `cartoon_series_save` refuses an asset, character, place or fact the show does not have.
3. Read `planned_reuse` in the result. From episode 2 each episode should meet the pack's `reuse_target`. If one does not,
   move its new places and props to another episode, or set it somewhere the show already has.
4. Put a new place or rig where its cost is spread. Episode 1 may carry more; two heavy episodes in a row may not.
5. Record what is true before the show starts with `cartoon_series_add_facts`, episode `s00e00`: who works where, who
   knows what, what is already broken. If an episode depends on a fact, put its id in `needs_facts`.
6. The artifact `continuity_ledger` is what `cartoon_series_facts` returns.

Approving this stage makes the `s00e00` facts canon.

## Checkpoint

Gated. Write `awaiting_human` with the season on one page: code, title, premise, new parts, reuse share. END YOUR TURN.
