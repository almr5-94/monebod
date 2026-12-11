# Monebod Studio — the living omnimedia production board

A read-only local production board (formerly Backlot) that shows each Monebod
production happening live: pipeline stages, script, scene plan filmstrip,
decisions, cost, activity, and omnimedia deliverables — all derived directly
from files written under `projects/<id>/`.

```bash
python -m backlot open <project-id>   # start server if needed + open browser
python -m backlot open                # library view (all projects)
python -m backlot serve --port 4750   # run the server in the foreground
```

## Configuration

| Environment variable | Purpose | Default |
|---|---|---|
| `MONEBOD_PORT` | Server port (falls back to `BACKLOT_PORT`) | `4750` |
| `BACKLOT_PORT` | Legacy server port fallback | `4750` |
| `MONEBOD_PROJECTS_DIR` / `OPENMONTAGE_PROJECTS_DIR` | Override projects root (resolved dynamically via `lib.studio_api.projects_dir()`) | `projects/` |

## How it stays live

No agent involvement. A `watchfiles` watcher on `projects/` publishes change
notifications over SSE; the browser refetches board state. State sources:

| Board element | Disk source |
|---|---|
| identity / rail order | `project.json` + `pipeline_defs/<type>.yaml` |
| stage states, gates, versions | `checkpoint_<stage>.json` + `history/` |
| script card / modal | `artifacts/script.json` |
| filmstrip cards | `scene_plan × script × asset_manifest` join |
| generating shimmer, activity | `events.jsonl` (written by `BaseTool` instrumentation) |
| cost meter | checkpoint `cost_snapshot` |
| decisions | `decision_log.json` / `decisions/*.json` |
| renders | `renders/*.mp4` (+ root-level mp4 heuristic) |

## Omnimedia deliverable scanning

`backlot.state.load_board_state(project_dir)` scans `deliverables` across 17
categories in a single pass (ignoring build noise and archived `components/`):

- `videos` (`.mp4`, `.webm`, `.mov`, `.mkv`, `.m4v`, `.avi`)
- `audio_podcasts` (`.mp3`, `.wav`, `.m4a`, `.ogg`, `.aac`, `.flac`, `.opus`, `podcasts/`)
- `stills_carousels` (finished stills, carousels, collage, generative art)
- `pdfs_magazines` (`.pdf`, `.epub`, `.print.html`, `.screen.html`, `layout/`, `magazines/`)
- `models_3d` (`.glb`, `.gltf`, `.usdz`, `.obj`, `.fbx`, `.blend`, `.stl`, `.ply`, `.dae`)
- `games_2d` (`games/`, `games_2d/`, `sprites/`, sprite sheets)
- `scrollytelling_sites` (`scrollytelling/`, `scrollytelling_sites/`, `parallax/`)
- `maps_geospatial` (`.geojson`, `.topojson`, `.kml`, `.gpx`, `maps/`, `geospatial/`)
- `cv_overlays` (`cv/`, `cv_overlays/`, `overlays/`, telemetry HUD videos/JSON)
- `web_apps` (`web/`, `web_apps/`, `webapp/`, `dist/`, `build/`, `.html` bundles)
- `mobile_apps` (`.apk`, `.aab`, `.ipa`, `.hap`, `mobile/`, `mobile_apps/`, `flutter/`)
- `qa_reports` (`qa/`, `qa_reports/`, `quality_gate*`, `anti_ai_tells*`, `face_gate*`, `maison_critique*`)
- `contact_sheets` (`contact_sheets/`, `*contact_sheet*`)
- `checkpoints`, `decisions`, `events`, `artifact_files`

Projects without checkpoints degrade gracefully to a "what the watcher
found" view — media, snapshots, renders, and discovered deliverables.

**Replay**: a completed run can be scrubbed end-to-end (▶ REPLAY RUN on the
board) — reconstructed from checkpoint history and event timestamps.

Try it without a real production:

```bash
python scripts/backlot_simulate_run.py          # live demo run (~1 min)
python -m backlot open backlot-demo-run
```

Design doc: `internal/design/LIVING_STORYBOARD.md`.
