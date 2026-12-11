# Asset Director — Geospatial Strategy Map Pipeline

## Goal

Run GDAL preprocessing, H3 v4 hex tessellation, terrain classification, and GeoJSON generation (`map.geojson`) into `asset_manifest`.

## Critical Steps

1. Archive any prior `map.geojson` or flyover videos to `components/` (never delete media).
2. Reproject DEM (`-r average`) and NLCD (`-r mode`) to `EPSG:4326` and compute slope (`gdaldem slope -s 111120`), or run `h3_strategy_map(offline_sample=True)`.
3. Tessellate via `h3.latlng_to_cell` & `h3.cell_to_boundary`: **explicitly swap `(lat, lon)` -> `[lon, lat]`** and close every GeoJSON polygon ring (`ring[0] == ring[-1]`).
4. Validate every cell ID with `h3.is_valid_cell()` and assign 9-biome yields + `extrude_m`.
