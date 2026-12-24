# Asset Director — Family Tree Pipeline

## When to Use

After the look is approved. Record the painted pieces the print uses; make new ones only if the user
elected a tool for it.

## Bundled pieces (the usual case)

List the files in `.agents/skills/family-tree-print/assets/round/` that are in use (`paper`, `bark`,
`sprigs`, `tile`, `mid`, `corner`) with `source_tool: "family_tree_print"`, `type: "image"`,
`scene_id` = the sheet, `cost_usd: 0`. Nothing to generate.

## Pieces of their own

Shapes and sizes are in `.agents/skills/family-tree-print/references/look.md`. One piece first, shown
to the user, then the rest. Ask the image tool for ornament only: no letters, no names, no numbers.
Save to `assets/images/`, write `assets/art.json` naming them, and pass it to the tool as `art`. The
two ends of `tile` must meet without a seam: put two copies side by side and look. Rejected takes go
to `assets/images/components/`.

Checkpoint `assets`.
