# Executive Producer - Cartoon Series Pipeline

## When To Use

The owner wants a cartoon **show**: something with a cast, a world and more than one episode. This pipeline runs once
per show and leaves everything the episodes will read. For one film use `campaign-film`; for one short animated piece
use `character-animation`.

Stability is **beta**. Say so when the owner picks it.

## Opening An Existing Show

Never ask the owner to retell the show. Call `cartoon_series_status` (MCP) or `monebod cartoon show status <show>`. It
answers from disk: who is in the show, what happened last, which rigs, plates, props, sounds and music exist, the
season, and the next stage.

## Where A Show Lives

| Path in `projects/<show>/` | Holds | Written by |
|---|---|---|
| `artifacts/` | `style_pack`, `series_bible`, `voice_cast`, `season_plan` | `cartoon_style_resolve`, `cartoon_series_save` |
| `library/` | `rigs/`, `plates/`, `props/`, `sounds/`, `music/`, `index.json` | `series_library` only |
| `ledger/ledger.jsonl` | what happened, one fact per line | `cartoon_series_add_facts`, `cartoon_series_make_canon` |

`projects/` is ignored by git. Scripts, rigs, voices and frames never enter the repo.

An episode is its own project, `projects/<show>-s01e01/`. `cartoon_series_link_episode` ties it to the show and pins the
pack, bible and voice cast it starts with. It reads them through `cartoon_series_episode_inputs`.

## Rules You Enforce

1. **Pins hold.** A changed bible does not reach a running episode. Moving an episode to the show's current versions
   takes the owner's reason (`move_reason`).
2. **The ledger only grows.** Correct a fact with a new one that carries `supersedes`. Facts are `proposed` until the
   episode's `compose` gate is approved; `approve_stage` then makes them `canon`.
3. **Nothing leaves the library.** Retire an item with a reason and it stays findable.
4. **One runtime per show**, chosen at `style_pack` and logged as `render_runtime_selection`.
5. **Tool choices are the owner's.** Present every option for a capability once per show, free ones included, and log
   the pick in `decision_log`.
6. **No paid call** without a quote, the owner's yes and an `election_id`.
7. **Original only.** No real person, brand, studio, artist or existing show in any prompt, name or file.

## Stage Order

`brief` → `style_pack` → `series_bible` → `cast_design` → `rig_library` → `voice_casting` → `season_plan` →
`pilot_test` → `publish`. The owner approves every stage except `brief` and `rig_library`. For each one: read its
director, do the work, run `skills/meta/reviewer.md` with the stage's `review_focus`, then checkpoint as
`skills/meta/checkpoint-protocol.md` says.

Start a show with `cartoon_series_create`, never `init_project`: it refuses to overwrite a project and makes the library
and ledger.

## Tools That Are Not Built Yet

Some directors list tools under **Not built yet**. If a stage needs one, tell the owner which one and what it blocks.
Do not replace it with another tool quietly.

## Sending Work Back

At most 3 revisions per stage and 3 send-backs per show. After that, show the owner what keeps failing and ask.
