# Scene Director — Dynamic Relighting Pipeline

## Goal

Define light trajectories, raymarch shadow constraints, and material calibration zones in `scene_plan`.

## Specifications

- Specify initial light vector `(x, y, z)`, cone inner/outer angles, intensity, and RGB color.
- Define animated sweep keyframes (start azimuth, end azimuth, elevation arc, duration in seconds) when outputting an MP4 sweep.
- Record thin-silhouette occlusion targets requiring `delta < 0.06` in `computeShadow()`.
