# Brief Director — Geospatial Strategy Map Pipeline

## Goal

Collect region boundaries, H3 resolution, public raster/vector data paths (or `offline_sample=True`), and output formats (interactive MapLibre web bundle and/or 60 fps flyover MP4) into `brief` / `print_brief`.

## Checklist

1. Geographic bounding box / country / state scope and H3 resolution (`res 3..7`).
2. Public data inputs: USGS 3DEP DEM GeoTIFF, MRLC NLCD Land Cover GeoTIFF, Census TIGER/Line shapefile, OR `offline_sample=True`.
3. Interactive controls: `h3.gridDisk` 1-ring hover tooltip showing Biome, Elevation (m), and `Food / Prod / Gold` yields in Latin digits `0-9`.
4. Flyover video target: `1920x1080` 60 fps MP4 (zero Vercel for web hosting).
