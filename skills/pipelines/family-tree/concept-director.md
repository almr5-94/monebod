# Concept Director — Family Tree Pipeline

## When to Use

After the names are confirmed. Show the user their own tree and agree the look.

## Drafts

```python
FamilyTreePrint().execute({"operation": "make", "project_dir": "projects/<id>", "family": "<name>",
    "who": ["men"], "size": {"men": "150x110"}, "draft": True})
```

A draft takes about a minute and is final in layout and names; only the painting is coarse. Draft at
least two real choices for the main sheet, for example:

- parchment and lapis border, plates coloured by living and deceased
- the same tree with plates coloured by branch (`colour: "branch"`)
- another theme (`theme: "botanical"`, `"museum"`, `"walnut"`)

Each `make` moves the earlier draft into `renders/drafts/components/`; pick the pictures up there.
Open them yourself first, then send them to the user.

## Painted pieces

The bundled paper, border, bark and leaves are free and lead the menu. If the user wants their own,
present the menu in `skills/meta/print-production.md`, get the election, and log it
(`category: provider_selection`, `subject: "Image source"`) with every option offered.

## Output

`studio_proposal` with the drafts as `concept_options` (`image_strategy: "mixed"`), `tool_plan`
naming `family_tree_print`, and a `cost_estimate` of 0 unless a paid tool was elected.
`decision_log` gets a `concept_selection` entry. Checkpoint `concept` as `awaiting_human`.
