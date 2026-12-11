# Computer Vision Biomechanics HUD & Geospatial H3 Strategy Maps (Layer 2 Master Guide)

This is the **Monebod** Layer 2 master guide for monocular **CV biomechanics rep grading & HUD rendering** (`biomechanics_grader`, `cv_tracked_overlay`) and **Civilization-style H3 hexagonal strategy maps** from real public datasets (`h3_strategy_map`).

## 1. Computer Vision Biomechanics Grader (`biomechanics_grader`)

### Stack & Calibration
- **Pose**: MediaPipe `PoseLandmarker` Heavy (`pose_landmarker_heavy.task` under `~/.monebod/models/`), extracting 33 sagittal landmarks (`shoulder`, `elbow`, `wrist`, `hip`, `knee`, `ankle`, `heel`, `toe`).
- **Barbell Calibration & Tracking**: OpenCV `HoughCircles` on standard `0.45 m` Olympic plates establishes pixel-to-meter scale `s`, followed by pyramidal Lucas-Kanade optical flow (`cv2.calcOpticalFlowPyrLK`) tracking barbell endcap `B = (x_B, y_B)`.
- **Velocity Differentiation**: Savitzky-Golay filter (`scipy.signal.savgol_filter`, `window_length=11`, `polyorder=3`, `deriv=1`, `delta=1/fps`) on calibrated vertical bar position `-y_B * s`.

### 8 Telemetry Channels
1. `Elbow` (`deg`) — interior elbow angle (`>= 172°` full lockout)
2. `Torso back` (`deg`) — signed lean relative to vertical
3. `Low back vs start` (`mm`) — horizontal lumbar shift vs rack start
4. `Knee` (`deg`) — interior knee angle (`118°–142°` optimal Push Press dip)
5. `Forearm from vertical` (`deg`) — `<= 10°` in rack, `<= 6°–8°` at lockout
6. `Bar ahead/behind midfoot` (`cm`)
7. `Bar vs shoulder` (`cm`) — positive above shoulder
8. `Bar speed` (`m/s`)

### 9-Check 100-Point Deterministic Push Press Rubric
Evaluated across auto-detected phases `idle -> dip -> press -> lockout -> lower`:
- Dip: torso vertical `<= 8°`, knee dip depth `118°..142°` (`-8` pts outside)
- Lockout: median elbow `>= 172°` (`-0.8` pts/deg deficit, min `-2`), arm vertical `<= 8°`, bar over midfoot `<= 4 cm`, low back arch `<= 15 mm`, lean-back `<= 7°`
- Lower: rack forearm `<= 12°`, controlled lowering time `>= 0.45 s` (`-3` pts if dropped uncontrolled)

### 410px Dark HUD + FFmpeg Pipe
Renders Matplotlib `Agg` dual-axis (`Bar height vs shoulder` + `m/s`) telemetry chart into a `410px` side HUD panel, composited with skeleton/bar path overlays and piped `bgr24` directly to FFmpeg H.264 (`yuv420p`). Use `cv_tracked_overlay` for general optical-flow / bbox motion-tracked video callouts.

## 2. Geospatial H3 Strategy Map (`h3_strategy_map`)

### Stage 1: Authoritative Public Data & GDAL Reprojection
- Ingest **USGS 3DEP DEM**, **MRLC NLCD Land Cover**, and **US Census TIGER/Line** boundaries (`offline_sample=True` synthesizes realistic elevation/landcover grids when offline).
- Reproject & derive slope in EPSG:4326:
  ```bash
  gdalwarp -t_srs EPSG:4326 -tr 0.01 0.01 -r average -co COMPRESS=DEFLATE dem.tif dem_1km.tif
  gdaldem slope -s 111120 dem_1km.tif slope_1km.tif
  gdalwarp -t_srs EPSG:4326 -tr 0.01 0.01 -r mode -co COMPRESS=DEFLATE nlcd.tif nlcd_1km.tif
  ```

### Stage 2: H3 v4 Tessellation & `[lon, lat]` Coordinate Invariant
- Use `h3` v4 (`h3.latlng_to_cell`, `h3.cell_to_boundary`, `h3.is_valid_cell`).
- **CRITICAL CRS GUARD**: `h3.cell_to_boundary()` returns `(lat, lon)` pairs, whereas GeoJSON & MapLibre GL JS require **`[lon, lat]`**! Always swap coordinates and close the polygon ring (`ring.append(ring[0])`).

### Stage 3: 9 Civ-Style Biomes & Yields
Classify every hex cell into `Coast` (`1/0/2`, base `0m`), `Marsh` (`2/0/1`, `2,000m`), `Grassland` (`2/1/1`, `4,000m`), `Plains` (`1/2/1`, `6,000m`), `Forest` (`1/2/0`, `9,000m`), `Desert` (`0/1/2`, `5,000m`), `Hills` (`1/3/1`, `18,000m`), `Mountain` (`0/2/0`, `42,000m`), or `Urban Capital` (`2/3/5`, `14,000m`), computing `extrude_m = ext_base + max(0, elev) * 14.0`.

### Stage 4: MapLibre GL JS 4.7 3D `fill-extrusion` & 60fps Flyover
Render `map.geojson` with MapLibre GL JS 4.7 `fill-extrusion`, `h3.gridDisk(cell, 1)` hover highlight, and deterministic Playwright 60fps spline flyover capture -> FFmpeg MP4. Use Latin digits `0-9` on all map HUD yields and elevation labels.

## 3. Monebod Tools

- `biomechanics_grader` — `grade_telemetry` (8-channel + 9-check rubric) and `grade_video` (MediaPipe + OpenCV + 410px HUD MP4).
- `cv_tracked_overlay` — Motion-tracked callouts & bounding-box HUD compositor.
- `h3_strategy_map` — GDAL/H3 v4 `[lon, lat]` GeoJSON builder + MapLibre GL JS 4.7 3D viewer + Playwright flyover exporter.
