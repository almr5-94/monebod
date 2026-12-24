---
name: family-tree-print
description: Turns a family's list (Excel, CSV, GEDCOM or a typed list, in Arabic or English) into a painted family tree for the wall - a natural round tree with the founder in the middle, a name plate for every person, an illuminated border and a title panel - as print-ready PDF files. Makes separate prints for the men, the women of the family, and everyone, checks every name against the list, and asks multiple-choice questions first. Use it whenever someone wants a family tree poster, a shajara, شجرة عائلة, مشجرة, a majlis or diwaniya wall tree, a tree of the daughters of a family, or a large print with every relative on it, even if they only send a family spreadsheet and say "make a nice tree". For other kinds of lineage chart (star map, interactive page, crystal, book, org chart) use lineage-chart-studio instead.
---

# Family tree print

One command reads the family's list, paints the tree and checks the result. Your part is the conversation: understand the family's list, ask the few questions that change the print, show a draft, and look at the pictures before anyone pays for printing.

`S` is this skill's folder. Work in a new folder beside the family's file, never inside `S`. Needs Python 3 with `numpy` and `Pillow` (`openpyxl` for Excel), Node 18+, and Chrome or Chromium (set `CHROME` if it is in an unusual place). Everything runs on this computer: no picture service, no credits, and the family's names go nowhere.

## 1. Read the list

```bash
python3 S/scripts/family_tree.py read "<file>" work/
```

If there is no file, offer to turn a list they paste into an outline (one name per line, children indented under the father). To show what it does, make an invented family: `python3 S/scripts/sample_family.py 200 sample.csv --lang ar`.

Tell the user in two or three plain sentences what is there: how many people and generations, how many men and women, who the tree starts from, and anything doubtful. Check these, because a mistake here is printed one metre wide:

- **Columns used.** A wrong guess is fixed with `--map father="Column name"` (roles: `id name parent father mother spouse sex birth death status`). Another Excel sheet: `--sheet`.
- **Starting points.** A family tree has one founder. Several usually means a father is missing from the list or spelled differently: ask.
- **Doubts.** `added from reference` for mothers is normal (wives rarely have a row). The same for a father means a missing row or a different spelling. `wife of two men` may be two women with one name; left as it is, she stands beside each husband. Show doubts in plain words, take the family's correction, fix a copy of their file and read it again. Never correct a family's record on a guess.

## 2. Ask

`work/facts.json` has `questions`, ready for the AskUserQuestion tool: who is on the tree, the size, the colours, the spelling, the title. The names and letter heights in them come from this family's list. The recommended size is the smallest that reads well from a metre away; when they say "big" or it is for a majlis or diwaniya wall, suggest 150 × 110 cm or more. Leave out what the user already said, and ask the rest in one round. Without a question tool, print them as a numbered list and wait.

| Answer | What to run |
|---|---|
| Men / Women of the family / Everyone | `--who men,women,everyone` (any of them) |
| Comfortable / one smaller / one larger / their own size | `--size recommended`, `smaller`, `larger`, `150x110`; for one sheet `--size women=120x85` |
| Living and deceased / branches / generations | leave out, `--colour branch`, `--colour generation` |
| One spelling | run `read` again with `--unify` |
| Family name / own words | `--family "السالم"`, or `--title "…"`, or `--title men="…" women="…"`. Made together with the men's sheet, the one with everyone is called «… الكبرى» ("The Great …") so the two can be told apart |

What each sheet holds: **men** is the line from father to son. **Women** is every woman born into the family; her fathers are joined in small on plain plates, wives from other families are left out. **Everyone** is the whole list, wives beside their husbands with first name and family name; a wife who is herself from the family stands in her father's branch and is named again beside her husband.

## 3. Draft, look, then print

```bash
python3 S/scripts/family_tree.py make work/ --family "السالم" --who men,women --draft
python3 S/scripts/family_tree.py make work/ --family "السالم" --who men,women
```

A draft takes about a minute a sheet; the layout and names are final, only the painting is coarse. The print takes 5 to 7 minutes a sheet and one to two gigabytes of memory, so run it in the background, two sheets at a time (`--at-once`).

After each run the command compares the picture with the list: everyone on it once, right name, right generation, nobody extra, nothing off the sheet. It exits with an error if anything is wrong. Then open every `-preview.png` yourself and look for names that touch, bare patches, a title that reads badly. Send the draft to the user and ask what to change before the print run.

| If | Then |
|---|---|
| `plates touch` in a draft or print | one size larger, or shorter names |
| Letters under 2 mm | tell the user before they pay; offer the larger size or a print per branch |
| They want another look | `references/look.md`: themes, plain frame, their own painted border, sibling order |

Earlier files are moved to `components/`, never overwritten.

## 4. Hand over

Give the PDF for the print shop and the preview picture for the family group, with the size, the height of the letters, and how many names were checked. Pass on: matte paper or canvas (gloss hides small letters), ask for a small colour proof first, and add 3 to 5 mm of background if the shop trims to the edge. Mention shortened wives' names and anyone the men's sheet had to leave out, by name; a family notices.

A family's list holds living people. Do not post it, the picture or names from it anywhere unless the user asks for that.
