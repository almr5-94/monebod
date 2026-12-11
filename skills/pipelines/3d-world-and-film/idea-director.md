# Idea Director — 3D World & Film Pipeline

## Goal

Define the world concept, architectural/biome aesthetic, and camera journey in `brief`.

## Process

1. Identify whether the project uses external CC0 GLB/HDRI assets (`threejs_asset_catalog` / PolyHaven), pure-Python procedural `bmesh` modeling (`badger_stationmaster` / `lighthouse`), or zero-asset GLSL/Three.js (`turtle_black_hole`, `twisted_skyline`, `stone_murmuration`).
2. Establish core mood, time of day, lighting model (`AgX` volumetrics vs `PMREMGenerator` Rayleigh sky vs `ACESFilmic`), and target FPS (`24` for `bpy` films, `30`/`60` for Three.js/R3F).
