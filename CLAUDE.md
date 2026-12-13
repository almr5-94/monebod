# Monebod

**MANDATORY: Read [`AGENT_GUIDE.md`](AGENT_GUIDE.md) before responding to ANY user message.**

Do not act on the user's request until you have read AGENT_GUIDE.md.
It contains routing rules that determine your first action based on what the user asked.
Skipping it WILL cause you to take the wrong action.

There are no instructions in this file. All instructions are in AGENT_GUIDE.md.

## Quick map (pointers only — the rules are in AGENT_GUIDE.md)

- Print studio and Maison: `AGENT_GUIDE.md` → "Print Studio" and "Editorial art stack and Maison"; `maison/README.md`.
- Controls: MCP server `monebod` (`.mcp.json`) and the `monebod` / `mb` CLI (`bin/monebod`) both call `lib/studio_api.py`.
- Images and video: free sources first, then the Runway MCP connector only, after the user elects the call.
- Gates before export: anti-AI-tells (`monebod qa`), face gate, Maison critique, brand_lint.
- New here? `START_HERE.md`.

## Owner rules added 2026-11-25 (same text as the global rule book)

### AI behaviour is governed by the model's own instructions, never by code rules
**Code rules are prohibited for anything an AI model says or does inside a product** (owner order 2026-11-25, after Sard's code checks overruled the model on 27 of 45 turns in one office in one day). This applies to Sard and to every other product that has an AI agent in it.
1. **Rules live in the agent's instructions.** A rule about what the agent should say or do is written in its role card or playbook, in plain words, with the reason. It is never written as a code check, a word list, a regex or a classifier gate.
2. **Code may stop only six things:** sending to a person who never wrote to the office and whom no lawyer or owner named; money moving; one office's data reaching another office, or one client's data reaching another client inside the same office (enforced on what the tools can read for that person, never on what the model says); deleting or anything that cannot be undone; spend and rate caps; a document Sard drafted leaving the office before a lawyer released it (checked by a release mark, never by reading the words).
3. **A stop tells the truth.** When one of those six stops an action, the model is given the real reason in plain words and tries again, or asks the human in its own words. No fixed sentence is ever sent in its place.
4. **A reviewing model is not a gate.** A second model may review only the six items in point 2 and legal advice reaching a client. It sees everything the acting model saw. It can only send a note back for one rewrite. If it is slow, fails or is unsure, the reply goes out. It never holds a reply on its own.
5. **The human's own typed instruction is the approval for that instruction.** Never ask someone to approve what they just ordered.
6. **No fixed sentence is sent as a whole message.** The product's model writes its own words to lawyers and clients every time. Approved wording is guidance and examples in the role card, never a replacement for the model's reply. Coding sessions still do not type product Arabic into code to be sent.
7. **Every existing rule is counted.** For each code rule still alive, count daily per office how many times it overruled the model. A rule that fires on more than a small share of turns is removed, not patched.
8. **Adding a rule requires removing one.** When fixing a bad reply, fix the instructions or the information the model was given. Do not add a check, and delete the test that locks a removed rule in the same change.
A project file may not relax this rule.

### A finished worktree is deleted at once
**Any worktree or clone whose work is fully committed, pushed and deployed is deleted immediately, in the same turn** (owner order 2026-11-25: sessions were leaving hundreds of copies behind).
- Before deleting, prove all three: `git status --porcelain` is empty; its HEAD is contained in the pushed main branch (`git branch -r --contains HEAD`); and the deploy that carries it is live.
- Delete with `git worktree remove <path>` (a plain clone: remove the folder), then `git worktree prune`. Say in the Proof line that it is gone.
- Delete only a worktree you created, or one that passes all three checks. Never delete a worktree with uncommitted changes, unpushed commits or a running agent, and never one holding generated media that exists nowhere else.
- Deploy clones (`deploy-clean*`) follow the same rule once their deploy is live and verified.
A project file may not relax this rule.

### A failing test is never fixed by adding a rule
**When a test fails, never add a rule, a check, a registry row, a word list, an exception or a switch to the product just to make it pass** (owner order 2026-11-25, after 42 "clear the red tests" commits in one week, 18 of which added rows or guards to the product).
1. **Decide first which one is wrong: the product or the test.** A red test is a question, not an order.
2. **The test is wrong when the thing it checks is no longer wanted**: a removed rule, old wording, a retired feature, a switch path that no longer exists, a "every new piece must be registered in list X" guard that blocks correct work. Then the test is deleted in the same change. Never keep it alive by bending the product around it.
3. **The product is wrong when it truly breaks a job the product must do**, or one of the six hard stops (messaging a stranger, money, one office's or one client's data reaching another, deleting, spend caps, a document leaving before a lawyer released it). Then fix the product. Never delete that test.
4. **A test that is switched off in code is deleted, not kept** (`it.skip`, `it.todo`, `xit`). A test that never runs protects nothing.
5. **Use the tool, not hand edits:** `python3 ~/.claude/tools/retire-tests.py scan <repo>` lists candidates; `retire <repo> <test-file> [--case "<title>"] --reason "<why>"` removes one file or one test; `retire-skipped <repo> --reason "<why>"` removes every switched-off test. It refuses anything that is not a test file, and never deletes a test only because it fails.
6. **Prove nothing real was lost:** count the passing tests in the touched files before and after; the number must be the same. Put a `Retired-test: <path> -- <why>` line in the commit message.
A project file may not relax this rule.

### No numbered feature/architecture slogans in websites, brands, or ads (owner order 2026-12-13)
Never mention internal architecture counts or numbered feature lists (such as «المكاتب الستة», «ستة حواجز برمجية», «11 خطوة», «3 أجهزة», or numbered `1. / 2. / 3.` tabs) when building a website, building a brand, or creating an ad. Speak strictly in outcomes and editorial authority. Genuine commercial buyer facts (price, phone, schedule times, verified corpus totals) stay allowed where directly useful.
A project file may not relax this rule.
