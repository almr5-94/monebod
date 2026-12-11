"""Mobile asset kit generator: iOS AppIconset, Android mipmaps, splash, and store frames.

Given a ``source_icon`` image, renders all required iOS ``AppIcon.appiconset``
icons (1024x1024, 180x180, 120x120, and full iPhone/iPad matrix + Contents.json),
Android adaptive ``mipmap-*`` icons (xxxhdpi 192x192 down to mdpi 48x48 +
foreground/round/adaptive XMLs), splash screens, and Play/App Store framed
screenshots using Pillow.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Optional

from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageOps

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

# Full Xcode AppIcon.appiconset matrix: (filename, idiom, size_pt, scale, px)
IOS_ICON_SPECS: list[tuple[str, str, str, str, int]] = [
    ("Icon-App-20x20@2x.png", "iphone", "20x20", "2x", 40),
    ("Icon-App-20x20@3x.png", "iphone", "20x20", "3x", 60),
    ("Icon-App-29x29@1x.png", "iphone", "29x29", "1x", 29),
    ("Icon-App-29x29@2x.png", "iphone", "29x29", "2x", 58),
    ("Icon-App-29x29@3x.png", "iphone", "29x29", "3x", 87),
    ("Icon-App-40x40@2x.png", "iphone", "40x40", "2x", 80),
    ("Icon-App-40x40@3x.png", "iphone", "40x40", "3x", 120),
    ("Icon-App-60x60@2x.png", "iphone", "60x60", "2x", 120),
    ("Icon-App-60x60@3x.png", "iphone", "60x60", "3x", 180),
    ("Icon-App-20x20@1x.png", "ipad", "20x20", "1x", 20),
    ("Icon-App-20x20@2x.png", "ipad", "20x20", "2x", 40),
    ("Icon-App-29x29@1x.png", "ipad", "29x29", "1x", 29),
    ("Icon-App-29x29@2x.png", "ipad", "29x29", "2x", 58),
    ("Icon-App-40x40@1x.png", "ipad", "40x40", "1x", 40),
    ("Icon-App-40x40@2x.png", "ipad", "40x40", "2x", 80),
    ("Icon-App-76x76@1x.png", "ipad", "76x76", "1x", 76),
    ("Icon-App-76x76@2x.png", "ipad", "76x76", "2x", 152),
    ("Icon-App-83.5x83.5@2x.png", "ipad", "83.5x83.5", "2x", 167),
    ("Icon-App-1024x1024@1x.png", "ios-marketing", "1024x1024", "1x", 1024),
]

# Android mipmap density table: (bucket_key, folder_name, launcher_px, adaptive_fg_px)
ANDROID_MIPMAP_SPECS: list[tuple[str, str, int, int]] = [
    ("android_xxxhdpi", "mipmap-xxxhdpi", 192, 432),
    ("android_xxhdpi", "mipmap-xxhdpi", 144, 324),
    ("android_xhdpi", "mipmap-xhdpi", 96, 216),
    ("android_hdpi", "mipmap-hdpi", 72, 162),
    ("android_mdpi", "mipmap-mdpi", 48, 108),
]

STORE_FRAME_SPECS: dict[str, tuple[int, int]] = {
    "appstore_iphone_6_7": (1290, 2796),
    "playstore_phone": (1080, 1920),
}

_ARABIC_INDIC_TO_LATIN = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _parse_rgb(color_str: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    try:
        rgb = ImageColor.getrgb(color_str)
        return (int(rgb[0]), int(rgb[1]), int(rgb[2]))
    except Exception:
        return fallback


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _flatten_rgb(rgba: Image.Image, bg_rgb: tuple[int, int, int]) -> Image.Image:
    base = Image.new("RGBA", rgba.size, (*bg_rgb, 255))
    composed = Image.alpha_composite(base, rgba)
    return composed.convert("RGB")


def _circle_mask(size: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((0, 0, size - 1, size - 1), fill=255)
    return mask


def _render_adaptive_foreground(src_square: Image.Image, fg_size: int) -> Image.Image:
    """Place icon within Android's 66% adaptive safe zone on a transparent canvas."""
    canvas = Image.new("RGBA", (fg_size, fg_size), (0, 0, 0, 0))
    safe_size = max(1, int(round(fg_size * (72.0 / 108.0))))
    inner = src_square.resize((safe_size, safe_size), Image.Resampling.LANCZOS)
    offset = (fg_size - safe_size) // 2
    canvas.paste(inner, (offset, offset), inner)
    return canvas


def _render_splash(
    src_square: Image.Image,
    width: int,
    height: int,
    bg_rgb: tuple[int, int, int],
    accent_rgb: tuple[int, int, int],
) -> Image.Image:
    canvas = Image.new("RGBA", (width, height), (*bg_rgb, 255))
    draw = ImageDraw.Draw(canvas)
    logo_size = max(128, int(min(width, height) * 0.28))
    ring_pad = max(18, logo_size // 12)
    cx, cy = width // 2, height // 2
    r = logo_size // 2 + ring_pad
    draw.ellipse(
        (cx - r, cy - r, cx + r, cy + r),
        outline=(*accent_rgb, 180),
        width=max(4, logo_size // 40),
    )
    logo = src_square.resize((logo_size, logo_size), Image.Resampling.LANCZOS)
    canvas.paste(logo, (cx - logo_size // 2, cy - logo_size // 2), logo)
    return canvas.convert("RGB")


def _render_framed_screenshot(
    *,
    width: int,
    height: int,
    title: str,
    subtitle: str,
    bg_rgb: tuple[int, int, int],
    accent_rgb: tuple[int, int, int],
    icon_rgba: Image.Image,
    raw_screenshot: Optional[Image.Image] = None,
) -> Image.Image:
    """Render a store-ready framed device screenshot with Latin-digit caption."""
    safe_title = title.translate(_ARABIC_INDIC_TO_LATIN)
    safe_subtitle = subtitle.translate(_ARABIC_INDIC_TO_LATIN)

    canvas = Image.new("RGBA", (width, height), (*bg_rgb, 255))
    draw = ImageDraw.Draw(canvas)

    # Subtle top accent band.
    draw.rectangle((0, 0, width, int(height * 0.015)), fill=(*accent_rgb, 255))

    title_font = _load_font(max(32, int(width * 0.052)))
    sub_font = _load_font(max(22, int(width * 0.032)))

    top_margin = int(height * 0.06)
    if safe_title:
        bbox = draw.textbbox((0, 0), safe_title, font=title_font)
        tw = bbox[2] - bbox[0]
        draw.text(((width - tw) // 2, top_margin), safe_title, fill=(248, 250, 252, 255), font=title_font)
    if safe_subtitle:
        bbox = draw.textbbox((0, 0), safe_subtitle, font=sub_font)
        sw = bbox[2] - bbox[0]
        draw.text(
            ((width - sw) // 2, top_margin + int(height * 0.055)),
            safe_subtitle,
            fill=(*accent_rgb, 255),
            font=sub_font,
        )

    # Device bezel geometry.
    bezel_w = int(width * 0.80)
    bezel_h = int(height * 0.72)
    bx0 = (width - bezel_w) // 2
    by0 = int(height * 0.21)
    bx1 = bx0 + bezel_w
    by1 = by0 + bezel_h
    radius = max(28, int(bezel_w * 0.09))

    # Outer bezel.
    draw.rounded_rectangle(
        (bx0, by0, bx1, by1),
        radius=radius,
        fill=(15, 23, 42, 255),
        outline=(100, 116, 139, 255),
        width=max(6, width // 140),
    )

    pad = max(18, int(bezel_w * 0.035))
    sx0, sy0 = bx0 + pad, by0 + pad
    sw, sh = bezel_w - 2 * pad, bezel_h - 2 * pad

    if raw_screenshot is not None:
        screen_img = ImageOps.fit(
            raw_screenshot.convert("RGBA"),
            (sw, sh),
            method=Image.Resampling.LANCZOS,
        )
    else:
        # Synthesize clean UI preview screen from the brand icon.
        screen_img = Image.new("RGBA", (sw, sh), (248, 250, 252, 255))
        sdraw = ImageDraw.Draw(screen_img)
        sdraw.rectangle((0, 0, sw, int(sh * 0.12)), fill=(*bg_rgb, 255))
        badge_size = max(96, int(sw * 0.28))
        badge = icon_rgba.resize((badge_size, badge_size), Image.Resampling.LANCZOS)
        screen_img.paste(
            badge,
            ((sw - badge_size) // 2, int(sh * 0.26)),
            badge,
        )
        # Clean UI card placeholders.
        card_margin = int(sw * 0.09)
        for idx in range(3):
            cy0 = int(sh * 0.54) + idx * int(sh * 0.11)
            sdraw.rounded_rectangle(
                (card_margin, cy0, sw - card_margin, cy0 + int(sh * 0.08)),
                radius=18,
                fill=(226, 232, 240, 255),
            )

    screen_mask = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(screen_mask).rounded_rectangle(
        (0, 0, sw - 1, sh - 1),
        radius=max(16, radius - pad // 2),
        fill=255,
    )
    canvas.paste(screen_img, (sx0, sy0), screen_mask)
    return canvas.convert("RGB")


class MobileAssetKit(BaseTool):
    name = "mobile_asset_kit"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "mobile_builder"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["python:PIL"]
    install_instructions = "Install Pillow (`pip install Pillow`) in the active Python environment."

    capabilities = [
        "ios_appiconset",
        "android_mipmap_adaptive_icons",
        "mobile_splash_screens",
        "store_framed_screenshots",
    ]
    supports = {
        "ios_appiconset": True,
        "android_adaptive_icons": True,
        "splash_screens": True,
        "store_screenshots": True,
        "latin_digits_only": True,
    }
    best_for = [
        "Rendering full iOS AppIcon.appiconset and Android mipmap-* icons from a single source_icon",
        "Generating splash screens and Play/App Store framed screenshots offline",
    ]
    not_good_for = [
        "AI image generation of the raw icon itself (generate source_icon first)",
    ]

    input_schema = {
        "type": "object",
        "required": ["source_icon"],
        "properties": {
            "source_icon": {
                "type": "string",
                "description": "Path to the source square (or crop-friendly) icon image.",
            },
            "project_dir": {
                "type": "string",
                "description": "Mobile project directory; writes directly into ios/ and android/ asset paths when present.",
            },
            "output_dir": {
                "type": "string",
                "description": "Explicit output directory for generated assets (optional if project_dir is given).",
            },
            "app_name": {"type": "string", "default": "Monebod App"},
            "brand_color": {"type": "string", "default": "#0F172A"},
            "accent_color": {"type": "string", "default": "#38BDF8"},
            "screenshots": {
                "type": "array",
                "description": "Optional list of screenshot image paths or {path, title, subtitle} dicts to frame.",
                "items": {},
            },
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "ios_appiconset_dir": {"type": "string"},
            "ios_icons": {"type": "object"},
            "ios_contents_json": {"type": "string"},
            "android_res_dir": {"type": "string"},
            "android_icons": {"type": "object"},
            "splash_screens": {"type": "array", "items": {"type": "string"}},
            "store_screenshots": {"type": "array", "items": {"type": "string"}},
            "files_written": {"type": "array", "items": {"type": "string"}},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=50, network_required=False
    )
    side_effects = ["renders iOS, Android, splash, and store PNG/XML/JSON assets to disk"]
    user_visible_verification = [
        "Check AppIcon.appiconset/Contents.json, android mipmap-* folders, splash, and store screenshots",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        raw_icon = inputs.get("source_icon")
        if not raw_icon:
            return ToolResult(success=False, error="source_icon is required")

        source_icon = Path(str(raw_icon)).expanduser().resolve()
        if not source_icon.is_file():
            return ToolResult(success=False, error=f"source_icon not found: {source_icon}")

        project_dir_raw = inputs.get("project_dir")
        output_dir_raw = inputs.get("output_dir")
        project_dir = Path(str(project_dir_raw)).expanduser().resolve() if project_dir_raw else None
        output_dir = Path(str(output_dir_raw)).expanduser().resolve() if output_dir_raw else None

        if project_dir is not None and output_dir is None:
            ios_runner_assets = project_dir / "ios" / "Runner" / "Assets.xcassets" / "AppIcon.appiconset"
            android_res_candidate = project_dir / "android" / "app" / "src" / "main" / "res"
            if (project_dir / "ios").is_dir() or (project_dir / "pubspec.yaml").is_file():
                ios_dir = ios_runner_assets
            else:
                ios_dir = project_dir / "assets" / "ios" / "AppIcon.appiconset"
            if (project_dir / "android").is_dir() or (project_dir / "pubspec.yaml").is_file():
                android_res_dir = android_res_candidate
            else:
                android_res_dir = project_dir / "assets" / "android" / "res"
            splash_dir = project_dir / "assets" / "splash"
            store_dir = project_dir / "assets" / "store_screenshots"
        else:
            root = output_dir or (source_icon.parent / "mobile_assets")
            ios_dir = root / "ios" / "AppIcon.appiconset"
            android_res_dir = root / "android" / "res"
            splash_dir = root / "splash"
            store_dir = root / "store_screenshots"

        app_name = str(inputs.get("app_name") or (project_dir.name if project_dir else "Monebod App")).strip()
        brand_color = str(inputs.get("brand_color") or "#0F172A").strip()
        accent_color = str(inputs.get("accent_color") or "#38BDF8").strip()
        bg_rgb = _parse_rgb(brand_color, (15, 23, 42))
        accent_rgb = _parse_rgb(accent_color, (56, 189, 248))

        with Image.open(source_icon) as img_handle:
            base_rgba = ImageOps.fit(
                img_handle.convert("RGBA"),
                (1024, 1024),
                method=Image.Resampling.LANCZOS,
            )

        files_written: list[str] = []

        # 1. iOS AppIcon.appiconset
        ios_dir.mkdir(parents=True, exist_ok=True)
        ios_icons: dict[str, str] = {}
        archive_root = (project_dir or output_dir or ios_dir.parent) / "components"

        def _archive_if_exists(target_path: Path) -> None:
            if not target_path.exists():
                return
            archive_root.mkdir(parents=True, exist_ok=True)
            stem = target_path.stem
            suffix = target_path.suffix
            idx = 1
            cand = archive_root / f"{stem}{suffix}"
            while cand.exists():
                cand = archive_root / f"{stem}_v{idx}{suffix}"
                idx += 1
            target_path.replace(cand)

        rendered_ios_files: dict[str, str] = {}
        contents_images: list[dict[str, str]] = []

        for filename, idiom, size_pt, scale, px in IOS_ICON_SPECS:
            dest = ios_dir / filename
            if filename not in rendered_ios_files:
                _archive_if_exists(dest)
                resized = base_rgba.resize((px, px), Image.Resampling.LANCZOS)
                if px == 1024:
                    # App Store Connect requires opaque 1024x1024 without alpha.
                    _flatten_rgb(resized, bg_rgb).save(dest, format="PNG")
                else:
                    resized.save(dest, format="PNG")
                rendered_ios_files[filename] = str(dest)
                files_written.append(str(dest))

            contents_images.append(
                {
                    "size": size_pt,
                    "idiom": idiom,
                    "filename": filename,
                    "scale": scale,
                }
            )
            if px == 1024:
                ios_icons["ios_1024"] = str(dest)
            elif px == 180:
                ios_icons["ios_180"] = str(dest)
            elif px == 120 and "ios_120" not in ios_icons:
                ios_icons["ios_120"] = str(dest)
            ios_icons.setdefault(f"ios_{px}", str(dest))

        contents_path = ios_dir / "Contents.json"
        contents_path.write_text(
            json.dumps(
                {"images": contents_images, "info": {"version": 1, "author": "xcode"}},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        files_written.append(str(contents_path))

        # 2. Android mipmap-* + adaptive foreground/round/xml
        android_res_dir.mkdir(parents=True, exist_ok=True)
        android_icons: dict[str, str] = {}
        for bucket_key, folder_name, launcher_px, fg_px in ANDROID_MIPMAP_SPECS:
            bucket_dir = android_res_dir / folder_name
            bucket_dir.mkdir(parents=True, exist_ok=True)

            launcher_path = bucket_dir / "ic_launcher.png"
            _archive_if_exists(launcher_path)
            launcher_img = base_rgba.resize((launcher_px, launcher_px), Image.Resampling.LANCZOS)
            launcher_img.save(launcher_path, format="PNG")
            files_written.append(str(launcher_path))
            android_icons[bucket_key] = str(launcher_path)
            android_icons[f"{bucket_key}_{launcher_px}"] = str(launcher_path)

            round_path = bucket_dir / "ic_launcher_round.png"
            _archive_if_exists(round_path)
            round_img = Image.new("RGBA", (launcher_px, launcher_px), (0, 0, 0, 0))
            round_img.paste(launcher_img, (0, 0), _circle_mask(launcher_px))
            round_img.save(round_path, format="PNG")
            files_written.append(str(round_path))

            fg_path = bucket_dir / "ic_launcher_foreground.png"
            _archive_if_exists(fg_path)
            _render_adaptive_foreground(base_rgba, fg_px).save(fg_path, format="PNG")
            files_written.append(str(fg_path))

        anydpi_dir = android_res_dir / "mipmap-anydpi-v26"
        anydpi_dir.mkdir(parents=True, exist_ok=True)
        adaptive_xml = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
            '    <background android:drawable="@color/ic_launcher_background" />\n'
            '    <foreground android:drawable="@mipmap/ic_launcher_foreground" />\n'
            '</adaptive-icon>\n'
        )
        for xml_name in ("ic_launcher.xml", "ic_launcher_round.xml"):
            xml_path = anydpi_dir / xml_name
            xml_path.write_text(adaptive_xml, encoding="utf-8")
            files_written.append(str(xml_path))

        values_dir = android_res_dir / "values"
        values_dir.mkdir(parents=True, exist_ok=True)
        bg_hex = f"#{bg_rgb[0]:02X}{bg_rgb[1]:02X}{bg_rgb[2]:02X}"
        bg_xml_path = values_dir / "ic_launcher_background.xml"
        bg_xml_path.write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n'
            "<resources>\n"
            f'    <color name="ic_launcher_background">{bg_hex}</color>\n'
            "</resources>\n",
            encoding="utf-8",
        )
        files_written.append(str(bg_xml_path))

        # Expo convenience icon copies if project_dir is an Expo project.
        if project_dir is not None and (project_dir / "app.json").is_file():
            expo_assets = project_dir / "assets"
            expo_assets.mkdir(parents=True, exist_ok=True)
            expo_icon = expo_assets / "icon.png"
            _flatten_rgb(base_rgba, bg_rgb).save(expo_icon, format="PNG")
            expo_adaptive = expo_assets / "adaptive-icon.png"
            _render_adaptive_foreground(base_rgba, 1024).save(expo_adaptive, format="PNG")
            files_written.extend([str(expo_icon), str(expo_adaptive)])

        # 3. Splash screens
        splash_dir.mkdir(parents=True, exist_ok=True)
        splash_screens: list[str] = []
        for s_name, (sw, sh) in (
            ("splash_ios_1242x2436.png", (1242, 2436)),
            ("splash_android_1080x1920.png", (1080, 1920)),
        ):
            s_path = splash_dir / s_name
            _render_splash(base_rgba, sw, sh, bg_rgb, accent_rgb).save(s_path, format="PNG")
            splash_screens.append(str(s_path))
            files_written.append(str(s_path))

        splash_logo_path = splash_dir / "splash_logo_512.png"
        base_rgba.resize((512, 512), Image.Resampling.LANCZOS).save(splash_logo_path, format="PNG")
        splash_screens.append(str(splash_logo_path))
        files_written.append(str(splash_logo_path))

        # 4. Play / App Store framed screenshots
        store_dir.mkdir(parents=True, exist_ok=True)
        raw_shots = list(inputs.get("screenshots") or [])
        if not raw_shots:
            raw_shots = [
                {
                    "path": None,
                    "title": app_name,
                    "subtitle": "v1.0.0 - Mobile Experience",
                }
            ]

        store_screenshots: list[str] = []
        for idx, shot in enumerate(raw_shots, start=1):
            if isinstance(shot, dict):
                shot_path_str = shot.get("path")
                title = str(shot.get("title") or app_name)
                subtitle = str(shot.get("subtitle") or f"Screen {idx}")
            else:
                shot_path_str = str(shot)
                title = app_name
                subtitle = f"Screen {idx}"

            raw_img: Optional[Image.Image] = None
            if shot_path_str:
                cand = Path(str(shot_path_str)).expanduser().resolve()
                if cand.is_file():
                    with Image.open(cand) as sh_handle:
                        raw_img = sh_handle.copy()

            for store_key, (fw, fh) in STORE_FRAME_SPECS.items():
                out_shot = store_dir / f"{store_key}_{idx:02d}.png"
                framed = _render_framed_screenshot(
                    width=fw,
                    height=fh,
                    title=title,
                    subtitle=subtitle,
                    bg_rgb=bg_rgb,
                    accent_rgb=accent_rgb,
                    icon_rgba=base_rgba,
                    raw_screenshot=raw_img,
                )
                framed.save(out_shot, format="PNG")
                store_screenshots.append(str(out_shot))
                files_written.append(str(out_shot))

        return ToolResult(
            success=True,
            data={
                "source_icon": str(source_icon),
                "ios_appiconset_dir": str(ios_dir),
                "ios_icons": ios_icons,
                "ios_1024": ios_icons.get("ios_1024"),
                "ios_contents_json": str(contents_path),
                "android_res_dir": str(android_res_dir),
                "android_icons": android_icons,
                "android_xxxhdpi": android_icons.get("android_xxxhdpi"),
                "splash_screens": splash_screens,
                "store_screenshots": store_screenshots,
                "files_written": files_written,
            },
            artifacts=files_written,
            duration_seconds=round(time.monotonic() - started, 3),
        )
