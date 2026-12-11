# Monebod — Start Here

**Monebod** is an agent-orchestrated omnimedia, 3D, interactive web, print, and mobile app production system spanning **30 declarative pipelines**, **7 Master Guide technical stacks**, and **20+ studio workbench capabilities**. You can drive Monebod three ways, and all of them share the same `lib/studio_api.py` contracts, artifacts, and `decision_log.json` audit trail:

| Surface | Best for | How |
|---|---|---|
| **AI Agent + `monebod` MCP server** (Claude Code, Claude Desktop, Cursor, Codex, Copilot) | End-to-end orchestration: *"make a 12-page issue about water"* or *"build a bilingual RTL product site"* | `mcp_server/monebod_mcp.py` (`python -m mcp_server.monebod_mcp`) registered in `.mcp.json` |
| **`monebod` CLI** | Running a single stage, sourcing assets, QA, or Maison commands from a terminal | `monebod --help` / `bin/monebod --help` |
| **Monebod Studio (`:4750`)** | Live production board, NanoBanana Lab, 3D & Relight, Print QA, App Simulator | `python -m backlot open` or `python -m backlot serve --port 4750` (`http://127.0.0.1:4750`) |

> **Legacy compatibility note:** `om` (`bin/om`, `cli/om.py`) and `openmontage-mcp` (`mcp_server/openmontage_mcp.py`) remain available as thin backwards-compatibility shims that forward directly to the Monebod CLI and `mcp_server/monebod_mcp.py`.

---

## 1. One-time setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
```

Optional runtime setups:
- **Remotion & Studio UI**: `cd remotion-composer && npm install` and `cd studio-ui && npm install && npm run build`.
- **Local models** (free; planning hints, face gate, and second critic): install [Ollama](https://ollama.com) and pull e.g. `ollama pull qwen2.5vl:7b` (configured in `config/local_models.yaml`; LM Studio also supported).
- **Free picture & stock media search**: put free keys in `.env` — `PEXELS_API_KEY`, `PIXABAY_API_KEY`, `UNSPLASH_ACCESS_KEY` (see `.env.example`).
- **Nano Banana 3 & Google Imagen/TTS**: set `GEMINI_API_KEY` / `GOOGLE_API_KEY`.
- **Met Museum server** (optional, free): needs Node 24 in `~/.local/node24`; `scripts/met_mcp.sh` starts it.
- **Claude Desktop**: merge entries from `integrations/claude-desktop/claude_desktop_config.snippet.json` into Desktop's config.

---

## 2. Mandatory Owner Rules (Every Session & Every Pipeline)

1. **Runway-MCP-only AI video generation**: All AI video generation routes exclusively through `prepare_runway_call` → explicit human approval → `record_election` → Runway MCP (`runway_video`). Local video-diffusion models (`wan_video`, `hunyuan_video`, `ltx_video_local`, `comfyui_video` video graphs) are policy-blocked.
2. **Subscription-first `claude -p`**: Autonomous long-horizon orchestration uses subscription-first `claude -p` (never `ANTHROPIC_API_KEY` in runtime).
3. **Never delete media (`components/`)**: Superseded, rejected, or prior renders and illustrations are archived under `components/` beside the work — never deleted.
4. **Latin digits `0-9` only (`ar-KW-u-nu-latn`)**: Even in Arabic/RTL outputs (videos, magazines, websites, mobile apps, Monebod Studio), never emit Arabic-Indic (`٠-٩`) or Extended Arabic-Indic (`۰-۹`) digits; pin `ar-KW-u-nu-latn`.
5. **Zero Vercel**: Never generate `vercel.json`, `@vercel/*` packages, or Vercel deploy configs. Websites target self-hosted static `dist/` tarballs, `nginx`, Docker, or `systemd`.
6. **Related-tests-only**: Never run the full `pytest` or `vitest` test suite — run only the test files covering what changed.

---

## 3. Your First Magazine (Free)

```bash
monebod new spring --pipeline editorial-magazine --title "Spring"
monebod plan spring
monebod source spring --from met --query "lantern"
```

Lay out pages (`monebod layout spring issue.json`), run QA (`monebod qa spring`), and export (`monebod export spring`). Every choice is logged to `projects/spring/decision_log.json`.

---

## 4. A Maison Issue for a House

```bash
monebod maison house new my-house --name "My House" --owner self --lang en --lang ar
monebod maison issue new spring-issue --house my-house --theme Water
```

Check next stage with `monebod status spring-issue`. Before export, four blocking gates must pass: `qa_anti_ai_tells`, `run_face_gate`, `maison_critique` (Claude + local models; anything under 4/5 returns to the named stage), and `brand_lint`. See [`maison/README.md`](maison/README.md).

---

## 5. Websites, Mobile Apps & Master Guide Workbenches

- **Website & PWA Builder (`website-builder`)**: Vite+React+TS, Next.js (`output: 'export'` / standalone), Astro, or PWA via `web_scaffold` → `web_design_bridge` → `web_qa_gate` → `web_package_deploy`.
- **Mobile App Builder (`mobile-app-builder`)**: Flutter (`/home/abood/flutter/bin/flutter`) or Expo/React Native via `mobile_scaffold` → `mobile_asset_kit` → `mobile_qa_gate` → `mobile_package_export` → `export_bundle`.
- **Monebod Studio (`:4750`)**: `python -m backlot open <project-id>` opens Command Hub, Co-Production Board, NanoBanana Lab, 3D & Relight, Print QA, and App Simulator.

---

## 6. When Something Costs Money

Paid AI image/video generation is gated by explicit election: `monebod generate <project> --prompt "..."` (or `prepare_runway_call`) quotes the model, item count, and credits and asks for approval first. Nothing is spent or recorded until you approve.

---

## 7. Where Things Are

| What | Where |
|---|---|
| Agent contract & routing | [`AGENT_GUIDE.md`](AGENT_GUIDE.md) |
| Architecture & 30-pipeline map | [`PROJECT_CONTEXT.md`](PROJECT_CONTEXT.md) |
| Pipeline manifests (30 total) | `pipeline_defs/*.yaml`, stage directors in `skills/pipelines/` |
| 7 Master Guide Layer-2 skills | `skills/core/` & `skills/creative/` |
| Studio MCP server & shims | `mcp_server/monebod_mcp.py` (`openmontage_mcp.py` shim) |
| Monebod Studio UI & server (`:4750`) | `studio-ui/`, `backlot/` |
| Maison editorial system | `maison/` |
| Project workspaces | `projects/<name>/` (artifacts, media, PDFs, `qa/`, `decision_log.json`, `PROVENANCE.json`) |
| Archived / superseded media | `components/` folders beside the work — nothing is deleted |
