# Render Director — Family Tree Pipeline

## When to Use

Look and names approved. Paint the prints at full quality.

```python
r = FamilyTreePrint().execute({"operation": "make", "project_dir": "projects/<id>", "family": "<name>",
    "who": ["men", "women", "everyone"], "size": {"men": "150x110", "everyone": "300x200"}})
r.data["checks"]         # {"pass": bool, "problems": [...]}
r.data["print_render"]   # the artifact, ready to save
```

Each sheet takes 5 to 7 minutes, two at a time. Run it in the background and keep other heavy work
off the machine.

`checks.pass` means that everyone on the list is on the sheet once, with the right name and
generation, nobody extra, nothing off the sheet, one page at the ordered size, fonts embedded, and
digits 0-9. False is a red gate: go back to the stage that owns the fault. `report.sheets[]` also
carries `warnings` (plates that touch, letters too small), `letterMm`, and `shortenedNames`; settle
the warnings or raise them with the user at review.

Save `print_render` exactly as returned. Checkpoint `render`.
