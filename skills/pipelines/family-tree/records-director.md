# Records Director — Family Tree Pipeline

## When to Use

After the brief. Settle every doubt in the family's list, because a wrong name is found on the wall
by the person it belongs to. Produce `family_records`.

## What to raise

From `records/facts.json`:

| Fact | Ask |
|---|---|
| `startCount` above 1 | "The tree starts from these people. Is one of them missing a father in the list?" |
| `doubts.added_from_reference` naming a father | A father is named who has no row: missing row, or another spelling? For mothers this is normal, not a doubt |
| `doubts.wife_of_two_men` | One woman, or two with the same name? |
| `doubts.ambiguous_name`, `ancestor_loop`, `duplicate_id` | Who is meant? |
| `spellings` | Unify, or keep as written (`unify_spelling: true` on `read`) |
| `menThroughMotherOnly` | They cannot stand on the men's sheet; does the family want them named elsewhere? |

Never answer for the family and never guess a parent. Copy their file to `projects/<id>/records/`,
put the corrections in the copy, and run `read` on it again until nothing new comes up. The original
stays as it was sent.

## Output

`family_records` (`schemas/artifacts/family_records.schema.json`): counts from `facts`, and one
entry in `doubts[]` for each question with the family's answer. "Leave it as it is" is an answer.
Checkpoint `records` as `awaiting_human`.
