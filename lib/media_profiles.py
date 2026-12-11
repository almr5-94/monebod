"""Internal media profile constants and render-profile helpers.

Defines platform-specific media profiles (resolution, aspect ratio, codec, etc.)
so the composer and publisher agents can format output correctly.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class AspectRatio(str, Enum):
    LANDSCAPE_16_9 = "16:9"
    PORTRAIT_9_16 = "9:16"
    SQUARE_1_1 = "1:1"
    CINEMATIC_21_9 = "21:9"
    STANDARD_4_3 = "4:3"
    PORTRAIT_4_5 = "4:5"
    DCI_17_9 = "17:9"


@dataclass(frozen=True)
class MediaProfile:
    """A named render profile for a target platform/format."""
    name: str
    width: int
    height: int
    aspect_ratio: AspectRatio
    fps: int
    codec: str
    audio_codec: str
    crf: int
    pixel_format: str = "yuv420p"
    max_file_size_mb: Optional[float] = None
    max_duration_seconds: Optional[float] = None
    caption_format: str = "srt"
    notes: str = ""


# ---- Platform profiles ----

YOUTUBE_LANDSCAPE = MediaProfile(
    name="youtube_landscape",
    width=1920, height=1080,
    aspect_ratio=AspectRatio.LANDSCAPE_16_9,
    fps=30, codec="libx264", audio_codec="aac", crf=18,
    caption_format="srt",
    notes="YouTube standard HD upload",
)

YOUTUBE_4K = MediaProfile(
    name="youtube_4k",
    width=3840, height=2160,
    aspect_ratio=AspectRatio.LANDSCAPE_16_9,
    fps=30, codec="libx264", audio_codec="aac", crf=18,
    caption_format="srt",
    notes="YouTube 4K upload",
)

YOUTUBE_SHORTS = MediaProfile(
    name="youtube_shorts",
    width=1080, height=1920,
    aspect_ratio=AspectRatio.PORTRAIT_9_16,
    fps=30, codec="libx264", audio_codec="aac", crf=20,
    max_duration_seconds=60,
    caption_format="srt",
    notes="YouTube Shorts (max 60s, vertical)",
)

INSTAGRAM_REELS = MediaProfile(
    name="instagram_reels",
    width=1080, height=1920,
    aspect_ratio=AspectRatio.PORTRAIT_9_16,
    fps=30, codec="libx264", audio_codec="aac", crf=20,
    max_file_size_mb=250,
    max_duration_seconds=90,
    caption_format="srt",
    notes="Instagram Reels (max 90s, vertical)",
)

INSTAGRAM_FEED = MediaProfile(
    name="instagram_feed",
    width=1080, height=1080,
    aspect_ratio=AspectRatio.SQUARE_1_1,
    fps=30, codec="libx264", audio_codec="aac", crf=20,
    max_file_size_mb=250,
    max_duration_seconds=60,
    notes="Instagram feed video (square)",
)

TIKTOK = MediaProfile(
    name="tiktok",
    width=1080, height=1920,
    aspect_ratio=AspectRatio.PORTRAIT_9_16,
    fps=30, codec="libx264", audio_codec="aac", crf=20,
    max_file_size_mb=287,
    max_duration_seconds=600,
    caption_format="srt",
    notes="TikTok (max 10min, vertical preferred)",
)

LINKEDIN = MediaProfile(
    name="linkedin",
    width=1920, height=1080,
    aspect_ratio=AspectRatio.LANDSCAPE_16_9,
    fps=30, codec="libx264", audio_codec="aac", crf=20,
    max_file_size_mb=5120,
    max_duration_seconds=600,
    caption_format="srt",
    notes="LinkedIn video (landscape preferred, max 10min)",
)

CINEMATIC = MediaProfile(
    name="cinematic",
    width=2560, height=1080,
    aspect_ratio=AspectRatio.CINEMATIC_21_9,
    fps=24, codec="libx264", audio_codec="aac", crf=16,
    notes="Cinematic ultra-wide format",
)

GENERIC_HD = MediaProfile(
    name="generic_hd",
    width=1920, height=1080,
    aspect_ratio=AspectRatio.LANDSCAPE_16_9,
    fps=30, codec="libx264", audio_codec="aac", crf=23,
    caption_format="srt",
    notes="Generic HD output (no platform-specific constraints)",
)

CINEMA_4K_DCI = MediaProfile(
    name="cinema_4k_dci",
    width=4096, height=2160,
    aspect_ratio=AspectRatio.DCI_17_9,
    fps=24, codec="libx265", audio_codec="pcm_s24le", crf=14,
    pixel_format="yuv420p10le",
    caption_format="srt",
    notes="Cinema 4K DCI master (4096x2160, 24fps, 10-bit)",
)

PRORES_4444_ALPHA = MediaProfile(
    name="prores_4444_alpha",
    width=1920, height=1080,
    aspect_ratio=AspectRatio.LANDSCAPE_16_9,
    fps=30, codec="prores_ks", audio_codec="pcm_s24le", crf=0,
    pixel_format="yuva444p10le",
    notes="Apple ProRes 4444 with straight alpha channel (yuva444p10le)",
)

PODCAST_STEREO_MASTER = MediaProfile(
    name="podcast_stereo_master",
    width=1080, height=1080,
    aspect_ratio=AspectRatio.SQUARE_1_1,
    fps=30, codec="libx264", audio_codec="aac", crf=20,
    caption_format="srt",
    notes="Podcast stereo audio master (-16 LUFS, 48kHz stereo with 1:1 cover)",
)

INSTAGRAM_CAROUSEL_4_5 = MediaProfile(
    name="instagram_carousel_4_5",
    width=1080, height=1350,
    aspect_ratio=AspectRatio.PORTRAIT_4_5,
    fps=30, codec="libx264", audio_codec="aac", crf=18,
    max_file_size_mb=30,
    max_duration_seconds=60,
    notes="Instagram carousel 4:5 portrait slide/video (1080x1350)",
)

YOUTUBE_THUMBNAIL_2MB = MediaProfile(
    name="youtube_thumbnail_2mb",
    width=1280, height=720,
    aspect_ratio=AspectRatio.LANDSCAPE_16_9,
    fps=1, codec="mjpeg", audio_codec="aac", crf=2,
    max_file_size_mb=2.0,
    notes="YouTube thumbnail image (1280x720, strictly under 2 MB cap)",
)

X_VIDEO = MediaProfile(
    name="x_video",
    width=1920, height=1080,
    aspect_ratio=AspectRatio.LANDSCAPE_16_9,
    fps=30, codec="libx264", audio_codec="aac", crf=20,
    max_file_size_mb=512,
    max_duration_seconds=140,
    caption_format="srt",
    notes="X (Twitter) video upload (landscape 1080p, max 140s)",
)

SNAP_STORY = MediaProfile(
    name="snap_story",
    width=1080, height=1920,
    aspect_ratio=AspectRatio.PORTRAIT_9_16,
    fps=30, codec="libx264", audio_codec="aac", crf=20,
    max_file_size_mb=32,
    max_duration_seconds=60,
    caption_format="srt",
    notes="Snapchat Story (1080x1920 vertical, max 60s)",
)

WEB_RESPONSIVE_BUNDLE = MediaProfile(
    name="web_responsive_bundle",
    width=1920, height=1080,
    aspect_ratio=AspectRatio.LANDSCAPE_16_9,
    fps=60, codec="libx264", audio_codec="aac", crf=20,
    notes="Responsive web bundle (desktop/tablet/mobile adaptive assets)",
)

ANDROID_APK_RELEASE = MediaProfile(
    name="android_apk_release",
    width=1080, height=2400,
    aspect_ratio=AspectRatio.PORTRAIT_9_16,
    fps=60, codec="libx264", audio_codec="aac", crf=20,
    notes="Android APK release bundle & Impeller mobile preview target",
)

IOS_XCODE_BUNDLE = MediaProfile(
    name="ios_xcode_bundle",
    width=1179, height=2556,
    aspect_ratio=AspectRatio.PORTRAIT_9_16,
    fps=60, codec="libx264", audio_codec="aac", crf=20,
    notes="iOS Xcode release bundle & Simulator/Metal preview target",
)


# ---- Profile registry ----

ALL_PROFILES: dict[str, MediaProfile] = {
    p.name: p for p in [
        YOUTUBE_LANDSCAPE, YOUTUBE_4K, YOUTUBE_SHORTS,
        INSTAGRAM_REELS, INSTAGRAM_FEED,
        TIKTOK, LINKEDIN, CINEMATIC, GENERIC_HD,
        CINEMA_4K_DCI, PRORES_4444_ALPHA, PODCAST_STEREO_MASTER,
        INSTAGRAM_CAROUSEL_4_5, YOUTUBE_THUMBNAIL_2MB,
        X_VIDEO, SNAP_STORY, WEB_RESPONSIVE_BUNDLE,
        ANDROID_APK_RELEASE, IOS_XCODE_BUNDLE,
    ]
}


def get_profile(name: str) -> MediaProfile:
    """Get a media profile by name."""
    if name not in ALL_PROFILES:
        available = ", ".join(ALL_PROFILES.keys())
        raise ValueError(f"Unknown profile {name!r}. Available: {available}")
    return ALL_PROFILES[name]


def get_profiles_for_platform(platform: str) -> list[MediaProfile]:
    """Get all profiles matching a platform prefix."""
    return [p for name, p in ALL_PROFILES.items() if name.startswith(platform)]


def ffmpeg_output_args(profile: MediaProfile) -> list[str]:
    """Generate FFmpeg output arguments for a media profile."""
    args = [
        "-c:v", profile.codec,
        "-c:a", profile.audio_codec,
        "-crf", str(profile.crf),
        "-pix_fmt", profile.pixel_format,
        "-r", str(profile.fps),
        "-vf", f"scale={profile.width}:{profile.height}",
    ]
    return args
