"""Tests for Web, Mobile, CarouselSlicer, ExportBundle omnimedia packaging, and Monebod print branding."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tarfile
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from pypdf import PdfReader

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from schemas.artifacts import validate_artifact
from tools.base_tool import ToolStatus, ToolTier
from tools.publishers.carousel_slicer import CarouselSlicer
from tools.publishers.export_bundle import ExportBundle
from tools.tool_registry import ToolRegistry


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_panorama(path: Path, slices: int = 5, w: int = 1080, h: int = 1350) -> None:
    colors = [
        (200, 40, 40),
        (40, 160, 60),
        (40, 80, 210),
        (220, 170, 30),
        (140, 50, 180),
        (30, 180, 180),
    ]
    canvas = Image.new("RGB", (slices * w, h))
    draw = ImageDraw.Draw(canvas)
    for idx in range(slices):
        c = colors[idx % len(colors)]
        draw.rectangle([idx * w, 0, (idx + 1) * w - 1, h - 1], fill=c)
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path, format="PNG")


def _make_pdf(path: Path, pages: int = 2) -> None:
    imgs = [Image.new("RGB", (600, 800), (240 - i * 40, 120, 90 + i * 30)) for i in range(pages)]
    path.parent.mkdir(parents=True, exist_ok=True)
    imgs[0].save(path, format="PDF", resolution=150.0, save_all=True, append_images=imgs[1:])


# ---------- CarouselSlicer ----------


def test_carousel_slicer_contract_and_registry():
    tool = CarouselSlicer()
    info = tool.get_info()
    assert info["name"] == "carousel_slicer"
    assert info["capability"] == "publishing"
    assert info["tier"] == ToolTier.PUBLISH.value
    assert tool.get_status() == ToolStatus.AVAILABLE
    assert tool.estimate_cost({}) == 0.0

    reg = ToolRegistry()
    reg.discover("tools.publishers")
    assert reg.get("carousel_slicer") is not None
    assert reg.get("export_bundle") is not None
    assert any(t.name == "carousel_slicer" for t in reg.get_by_capability("publishing"))
    assert reg.get_by_capability("publish")[0].name == "export_bundle"


def test_carousel_slicer_slices_panorama_to_png_webp_and_linkedin_pdf(tmp_path: Path):
    pano = tmp_path / "panorama_5x.png"
    _make_panorama(pano, slices=5)
    out_dir = tmp_path / "carousel_out"

    res = CarouselSlicer().execute({"image_path": str(pano), "slices": 5, "output_dir": str(out_dir)})
    assert res.success is True, res.error
    assert res.data["slide_count"] == 5
    assert res.data["slide_size"] == {"width_px": 1080, "height_px": 1350}
    assert len(res.data["png_paths"]) == 5
    assert len(res.data["webp_paths"]) == 5

    expected_centers = [(200, 40, 40), (40, 160, 60), (40, 80, 210), (220, 170, 30), (140, 50, 180)]
    for idx, (png_p, webp_p) in enumerate(zip(res.data["png_paths"], res.data["webp_paths"])):
        with Image.open(png_p) as im_png:
            assert im_png.size == (1080, 1350)
            assert im_png.getpixel((540, 675))[:3] == expected_centers[idx]
        with Image.open(webp_p) as im_webp:
            assert im_webp.size == (1080, 1350)

    pdf_path = Path(res.data["pdf_path"])
    assert pdf_path.is_file()
    reader = PdfReader(str(pdf_path))
    assert len(reader.pages) == 5


def test_carousel_slicer_infers_slices_and_archives_existing(tmp_path: Path):
    pano = tmp_path / "pano_3x.png"
    _make_panorama(pano, slices=3)
    out_dir = tmp_path / "carousel_3"

    first = CarouselSlicer().execute({"image_path": str(pano), "output_dir": str(out_dir)})
    assert first.success is True, first.error
    assert first.data["slide_count"] == 3

    # Re-running archives superseded slides under components/ instead of deleting
    second = CarouselSlicer().execute({"image_path": str(pano), "output_dir": str(out_dir)})
    assert second.success is True, second.error
    archived = list((out_dir / "components").glob("slide_01.*"))
    assert len(archived) >= 1


# ---------- ExportBundle Omnimedia ----------


def test_export_bundle_omnimedia_sha256_manifest_and_cmyk_preflight(tmp_path: Path):
    src = tmp_path / "src"
    src.mkdir()

    video = src / "final.mp4"
    video.write_bytes(b"\x00\x00\x00\x18ftypmp42omnimedia")
    subs = src / "captions.srt"
    subs.write_text("1\n00:00:00,000 --> 00:00:02,000\nMonebod\n", encoding="utf-8")
    audio = src / "podcast_ep01.mp3"
    audio.write_bytes(b"ID3\x03\x00\x00\x00\x00\x00\x00fakepodcast")

    pano = src / "pano.png"
    _make_panorama(pano, slices=2)
    car_res = CarouselSlicer().execute({"image_path": str(pano), "slices": 2, "output_dir": str(src / "car")})
    assert car_res.success is True

    print_pdf = src / "issue_01.pdf"
    _make_pdf(print_pdf, pages=2)

    glb = src / "world_stage.glb"
    glb.write_bytes(b"glTF\x02\x00\x00\x00\x14\x00\x00\x00fakeglb")

    web_dist = src / "web_dist"
    web_dist.mkdir()
    (web_dist / "index.html").write_text("<!doctype html><html><body>Monebod</body></html>", encoding="utf-8")
    web_tar = src / "web_bundle.tar.gz"
    with tarfile.open(web_tar, "w:gz") as tf:
        tf.add(web_dist / "index.html", arcname="index.html")

    apk = src / "app-release.apk"
    apk.write_bytes(b"PK\x03\x04fakeapk")
    aab = src / "app-release.aab"
    aab.write_bytes(b"PK\x03\x04fakeaab")

    ios_tar = src / "ios_xcode.tar.gz"
    ios_proj = src / "ios"
    (ios_proj / "Runner.xcodeproj").mkdir(parents=True)
    (ios_proj / "Runner.xcodeproj" / "project.pbxproj").write_text("DEVELOPMENT_TEAM = CHZPP8J8LH;", encoding="utf-8")
    with tarfile.open(ios_tar, "w:gz") as tf:
        tf.add(ios_proj / "Runner.xcodeproj" / "project.pbxproj", arcname="Runner.xcodeproj/project.pbxproj")

    export_dir = tmp_path / "omnimedia_export"
    res = ExportBundle().execute(
        {
            "title": "Monebod Omnimedia Launch",
            "project_name": "monebod-launch",
            "export_dir": str(export_dir),
            "video_path": str(video),
            "subtitles_path": str(subs),
            "audio_path": str(audio),
            "carousel_paths": car_res.data["png_paths"] + [car_res.data["pdf_path"]],
            "pdf_path": str(print_pdf),
            "cmyk_preflight": True,
            "glb_path": str(glb),
            "web_bundle_path": str(web_tar),
            "android_apk_path": str(apk),
            "android_aab_path": str(aab),
            "ios_tarball_path": str(ios_tar),
            "platform": "omnimedia",
            "timestamp": "2026-12-11T12:00:00+00:00",
        }
    )
    assert res.success is True, res.error

    validate_artifact("publish_log", res.data["publish_log"])
    manifest_path = export_dir / "bundle_manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    expected_categories = {"video", "audio", "carousel", "pdf", "model_3d", "web", "android", "ios", "subtitles", "metadata"}
    assert expected_categories <= set(manifest["by_category"].keys())

    # Every recorded file must exist and match its SHA-256 checksum
    for asset in manifest["assets"]:
        packaged = export_dir / asset["path"]
        assert packaged.is_file(), asset["path"]
        assert asset["sha256"] == _sha256(packaged), asset["path"]
        assert manifest["checksums"][asset["path"]] == asset["sha256"]

    pdf_entries = manifest["by_category"]["pdf"]
    assert len(pdf_entries) == 1
    preflight = pdf_entries[0]["cmyk_preflight"]
    if shutil.which("gs"):
        assert preflight["passed"] is True
        assert preflight["page_count"] == 2
        assert preflight["status"] in ("passed", "high_ink_warning")
    else:
        assert preflight["status"] == "skipped"


def test_export_bundle_without_video_packages_omnimedia(tmp_path: Path):
    glb = tmp_path / "prop.glb"
    glb.write_bytes(b"glTF\x02\x00\x00\x00")
    res = ExportBundle().execute(
        {
            "title": "3D Only Drop",
            "glb_path": str(glb),
            "export_dir": str(tmp_path / "out"),
        }
    )
    assert res.success is True, res.error
    manifest = json.loads((tmp_path / "out" / "bundle_manifest.json").read_text(encoding="utf-8"))
    assert "model_3d" in manifest["by_category"]
    assert manifest["by_category"]["model_3d"][0]["sha256"] == _sha256(tmp_path / "out" / "models_3d" / "prop.glb")


# ---------- Print-studio & Maison branding ----------


def test_print_studio_and_maison_branding_is_monebod():
    targets = [
        PROJECT_ROOT / "print-studio" / "templates" / "magazine" / "issue.html",
        PROJECT_ROOT / "print-studio" / "templates" / "stills" / "social-post.html",
        PROJECT_ROOT / "maison" / "README.md",
    ]
    for path in targets:
        text = path.read_text(encoding="utf-8")
        assert "Monebod" in text or "MONEBOD" in text, f"Missing Monebod branding in {path}"
        assert "OpenMontage" not in text, f"Stale OpenMontage branding in {path}"


# ---------- WebScaffold + WebQaGate ----------


def test_web_scaffold_and_qa_gate(tmp_path: Path):
    web_scaffold_mod = pytest.importorskip("tools.web_builder.web_scaffold")
    web_qa_mod = pytest.importorskip("tools.web_builder.web_qa_gate")
    WebScaffold = web_scaffold_mod.WebScaffold
    WebQaGate = web_qa_mod.WebQaGate

    site_dir = tmp_path / "monebod-site"
    ws_res = WebScaffold().execute(
        {
            "project_dir": str(site_dir),
            "name": "Monebod Showcase",
            "framework": "vite_react",
            "rtl": True,
            "locale": "ar-KW-u-nu-latn",
        }
    )
    assert ws_res.success is True, ws_res.error
    assert site_dir.is_dir()

    qa_res = WebQaGate().execute({"project_dir": str(site_dir), "build": True})
    assert qa_res.success is True, qa_res.error
    for p in site_dir.rglob("*"):
        if p.is_file() and "node_modules" not in p.parts:
            content = p.read_text(encoding="utf-8", errors="ignore").lower()
            assert "vercel" not in content, f"Forbidden vercel reference in {p}"


# ---------- MobileScaffold + MobileAssetKit ----------


def test_mobile_scaffold_flutter_analyze_and_asset_kit(tmp_path: Path):
    mobile_scaffold_mod = pytest.importorskip("tools.mobile_builder.mobile_scaffold")
    mobile_asset_mod = pytest.importorskip("tools.mobile_builder.mobile_asset_kit")
    MobileScaffold = mobile_scaffold_mod.MobileScaffold
    MobileAssetKit = mobile_asset_mod.MobileAssetKit

    app_dir = tmp_path / "monebod_app"
    ms_res = MobileScaffold().execute(
        {
            "project_dir": str(app_dir),
            "app_name": "monebod_app",
            "framework": "flutter",
            "team_id": "CHZPP8J8LH",
            "locale": "ar-KW-u-nu-latn",
        }
    )
    assert ms_res.success is True, ms_res.error
    pbx = app_dir / "ios" / "Runner.xcodeproj" / "project.pbxproj"
    assert pbx.is_file() and "CHZPP8J8LH" in pbx.read_text(encoding="utf-8")
    if "analyze_passed" in ms_res.data:
        assert ms_res.data["analyze_passed"] is True

    logo = tmp_path / "icon_1024.png"
    Image.new("RGBA", (1024, 1024), (20, 40, 90, 255)).save(logo)
    icons_dir = tmp_path / "icons"
    kit_res = MobileAssetKit().execute({"source_icon": str(logo), "output_dir": str(icons_dir)})
    assert kit_res.success is True, kit_res.error
