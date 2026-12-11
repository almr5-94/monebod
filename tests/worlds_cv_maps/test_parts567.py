"""Integration and contract tests for Parts 5, 6, and 7 tools.

Covers:
1. GpuPreflight hardware/binary probe
2. ComfyUIClient video-diffusion policy refusal (Runway-MCP-only)
3. VisualQaGate black-video rejection and valid-video pass + contact sheet
4. ProceduralDspSynth 48 kHz stereo PCM16 WAV synthesis (> -40 dBFS)
5. BiomechanicsGrader differential grading (clean > flawed Push Press score)
6. H3StrategyMap offline synthetic + GDAL EPSG:4326 GeoTIFF pipelines,
   [lon, lat] ring invariant, h3.is_valid_cell, MapLibre 4.7 + Playwright bundle
7. ProceduralZeroAssetWorlds (turtle_black_hole, twisted_skyline, stone_murmuration)
   and flock_telemetry.json -> ProceduralDspSynth round-trip
"""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

import h3
import numpy as np
import pytest
from scipy.io import wavfile

from tools._comfyui.client import ComfyUIClient
from tools.analysis.gpu_preflight import GpuPreflight
from tools.analysis.visual_qa_gate import VisualQaGate
from tools.audio.procedural_dsp_synth import ProceduralDspSynth
from tools.cv.biomechanics_grader import BiomechanicsGrader
from tools.geospatial.h3_strategy_map import (
    TERRAIN_SPEC,
    H3StrategyMap,
    compute_extrusion_m,
)
from tools.geospatial.procedural_worlds import ProceduralZeroAssetWorlds
from tools.tool_registry import ToolRegistry


def _make_push_press_rep(*, clean: bool) -> list[dict[str, float]]:
    """Synthesize a single Push Press rep through idle->dip->press->lockout->lower->idle."""
    frames: list[dict[str, float]] = []
    dt = 1.0 / 30.0
    t = 0.0

    def push(n: int, **kw: float) -> None:
        nonlocal t
        for _ in range(n):
            row = {"t": round(t, 4), **kw}
            frames.append(row)
            t += dt

    # 1. Idle rack
    push(
        6,
        elbow_deg=65.0,
        torso_deg=1.0,
        lowback_mm=0.0,
        knee_deg=176.0,
        forearm_deg=2.0,
        bar_midfoot_cm=0.5,
        bar_vs_sh_cm=0.0,
        bar_speed_ms=0.0,
    )
    # 2. Dip
    dip_knee = 130.0 if clean else 158.0
    dip_torso = 2.0 if clean else 16.0
    push(
        6,
        elbow_deg=65.0,
        torso_deg=dip_torso,
        lowback_mm=1.0,
        knee_deg=dip_knee,
        forearm_deg=3.0,
        bar_midfoot_cm=0.5,
        bar_vs_sh_cm=-4.0,
        bar_speed_ms=-0.25,
    )
    # 3. Press
    for i in range(10):
        frac = (i + 1) / 10.0
        push(
            1,
            elbow_deg=70.0 + frac * (105.0 if clean else 80.0),
            torso_deg=2.0 if clean else 12.0,
            lowback_mm=-2.0 if clean else 22.0,
            knee_deg=174.0,
            forearm_deg=3.0 if clean else 14.0,
            bar_midfoot_cm=1.0 if clean else 10.0,
            bar_vs_sh_cm=9.0 + frac * 40.0,
            bar_speed_ms=0.85 if i < 8 else 0.45,
        )
    # 4. Lockout hold
    push(
        10,
        elbow_deg=176.0 if clean else 154.0,
        torso_deg=2.0 if clean else 14.0,
        lowback_mm=-4.0 if clean else 24.0,
        knee_deg=177.0,
        forearm_deg=2.0 if clean else 14.0,
        bar_midfoot_cm=0.5 if clean else 11.0,
        bar_vs_sh_cm=58.0,
        bar_speed_ms=0.0,
    )
    # 5. Lower (controlled >= 0.45s vs uncontrolled < 0.45s)
    lower_frames = 20 if clean else 6
    for i in range(lower_frames):
        frac = (i + 1) / float(lower_frames)
        push(
            1,
            elbow_deg=170.0 - frac * 100.0,
            torso_deg=2.0 if clean else 10.0,
            lowback_mm=0.0,
            knee_deg=175.0,
            forearm_deg=3.0 if clean else 18.0,
            bar_midfoot_cm=1.0,
            bar_vs_sh_cm=55.0 - frac * 50.0,
            bar_speed_ms=-0.45 if clean else -1.5,
        )
    # 6. Return to rack
    push(
        6,
        elbow_deg=65.0,
        torso_deg=1.0,
        lowback_mm=0.0,
        knee_deg=176.0,
        forearm_deg=2.0 if clean else 18.0,
        bar_midfoot_cm=0.5,
        bar_vs_sh_cm=0.0,
        bar_speed_ms=0.0,
    )
    return frames


def test_gpu_preflight_probe_and_thresholds():
    tool = GpuPreflight()
    assert tool.name == "gpu_preflight"

    res = tool.execute({})
    assert res.success, res.error
    data = res.data
    assert "cuda_available" in data
    assert "ffmpeg" in data
    assert "comfyui_launch_flags" in data
    assert isinstance(data["comfyui_launch_flags"], list)
    assert data["ffmpeg"] is True

    # Impossible VRAM floor must fail preflight cleanly
    fail_res = tool.execute({"min_vram_mb": 99_999_999})
    assert fail_res.success is False
    assert fail_res.error and "VRAM" in fail_res.error


@pytest.mark.parametrize(
    "workflow",
    [
        {
            "1": {"class_type": "WanImageToVideo", "inputs": {}},
            "2": {"class_type": "KSampler", "inputs": {}},
        },
        {
            "1": {"class_type": "EmptyHunyuanLatentVideo", "inputs": {}},
        },
        {
            "1": {"class_type": "LTXVConditioning", "inputs": {}},
        },
        {
            "1": {"class_type": "KSampler", "inputs": {}},
            "2": {"class_type": "VHS_VideoCombine", "inputs": {}},
        },
    ],
)
def test_comfyui_client_refuses_video_diffusion_workflows(workflow):
    client = ComfyUIClient(server_url="http://127.0.0.1:19999")
    with pytest.raises(PermissionError, match="Runway MCP"):
        client.submit(workflow)


def test_visual_qa_gate_rejects_black_video_and_passes_dynamic(tmp_path: Path):
    black_mp4 = tmp_path / "black.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:r=15:d=1.5",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(black_mp4),
        ],
        check=True,
        capture_output=True,
    )

    gate = VisualQaGate()
    black_res = gate.execute(
        {
            "input_path": str(black_mp4),
            "output_dir": str(tmp_path / "qa_black"),
            "num_frames": 6,
        }
    )
    assert black_res.success is False
    assert black_res.data["passed"] is False
    assert black_res.data["blank_frames"]
    assert black_res.data["clipped_frames"]

    # Dynamic color bars should pass VisualQaGate and produce contact_sheet.png
    good_mp4 = tmp_path / "good.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=15:duration=1.5",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(good_mp4),
        ],
        check=True,
        capture_output=True,
    )
    good_res = gate.execute(
        {
            "input_path": str(good_mp4),
            "output_dir": str(tmp_path / "qa_good"),
            "num_frames": 6,
        }
    )
    assert good_res.success, good_res.error
    assert good_res.data["passed"] is True
    assert Path(good_res.data["contact_sheet"]).is_file()


def test_procedural_dsp_synth_48khz_stereo_above_minus_40_dbfs(tmp_path: Path):
    wav_path = tmp_path / "synth_test.wav"
    synth = ProceduralDspSynth()
    res = synth.execute(
        {
            "output_path": str(wav_path),
            "duration_seconds": 3.0,
            "seed": 7,
        }
    )
    assert res.success, res.error
    assert wav_path.is_file()

    sr, samples = wavfile.read(wav_path)
    assert sr == 48000
    assert samples.ndim == 2
    assert samples.shape[1] == 2
    assert samples.dtype == np.int16

    norm = samples.astype(np.float64) / 32767.0
    rms = float(np.sqrt(np.mean(norm**2)))
    rms_dbfs = 20.0 * math.log10(max(rms, 1e-12))
    assert rms_dbfs > -40.0, f"Expected RMS > -40 dBFS, got {rms_dbfs:.2f} dBFS"


def test_biomechanics_grader_differential_clean_gt_flawed():
    grader = BiomechanicsGrader()
    clean_res = grader.execute(
        {
            "operation": "grade_telemetry",
            "fps": 30.0,
            "telemetry": _make_push_press_rep(clean=True),
        }
    )
    flawed_res = grader.execute(
        {
            "operation": "grade_telemetry",
            "fps": 30.0,
            "telemetry": _make_push_press_rep(clean=False),
        }
    )
    assert clean_res.success, clean_res.error
    assert flawed_res.success, flawed_res.error
    assert clean_res.data["rep_count"] >= 1
    assert flawed_res.data["rep_count"] >= 1

    clean_score = clean_res.data["overall_score"]
    flawed_score = flawed_res.data["overall_score"]
    assert clean_score is not None and flawed_score is not None
    assert clean_score > flawed_score, (
        f"Expected clean score ({clean_score}) > flawed score ({flawed_score})"
    )
    assert clean_score >= 95
    assert flawed_score < 85


def test_h3_strategy_map_offline_lon_lat_and_bundle(tmp_path: Path):
    registry = ToolRegistry()
    registry.discover("tools.geospatial")
    assert "h3_strategy_map" in {
        t.name for t in registry.get_by_capability("geospatial_maps")
    }

    out_dir = tmp_path / "us_hex_map"
    tool = H3StrategyMap()
    assert tool.name == "h3_strategy_map"
    assert tool.capability == "geospatial_maps"

    res = tool.execute(
        {
            "operation": "build",
            "offline_sample": True,
            "output_dir": str(out_dir),
            "h3_resolution": 3,
            "title": "US Strategy Map",
        }
    )
    assert res.success, res.error
    geojson_path = Path(res.data["geojson_path"])
    assert geojson_path.is_file()
    assert Path(res.data["index_html"]).is_file()
    assert Path(res.data["main_js"]).is_file()
    assert Path(res.data["flyover_script"]).is_file()

    payload = json.loads(geojson_path.read_text(encoding="utf-8"))
    assert payload["type"] == "FeatureCollection"
    features = payload["features"]
    assert len(features) >= 100

    biomes_seen = set()
    for feat in features:
        props = feat["properties"]
        cid = props["h3"]
        assert h3.is_valid_cell(cid)
        terrain = props["terrain"]
        assert terrain in TERRAIN_SPEC
        biomes_seen.add(terrain)

        # Verify extrusion formula: ext_base + max(0, elev) * 14.0
        expected_ext = compute_extrusion_m(terrain, props["elev_m"])
        assert abs(props["extrude_m"] - expected_ext) <= 2

        ring = feat["geometry"]["coordinates"][0]
        assert ring[0] == ring[-1], "GeoJSON polygon ring must be closed"
        for pt in ring:
            lon, lat = pt[0], pt[1]
            # CONUS longitudes are negative [-130, -60]; latitudes are positive [20, 55]
            assert -135.0 <= lon <= -60.0, f"Expected CONUS lon first, got {pt}"
            assert 20.0 <= lat <= 55.0, f"Expected CONUS lat second, got {pt}"

    # Should synthesize diverse biomes including Mountain and Coast/Urban/Forest/Desert
    assert len(biomes_seen) >= 6

    main_js = Path(res.data["main_js"]).read_text(encoding="utf-8")
    assert "fill-extrusion" in main_js
    assert "h3.gridDisk" in main_js
    assert "maplibre-gl" in main_js

    pkg_json = json.loads(Path(res.data["package_json"]).read_text(encoding="utf-8"))
    assert pkg_json["dependencies"]["maplibre-gl"].startswith("^4.7")

    flyover_js = Path(res.data["flyover_script"]).read_text(encoding="utf-8")
    assert "playwright" in flyover_js
    assert "__flyToKeyframe" in flyover_js


def test_h3_strategy_map_gdal_geotiff_preprocessing(tmp_path: Path):
    import rasterio
    from rasterio.transform import from_origin

    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    dem_tif = raw_dir / "dem.tif"
    nlcd_tif = raw_dir / "nlcd.tif"

    # Write small 20x20 synthetic GeoTIFFs in EPSG:4326 over Colorado Rockies [-107..-105, 38..40]
    transform = from_origin(-107.0, 40.0, 0.1, 0.1)
    dem_arr = np.full((20, 20), 2200.0, dtype=np.float32)
    nlcd_arr = np.full((20, 20), 42, dtype=np.uint8)

    with rasterio.open(
        dem_tif,
        "w",
        driver="GTiff",
        height=20,
        width=20,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=transform,
    ) as dst:
        dst.write(dem_arr, 1)

    with rasterio.open(
        nlcd_tif,
        "w",
        driver="GTiff",
        height=20,
        width=20,
        count=1,
        dtype="uint8",
        crs="EPSG:4326",
        transform=transform,
    ) as dst:
        dst.write(nlcd_arr, 1)

    out_dir = tmp_path / "gdal_out"
    res = H3StrategyMap().execute(
        {
            "operation": "build",
            "offline_sample": False,
            "dem_tif": str(dem_tif),
            "nlcd_tif": str(nlcd_tif),
            "output_dir": str(out_dir),
            "h3_resolution": 4,
            "target_res_deg": 0.05,
        }
    )
    assert res.success, res.error
    assert len(res.data["gdal_commands"]) == 3
    assert any("gdalwarp" in c and "EPSG:4326" in c for c in res.data["gdal_commands"])
    assert any("gdaldem slope" in c for c in res.data["gdal_commands"])
    assert res.data["tile_count"] >= 1
    assert "Mountain" in res.data["biomes_present"]


def test_procedural_zero_asset_worlds_all_archetypes_and_dsp_roundtrip(tmp_path: Path):
    registry = ToolRegistry()
    registry.discover("tools.geospatial")
    assert "procedural_zero_asset_worlds" in {
        t.name for t in registry.get_by_capability("3d_world_generation")
    }

    tool = ProceduralZeroAssetWorlds()
    assert tool.name == "procedural_zero_asset_worlds"
    assert tool.capability == "3d_world_generation"

    # 1. turtle_black_hole (§7.1)
    tbh_dir = tmp_path / "turtle_black_hole"
    tbh_res = tool.execute(
        {"operation": "build", "world_type": "turtle_black_hole", "output_dir": str(tbh_dir)}
    )
    assert tbh_res.success, tbh_res.error
    tbh_js = Path(tbh_res.data["world_js"]).read_text(encoding="utf-8")
    assert "GLTFLoader" not in tbh_js and "TextureLoader" not in tbh_js
    assert "fbm2D" in tbh_js
    assert "for(int i=0; i<96; i++)" in tbh_js
    assert "smoothstep(1.65,2.05,hr)" in tbh_js
    assert "frustumCulled = false" in tbh_js
    assert "window.__stepFrame" in tbh_js
    assert Path(tbh_res.data["index_html"]).is_file()

    # 2. twisted_skyline (§7.2)
    sky_dir = tmp_path / "twisted_skyline"
    sky_res = tool.execute(
        {"operation": "build", "world_type": "twisted_skyline", "output_dir": str(sky_dir)}
    )
    assert sky_res.success, sky_res.error
    sky_js = Path(sky_res.data["world_js"]).read_text(encoding="utf-8")
    assert "PMREMGenerator" in sky_js
    assert "GTAOPass" in sky_js
    assert "UnrealBloomPass" in sky_js
    assert "ACESFilmicToneMapping" in sky_js
    assert "OutputPass" in sky_js
    assert Path(sky_res.data["index_html"]).is_file()

    # 3. stone_murmuration (§7.3) + flock_telemetry.json -> ProceduralDspSynth
    mur_dir = tmp_path / "stone_murmuration"
    mur_res = tool.execute(
        {
            "operation": "build",
            "world_type": "stone_murmuration",
            "output_dir": str(mur_dir),
            "duration_seconds": 2.5,
            "fps": 60,
        }
    )
    assert mur_res.success, mur_res.error
    mur_js = Path(mur_res.data["world_js"]).read_text(encoding="utf-8")
    assert "const N = 2400;" in mur_js
    assert "voronoi3D" in mur_js
    assert "dFdx" in mur_js and "dFdy" in mur_js
    assert "window.__stepFrame" in mur_js

    tele_path = Path(mur_res.data["telemetry_path"])
    assert tele_path.is_file()
    tele_rows = json.loads(tele_path.read_text(encoding="utf-8"))
    assert len(tele_rows) == 150
    assert {"t", "mean_speed", "collision_rate", "stereo_pan"} <= set(tele_rows[0].keys())

    wav_out = mur_dir / "murmuration_audio.wav"
    dsp_res = ProceduralDspSynth().execute(
        {"output_path": str(wav_out), "telemetry_path": str(tele_path)}
    )
    assert dsp_res.success, dsp_res.error
    sr, samples = wavfile.read(wav_out)
    assert sr == 48000
    assert samples.shape[1] == 2
    rms = float(np.sqrt(np.mean((samples.astype(np.float64) / 32767.0) ** 2)))
    assert 20.0 * math.log10(max(rms, 1e-12)) > -40.0
