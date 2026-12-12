"""Civilization-style H3 v4 hexagonal strategy map builder and MapLibre GL JS 4.7 exporter.

Implements the §7.5 public-data strategy map pipeline:
- Stage 1: GDAL ``gdalwarp`` / ``gdaldem`` EPSG:4326 preprocessing for USGS 3DEP DEMs,
  MRLC NLCD Land Cover, and US Census TIGER/Line state boundaries, plus deterministic
  ``offline_sample=True`` synthetic CONUS elevation/landcover generation.
- Stage 2: Uber ``h3`` v4 tessellation (``latlng_to_cell``, ``polygon_to_cells``,
  ``cell_to_boundary``, ``is_valid_cell``) with strict ``(lat, lon) -> [lon, lat]``
  GeoJSON ring axis swapping and ring closure.
- Stage 3: 9 Civ-style biomes (``Coast``, ``Marsh``, ``Grassland``, ``Plains``,
  ``Forest``, ``Desert``, ``Hills``, ``Mountain``, ``Urban Capital``) with
  Food/Prod/Gold yields and ``extrude_m = ext_base + max(0, elev) * 14.0``.
- Stage 4: Interactive MapLibre GL JS 4.7 3D ``fill-extrusion`` bundle with
  ``h3.gridDisk`` 1-ring hover highlight and Playwright 60fps flyover script.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import time
from collections import Counter
from pathlib import Path
from typing import Any, Optional

import h3
import numpy as np

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

H3_RES = 4
EXCLUDE_FIPS = frozenset({"02", "15", "60", "66", "69", "72", "78"})
CONUS_BOUNDS: dict[str, float] = {
    "west": -124.8,
    "south": 24.5,
    "east": -66.9,
    "north": 49.4,
}

# Biome -> (hex_color, food, production, gold, extrude_base_m)
TERRAIN_SPEC: dict[str, tuple[str, int, int, int, int]] = {
    "Coast": ("#153e5c", 1, 0, 2, 0),
    "Marsh": ("#3c6e57", 2, 0, 1, 2000),
    "Grassland": ("#567d39", 2, 1, 1, 4000),
    "Plains": ("#8e8c4c", 1, 2, 1, 6000),
    "Forest": ("#2b542b", 1, 2, 0, 9000),
    "Desert": ("#b99a6b", 0, 1, 2, 5000),
    "Hills": ("#786c4e", 1, 3, 1, 18000),
    "Mountain": ("#5a5856", 0, 2, 0, 42000),
    "Urban Capital": ("#c9a23f", 2, 3, 5, 14000),
}

# Representative urban centers (lat, lon, radius_deg) for realistic offline synthesis
_OFFLINE_CAPITALS: tuple[tuple[float, float, float], ...] = (
    (40.71, -74.01, 0.85),   # New York
    (38.90, -77.04, 0.75),   # Washington DC
    (41.88, -87.63, 0.80),   # Chicago
    (34.05, -118.24, 0.85),  # Los Angeles
    (37.77, -122.42, 0.70),  # San Francisco
    (29.76, -95.37, 0.75),   # Houston
    (33.75, -84.39, 0.70),   # Atlanta
    (47.61, -122.33, 0.70),  # Seattle
    (39.74, -104.99, 0.70),  # Denver
)


def classify_tile(
    elev_m: float, slope_deg: float, nlcd: int, urban_frac: float
) -> tuple[str, int, int, int]:
    """Classify a hex cell into one of the 9 Civ-style biomes and compute yields."""
    if nlcd == 11:
        terrain = "Coast"
    elif urban_frac >= 0.22 or nlcd in (23, 24):
        terrain = "Urban Capital"
    elif elev_m >= 1850.0 or slope_deg >= 12.5:
        terrain = "Mountain"
    elif elev_m >= 950.0 or slope_deg >= 5.5:
        terrain = "Hills"
    elif nlcd in (90, 95):
        terrain = "Marsh"
    elif nlcd in (41, 42, 43):
        terrain = "Forest"
    elif nlcd in (31, 52) and elev_m < 1400.0:
        terrain = "Desert"
    elif nlcd in (81, 82):
        terrain = "Grassland"
    else:
        terrain = "Plains"

    _, food, prod, gold, _ = TERRAIN_SPEC[terrain]
    if terrain == "Grassland" and nlcd == 82:
        food += 1
    if terrain == "Hills" and nlcd in (41, 42, 43):
        prod += 1
    return terrain, food, prod, gold


def compute_extrusion_m(terrain: str, elev_m: float) -> int:
    """Compute MapLibre fill-extrusion height in meters from biome base and elevation."""
    ext_base = TERRAIN_SPEC[terrain][4]
    return int(ext_base + max(0.0, float(elev_m)) * 14.0)


def cell_to_geojson_ring(cell_id: str) -> list[list[float]]:
    """Return closed ``[lon, lat]`` GeoJSON polygon ring for an H3 v4 cell."""
    if not h3.is_valid_cell(cell_id):
        raise ValueError(f"Invalid H3 cell id: {cell_id!r}")
    # h3 v4 returns (lat, lon) tuples; GeoJSON requires [lon, lat].
    ring = [[round(float(lon), 6), round(float(lat), 6)] for lat, lon in h3.cell_to_boundary(cell_id)]
    if ring[0] != ring[-1]:
        ring.append(list(ring[0]))
    return ring


def build_gdal_commands(
    *,
    dem_tif: Optional[Path] = None,
    nlcd_tif: Optional[Path] = None,
    processed_dir: Path,
    target_res_deg: float = 0.01,
) -> list[list[str]]:
    """Construct GDAL EPSG:4326 preprocessing commands matching §7.5."""
    cmds: list[list[str]] = []
    tr = f"{target_res_deg:g}"
    if dem_tif is not None:
        dem_1km = processed_dir / "conus_dem_1km.tif"
        slope_1km = processed_dir / "conus_slope_1km.tif"
        cmds.append(
            [
                "gdalwarp",
                "-overwrite",
                "-t_srs",
                "EPSG:4326",
                "-tr",
                tr,
                tr,
                "-r",
                "average",
                "-co",
                "COMPRESS=DEFLATE",
                str(dem_tif),
                str(dem_1km),
            ]
        )
        cmds.append(
            [
                "gdaldem",
                "slope",
                "-s",
                "111120",
                str(dem_1km),
                str(slope_1km),
            ]
        )
    if nlcd_tif is not None:
        nlcd_1km = processed_dir / "conus_nlcd_1km.tif"
        cmds.append(
            [
                "gdalwarp",
                "-overwrite",
                "-t_srs",
                "EPSG:4326",
                "-tr",
                tr,
                tr,
                "-r",
                "mode",
                "-co",
                "COMPRESS=DEFLATE",
                str(nlcd_tif),
                str(nlcd_1km),
            ]
        )
    return cmds


def preprocess_rasters_with_gdal(
    *,
    dem_tif: Optional[Path],
    nlcd_tif: Optional[Path],
    processed_dir: Path,
    target_res_deg: float = 0.01,
) -> dict[str, Any]:
    """Run ``gdalwarp`` and ``gdaldem slope`` to produce aligned EPSG:4326 GeoTIFFs."""
    for bin_name in ("gdalwarp", "gdaldem"):
        if shutil.which(bin_name) is None:
            raise RuntimeError(f"Required GDAL binary {bin_name!r} not found on PATH.")

    processed_dir.mkdir(parents=True, exist_ok=True)
    cmds = build_gdal_commands(
        dem_tif=dem_tif,
        nlcd_tif=nlcd_tif,
        processed_dir=processed_dir,
        target_res_deg=target_res_deg,
    )
    for cmd in cmds:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(
                f"GDAL command failed ({' '.join(cmd)}): {proc.stderr.strip() or proc.stdout.strip()}"
            )

    return {
        "dem_1km_tif": processed_dir / "conus_dem_1km.tif" if dem_tif is not None else None,
        "slope_1km_tif": processed_dir / "conus_slope_1km.tif" if dem_tif is not None else None,
        "nlcd_1km_tif": processed_dir / "conus_nlcd_1km.tif" if nlcd_tif is not None else None,
        "commands": [" ".join(c) for c in cmds],
    }


def _synthesize_cell_metrics(lat: float, lon: float, seed: int = 42) -> tuple[float, float, int, float]:
    """Deterministic synthetic CONUS elevation, slope, NLCD, and urban fraction."""
    # Mountain chains: Rockies (~-108..-104), Sierra (~-120..-118), Appalachians (~-82..-77)
    rockies = math.exp(-((lon + 106.5) / 3.4) ** 2) * math.exp(-((lat - 39.5) / 8.5) ** 2) * 2450.0
    sierra = math.exp(-((lon + 119.3) / 1.4) ** 2) * math.exp(-((lat - 37.3) / 4.2) ** 2) * 2150.0
    appalachians = math.exp(-((lon + 80.5 - (lat - 35.0) * 0.45) / 2.1) ** 2) * math.exp(-((lat - 38.0) / 6.5) ** 2) * 1180.0
    wave = 140.0 * math.sin(lat * 0.45 + seed * 0.01) * math.cos(lon * 0.35)
    elev_m = max(0.0, 120.0 + rockies + sierra + appalachians + wave)

    # Approximate topographic slope from analytical gradient magnitude
    slope_deg = min(
        26.0,
        (rockies / 180.0) + (sierra / 140.0) + (appalachians / 170.0) + abs(math.sin(lat * 1.1 + lon * 0.9)) * 2.2,
    )

    # Urban proximity
    urban_frac = 0.04
    for c_lat, c_lon, rad in _OFFLINE_CAPITALS:
        dist = math.hypot(lat - c_lat, lon - c_lon)
        if dist < rad:
            urban_frac = max(urban_frac, 0.38 * (1.0 - dist / rad) + 0.12)

    # Coastal / water fringe
    is_coast_fringe = (
        lat < 25.3
        or lon < -124.2
        or lon > -67.6
        or (lat < 29.8 and -94.0 < lon < -82.0 and elev_m < 45.0)
    )
    if is_coast_fringe and elev_m < 55.0:
        nlcd = 11
        elev_m = 0.0
        slope_deg = 0.2
    elif urban_frac >= 0.22:
        nlcd = 24
    elif lat < 31.2 and -92.5 < lon < -80.5 and elev_m < 140.0:
        nlcd = 90  # Gulf / Atlantic coastal wetlands -> Marsh
    elif lat < 36.8 and -118.0 < lon < -102.0 and elev_m < 1350.0:
        nlcd = 52  # Arid Southwest -> Desert
    elif lon > -89.0 or (lat > 43.0 and lon < -119.0):
        nlcd = 42 if (int(abs(lat * 10 + lon * 10)) % 2 == 0) else 41  # Forest
    elif -101.0 < lon <= -89.0 and 35.5 < lat < 46.5:
        nlcd = 82 if (int(abs(lat * 7 + lon * 5)) % 2 == 0) else 81  # Cropland/Pasture -> Grassland
    else:
        nlcd = 71  # Plains herbaceous

    return elev_m, slope_deg, nlcd, urban_frac


def build_offline_hex_features(
    bounds: dict[str, float],
    h3_resolution: int = H3_RES,
    seed: int = 42,
    max_cells: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Tessellate bounding box into H3 v4 hexes and classify synthetic biomes."""
    west = float(bounds["west"])
    south = float(bounds["south"])
    east = float(bounds["east"])
    north = float(bounds["north"])

    outer = [
        (south, west),
        (north, west),
        (north, east),
        (south, east),
    ]
    cells_set: set[str] = set()
    try:
        cells_set.update(h3.polygon_to_cells(h3.LatLngPoly(outer), h3_resolution))
    except Exception:
        cells_set = set()

    # Fallback / supplement grid sampling via h3.latlng_to_cell for small boxes
    if not cells_set:
        lat_steps = max(4, min(60, int(math.ceil((north - south) * 4.0))))
        lon_steps = max(4, min(60, int(math.ceil((east - west) * 4.0))))
        for lat in np.linspace(south, north, lat_steps):
            for lon in np.linspace(west, east, lon_steps):
                cid = h3.latlng_to_cell(float(lat), float(lon), h3_resolution)
                if h3.is_valid_cell(cid):
                    cells_set.add(cid)

    sorted_cells = sorted(c for c in cells_set if h3.is_valid_cell(c))
    if max_cells is not None and max_cells > 0:
        sorted_cells = sorted_cells[:max_cells]

    features: list[dict[str, Any]] = []
    for cid in sorted_cells:
        lat_c, lon_c = h3.cell_to_latlng(cid)
        elev_m, slope_deg, nlcd_code, urban_frac = _synthesize_cell_metrics(lat_c, lon_c, seed=seed)
        terrain, food, prod, gold = classify_tile(elev_m, slope_deg, nlcd_code, urban_frac)
        color = TERRAIN_SPEC[terrain][0]
        extrude_m = compute_extrusion_m(terrain, elev_m)
        ring = cell_to_geojson_ring(cid)
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {
                    "h3": cid,
                    "terrain": terrain,
                    "color": color,
                    "elev_m": round(elev_m, 1),
                    "slope_deg": round(slope_deg, 2),
                    "nlcd": int(nlcd_code),
                    "food": int(food),
                    "production": int(prod),
                    "gold": int(gold),
                    "extrude_m": int(extrude_m),
                    "center": [round(float(lon_c), 4), round(float(lat_c), 4)],
                },
            }
        )
    return features


def _sample_raster_vals(src: Any, geom: dict[str, Any]) -> np.ndarray:
    """Mask a rasterio dataset by a GeoJSON geometry and return 1D valid values."""
    from rasterio.mask import mask

    try:
        arr, _ = mask(src, [geom], crop=True, filled=False)
        band = arr[0]
        return band.compressed() if np.ma.isMaskedArray(band) else band.ravel()
    except ValueError:
        return np.array([])


def build_raster_hex_features(
    *,
    dem_tif: Path,
    slope_tif: Path,
    nlcd_tif: Path,
    states_shp: Optional[Path] = None,
    bounds: Optional[dict[str, float]] = None,
    h3_resolution: int = H3_RES,
    exclude_fips: frozenset[str] = EXCLUDE_FIPS,
    max_cells: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Tessellate real USGS 3DEP / NLCD / Census TIGER GeoTIFFs into H3 hexes."""
    import rasterio
    from shapely.geometry import Polygon, mapping

    cells: set[str] = set()
    if states_shp is not None:
        import geopandas as gpd

        states = gpd.read_file(states_shp).to_crs("EPSG:4326")
        if "STATEFP" in states.columns:
            states = states[~states["STATEFP"].isin(exclude_fips)]
        union_geom = states.geometry.union_all() if hasattr(states.geometry, "union_all") else states.geometry.unary_union
        polys = list(union_geom.geoms) if union_geom.geom_type == "MultiPolygon" else [union_geom]
        for poly in polys:
            if poly.area >= 0.02:
                coords = [(float(lat), float(lon)) for lon, lat in poly.exterior.coords]
                cells.update(h3.polygon_to_cells(h3.LatLngPoly(coords), h3_resolution))
    else:
        with rasterio.open(dem_tif) as dem_probe:
            b = bounds or {
                "west": float(dem_probe.bounds.left),
                "south": float(dem_probe.bounds.bottom),
                "east": float(dem_probe.bounds.right),
                "north": float(dem_probe.bounds.top),
            }
        outer = [
            (float(b["south"]), float(b["west"])),
            (float(b["north"]), float(b["west"])),
            (float(b["north"]), float(b["east"])),
            (float(b["south"]), float(b["east"])),
        ]
        cells.update(h3.polygon_to_cells(h3.LatLngPoly(outer), h3_resolution))
        if not cells:
            mid_lat = 0.5 * (float(b["south"]) + float(b["north"]))
            mid_lon = 0.5 * (float(b["west"]) + float(b["east"]))
            cells.add(h3.latlng_to_cell(mid_lat, mid_lon, h3_resolution))

    sorted_cells = sorted(c for c in cells if h3.is_valid_cell(c))
    if max_cells is not None and max_cells > 0:
        sorted_cells = sorted_cells[:max_cells]

    features: list[dict[str, Any]] = []
    with rasterio.open(dem_tif) as dem_s, rasterio.open(slope_tif) as slp_s, rasterio.open(nlcd_tif) as nlcd_s:
        for cid in sorted_cells:
            ring = cell_to_geojson_ring(cid)
            geom = mapping(Polygon(ring))
            dv = _sample_raster_vals(dem_s, geom)
            sv = _sample_raster_vals(slp_s, geom)
            nv = _sample_raster_vals(nlcd_s, geom)
            valid_n = nv[nv > 0]
            if not len(dv) or not len(valid_n):
                continue
            elev = float(np.nanmedian(dv))
            slp = float(np.nanpercentile(sv, 75)) if len(sv) else 0.0
            nlcd_mode = int(Counter(valid_n.tolist()).most_common(1)[0][0])
            urb = float(np.mean(np.isin(valid_n, [22, 23, 24])))
            terrain, food, prod, gold = classify_tile(elev, slp, nlcd_mode, urb)
            col = TERRAIN_SPEC[terrain][0]
            extrude_m = compute_extrusion_m(terrain, elev)
            lat_c, lon_c = h3.cell_to_latlng(cid)
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": [ring]},
                    "properties": {
                        "h3": cid,
                        "terrain": terrain,
                        "color": col,
                        "elev_m": round(elev, 1),
                        "slope_deg": round(slp, 2),
                        "nlcd": nlcd_mode,
                        "food": int(food),
                        "production": int(prod),
                        "gold": int(gold),
                        "extrude_m": int(extrude_m),
                        "center": [round(float(lon_c), 4), round(float(lat_c), 4)],
                    },
                }
            )
    return features


def _render_maplibre_main_js(geojson_rel: str = "./map.geojson", center: list[float] | None = None) -> str:
    """Return interactive MapLibre GL JS 4.7 + h3-js 4.1 3D fill-extrusion entry module."""
    ctr = center or [-96.5, 38.6]
    return f"""import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import * as h3 from 'h3-js';

const formatLatinNumber = (value) => new Intl.NumberFormat('en-US').format(Number(value));

const map = new maplibregl.Map({{
  container: 'map',
  center: [{ctr[0]}, {ctr[1]}],
  zoom: 4.15,
  pitch: 36,
  bearing: 0,
  antialias: true,
  style: {{
    version: 8,
    sources: {{}},
    layers: [
      {{
        id: 'ocean-bg',
        type: 'background',
        paint: {{ 'background-color': '#0b1926' }}
      }}
    ]
  }}
}});

const inspector = document.createElement('div');
Object.assign(inspector.style, {{
  position: 'fixed',
  right: '20px',
  bottom: '20px',
  width: '260px',
  padding: '14px 16px',
  background: 'rgba(14,20,28,0.92)',
  border: '1px solid #c9a23f',
  borderRadius: '8px',
  color: '#eef2f6',
  fontFamily: 'Georgia, serif',
  fontSize: '13px',
  pointerEvents: 'none'
}});
inspector.innerHTML = '<strong>Hover a hex tile</strong>';
document.body.appendChild(inspector);

map.on('load', () => {{
  map.addSource('us-hexes', {{
    type: 'geojson',
    data: '{geojson_rel}',
    promoteId: 'h3'
  }});

  map.addLayer({{
    id: 'hex-extrusion',
    type: 'fill-extrusion',
    source: 'us-hexes',
    paint: {{
      'fill-extrusion-color': ['get', 'color'],
      'fill-extrusion-height': ['get', 'extrude_m'],
      'fill-extrusion-base': 0,
      'fill-extrusion-opacity': 0.96,
      'fill-extrusion-vertical-gradient': true
    }}
  }});

  map.addLayer({{
    id: 'hex-borders',
    type: 'line',
    source: 'us-hexes',
    paint: {{
      'line-color': 'rgba(220,210,170,0.18)',
      'line-width': ['interpolate', ['linear'], ['zoom'], 3, 0.4, 7, 1.4]
    }}
  }});

  map.addSource('hover-ring', {{
    type: 'geojson',
    data: {{ type: 'FeatureCollection', features: [] }}
  }});

  map.addLayer({{
    id: 'hover-ring-line',
    type: 'line',
    source: 'hover-ring',
    paint: {{ 'line-color': '#f5d061', 'line-width': 2.2 }}
  }});

  map.on('mousemove', 'hex-extrusion', (e) => {{
    const p = e.features?.[0]?.properties;
    if (!p) return;
    const ringFeatures = h3.gridDisk(p.h3, 1).map((id) => {{
      const coords = h3.cellToBoundary(id, true);
      coords.push(coords[0]);
      return {{
        type: 'Feature',
        geometry: {{ type: 'Polygon', coordinates: [coords] }},
        properties: {{}}
      }};
    }});
    map.getSource('hover-ring').setData({{
      type: 'FeatureCollection',
      features: ringFeatures
    }});
    inspector.innerHTML = `
      <div style="color:#f5d061;font-size:15px;">${{String(p.terrain).toUpperCase()}}</div>
      <div style="color:#9db0c2;font-size:11px;margin-bottom:8px;">H3: ${{p.h3}} | Elev: ${{formatLatinNumber(p.elev_m)}} m</div>
      <div>Food: <b>+${{formatLatinNumber(p.food)}}</b> | Prod: <b>+${{formatLatinNumber(p.production)}}</b> | Gold: <b>+${{formatLatinNumber(p.gold)}}</b></div>
      <div style="color:#9db0c2;font-size:11px;margin-top:6px;">Slope (p75): ${{p.slope_deg}} deg | NLCD: ${{p.nlcd}}</div>
    `;
  }});

  window.__flyToKeyframe = (kf) => new Promise((resolve) => {{
    map.once('moveend', resolve);
    map.easeTo({{ ...kf, duration: kf.duration ?? 2400 }});
  }});
}});
"""


def _render_index_html(title: str) -> str:
    """Return standalone HTML shell loading the MapLibre GL JS 4.7 strategy map."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <style>
    html, body, #map {{ margin: 0; padding: 0; width: 100%; height: 100%; background: #0b1926; overflow: hidden; }}
    .map-title {{
      position: fixed; top: 18px; left: 20px; z-index: 10;
      padding: 10px 16px; border-radius: 8px;
      background: rgba(11, 25, 38, 0.88); border: 1px solid rgba(201, 162, 63, 0.6);
      color: #f5e6c4; font-family: Georgia, serif; font-size: 16px; letter-spacing: 0.04em;
    }}
  </style>
</head>
<body>
  <div class="map-title">{title}</div>
  <div id="map"></div>
  <script type="module" src="./src/main.js"></script>
</body>
</html>
"""


def _render_standalone_preview_html(title: str) -> str:
    """Return a zero-dependency interactive 3D-extruded HTML5 Canvas viewer for ./map.geojson."""
    safe_title = (
        str(title)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    template = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>__TITLE__</title>
  <style>
    * { box-sizing: border-box; }
    html, body { margin: 0; padding: 0; width: 100%; height: 100%; background: #0b1926; overflow: hidden; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; color: #eef2f6; }
    canvas { display: block; width: 100%; height: 100%; cursor: grab; }
    canvas:active { cursor: grabbing; }
    .hud-title {
      position: fixed; top: 14px; left: 16px; z-index: 10;
      padding: 8px 14px; border-radius: 8px;
      background: rgba(11, 25, 38, 0.9); border: 1px solid rgba(201, 162, 63, 0.55);
      color: #f5e6c4; font-size: 13px; letter-spacing: 0.04em;
    }
    .hud-meta { margin-top: 3px; font-size: 10px; color: #9db0c4; }
    .inspector {
      position: fixed; right: 16px; bottom: 16px; z-index: 10; width: 236px;
      padding: 12px 14px; border-radius: 8px;
      background: rgba(14, 20, 28, 0.92); border: 1px solid #c9a23f;
      font-size: 11px; line-height: 1.5; pointer-events: none;
    }
    .inspector strong { color: #f5e6c4; display: block; margin-bottom: 4px; }
  </style>
</head>
<body>
  <div class="hud-title">
    <div>__TITLE__</div>
    <div class="hud-meta" id="hud-meta">Loading H3 GeoJSON... · Drag pan · Scroll zoom</div>
  </div>
  <canvas id="hex-canvas"></canvas>
  <div class="inspector" id="inspector"><strong>Hover a hex tile</strong><span>Move pointer over extruded cells</span></div>
  <script>
    const fmt = (v) => new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 }).format(Number(v) || 0);
    const canvas = document.getElementById('hex-canvas');
    const ctx = canvas.getContext('2d');
    const inspector = document.getElementById('inspector');
    const hudMeta = document.getElementById('hud-meta');
    let dpr = Math.min(window.devicePixelRatio || 1, 2);
    let cells = [];
    let bounds = { minLon: -125, maxLon: -66, minLat: 24, maxLat: 50, cosLat: 0.8 };
    let zoom = 1.0, panX = 0, panY = 0, hovered = null, dragging = false, lastX = 0, lastY = 0;

    function shade(hex, factor) {
      const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex || '#4c7a52');
      if (!m) return hex || '#4c7a52';
      const r = Math.max(0, Math.min(255, Math.round(parseInt(m[1], 16) * factor)));
      const g = Math.max(0, Math.min(255, Math.round(parseInt(m[2], 16) * factor)));
      const b = Math.max(0, Math.min(255, Math.round(parseInt(m[3], 16) * factor)));
      return `rgb(${r},${g},${b})`;
    }

    function pointInPoly(px, py, pts) {
      let inside = false;
      for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
        const xi = pts[i][0], yi = pts[i][1], xj = pts[j][0], yj = pts[j][1];
        if (((yi > py) !== (yj > py)) && (px < ((xj - xi) * (py - yi)) / ((yj - yi) || 1e-9) + xi)) inside = !inside;
      }
      return inside;
    }

    function resize() {
      canvas.width = Math.max(1, Math.floor(window.innerWidth * dpr));
      canvas.height = Math.max(1, Math.floor(window.innerHeight * dpr));
      render();
    }

    function project(lon, lat) {
      const w = canvas.width, h = canvas.height;
      const spanX = Math.max((bounds.maxLon - bounds.minLon) * bounds.cosLat, 0.01);
      const spanY = Math.max(bounds.maxLat - bounds.minLat, 0.01);
      const pad = Math.min(w, h) * 0.1;
      const scale = Math.min((w - pad * 2) / spanX, (h - pad * 2) / (spanY * 0.68)) * zoom;
      const cx = (bounds.minLon + bounds.maxLon) * 0.5;
      const cy = (bounds.minLat + bounds.maxLat) * 0.5;
      return [
        w * 0.5 + panX * dpr + (lon - cx) * bounds.cosLat * scale,
        h * 0.52 + panY * dpr - (lat - cy) * 0.68 * scale,
      ];
    }

    function render() {
      const w = canvas.width, h = canvas.height;
      ctx.fillStyle = '#0b1926';
      ctx.fillRect(0, 0, w, h);
      if (!cells.length) return;
      const extrudeScale = (Math.min(w, h) / 280000) * zoom;
      for (const cell of cells) {
        const base = cell.ring.map(([lon, lat]) => project(lon, lat));
        const lift = Math.max(2, (cell.props.extrude_m || 4000) * extrudeScale);
        const top = base.map(([x, y]) => [x, y - lift]);
        cell._screenTop = top;
        const sideCol = shade(cell.props.color, 0.58);
        ctx.fillStyle = sideCol;
        for (let i = 0; i < base.length - 1; i++) {
          ctx.beginPath();
          ctx.moveTo(base[i][0], base[i][1]);
          ctx.lineTo(base[i + 1][0], base[i + 1][1]);
          ctx.lineTo(top[i + 1][0], top[i + 1][1]);
          ctx.lineTo(top[i][0], top[i][1]);
          ctx.closePath();
          ctx.fill();
        }
        ctx.beginPath();
        top.forEach(([x, y], idx) => (idx === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
        ctx.closePath();
        const isHot = hovered && hovered.props.h3 === cell.props.h3;
        ctx.fillStyle = isHot ? shade(cell.props.color, 1.25) : cell.props.color;
        ctx.fill();
        ctx.strokeStyle = isHot ? '#f5e6c4' : 'rgba(11, 25, 38, 0.72)';
        ctx.lineWidth = isHot ? 2 * dpr : 0.9 * dpr;
        ctx.stroke();
      }
    }

    canvas.addEventListener('mousedown', (e) => { dragging = true; lastX = e.clientX; lastY = e.clientY; });
    window.addEventListener('mouseup', () => { dragging = false; });
    window.addEventListener('mousemove', (e) => {
      if (dragging) {
        panX += e.clientX - lastX;
        panY += e.clientY - lastY;
        lastX = e.clientX; lastY = e.clientY;
        render();
        return;
      }
      const rect = canvas.getBoundingClientRect();
      const px = (e.clientX - rect.left) * dpr, py = (e.clientY - rect.top) * dpr;
      let hit = null;
      for (let i = cells.length - 1; i >= 0; i--) {
        if (cells[i]._screenTop && pointInPoly(px, py, cells[i]._screenTop)) { hit = cells[i]; break; }
      }
      if (hit !== hovered) {
        hovered = hit;
        if (hit) {
          const p = hit.props;
          inspector.innerHTML =
            `<strong>${p.terrain} · ${p.h3}</strong>` +
            `Elevation: ${fmt(p.elev_m)} m<br/>` +
            `Yields: ${fmt(p.food)} Food · ${fmt(p.production)} Prod · ${fmt(p.gold)} Gold`;
        } else {
          inspector.innerHTML = '<strong>Hover a hex tile</strong><span>Move pointer over extruded cells</span>';
        }
        render();
      }
    });
    canvas.addEventListener('wheel', (e) => {
      e.preventDefault();
      zoom = Math.max(0.6, Math.min(5.0, zoom * (e.deltaY > 0 ? 0.9 : 1.1)));
      render();
    }, { passive: false });
    window.addEventListener('resize', resize);

    fetch('./map.geojson')
      .then((r) => r.json())
      .then((gj) => {
        const feats = Array.isArray(gj.features) ? gj.features : [];
        let minLon = Infinity, maxLon = -Infinity, minLat = Infinity, maxLat = -Infinity;
        cells = feats.map((f) => {
          const ring = (f.geometry && f.geometry.coordinates && f.geometry.coordinates[0]) || [];
          let sumLat = 0;
          for (const [lon, lat] of ring) {
            minLon = Math.min(minLon, lon); maxLon = Math.max(maxLon, lon);
            minLat = Math.min(minLat, lat); maxLat = Math.max(maxLat, lat);
            sumLat += lat;
          }
          return { ring, props: f.properties || {}, cLat: ring.length ? sumLat / ring.length : 0 };
        }).sort((a, b) => b.cLat - a.cLat);
        if (Number.isFinite(minLon)) {
          bounds = { minLon, maxLon, minLat, maxLat, cosLat: Math.cos(((minLat + maxLat) * 0.5) * Math.PI / 180) || 0.8 };
        }
        hudMeta.textContent = `${fmt(cells.length)} H3 hex tiles · 3D Extruded · Drag pan · Scroll zoom`;
        resize();
      })
      .catch((err) => { hudMeta.textContent = 'GeoJSON error: ' + err.message; });
  </script>
</body>
</html>
"""
    return template.replace("__TITLE__", safe_title)


def _render_package_json() -> str:
    """Return package.json pinned to maplibre-gl 4.7.1, h3-js 4.1.0, and d3-hexbin."""
    pkg = {
        "name": "monebod-h3-strategy-map",
        "version": "1.0.0",
        "private": True,
        "type": "module",
        "scripts": {
            "dev": "vite",
            "build": "vite build",
            "preview": "vite preview",
        },
        "dependencies": {
            "maplibre-gl": "^4.7.1",
            "h3-js": "^4.1.0",
            "d3-hexbin": "^0.2.2",
        },
        "devDependencies": {
            "vite": "^6.0.0",
        },
    }
    return json.dumps(pkg, indent=2) + "\n"


def _render_playwright_flyover_script() -> str:
    """Return deterministic 60fps Playwright flyover frame capture script (§7.5)."""
    return """import { chromium } from 'playwright';
import fs from 'node:fs';

fs.mkdirSync('flyover_frames', { recursive: true });
const targetUrl = process.env.MAP_DEV_URL || 'http://127.0.0.1:5173';
const browser = await chromium.launch({
  headless: true,
  args: process.platform === 'darwin'
    ? ['--ignore-gpu-blocklist']
    : ['--use-gl=angle', '--use-angle=swiftshader']
});
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
await page.goto(targetUrl, { waitUntil: 'networkidle' });
await page.waitForTimeout(1500);

const keyframes = [
  { center: [-96.5, 38.6], zoom: 4.15, pitch: 36, bearing: 0 },
  { center: [-78.5, 37.8], zoom: 5.6, pitch: 52, bearing: -25 },
  { center: [-106.2, 39.4], zoom: 5.8, pitch: 58, bearing: 18 },
  { center: [-119.5, 37.2], zoom: 5.7, pitch: 54, bearing: -14 },
  { center: [-96.5, 38.6], zoom: 4.15, pitch: 36, bearing: 0 }
];

let frameIdx = 0;
const stepsPerSegment = 90;
for (let k = 0; k < keyframes.length - 1; k++) {
  const a = keyframes[k];
  const b = keyframes[k + 1];
  for (let s = 0; s < stepsPerSegment; s++) {
    const t = s / stepsPerSegment;
    const ease = t * t * (3 - 2 * t);
    const cam = {
      center: [
        a.center[0] + (b.center[0] - a.center[0]) * ease,
        a.center[1] + (b.center[1] - a.center[1]) * ease
      ],
      zoom: a.zoom + (b.zoom - a.zoom) * ease,
      pitch: a.pitch + (b.pitch - a.pitch) * ease,
      bearing: a.bearing + (b.bearing - a.bearing) * ease
    };
    await page.evaluate((c) => window.__flyToKeyframe({ ...c, duration: 0 }), cam);
    await page.screenshot({
      path: `flyover_frames/frame_${String(frameIdx++).padStart(5, '0')}.png`
    });
  }
}
await browser.close();
"""


class H3StrategyMap(BaseTool):
    """Build H3 v4 hexagonal strategy maps and interactive MapLibre GL JS 4.7 bundles."""

    name = "h3_strategy_map"
    version = "1.0.0"
    tier = ToolTier.GENERATE
    capability = "geospatial_maps"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["python:h3", "python:numpy"]
    install_instructions = (
        "Install h3>=4.1.2, numpy, rasterio, geopandas, shapely, and GDAL (gdalwarp, gdaldem) "
        "for real raster pipelines."
    )
    agent_skills = ["d3-viz", "motion-graphics"]
    capabilities = [
        "gdal_epsg4326_preprocessing",
        "h3_v4_hex_tessellation",
        "civ_biome_yield_classification",
        "maplibre_gl_3d_extrusion",
        "playwright_60fps_flyover",
    ]
    best_for = [
        "Building Civilization-style 4X hexagonal strategy maps from USGS 3DEP, NLCD, and Census TIGER",
        "Generating offline synthetic CONUS hex maps and interactive MapLibre GL JS 4.7 bundles",
    ]
    not_good_for = [
        "Turn-by-turn street routing or live vector tile hosting on Vercel",
    ]

    input_schema = {
        "type": "object",
        "required": [],
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["build", "classify", "gdal_commands"],
                "default": "build",
            },
            "offline_sample": {
                "type": "boolean",
                "default": True,
                "description": "Use synthetic CONUS elevation/landcover instead of external GeoTIFFs.",
            },
            "output_dir": {
                "type": "string",
                "description": "Directory where map.geojson, MapLibre bundle, and flyover script are written.",
            },
            "output_path": {
                "type": "string",
                "description": "Optional directory or explicit .geojson file path.",
            },
            "title": {
                "type": "string",
                "default": "US Strategy Map",
            },
            "h3_resolution": {
                "type": "integer",
                "minimum": 0,
                "maximum": 15,
                "default": H3_RES,
            },
            "bounds": {
                "type": "object",
                "properties": {
                    "west": {"type": "number"},
                    "south": {"type": "number"},
                    "east": {"type": "number"},
                    "north": {"type": "number"},
                },
            },
            "seed": {"type": "integer", "default": 42},
            "max_cells": {"type": "integer", "minimum": 1},
            "states_shp": {"type": "string"},
            "dem_tif": {"type": "string"},
            "slope_tif": {"type": "string"},
            "nlcd_tif": {"type": "string"},
            "preprocess_gdal": {"type": "boolean", "default": True},
            "target_res_deg": {"type": "number", "default": 0.01},
            "elev_m": {"type": "number"},
            "slope_deg": {"type": "number"},
            "nlcd": {"type": "integer"},
            "urban_frac": {"type": "number"},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "geojson_path": {"type": "string"},
            "bundle_dir": {"type": "string"},
            "index_html": {"type": "string"},
            "main_js": {"type": "string"},
            "package_json": {"type": "string"},
            "flyover_script": {"type": "string"},
            "map_spec_path": {"type": "string"},
            "tile_count": {"type": "integer"},
            "h3_resolution": {"type": "integer"},
            "biomes_present": {"type": "array", "items": {"type": "string"}},
            "offline_sample": {"type": "boolean"},
            "gdal_commands": {"type": "array", "items": {"type": "string"}},
        },
    }
    artifact_schema = {"artifact": "geospatial_map"}
    resource_profile = ResourceProfile(cpu_cores=2, ram_mb=1024, vram_mb=0, disk_mb=500)
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = ["operation", "offline_sample", "h3_resolution", "bounds", "seed"]
    side_effects = [
        "writes map.geojson, MapLibre GL JS 4.7 bundle, and Playwright flyover script to output_dir"
    ]

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        op = str(inputs.get("operation") or "build").lower()

        if op == "classify":
            elev_m = float(inputs.get("elev_m", 100.0))
            slope_deg = float(inputs.get("slope_deg", 1.5))
            nlcd = int(inputs.get("nlcd", 71))
            urban_frac = float(inputs.get("urban_frac", 0.0))
            terrain, food, prod, gold = classify_tile(elev_m, slope_deg, nlcd, urban_frac)
            return ToolResult(
                success=True,
                data={
                    "terrain": terrain,
                    "color": TERRAIN_SPEC[terrain][0],
                    "food": food,
                    "production": prod,
                    "gold": gold,
                    "extrude_m": compute_extrusion_m(terrain, elev_m),
                },
                duration_seconds=round(time.time() - started, 3),
            )

        if op == "gdal_commands":
            dem = Path(inputs["dem_tif"]) if inputs.get("dem_tif") else Path("data/raw/conus_dem_3dep.tif")
            nlcd = Path(inputs["nlcd_tif"]) if inputs.get("nlcd_tif") else Path("data/raw/nlcd_conus_landcover.tif")
            proc_dir = Path(inputs.get("output_dir") or "data/processed")
            cmds = build_gdal_commands(
                dem_tif=dem,
                nlcd_tif=nlcd,
                processed_dir=proc_dir,
                target_res_deg=float(inputs.get("target_res_deg", 0.01)),
            )
            return ToolResult(
                success=True,
                data={"gdal_commands": [" ".join(c) for c in cmds]},
                duration_seconds=round(time.time() - started, 3),
            )

        if op != "build":
            return ToolResult(success=False, error=f"Unknown operation: {op}")

        raw_out = inputs.get("output_dir") or inputs.get("output_path")
        if not raw_out:
            return ToolResult(success=False, error="output_dir or output_path is required")

        out_candidate = Path(str(raw_out)).expanduser().resolve()
        if out_candidate.suffix.lower() == ".geojson":
            geojson_path = out_candidate
            bundle_dir = out_candidate.parent
        else:
            bundle_dir = out_candidate
            geojson_path = bundle_dir / "map.geojson"

        bundle_dir.mkdir(parents=True, exist_ok=True)
        raw_res = inputs.get("h3_resolution")
        h3_res = int(raw_res) if raw_res is not None else int(inputs.get("resolution", H3_RES))
        if not (0 <= h3_res <= 15):
            return ToolResult(success=False, error=f"h3_resolution must be 0..15, got {h3_res}")

        title = str(inputs.get("title") or "US Strategy Map")
        seed = int(inputs.get("seed", 42))
        max_cells = int(inputs["max_cells"]) if inputs.get("max_cells") else None
        if inputs.get("bounds"):
            bounds = dict(inputs["bounds"])
        elif inputs.get("center_lat") is not None and inputs.get("center_lon") is not None:
            clat = float(inputs["center_lat"])
            clon = float(inputs["center_lon"])
            span = 0.25 if h3_res >= 6 else 1.5
            bounds = {"west": clon - span, "south": clat - span, "east": clon + span, "north": clat + span}
        else:
            bounds = dict(CONUS_BOUNDS)

        has_rasters = bool(inputs.get("dem_tif") and inputs.get("nlcd_tif"))
        offline_sample = bool(inputs.get("offline_sample", not has_rasters))
        gdal_commands: list[str] = []

        try:
            if offline_sample:
                features = build_offline_hex_features(
                    bounds=bounds,
                    h3_resolution=h3_res,
                    seed=seed,
                    max_cells=max_cells,
                )
            else:
                if not has_rasters:
                    return ToolResult(
                        success=False,
                        error="dem_tif and nlcd_tif are required when offline_sample=False",
                    )
                dem_tif = Path(str(inputs["dem_tif"])).expanduser().resolve()
                nlcd_tif = Path(str(inputs["nlcd_tif"])).expanduser().resolve()
                slope_raw = inputs.get("slope_tif")
                states_raw = inputs.get("states_shp")
                states_shp = Path(str(states_raw)).expanduser().resolve() if states_raw else None

                if inputs.get("preprocess_gdal", True) or not slope_raw:
                    proc_dir = bundle_dir / "processed"
                    gdal_res = preprocess_rasters_with_gdal(
                        dem_tif=dem_tif,
                        nlcd_tif=nlcd_tif,
                        processed_dir=proc_dir,
                        target_res_deg=float(inputs.get("target_res_deg", 0.01)),
                    )
                    dem_1km = gdal_res["dem_1km_tif"]
                    slope_1km = gdal_res["slope_1km_tif"]
                    nlcd_1km = gdal_res["nlcd_1km_tif"]
                    gdal_commands = gdal_res["commands"]
                else:
                    dem_1km = dem_tif
                    slope_1km = Path(str(slope_raw)).expanduser().resolve()
                    nlcd_1km = nlcd_tif

                features = build_raster_hex_features(
                    dem_tif=dem_1km,
                    slope_tif=slope_1km,
                    nlcd_tif=nlcd_1km,
                    states_shp=states_shp,
                    bounds=inputs.get("bounds"),
                    h3_resolution=h3_res,
                    max_cells=max_cells,
                )
        except Exception as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                duration_seconds=round(time.time() - started, 3),
            )

        if not features:
            return ToolResult(
                success=False,
                error="No H3 hex features produced for the supplied bounds/rasters.",
                duration_seconds=round(time.time() - started, 3),
            )

        geojson_payload = {"type": "FeatureCollection", "features": features}
        geojson_path.write_text(json.dumps(geojson_payload, indent=2), encoding="utf-8")

        # Also place public copy under public/map.geojson for Vite dev server convenience
        public_dir = bundle_dir / "public"
        public_dir.mkdir(parents=True, exist_ok=True)
        (public_dir / "map.geojson").write_text(
            json.dumps(geojson_payload, indent=2), encoding="utf-8"
        )

        center_lon = 0.5 * (float(bounds["west"]) + float(bounds["east"]))
        center_lat = 0.5 * (float(bounds["south"]) + float(bounds["north"]))

        src_dir = bundle_dir / "src"
        src_dir.mkdir(parents=True, exist_ok=True)
        main_js_path = src_dir / "main.js"
        main_js_path.write_text(
            _render_maplibre_main_js(geojson_rel="./map.geojson", center=[round(center_lon, 3), round(center_lat, 3)]),
            encoding="utf-8",
        )

        index_html_path = bundle_dir / "index.html"
        index_html_path.write_text(_render_index_html(title), encoding="utf-8")

        preview_html_path = bundle_dir / "preview.html"
        preview_html_path.write_text(_render_standalone_preview_html(title), encoding="utf-8")

        package_json_path = bundle_dir / "package.json"
        package_json_path.write_text(_render_package_json(), encoding="utf-8")

        scripts_dir = bundle_dir / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)
        flyover_path = scripts_dir / "capture_flyover.mjs"
        flyover_path.write_text(_render_playwright_flyover_script(), encoding="utf-8")

        biomes_present = sorted({str(f["properties"]["terrain"]) for f in features})
        map_spec = {
            "version": "1.0",
            "title": title,
            "projection": "mercator",
            "bounds": {
                "west": float(bounds["west"]),
                "south": float(bounds["south"]),
                "east": float(bounds["east"]),
                "north": float(bounds["north"]),
            },
            "h3_resolution": h3_res,
            "data_sources": [
                {
                    "id": "offline-synthetic" if offline_sample else "usgs-3dep-nlcd",
                    "provider": "synthetic" if offline_sample else "usgs_mrlc_census",
                    "dataset_name": (
                        "Synthetic CONUS DEM + NLCD"
                        if offline_sample
                        else "USGS 3DEP DEM + MRLC NLCD + Census TIGER"
                    ),
                }
            ],
            "hex_cells_summary": {
                "total_cells": len(features),
                "terrain_classes": biomes_present,
                "yield_fields": ["food", "production", "gold", "extrude_m"],
            },
            "renderer": {
                "engine": "maplibre_gl",
                "style_path": str(main_js_path),
                "tiles_dir": str(bundle_dir),
                "output_preview_path": str(geojson_path),
            },
        }
        map_spec_path = bundle_dir / "geospatial_map.json"
        map_spec_path.write_text(json.dumps(map_spec, indent=2), encoding="utf-8")

        artifacts = [
            str(geojson_path),
            str(preview_html_path),
            str(index_html_path),
            str(main_js_path),
            str(package_json_path),
            str(flyover_path),
            str(map_spec_path),
        ]

        return ToolResult(
            success=True,
            data={
                "geojson_path": str(geojson_path),
                "bundle_dir": str(bundle_dir),
                "preview_html": str(preview_html_path),
                "index_html": str(index_html_path),
                "main_js": str(main_js_path),
                "package_json": str(package_json_path),
                "flyover_script": str(flyover_path),
                "map_spec_path": str(map_spec_path),
                "tile_count": len(features),
                "h3_resolution": h3_res,
                "biomes_present": biomes_present,
                "offline_sample": offline_sample,
                "gdal_commands": gdal_commands,
            },
            artifacts=artifacts,
            seed=seed,
            duration_seconds=round(time.time() - started, 3),
        )
