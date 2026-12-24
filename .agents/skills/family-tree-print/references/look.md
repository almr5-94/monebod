# Look and settings

## From the command

| Option | What it does |
|---|---|
| `--theme` | `manuscript` (parchment, blue and gold; the default and the best tested). Also `botanical`, `museum`, `walnut`, `ink`, `pearl`, `desert`. Dark themes use a lot of ink and show fingerprints |
| `--colour` | `living`, `branch`, `generation`, `sex`, `kin` (men, women, wives, deceased; the default when everyone is on the sheet) |
| `--font` | `naskh` (Noto Naskh Arabic, clearest in small letters) or `amiri` (classical book hand) |
| `--lang` | `ar` or `en` for the small labels, when the guess from the names is wrong |
| `--keep-order` | brothers and sisters in the order of the list; without it they sit where they fit best when most birth years are missing |
| `--detail` | painted dots per unit; leave it out for print, `1.5` is what a draft uses |
| `--art art.json` | the user's own painted pieces, see below |

## Finer settings

`make` writes its settings itself. For something it has no option for, write the two files and use the engine directly:

```bash
node S/scripts/studio.mjs build model.json spec.json out/
```

`spec.json` takes `"frame": "plain"` (gold lines in place of the painted border), `"generationLabels": false`, `"legend": false`, `"palette": ["#…"]`. Then run `family_tree.py check work/family.json out/<file>.svg men` on the result.

## Own painted pieces

`art.json` names any of these; what is left out comes from the bundled set. Paths start from the file.

```json
{"paper": {"file": "paper.jpg", "w": 2720, "h": 1530}, "tile": {"file": "tile.jpg", "w": 1600, "h": 300}, "mid": {"file": "mid.jpg", "w": 2400, "h": 300}, "corner": {"file": "corner.jpg", "w": 900, "h": 900}}
```

`paper` fills the sheet. `tile` is a repeat of the border lying flat, and its two ends must match. `mid` is a longer centre piece of the same height. `corner` is a square. `bark` and `sprigs` (leaf sprays on plain white) can be replaced too. Painted pieces hold no lettering: names and title are always set in real type.
