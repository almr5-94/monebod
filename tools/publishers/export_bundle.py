"""Local omnimedia export bundler — PUBLISH-tier packaging with SHA-256 manifest.

Packages a finished production into a deterministic, self-contained export
directory with a schema-valid `publish_log` and a `bundle_manifest.json`
recording SHA-256 checksums for every asset across:
- Video & subtitles
- Audio / podcast tracks
- Carousel slides & swipeable PDFs
- Print PDFs (with optional Ghostscript CMYK ink-coverage preflight)
- 3D GLB models
- Web static/PWA bundles
- Android APK / AAB builds
- iOS Xcode tarballs
- Thumbnails & SEO metadata
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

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

_INKCOV_RE = re.compile(
    r"^\s*([0-9]+(?:\.[0-9]+)?)\s+"
    r"([0-9]+(?:\.[0-9]+)?)\s+"
    r"([0-9]+(?:\.[0-9]+)?)\s+"
    r"([0-9]+(?:\.[0-9]+)?)\s+CMYK OK\s*$"
)


class ExportBundle(BaseTool):
    name = "export_bundle"
    version = "0.2.0"
    tier = ToolTier.PUBLISH
    capability = "publish"
    provider = "local"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = []  # pure filesystem packaging (optional gs for CMYK preflight)
    install_instructions = (
        "No setup required — runs locally with the Python standard library "
        "(install Ghostscript `gs` for optional PDF CMYK preflight)."
    )

    agent_skills = []

    capabilities = [
        "package_export",
        "package_omnimedia_bundle",
        "compute_sha256_manifest",
        "pdf_cmyk_preflight",
        "write_publish_log",
    ]
    supports = {
        "local_offline": True,
        "free": True,
        "uploads": False,
        "omnimedia": True,
        "cmyk_preflight": True,
    }
    best_for = [
        "packaging omnimedia deliverables (video, audio, carousels, print PDFs, 3D GLB, web, Android, iOS) with SHA-256 verification",
        "producing a schema-valid publish_log and bundle_manifest.json without an external account",
        "offline / no-API-key publishing",
    ]
    not_good_for = [
        "uploading directly to YouTube/TikTok/App Store (no network publish)",
        "generating SEO metadata or thumbnails (the publish-director prepares those)",
    ]

    input_schema = {
        "type": "object",
        "required": ["title"],
        "properties": {
            "title": {"type": "string", "description": "Release title / SEO title."},
            "video_path": {
                "type": "string",
                "description": "Path to the primary rendered video (from render_report.outputs[].path).",
            },
            "video_paths": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Additional rendered video files.",
            },
            "audio_path": {"type": "string", "description": "Path to primary audio or podcast file."},
            "podcast_path": {"type": "string", "description": "Alias for audio_path."},
            "audio_paths": {"type": "array", "items": {"type": "string"}},
            "carousel_paths": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Paths to carousel slide images (PNG/WebP) and/or carousel PDF.",
            },
            "carousel_dir": {
                "type": "string",
                "description": "Directory containing carousel slides and carousel.pdf.",
            },
            "carousel_pdf_path": {"type": "string"},
            "pdf_path": {"type": "string", "description": "Path to a print/editorial PDF deliverable."},
            "pdf_paths": {"type": "array", "items": {"type": "string"}},
            "cmyk_preflight": {
                "type": "boolean",
                "default": False,
                "description": "Run Ghostscript CMYK ink-coverage preflight on packaged PDFs.",
            },
            "preflight_cmyk": {"type": "boolean", "description": "Alias for cmyk_preflight."},
            "cmyk_convert": {
                "type": "boolean",
                "default": False,
                "description": "When cmyk_preflight is enabled and gs is installed, also emit a DeviceCMYK PDF.",
            },
            "glb_path": {"type": "string", "description": "Path to a 3D GLB/glTF asset."},
            "model_3d_path": {"type": "string", "description": "Alias for glb_path."},
            "glb_paths": {"type": "array", "items": {"type": "string"}},
            "web_bundle_path": {
                "type": "string",
                "description": "Path to a static/PWA web bundle tarball, zip, or dist/ directory.",
            },
            "web_tarball_path": {"type": "string", "description": "Alias for web_bundle_path."},
            "web_bundle_paths": {"type": "array", "items": {"type": "string"}},
            "android_apk_path": {"type": "string", "description": "Path to an Android .apk build."},
            "apk_path": {"type": "string", "description": "Alias for android_apk_path."},
            "android_aab_path": {"type": "string", "description": "Path to an Android .aab build."},
            "aab_path": {"type": "string", "description": "Alias for android_aab_path."},
            "android_paths": {"type": "array", "items": {"type": "string"}},
            "ios_tarball_path": {
                "type": "string",
                "description": "Path to an iOS Xcode workspace tarball (.tar.gz/.tgz) or ios/ directory.",
            },
            "ios_xcode_tarball": {"type": "string", "description": "Alias for ios_tarball_path."},
            "ios_path": {"type": "string", "description": "Alias for ios_tarball_path."},
            "project_name": {
                "type": "string",
                "description": "Project name; used for the export folder.",
            },
            "export_dir": {
                "type": "string",
                "description": "Override the export root. Defaults to 'exports/<project_name>'.",
            },
            "description": {"type": "string"},
            "tags": {"type": "array", "items": {"type": "string"}},
            "hashtags": {"type": "array", "items": {"type": "string"}},
            "chapters": {
                "type": "array",
                "items": {
                    "type": "object",
                    "description": "Either {start_seconds, title} or {time, label}.",
                },
            },
            "subtitles_path": {"type": "string"},
            "thumbnail_path": {"type": "string"},
            "thumbnail_concept": {
                "type": "object",
                "description": "Thumbnail concept JSON when no rendered thumbnail exists.",
            },
            "platform": {
                "type": "string",
                "description": "Target platform label for the publish_log entry. Defaults to 'local'.",
            },
            "visibility": {"type": "string", "enum": ["public", "private", "unlisted"]},
            "timestamp": {
                "type": "string",
                "description": "Override the ISO-8601 timestamp (mainly for deterministic tests).",
            },
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "publish_log": {"type": "object"},
            "export_path": {"type": "string"},
            "files_written": {"type": "array", "items": {"type": "string"}},
            "bundle_manifest_path": {"type": "string"},
            "bundle_manifest": {"type": "object"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=50, network_required=False
    )
    side_effects = ["writes an omnimedia export bundle directory and bundle_manifest.json to disk"]
    user_visible_verification = [
        "Open bundle_manifest.json and verify SHA-256 checksums for all packaged deliverables",
        "Open the export folder and confirm video, audio, carousel, print PDF, 3D, web, and mobile assets are present",
    ]

    # ---- Helpers ----

    @staticmethod
    def _format_chapter_time(seconds: float) -> str:
        seconds = int(round(seconds))
        h, rem = divmod(seconds, 3600)
        m, s = divmod(rem, 60)
        if h:
            return f"{h}:{m:02d}:{s:02d}"
        return f"{m}:{s:02d}"

    def _chapter_lines(self, chapters: list[dict[str, Any]]) -> list[str]:
        lines: list[str] = []
        for ch in chapters:
            label = ch.get("title") or ch.get("label") or ""
            if "start_seconds" in ch or "time_seconds" in ch:
                ts = self._format_chapter_time(ch.get("start_seconds", ch.get("time_seconds", 0)))
            elif "time" in ch:
                ts = str(ch["time"])
            else:
                ts = "0:00"
            lines.append(f"{ts} - {label}".rstrip(" -"))
        return lines

    @staticmethod
    def _sha256_file(path: Path) -> str:
        digest = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _unique_dest(dest_dir: Path, filename: str) -> Path:
        candidate = dest_dir / filename
        if not candidate.exists():
            return candidate
        stem = Path(filename).stem
        suffix = "".join(Path(filename).suffixes)
        if suffix and stem.endswith(suffix[:-len(Path(filename).suffix)] if len(Path(filename).suffixes) > 1 else ""):
            pass
        # Split cleanly at first dot for compound suffixes like .tar.gz
        if filename.endswith(".tar.gz"):
            base, ext = filename[:-7], ".tar.gz"
        else:
            p = Path(filename)
            base, ext = p.stem, p.suffix
        idx = 2
        while True:
            alt = dest_dir / f"{base}_{idx}{ext}"
            if not alt.exists():
                return alt
            idx += 1

    @staticmethod
    def _pack_directory_tar_gz(src_dir: Path, dest_tar: Path) -> Path:
        dest_tar.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(dest_tar, "w:gz") as tar:
            for item in sorted(src_dir.rglob("*")):
                tar.add(item, arcname=item.relative_to(src_dir).as_posix(), recursive=False)
        return dest_tar

    @staticmethod
    def _run_cmyk_preflight(
        pdf_file: Path,
        *,
        convert_cmyk: bool = False,
        cmyk_out_path: Optional[Path] = None,
    ) -> dict[str, Any]:
        gs_bin = shutil.which("gs")
        if gs_bin is None:
            return {
                "tool": "ghostscript",
                "status": "skipped",
                "passed": False,
                "reason": "gs binary not installed",
            }

        try:
            proc = subprocess.run(
                [gs_bin, "-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=inkcov", "-o", "-", str(pdf_file)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
                check=False,
            )
        except Exception as exc:
            return {
                "tool": "ghostscript",
                "status": "error",
                "passed": False,
                "error": str(exc),
            }

        if proc.returncode != 0:
            return {
                "tool": "ghostscript",
                "status": "error",
                "passed": False,
                "returncode": proc.returncode,
                "stderr": (proc.stderr or "").strip()[:400],
            }

        pages: list[dict[str, Any]] = []
        for idx, line in enumerate(proc.stdout.splitlines(), start=1):
            match = _INKCOV_RE.match(line)
            if not match:
                continue
            c, m, y, k = (float(match.group(i)) for i in range(1, 5))
            tac_pct = round((c + m + y + k) * 100.0, 2)
            pages.append({
                "page": len(pages) + 1,
                "c": c,
                "m": m,
                "y": y,
                "k": k,
                "total_ink_pct": tac_pct,
            })

        max_tac = max((p["total_ink_pct"] for p in pages), default=0.0)
        report: dict[str, Any] = {
            "tool": "ghostscript",
            "status": "high_ink_warning" if max_tac > 300.0 else "passed",
            "passed": True,
            "page_count": len(pages),
            "max_total_ink_pct": max_tac,
            "pages": pages,
        }

        if convert_cmyk and cmyk_out_path is not None:
            conv = subprocess.run(
                [
                    gs_bin,
                    "-q",
                    "-dSAFER",
                    "-dBATCH",
                    "-dNOPAUSE",
                    "-sDEVICE=pdfwrite",
                    "-sProcessColorModel=DeviceCMYK",
                    "-sColorConversionStrategy=CMYK",
                    f"-o{cmyk_out_path}",
                    str(pdf_file),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
                check=False,
            )
            if conv.returncode == 0 and cmyk_out_path.is_file():
                report["cmyk_pdf"] = str(cmyk_out_path)
            else:
                report["cmyk_convert_error"] = (conv.stderr or "").strip()[:400]

        return report

    @staticmethod
    def _collect_paths(inputs: dict[str, Any], single_keys: tuple[str, ...], list_keys: tuple[str, ...]) -> list[tuple[str, Path]]:
        collected: list[tuple[str, Path]] = []
        for k in single_keys:
            val = inputs.get(k)
            if val:
                collected.append((k, Path(val).expanduser()))
        for k in list_keys:
            vals = inputs.get(k) or []
            for item in vals:
                if item:
                    collected.append((k, Path(item).expanduser()))
        return collected

    # ---- Execution ----

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        # Validate primary video_path if explicitly provided
        raw_video = inputs.get("video_path")
        video_path: Optional[Path] = Path(raw_video).expanduser() if raw_video else None
        if video_path is not None and not video_path.is_file():
            return ToolResult(success=False, error=f"video_path not found: {video_path}")

        # Validate explicitly provided optional file inputs (never drop silently)
        single_file_keys = (
            "subtitles_path",
            "thumbnail_path",
            "audio_path",
            "podcast_path",
            "carousel_pdf_path",
            "pdf_path",
            "glb_path",
            "model_3d_path",
            "android_apk_path",
            "apk_path",
            "android_aab_path",
            "aab_path",
        )
        for key in single_file_keys:
            val = inputs.get(key)
            if val and not Path(val).expanduser().is_file():
                return ToolResult(success=False, error=f"{key} provided but not found: {val}")

        list_file_keys = (
            "video_paths",
            "audio_paths",
            "carousel_paths",
            "pdf_paths",
            "glb_paths",
            "web_bundle_paths",
            "android_paths",
        )
        for key in list_file_keys:
            for item in inputs.get(key) or []:
                if item and not Path(item).expanduser().is_file():
                    return ToolResult(success=False, error=f"{key} item provided but not found: {item}")

        # Keys that can be either a file OR a directory
        path_or_dir_keys = ("web_bundle_path", "web_tarball_path", "ios_tarball_path", "ios_xcode_tarball", "ios_path")
        for key in path_or_dir_keys:
            val = inputs.get(key)
            if val:
                p = Path(val).expanduser()
                if not p.exists():
                    return ToolResult(success=False, error=f"{key} provided but not found: {val}")

        carousel_dir_raw = inputs.get("carousel_dir")
        carousel_dir: Optional[Path] = Path(carousel_dir_raw).expanduser() if carousel_dir_raw else None
        if carousel_dir is not None and not carousel_dir.is_dir():
            return ToolResult(success=False, error=f"carousel_dir provided but not found: {carousel_dir_raw}")

        # Gather all omnimedia inputs
        extra_videos = self._collect_paths(inputs, (), ("video_paths",))
        audio_items = self._collect_paths(inputs, ("audio_path", "podcast_path"), ("audio_paths",))
        carousel_items = self._collect_paths(inputs, ("carousel_pdf_path",), ("carousel_paths",))
        if carousel_dir is not None:
            for item in sorted(carousel_dir.iterdir()):
                if item.is_file() and item.suffix.lower() in (".png", ".webp", ".jpg", ".jpeg", ".pdf"):
                    carousel_items.append(("carousel_dir", item))
        pdf_items = self._collect_paths(inputs, ("pdf_path",), ("pdf_paths",))
        glb_items = self._collect_paths(inputs, ("glb_path", "model_3d_path"), ("glb_paths",))
        web_items = self._collect_paths(inputs, ("web_bundle_path", "web_tarball_path"), ("web_bundle_paths",))
        android_items = self._collect_paths(
            inputs,
            ("android_apk_path", "apk_path", "android_aab_path", "aab_path"),
            ("android_paths",),
        )
        ios_items = self._collect_paths(inputs, ("ios_tarball_path", "ios_xcode_tarball", "ios_path"), ())
        extra_artifact_items: list[Path] = []
        for raw_art in inputs.get("artifacts") or []:
            if not raw_art:
                continue
            ap = Path(raw_art).expanduser()
            if not ap.exists():
                return ToolResult(success=False, error=f"artifacts item provided but not found: {raw_art}")
            sfx = ap.suffix.lower()
            if sfx in (".mp4", ".mov", ".mkv", ".webm"):
                extra_videos.append(("artifacts", ap))
            elif sfx in (".wav", ".mp3", ".aac", ".flac", ".ogg"):
                audio_items.append(("artifacts", ap))
            elif sfx == ".pdf":
                pdf_items.append(("artifacts", ap))
            elif sfx in (".glb", ".gltf"):
                glb_items.append(("artifacts", ap))
            elif sfx in (".apk", ".aab"):
                android_items.append(("artifacts", ap))
            elif sfx in (".png", ".webp", ".jpg", ".jpeg"):
                carousel_items.append(("artifacts", ap))
            else:
                extra_artifact_items.append(ap)

        has_any_asset = any([
            video_path is not None,
            extra_videos,
            audio_items,
            carousel_items,
            pdf_items,
            glb_items,
            web_items,
            android_items,
            ios_items,
            extra_artifact_items,
            bool(inputs.get("thumbnail_path")),
        ])
        if not has_any_asset:
            return ToolResult(
                success=False,
                error=(
                    "At least one deliverable asset is required "
                    "(e.g. video_path, audio_path, carousel_paths, pdf_path, glb_path, "
                    "web_bundle_path, android_apk_path, android_aab_path, ios_tarball_path)."
                ),
            )

        title = inputs.get("title") or inputs.get("bundle_name") or inputs.get("project_name") or "Omnimedia Export"
        anchor_path = video_path or next(
            (p for _, p in (audio_items + carousel_items + pdf_items + glb_items + web_items + android_items + ios_items)),
            extra_artifact_items[0] if extra_artifact_items else Path(title.lower().replace(" ", "_")),
        )
        project_name = inputs.get("project_name") or inputs.get("bundle_name") or self._infer_project_name(anchor_path)

        raw_export_dir = inputs.get("export_dir") or inputs.get("output_dir")
        export_root = (
            Path(raw_export_dir).expanduser()
            if raw_export_dir
            else self._default_export_dir(anchor_path, project_name)
        )

        video_dir = export_root / "video"
        meta_dir = export_root / "metadata"
        thumb_dir = export_root / "thumbnails"
        for d in (export_root, meta_dir, thumb_dir):
            d.mkdir(parents=True, exist_ok=True)
        if video_path is not None or extra_videos or inputs.get("subtitles_path"):
            video_dir.mkdir(parents=True, exist_ok=True)

        files_written: list[str] = []
        manifest_assets: list[dict[str, Any]] = []
        artifacts: list[str] = []

        def _record_asset(
            category: str,
            out_path: Path,
            *,
            role: str = "deliverable",
            extra: Optional[dict[str, Any]] = None,
        ) -> dict[str, Any]:
            rel = out_path.relative_to(export_root).as_posix()
            sha = self._sha256_file(out_path)
            size_bytes = out_path.stat().st_size
            files_written.append(str(out_path))
            entry: dict[str, Any] = {
                "category": category,
                "role": role,
                "path": rel,
                "abs_path": str(out_path),
                "size_bytes": size_bytes,
                "sha256": sha,
            }
            if extra:
                entry.update(extra)
            manifest_assets.append(entry)
            return entry

        # Primary video
        def _archive_if_exists(target_path: Path) -> None:
            if not target_path.exists():
                return
            comp_dir = export_root / "components"
            comp_dir.mkdir(parents=True, exist_ok=True)
            archived = self._unique_dest(comp_dir, target_path.name)
            shutil.move(str(target_path), str(archived))

        if video_path is not None:
            out_video = video_dir / f"output{video_path.suffix or '.mp4'}"
            _archive_if_exists(out_video)
            shutil.copy2(video_path, out_video)
            _record_asset("video", out_video, role="primary_video")
            artifacts.append(str(out_video))

        # Extra videos
        for _, vpath in extra_videos:
            out_v = self._unique_dest(video_dir, vpath.name)
            shutil.copy2(vpath, out_v)
            _record_asset("video", out_v, role="extra_video")
            artifacts.append(str(out_v))

        # Subtitles (optional)
        subs_in = inputs.get("subtitles_path")
        if subs_in:
            subs_path = Path(subs_in).expanduser()
            if subs_path.is_file():
                out_subs = video_dir / f"subtitles{subs_path.suffix or '.srt'}"
                _archive_if_exists(out_subs)
                shutil.copy2(subs_path, out_subs)
                _record_asset("subtitles", out_subs, role="captions")

        # Audio / Podcast
        if audio_items:
            audio_dir = export_root / "audio"
            audio_dir.mkdir(parents=True, exist_ok=True)
            for key, apath in audio_items:
                out_a = self._unique_dest(audio_dir, apath.name)
                shutil.copy2(apath, out_a)
                _record_asset("audio", out_a, role="podcast" if "podcast" in key else "audio")
                artifacts.append(str(out_a))

        # Carousel slides + PDF
        if carousel_items:
            car_out_dir = export_root / "carousel"
            car_out_dir.mkdir(parents=True, exist_ok=True)
            for _, cpath in carousel_items:
                out_c = self._unique_dest(car_out_dir, cpath.name)
                shutil.copy2(cpath, out_c)
                role = "carousel_pdf" if cpath.suffix.lower() == ".pdf" else "carousel_slide"
                _record_asset("carousel", out_c, role=role)
                artifacts.append(str(out_c))

        # Print / Editorial PDFs (+ optional Ghostscript CMYK preflight)
        cmyk_preflight = bool(
            inputs["preflight_cmyk"] if "preflight_cmyk" in inputs else inputs.get("cmyk_preflight", False)
        )
        cmyk_convert = bool(inputs.get("cmyk_convert", False))
        if pdf_items:
            print_dir = export_root / "print"
            print_dir.mkdir(parents=True, exist_ok=True)
            for _, ppath in pdf_items:
                out_p = self._unique_dest(print_dir, ppath.name)
                shutil.copy2(ppath, out_p)
                extra_pdf: dict[str, Any] = {}
                if cmyk_preflight:
                    cmyk_target = (
                        self._unique_dest(print_dir, f"{out_p.stem}_cmyk.pdf")
                        if cmyk_convert
                        else None
                    )
                    preflight_info = self._run_cmyk_preflight(
                        out_p,
                        convert_cmyk=cmyk_convert,
                        cmyk_out_path=cmyk_target,
                    )
                    extra_pdf["cmyk_preflight"] = preflight_info
                    if cmyk_target is not None and cmyk_target.is_file():
                        _record_asset("pdf", cmyk_target, role="print_pdf_cmyk")
                        artifacts.append(str(cmyk_target))
                _record_asset("pdf", out_p, role="print_pdf", extra=extra_pdf)
                artifacts.append(str(out_p))

        # 3D GLB models
        if glb_items:
            models_dir = export_root / "models_3d"
            models_dir.mkdir(parents=True, exist_ok=True)
            for _, gpath in glb_items:
                out_g = self._unique_dest(models_dir, gpath.name)
                shutil.copy2(gpath, out_g)
                _record_asset("model_3d", out_g, role="3d_asset")
                artifacts.append(str(out_g))

        # Web bundle
        if web_items:
            web_dir = export_root / "web"
            web_dir.mkdir(parents=True, exist_ok=True)
            for _, wpath in web_items:
                if wpath.is_dir():
                    out_w = self._unique_dest(web_dir, f"{wpath.name or 'web_bundle'}.tar.gz")
                    self._pack_directory_tar_gz(wpath, out_w)
                else:
                    out_w = self._unique_dest(web_dir, wpath.name)
                    shutil.copy2(wpath, out_w)
                _record_asset("web", out_w, role="web_bundle")
                artifacts.append(str(out_w))

        # Android APK / AAB
        if android_items:
            android_dir = export_root / "mobile" / "android"
            android_dir.mkdir(parents=True, exist_ok=True)
            for key, apath in android_items:
                out_and = self._unique_dest(android_dir, apath.name)
                shutil.copy2(apath, out_and)
                ext = apath.suffix.lower()
                role = "android_aab" if ext == ".aab" or "aab" in key else "android_apk"
                _record_asset("android", out_and, role=role)
                artifacts.append(str(out_and))

        # iOS Xcode tarball
        if ios_items:
            ios_dir = export_root / "mobile" / "ios"
            ios_dir.mkdir(parents=True, exist_ok=True)
            for _, ipath in ios_items:
                if ipath.is_dir():
                    out_ios = self._unique_dest(ios_dir, f"{ipath.name or 'ios_xcode'}.tar.gz")
                    self._pack_directory_tar_gz(ipath, out_ios)
                else:
                    out_ios = self._unique_dest(ios_dir, ipath.name)
                    shutil.copy2(ipath, out_ios)
                _record_asset("ios", out_ios, role="ios_xcode_tarball")
                artifacts.append(str(out_ios))

        # Generic deliverables passed via inputs['artifacts']
        if extra_artifact_items:
            other_dir = export_root / "assets"
            other_dir.mkdir(parents=True, exist_ok=True)
            for ep in extra_artifact_items:
                out_other = self._unique_dest(other_dir, ep.name)
                if ep.is_dir():
                    out_other = self._unique_dest(other_dir, f"{ep.name}.tar.gz")
                    self._pack_directory_tar_gz(ep, out_other)
                else:
                    shutil.copy2(ep, out_other)
                _record_asset("other", out_other, role="artifact")
                artifacts.append(str(out_other))

        # Metadata files
        description = inputs.get("description", "")
        tags = inputs.get("tags", []) or []
        hashtags = inputs.get("hashtags", []) or []
        chapters = inputs.get("chapters", []) or []
        chapter_lines = self._chapter_lines(chapters)

        metadata = {
            "title": title,
            "description": description,
            "tags": tags,
            "hashtags": hashtags,
            "chapters": chapters,
        }
        meta_json = meta_dir / "metadata.json"
        meta_json.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        _record_asset("metadata", meta_json, role="metadata_json")

        desc_parts = [description] if description else []
        if chapter_lines:
            desc_parts.append("\n".join(chapter_lines))
        desc_txt = meta_dir / "description.txt"
        desc_txt.write_text("\n\n".join(desc_parts) + ("\n" if desc_parts else ""), encoding="utf-8")
        _record_asset("metadata", desc_txt, role="description_txt")

        if tags:
            tags_txt = meta_dir / "tags.txt"
            tags_txt.write_text("\n".join(tags) + "\n", encoding="utf-8")
            _record_asset("metadata", tags_txt, role="tags_txt")

        if chapter_lines:
            chapters_txt = meta_dir / "chapters.txt"
            chapters_txt.write_text("\n".join(chapter_lines) + "\n", encoding="utf-8")
            _record_asset("metadata", chapters_txt, role="chapters_txt")

        # Thumbnail: real image if given, else concept JSON
        thumb_in = inputs.get("thumbnail_path")
        if thumb_in and Path(thumb_in).expanduser().is_file():
            thumb_path = Path(thumb_in).expanduser()
            out_thumb = thumb_dir / f"thumbnail{thumb_path.suffix or '.png'}"
            _archive_if_exists(out_thumb)
            shutil.copy2(thumb_path, out_thumb)
            _record_asset("thumbnail", out_thumb, role="thumbnail")
        elif inputs.get("thumbnail_concept"):
            concept = thumb_dir / "concept.json"
            concept.write_text(json.dumps(inputs["thumbnail_concept"], indent=2), encoding="utf-8")
            _record_asset("metadata", concept, role="thumbnail_concept")

        timestamp = inputs.get("timestamp") or datetime.now(timezone.utc).isoformat()
        platform = inputs.get("platform", "local")

        # Build bundle_manifest.json with SHA-256 checksums for every packaged file
        checksums = {item["path"]: item["sha256"] for item in manifest_assets}
        by_category: dict[str, list[dict[str, Any]]] = {}
        for item in manifest_assets:
            by_category.setdefault(item["category"], []).append(item)

        bundle_manifest: dict[str, Any] = {
            "version": "1.0",
            "generator": "monebod.export_bundle",
            "title": title,
            "project_name": project_name,
            "platform": platform,
            "created_at": timestamp,
            "total_files": len(manifest_assets),
            "total_bytes": sum(item["size_bytes"] for item in manifest_assets),
            "checksum_algorithm": "sha256",
            "assets": manifest_assets,
            "checksums": checksums,
            "by_category": by_category,
        }
        manifest_path = export_root / "bundle_manifest.json"
        manifest_path.write_text(json.dumps(bundle_manifest, indent=2), encoding="utf-8")
        files_written.append(str(manifest_path))
        artifacts.append(str(manifest_path))

        entry: dict[str, Any] = {
            "platform": platform,
            "status": "exported",
            "export_path": str(export_root),
            "timestamp": timestamp,
            "metadata_used": {
                "title": title,
                "description": description,
                "hashtags": hashtags,
                "chapters": chapters,
            },
        }
        if inputs.get("visibility"):
            entry["visibility"] = inputs["visibility"]

        publish_log = {"version": "1.0", "entries": [entry]}

        # Validate against the canonical schema so a bad entry fails here, not at checkpoint.
        try:
            from schemas.artifacts import validate_artifact

            validate_artifact("publish_log", publish_log)
        except Exception as exc:  # pragma: no cover - defensive
            return ToolResult(success=False, error=f"publish_log failed schema validation: {exc}")

        return ToolResult(
            success=True,
            data={
                "publish_log": publish_log,
                "export_path": str(export_root),
                "files_written": files_written,
                "bundle_manifest_path": str(manifest_path),
                "manifest_path": str(manifest_path),
                "bundle_manifest": bundle_manifest,
            },
            artifacts=artifacts,
        )

    @staticmethod
    def _default_export_dir(asset_path: Path, project_name: str) -> Path:
        """Keep run output inside the project workspace.

        When the render lives at ``projects/<name>/renders/...`` (the Monebod
        convention), default the bundle to ``projects/<name>/exports/`` alongside
        ``artifacts/``, ``assets/`` and ``renders/``. Otherwise fall back to a
        top-level ``exports/<project_name>/``.
        """
        resolved = asset_path.resolve()
        if resolved.parent.name == "renders":
            return resolved.parent.parent / "exports"
        return Path("exports") / project_name

    @staticmethod
    def _infer_project_name(asset_path: Path) -> str:
        # projects/<name>/renders/final.mp4 -> <name>; fall back to the file stem.
        parents = asset_path.resolve().parents
        if len(parents) >= 2:
            return parents[1].name
        return asset_path.stem
