# Research Director — Geospatial Strategy Map Pipeline

## Goal

Audit source raster CRS/resolution, GDAL CLI tools, `h3` v4 bindings, and MapLibre GL JS 4.7 capabilities (`research_brief`).

## Process

1. Verify `gdalwarp`, `gdaldem`, `h3==4.1.2` (`latlng_to_cell`, `cell_to_boundary`, `is_valid_cell`), `rasterio`, `geopandas`, and `shapely` availability (or `offline_sample=True`).
2. Check input DEM and NLCD projections and plan `EPSG:4326` reprojection (`-tr 0.01 0.01`, `-r average` for DEM, `-r mode` for categorical NLCD).
3. Verify `h3.cell_to_boundary()` `(lat, lon)` -> GeoJSON `[lon, lat]` swap logic.
