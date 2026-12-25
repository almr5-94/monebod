# Series Bible Director - Cartoon Series Pipeline

## Goal

`series_bible`: what stays true for the whole show. It is approved once and then changes rarely.

## Process

1. **Engine first.** Write four sentences: where a new problem comes from, why the characters cannot walk away, why
   these characters make it worse, and what brings everything back to a place the next episode can start from. Join them
   into `engine`.
2. **Prove it.** Write 20 one-line episode ideas. Drop any that would work unchanged with a different cast. If fewer than
   20 remain, repair the engine or a character and write more. Show the owner the list with the bible.
3. **Characters.** `want` and `flaw` must say what the person does, not what they are like: "hides every letter that
   looks official", not "shy and funny". `silhouette` must tell each lead apart with the lights off. `speech` says how
   long their sentences are and what they never say.
4. **Places** exist because scenes happen there. `purpose` says which scenes.
5. **Continuity:** `reset` (each episode starts clean), `light` (relationships and jokes build up, injuries do not) or
   `serial` (everything builds up). Recommend `light` for comedy.
6. `style_pack.sha` is the sha256 from the style pack stage. `format.render_runtime` is the logged choice.
7. Save with `cartoon_series_save`. It refuses a pack version the show does not use, an id listed twice and a face profile
   that does not exist.

`design_ref` points at the place the lead's rig will have, `library/rigs/<cast id>/v1`.

## After Approval

A change is a proposal with a reason, shown to the owner. Episodes already linked keep the version they pinned.

## Checkpoint

Gated. Write `awaiting_human` with the logline, the engine, the cast in one line each and the 20 ideas. END YOUR TURN.
