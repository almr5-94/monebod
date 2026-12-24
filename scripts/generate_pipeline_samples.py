#!/usr/bin/env python3
"""Generate lightweight, authentic example media for all 30 Monebod pipelines.

Outputs live in ``backlot/samples/<pipeline_id>/`` (served at ``/samples/...``) plus
``backlot/samples/manifest.json`` and a 6x5 inspection contact sheet if requested.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageOps
from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO / "backlot" / "samples"

sys.path.insert(0, str(REPO / "scripts"))
from pipeline_sample_scenes import build_scene_html  # noqa: E402

SAMPLE_META: dict[str, dict[str, str]] = {
    "cinematic": {
        "mediaKind": "LIVE FILM CUT",
        "outputSpec": "16:9 24 fps H.264 Master · Runway MCP + EBU R128",
        "caption": "Real 16:9 graded montage cut from projects/sard-momentum-montage.",
        "captionAr": "مقطع حقيقي 16:9 من مشروع سرد التوثيقي مع معالجة لونية وصوتية.",
    },
    "animated-explainer": {
        "mediaKind": "REMOTION JSX",
        "outputSpec": "1080p 24 fps MP4 · Word-Synced Narration & Spring Nodes",
        "caption": "Diagram-led Remotion composition with animated flow pulses and lower-thirds.",
        "captionAr": "فيديو شرح تقني تفاعلي بمحرك Remotion مع مزامنة الصوت والرسوم.",
    },
    "animation": {
        "mediaKind": "KINETIC TYPE",
        "outputSpec": "1080p 60 fps ProRes / H.264 · Procedural Timing & Ease",
        "caption": "Swiss editorial kinetic typography with geometric stagger and timing curves.",
        "captionAr": "موشن جرافيكس وتايبوجرافي حركي بضبط إيقاع برمجي.",
    },
    "character-animation": {
        "mediaKind": "2D RIG + LIPSYNC",
        "outputSpec": "24 fps HyperFrames Capture · Reusable SVG Joint Rig",
        "caption": "Expressive 2D rigged character with viseme mouth states and joint hierarchy.",
        "captionAr": "تحريك شخصية ثنائية الأبعاد مع ربط المفاصل وتزامن الشفاه.",
    },
    "documentary-montage": {
        "mediaKind": "CORPUS MONTAGE",
        "outputSpec": "16:9 Archival Edit · Semantic Clip Retrieval + Loudnorm",
        "caption": "Real thematic documentary cut assembled from indexed archival footage.",
        "captionAr": "مونتاج وثائقي حقيقي مستخرج دلاليا من أرشيف اللقطات.",
    },
    "talking-head": {
        "mediaKind": "A-ROLL + B-ROLL",
        "outputSpec": "Transcript Cut + Highlighted Captions · -14 LUFS",
        "caption": "Presenter A-roll trimmed via transcript with dynamic lower-thirds and waveform.",
        "captionAr": "فيديو متحدث مباشر مع مونتاج النص وإبراز الكلمات وموازنة الصوت.",
    },
    "screen-demo": {
        "mediaKind": "PRODUCT TOUR",
        "outputSpec": "1080p Browser Capture + Animated Cursor & Zoom Callouts",
        "caption": "Interactive UI tour featuring spotlight focus frames and cursor choreography.",
        "captionAr": "جولة تطبيق تفاعلية مع تكبير ذكي وحركة مؤشر سلسة.",
    },
    "hybrid": {
        "mediaKind": "FOOTAGE + HUD",
        "outputSpec": "Dawn Live Plate + Composited Telemetry Graphic Layer",
        "caption": "Real live timelapse plate composited with crisp designed overlay layers.",
        "captionAr": "دمج لقطات حية حقيقية مع طبقات جرافيكس مصممة فوقها.",
    },
    "avatar-spokesperson": {
        "mediaKind": "AVATAR KEYNOTE",
        "outputSpec": "Runway Aleph Presenter + Executive Deck Lower-Thirds",
        "caption": "Spokesperson presenter framed alongside keynote bullets after human election.",
        "captionAr": "مقدم افتراضي مع شرائح عرض تنفيذية بعد اعتماد التكلفة.",
    },
    "clip-factory": {
        "mediaKind": "MULTI-CUT 9:16",
        "outputSpec": "16:9 Source -> Scored 9:16 Reels + ASS Karaoke",
        "caption": "Automatic hook scoring and vertical reframing into short-form 9:16 cuts.",
        "captionAr": "استخراج مقاطع طولية 9:16 من الندوات مع تقييم الخطاف والنصوص.",
    },
    "podcast-repurpose": {
        "mediaKind": "SPEAKER WAVEFORM",
        "outputSpec": "Diarized Dual-Speaker Card + Live Waveform + Captions",
        "caption": "Long-form podcast audio transformed into diarized speaker quote reels.",
        "captionAr": "تحويل البودكاست لمقاطع مرئية مع تمييز المتحدثين والموجة الصوتية.",
    },
    "localization-dub": {
        "mediaKind": "RTL EN -> ar-KW",
        "outputSpec": "Subtitle Translation + Dubbing + Latin 0-9 Enforcement",
        "caption": "Bilingual localization with Kuwaiti Arabic RTL and strict Latin 0-9 numerals.",
        "captionAr": "توطين ودبلجة للعربية بنظام RTL مع التزام صارم بالأرقام اللاتينية 0-9.",
    },
    "kli-daily-reel": {
        "mediaKind": "9:16 KLI REEL",
        "outputSpec": "Automated 9:16 Arabic Legal Reel · ar-KW-u-nu-latn · Judge QA",
        "caption": "Kuwait Legal Info vertical reel in OFL Cairo type with Latin 0-9 dates.",
        "captionAr": "ريلز قانوني عمودي 9:16 بخط Cairo وأرقام 0-9 مع بوابة التحكيم.",
    },
    "editorial-magazine": {
        "mediaKind": "PRINT SPREAD",
        "outputSpec": "CMYK PDF + OFL Type + Archival Fragments (Real Smoke Issue)",
        "caption": "Actual rendered spreads from projects/editorial-smoke with Met CC0 cutouts.",
        "captionAr": "صفحات حقيقية من مشروع المجلة التحريرية مع قصاصات متحف المتروبوليتان.",
    },
    "magazine": {
        "mediaKind": "ISSUE LAYOUT",
        "outputSpec": "Multi-Page Screen & Print PDF · WeasyPrint / Chromium",
        "caption": "Actual rendered spreads from projects/print-demo-magazine/montage-issue-01.",
        "captionAr": "صفحات حقيقية من منشور Montage متعدد الصفحات بصيغة PDF.",
    },
    "image-studio": {
        "mediaKind": "SOCIAL PACK",
        "outputSpec": "1:1 + 4:5 + 9:16 + 16:9 Spec-Locked Stills & Carousels",
        "caption": "Actual rendered social campaign suite from projects/print-demo-images.",
        "captionAr": "حزمة تصاميم حقيقية لمنصات التواصل بمقاسات متعددة.",
    },
    "family-tree": {
        "mediaKind": "WALL PRINT",
        "outputSpec": "Print PDF + SVG · up to 300 × 200 cm · every name checked",
        "caption": "A painted tree for the men, the women of the family, and everyone, from the family's own list. The names shown are made up.",
        "captionAr": "شجرة مرسومة للرجال ولبنات العائلة وللجميع من كشف العائلة نفسه، والأسماء الظاهرة للتوضيح.",
    },
    "maison-issue": {
        "mediaKind": "MAISON ISSUE",
        "outputSpec": "Collectible Monograph · Face Gate + Critique Sheet + Anti-AI QA",
        "caption": "Actual monograph pages from projects/maison-water passed Maison critique.",
        "captionAr": "صفحات حقيقية من إصدار ميزون المائي مجتازة لبوابة النقد.",
    },
    "maison-campaign": {
        "mediaKind": "CAMPAIGN PLATE",
        "outputSpec": "Brand-Linted Single-Object Campaign + Critic Sheet",
        "caption": "Actual sundial campaign keyframe and critic contact sheet from maison-sundial.",
        "captionAr": "لقطة حملة ميزون الفاخرة مع ورقة النقد البصري.",
    },
    "maison-drawing-series": {
        "mediaKind": "DRAWING SERIES",
        "outputSpec": "Style-Locked Numbered Ink Series on Archival Paper",
        "caption": "Actual numbered ink study pages from projects/maison-drawings.",
        "captionAr": "لوحات سلسلة رسوم ميزون المرقمة بستايل ثابت على ورق أرشيفي.",
    },
    "framework-smoke": {
        "mediaKind": "CONTRACT GATE",
        "outputSpec": "2-Stage Determinism & decision_log.json Schema Check",
        "caption": "Minimal pipeline smoke runner verifying checkpoints and SSE event parity.",
        "captionAr": "فحص عقود البيانات والمراحل لضمان اتساق الحفظ والمراقبة.",
    },
    "3d-world-and-film": {
        "mediaKind": "BLENDER 4.5 3D",
        "outputSpec": "Blender 4.5 LTS Procedural PBR Studio Orbit · 640x360 MP4",
        "caption": "Real headless Blender 4.5 PBR render of a lit obsidian and brass monolith.",
        "captionAr": "تصيير ثلاثي الأبعاد حقيقي بمحرك Blender 4.5 لإضاءة ومواد PBR.",
    },
    "dynamic-relighting": {
        "mediaKind": "G-BUFFER PBR",
        "outputSpec": "Three.js Deferred Normal + Depth Relighting · ACESFilmic GLSL",
        "caption": "Real-time dual-light azimuth/elevation relighting over single-photo normals.",
        "captionAr": "إعادة إضاءة فيزيائية تفاعلية عبر خرائط العمق والأسطح GLSL.",
    },
    "geospatial-strategy-map": {
        "mediaKind": "H3 + DEM MAP",
        "outputSpec": "H3 Res-6 [lon, lat] Hex Extrusion · MapLibre GL JS 4.7",
        "caption": "Hexagonal biome terrain map with glowing corridor vector flyover.",
        "captionAr": "خريطة تضاريس سداسية H3 ثلاثية الأبعاد مع مسارات استراتيجية.",
    },
    "parallax-scrollytelling": {
        "mediaKind": "RGBA PARALLAX",
        "outputSpec": "Multi-Plane Alpha Depth Planes + Scroll-Scrubbed Motion",
        "caption": "Layered alpha landscape planes scrolling at calibrated parallax speeds.",
        "captionAr": "مشهد ويب متعدد الطبقات يتحرك بتمرير متوازي للعمق.",
    },
    "sprite-and-2d-game": {
        "mediaKind": "PHASER 3 RPG",
        "outputSpec": "SceneFromImage.ts · ySortLayer + Water Bridge Collider",
        "caption": "Top-down 2D RPG stage generated from single image decomposition.",
        "captionAr": "لعبة ثنائية الأبعاد بمنظور علوي من تفكيك صورة واحدة وربط الفيزياء.",
    },
    "website-builder": {
        "mediaKind": "SELF-HOST WEB",
        "outputSpec": "Vite + React / Astro Static + nginx tar.gz · EN + ar-KW RTL",
        "caption": "Responsive desktop & Kuwaiti RTL mobile site bundle with OFL fonts.",
        "captionAr": "موقع ويب تفاعلي للاستضافة الذاتية بدعم الإنجليزية والعربية 0-9.",
    },
    "mobile-app-builder": {
        "mediaKind": "FLUTTER iOS/APK",
        "outputSpec": "Signed .apk / .aab + Xcode Archive (CHZPP8J8LH) · Impeller",
        "caption": "Cross-platform Flutter viewport preview with signed Android & iOS exports.",
        "captionAr": "تطبيق جوال Flutter لنظامي Android وiOS مع حزم التصدير الموقعة.",
    },
    "beat-synced-mv": {
        "mediaKind": "128 BPM MV",
        "outputSpec": "Whisper + Librosa HPSS 8-Beat Cuts · 24 fps BT.709 QA",
        "caption": "Music-synchronized stylized cuts locked to beat onsets and spectrum energy.",
        "captionAr": "فيديو موسيقي متزامن مع الإيقاع بتحليل الطيف والنبض.",
    },
    "motion-canvas-explainer": {
        "mediaKind": "MOTION CANVAS",
        "outputSpec": "@motion-canvas/2d Procedural Splines -> FFmpeg RGBA Pipe",
        "caption": "Programmatic vector curve animation synced cleanly to narration timestamps.",
        "captionAr": "رسوم بيانية ومنحنيات متجهية مبرمجة بمحرك Motion Canvas.",
    },
    "cv-biomechanics-hud": {
        "mediaKind": "33-KP CV HUD",
        "outputSpec": "MediaPipe PoseLandmarker + 0.45m Calibration + 410px HUD",
        "caption": "Exercise skeleton tracking with barbell velocity telemetry and 96/100 rubric.",
        "captionAr": "تحليل حركة رياضي بـ 33 نقطة هيكلية وسرعة البار مع تقييم آلي.",
    },
}


def _save_webp(img: Image.Image, dst: Path, size: tuple[int, int]) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    resized = ImageOps.fit(img.convert("RGB"), size, method=Image.Resampling.LANCZOS)
    resized.save(dst, "WEBP", quality=85, method=4)


def _compose_wall_prints(report: Path, out_dir: Path) -> None:
    """One large wall print with the other two beside it, from a made-up family's finished prints."""
    if not report.is_file():
        print(f"  [warn] No family tree prints at {report}, skipping...")
        return
    sheets = json.loads(report.read_text(encoding="utf-8"))["sheets"]
    canvas = Image.new("RGB", (1280, 720), "#0E1014")
    places = [(28, 88, 780, 546), (832, 40, 420, 312), (832, 368, 420, 312)]
    for sheet, (x, y, w, h) in zip(sheets, places):
        with Image.open(sheet["files"]["preview"]) as im:
            art = ImageOps.contain(im.convert("RGB"), (w, h), method=Image.Resampling.LANCZOS)
        canvas.paste(art, (x + (w - art.width) // 2, y + (h - art.height) // 2))
    _save_webp(canvas, out_dir / "showcase.webp", (1280, 720))
    _save_webp(canvas, out_dir / "poster.webp", (640, 360))


def _compose_print_spread(
    sources: list[Path], out_dir: Path, title: str
) -> None:
    """Create a 1280x720 showcase.webp and 640x360 poster.webp from real page PNGs/JPGs."""
    w, h = 1280, 720
    canvas = Image.new("RGB", (w, h), (15, 16, 20))
    draw = ImageDraw.Draw(canvas)
    # Subtle matte desk grid lines
    for x in range(0, w, 64):
        draw.line([(x, 0), (x, h)], fill=(23, 25, 32), width=1)
    for y in range(0, h, 64):
        draw.line([(0, y), (w, y)], fill=(23, 25, 32), width=1)

    loaded: list[Image.Image] = []
    for p in sources:
        if p.is_file():
            loaded.append(Image.open(p).convert("RGB"))
    if not loaded:
        raise FileNotFoundError(f"No print sources found for {out_dir.name}: {sources}")

    n = len(loaded)
    gap = 28
    avail_w = w - 120 - gap * (n - 1)
    card_w = avail_w // n
    card_h = h - 130

    for i, src_img in enumerate(loaded):
        thumb = ImageOps.contain(src_img, (card_w, card_h), method=Image.Resampling.LANCZOS)
        x = 60 + i * (card_w + gap) + (card_w - thumb.width) // 2
        y = 76 + (card_h - thumb.height) // 2
        # Soft drop shadow + crisp cream mat border
        draw.rectangle([x + 8, y + 10, x + thumb.width + 8, y + thumb.height + 10], fill=(6, 7, 9))
        draw.rectangle([x - 3, y - 3, x + thumb.width + 3, y + thumb.height + 3], fill=(46, 50, 62))
        canvas.paste(thumb, (x, y))

    font = ImageFont.load_default(size=20)
    draw.text((60, 26), title, fill=(240, 168, 60), font=font)

    out_dir.mkdir(parents=True, exist_ok=True)
    canvas.save(out_dir / "showcase.webp", "WEBP", quality=86, method=4)
    _save_webp(canvas, out_dir / "poster.webp", (640, 360))


def _extract_real_video(
    src_mp4: Path, out_dir: Path, start_sec: float, duration: float, hud_title: str | None = None
) -> None:
    """Transcode a clean 640x360 MP4 loop + poster.webp from an existing render."""
    if not src_mp4.is_file():
        raise FileNotFoundError(f"Source MP4 missing: {src_mp4}")
    out_dir.mkdir(parents=True, exist_ok=True)
    dst_mp4 = out_dir / "preview.mp4"
    overlay_png: Path | None = None

    if hud_title:
        overlay_png = out_dir / "_overlay.png"
        ov = Image.new("RGBA", (640, 360), (0, 0, 0, 0))
        draw = ImageDraw.Draw(ov)
        draw.rectangle([16, 294, 624, 344], fill=(12, 14, 18, 210), outline=(240, 168, 60, 220), width=2)
        font = ImageFont.load_default(size=16)
        draw.text((28, 309), hud_title, fill=(243, 239, 230, 255), font=font)
        ov.save(overlay_png)
        cmd = [
            "ffmpeg", "-y", "-ss", str(start_sec), "-t", str(duration), "-i", str(src_mp4),
            "-i", str(overlay_png),
            "-filter_complex", "[0:v]scale=640:360:force_original_aspect_ratio=increase,crop=640:360,fps=24[bg];[bg][1:v]overlay=0:0[v]",
            "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "27",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst_mp4),
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-ss", str(start_sec), "-t", str(duration), "-i", str(src_mp4),
            "-vf", "scale=640:360:force_original_aspect_ratio=increase,crop=640:360,fps=24",
            "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "27",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst_mp4),
        ]
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    finally:
        if overlay_png and overlay_png.exists():
            overlay_png.unlink()

    poster_png = out_dir / "_poster.png"
    subprocess.run(
        ["ffmpeg", "-y", "-ss", "1.2", "-i", str(dst_mp4), "-frames:v", "1", str(poster_png)],
        check=True, capture_output=True,
    )
    with Image.open(poster_png) as im:
        _save_webp(im, out_dir / "poster.webp", (640, 360))
    poster_png.unlink(missing_ok=True)


def _render_blender_3d_sample(out_dir: Path) -> None:
    """Render a real 72-frame Blender 4.5 PBR studio orbit animation."""
    out_dir.mkdir(parents=True, exist_ok=True)
    blender = "/usr/local/bin/blender"
    with tempfile.TemporaryDirectory() as tmp:
        frames_dir = Path(tmp) / "frames"
        frames_dir.mkdir()
        bpy_script = Path(tmp) / "render_sample.py"
        bpy_script.write_text(
            f"""
import math
import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
try:
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'CUDA'
    prefs.get_devices()
    for d in prefs.devices:
        d.use = True
    scene.cycles.device = 'GPU'
except Exception:
    scene.cycles.device = 'CPU'
scene.cycles.samples = 16
scene.cycles.use_denoising = True
scene.render.resolution_x = 640
scene.render.resolution_y = 360
scene.render.resolution_percentage = 100
scene.frame_start = 1
scene.frame_end = 48
scene.render.fps = 24
scene.render.image_settings.file_format = 'PNG'
scene.render.filepath = {json.dumps(str(frames_dir / "f_"))}

# Dark studio world
world = bpy.data.worlds.new('Studio')
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get('Background')
bg.inputs[0].default_value = (0.015, 0.018, 0.025, 1.0)
bg.inputs[1].default_value = 0.6

# Matte obsidian floor
bpy.ops.mesh.primitive_plane_add(size=24, location=(0, 0, -1.1))
floor = bpy.context.active_object
fmat = bpy.data.materials.new('FloorMat')
fmat.use_nodes = True
f_bsdf = fmat.node_tree.nodes['Principled BSDF']
f_bsdf.inputs['Base Color'].default_value = (0.025, 0.027, 0.033, 1.0)
f_bsdf.inputs['Roughness'].default_value = 0.22
floor.data.materials.append(fmat)

# Architectural gold torus + faceted core crystal
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.85, location=(0, 0, 0.15))
core = bpy.context.active_object
cmat = bpy.data.materials.new('ObsidianCore')
cmat.use_nodes = True
c_bsdf = cmat.node_tree.nodes['Principled BSDF']
c_bsdf.inputs['Base Color'].default_value = (0.06, 0.07, 0.10, 1.0)
c_bsdf.inputs['Metallic'].default_value = 0.85
c_bsdf.inputs['Roughness'].default_value = 0.14
core.data.materials.append(cmat)

bpy.ops.mesh.primitive_torus_add(major_radius=1.55, minor_radius=0.14, major_segments=48, minor_segments=20, location=(0, 0, 0.15))
ring = bpy.context.active_object
ring.rotation_euler = (math.radians(65), math.radians(18), 0)
rmat = bpy.data.materials.new('BrassRing')
rmat.use_nodes = True
r_bsdf = rmat.node_tree.nodes['Principled BSDF']
r_bsdf.inputs['Base Color'].default_value = (0.94, 0.66, 0.22, 1.0)
r_bsdf.inputs['Metallic'].default_value = 1.0
r_bsdf.inputs['Roughness'].default_value = 0.18
ring.data.materials.append(rmat)

# Key & cyan rim lights
bpy.ops.object.light_add(type='AREA', location=(4.2, -3.5, 4.0))
klight = bpy.context.active_object
klight.data.energy = 650
klight.data.size = 3.0
klight.data.color = (1.0, 0.82, 0.56)

bpy.ops.object.light_add(type='AREA', location=(-4.0, 3.8, 2.6))
rlight = bpy.context.active_object
rlight.data.energy = 420
rlight.data.size = 2.5
rlight.data.color = (0.35, 0.72, 1.0)

# Camera tracking target + 360 orbit keyframes
bpy.ops.object.empty_add(location=(0, 0, 0.15))
target = bpy.context.active_object
bpy.ops.object.camera_add(location=(0, -5.0, 1.5))
cam = bpy.context.active_object
scene.camera = cam
cns = cam.constraints.new(type='TRACK_TO')
cns.target = target
cns.track_axis = 'TRACK_NEGATIVE_Z'
cns.up_axis = 'UP_Y'

for f in range(1, 49):
    ang = (f - 1) / 48.0 * math.tau
    cam.location = (math.sin(ang) * 4.8, -math.cos(ang) * 4.8, 1.35 + 0.35 * math.sin(ang))
    cam.keyframe_insert(data_path='location', frame=f)
    ring.rotation_euler = (math.radians(65), math.radians(18) + ang * 0.5, ang)
    ring.keyframe_insert(data_path='rotation_euler', frame=f)

bpy.ops.render.render(animation=True)
""",
            encoding="utf-8",
        )
        subprocess.run([blender, "--background", "--python", str(bpy_script)], check=True, capture_output=True)
        frame_files = sorted(frames_dir.glob("f_*.png"))
        if not frame_files:
            raise RuntimeError("Blender produced 0 frames")
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", "24", "-i", str(frames_dir / "f_%04d.png"),
                "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "26",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_dir / "preview.mp4"),
            ],
            check=True, capture_output=True,
        )
        with Image.open(frame_files[len(frame_files) // 3]) as im:
            _save_webp(im, out_dir / "poster.webp", (640, 360))


def _render_playwright_samples(pipeline_ids: list[str]) -> None:
    """Render deterministic 72-frame MP4 + poster.webp for all Playwright scenes."""
    num_frames = 48
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 640, "height": 360}, device_scale_factor=1)
            for pid in pipeline_ids:
                out_dir = SAMPLES_DIR / pid
                out_dir.mkdir(parents=True, exist_ok=True)
                html_path = tmp_dir / f"{pid}.html"
                html_path.write_text(build_scene_html(pid), encoding="utf-8")
                page.goto(html_path.as_uri(), wait_until="load")
                page.evaluate("() => document.fonts.ready")

                mp4_path = out_dir / "preview.mp4"
                ff = subprocess.Popen(
                    [
                        "ffmpeg", "-y", "-f", "image2pipe", "-vcodec", "png", "-framerate", "24",
                        "-i", "-", "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "28",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4_path),
                    ],
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                )
                assert ff.stdin is not None
                poster_bytes: bytes | None = None
                for idx in range(num_frames):
                    page.evaluate(f"window.setProgress({idx / num_frames:.6f})")
                    png_bytes = page.screenshot(type="png")
                    ff.stdin.write(png_bytes)
                    if idx == 18:
                        poster_bytes = png_bytes
                ff.stdin.close()
                assert ff.stderr is not None
                err = ff.stderr.read()
                ff.wait(timeout=60)
                if ff.returncode != 0:
                    raise RuntimeError(f"FFmpeg encode failed for {pid}: {err.decode(errors='ignore')}")
                assert poster_bytes is not None
                from io import BytesIO
                with Image.open(BytesIO(poster_bytes)) as im:
                    _save_webp(im, out_dir / "poster.webp", (640, 360))
                print(f"  [playwright] {pid}: poster.webp + preview.mp4 OK")
            browser.close()


def _build_contact_sheet(manifest: dict[str, Any], out_path: Path) -> None:
    """Create a 6x5 labeled visual contact sheet of the pipeline posters."""
    cols, rows = 5, 6
    tw, th = 320, 180
    pad = 8
    sheet = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + pad) + pad), (12, 13, 18))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=14)
    pids = list(manifest.keys())
    for i, pid in enumerate(pids[: cols * rows]):
        r, c = divmod(i, cols)
        x = pad + c * (tw + pad)
        y = pad + r * (th + pad)
        poster = REPO / "backlot" / manifest[pid]["poster"].lstrip("/")
        with Image.open(poster) as im:
            tile = ImageOps.fit(im.convert("RGB"), (tw, th), method=Image.Resampling.LANCZOS)
        sheet.paste(tile, (x, y))
        draw.rectangle([x, y, x + tw, y + 22], fill=(0, 0, 0))
        draw.text((x + 6, y + 3), f"{i + 1:02d}. {pid}", fill=(240, 168, 60), font=font)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, "PNG")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--contact-sheet", type=Path, default=None)
    args = parser.parse_args()

    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)

    print("1/4 Generating print/still spreads from real renders...")
    _compose_print_spread(
        [REPO / f"projects/editorial-smoke/qa/pages/page-{i}.png" for i in (1, 2, 3)],
        SAMPLES_DIR / "editorial-magazine",
        "EDITORIAL ART MAGAZINE · CMYK + OFL + MET CC0",
    )
    _compose_print_spread(
        [REPO / f"projects/print-demo-magazine/renders/montage-issue-01_screen_pages/page-{i}.png" for i in (1, 2, 3)],
        SAMPLES_DIR / "magazine",
        "MULTI-PAGE PUBLICATION · MONTAGE ISSUE 01",
    )
    _compose_print_spread(
        [
            REPO / "projects/print-demo-images/renders/launch_f01_instagram_post.jpg",
            REPO / "projects/print-demo-images/renders/launch_f01_x_post.jpg",
            REPO / "projects/print-demo-images/renders/launch_f01_instagram_story.jpg",
        ],
        SAMPLES_DIR / "image-studio",
        "IMAGE STUDIO & CAROUSELS · SPEC-LOCKED PACK",
    )
    _compose_wall_prints(REPO / "projects/family-tree-demo/renders/report.json", SAMPLES_DIR / "family-tree")
    _compose_print_spread(
        [REPO / f"projects/maison-water/qa/pages/page-0{i}.png" for i in (3, 4, 5)],
        SAMPLES_DIR / "maison-issue",
        "MAISON COLLECTIBLE ISSUE · HOUSE MONOGRAPH",
    )
    _compose_print_spread(
        [
            REPO / "projects/maison-sundial/qa/pages/page-1.png",
            REPO / "projects/maison-sundial/qa/critic/critic-sheet.jpg",
        ],
        SAMPLES_DIR / "maison-campaign",
        "MAISON LUXURY CAMPAIGN · BRAND LINT + CRITIQUE",
    )
    _compose_print_spread(
        [REPO / f"projects/maison-drawings/qa/pages/page-{i}.png" for i in (2, 3, 5)],
        SAMPLES_DIR / "maison-drawing-series",
        "MAISON DRAWING SERIES · STYLE-LOCKED INK PLATES",
    )

    print("2/4 Extracting 3 real project video loops...")
    _extract_real_video(
        REPO / "projects/sard-momentum-montage/renders/filmA_full_16x9_v2_share.mp4",
        SAMPLES_DIR / "cinematic", 4.0, 3.2,
    )
    _extract_real_video(
        REPO / "projects/sard-momentum-montage/renders/filmB_full_16x9_v2_share.mp4",
        SAMPLES_DIR / "documentary-montage", 3.0, 3.2,
    )
    _extract_real_video(
        REPO / "projects/lawtriage-web-cinematic/assets/video/tl-dawn-morning.mp4",
        SAMPLES_DIR / "hybrid", 0.5, 3.2,
        hud_title="HYBRID PLATE + DESIGNED OVERLAY · TIMELAPSE DAWN",
    )

    print("3/4 Rendering Blender 4.5 PBR 3D studio sample...")
    _render_blender_3d_sample(SAMPLES_DIR / "3d-world-and-film")

    print("4/4 Rendering 20 bespoke Playwright animated samples...")
    pw_ids = [
        pid for pid in SAMPLE_META
        if pid not in {
            "editorial-magazine", "magazine", "image-studio", "family-tree",
            "maison-issue", "maison-campaign", "maison-drawing-series",
            "cinematic", "documentary-montage", "hybrid", "3d-world-and-film",
        }
    ]
    _render_playwright_samples(pw_ids)

    manifest: dict[str, Any] = {}
    for pid, meta in SAMPLE_META.items():
        pdir = SAMPLES_DIR / pid
        entry: dict[str, Any] = {
            "poster": f"/samples/{pid}/poster.webp",
            **meta,
        }
        if (pdir / "preview.mp4").is_file():
            entry["video"] = f"/samples/{pid}/preview.mp4"
        if (pdir / "showcase.webp").is_file():
            entry["showcase"] = f"/samples/{pid}/showcase.webp"
        manifest[pid] = entry

    (SAMPLES_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    total_bytes = sum(f.stat().st_size for f in SAMPLES_DIR.rglob("*") if f.is_file())
    print(f"Done! {len(manifest)} samples written. Total size: {total_bytes / (1024 * 1024):.2f} MiB")

    if args.contact_sheet:
        _build_contact_sheet(manifest, args.contact_sheet)
        print(f"Contact sheet written to {args.contact_sheet}")


if __name__ == "__main__":
    main()
