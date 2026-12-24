# Brief Director — Family Tree Pipeline

## When to Use

First stage. Read the family's list, then turn the request into a `print_brief` the user confirms.

## Read before asking

```python
from tools.graphics.family_tree_print import FamilyTreePrint
r = FamilyTreePrint().execute({"operation": "read", "project_dir": "projects/<id>", "file": "<the family's list>"})
r.data["summary"]              # what the list holds, in plain words
r.data["facts"]["questions"]   # the questions to ask, already filled with this family's numbers
```

No list yet? Ask for one, or type what the user dictates into an outline: one name per line, children
indented under the father. A wrong column is fixed with `columns={"father": "<column name>"}`.

## Ask

Ask the questions the tool returns, in one message, leaving out what the user already said: who is
on the tree (each choice is its own print), size, colours, spelling, title.

## Output

`print_brief` with:

- `kind: "poster"`, one entry in `formats[]` per print, named `men`, `women` or `everyone`, with
  `width_mm` and `height_mm`
- `mandatory_copy`: the title, letter for letter
- `languages[]`: `ar` (`rtl`) or `en`, following the names
- `user_assets`: the family's list
- `delivery`: `pdf_print` and `png`
- `success_criteria`: every name on the list appears once, spelled as the family confirmed it

Present it as a short plain summary. Checkpoint `brief` as `awaiting_human`.
