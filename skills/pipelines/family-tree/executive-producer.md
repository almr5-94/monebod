# Executive Producer — Family Tree Pipeline

## When to Use

You run the `family-tree` pipeline: a painted family tree for the wall, printed from the family's
own list. Read `.agents/skills/family-tree-print/SKILL.md` first (what the sheets are, what the
doubts mean), then `skills/meta/print-production.md` for the shared print rules.

## The run

```
brief -> records -> concept -> assets -> render -> review -> publish
```

| Stage | Director | Artifact | Human gate |
|-------|----------|----------|-----------|
| brief | brief-director | `print_brief` | yes |
| records | records-director | `family_records` | yes — the family confirms the names |
| concept | concept-director | `studio_proposal`, `decision_log` | yes — drafts of their own tree |
| assets | asset-director | `asset_manifest` | no |
| render | render-director | `print_render` | no (checks must pass) |
| review | review-director | `print_review` | yes — the user sees the prints |
| publish | publish-director | `publish_log` | yes |

Start: `init_project('<id>', title='<Title>', pipeline_type='family-tree')`, then
`python -m backlot open <id>` (best effort). Resume with `checkpoint.get_next_stage()`.

Everything is made by one tool, `family_tree_print` (`tools/graphics/family_tree_print.py`): free,
local, no picture service. A paid tool enters only if the user wants a border or paper painted
specially, and then it is elected like any other.

## Choosing this pipeline

- A family tree for a wall, from a list of names → **family-tree**.
- A book, a star map, an interactive page or a staff chart → the `lineage-chart-studio` skill.
- A poster about a family with a few names and photos → **image-studio**.

## The family's names

A family's list holds living people. It stays in `projects/<id>/` (never committed) and on this
machine: never put names from it in a prompt, a search, a commit or a post. For demonstrations use
`.agents/skills/family-tree-print/scripts/sample_family.py`.

## Send-backs

- A name is wrong or someone is missing → back to records: fix the copy of the list, read it again,
  render again. Never correct the picture by hand; the next render would lose it.
- Letters too small or plates touching → back to brief for a larger sheet.
- The look is wrong → back to concept.
