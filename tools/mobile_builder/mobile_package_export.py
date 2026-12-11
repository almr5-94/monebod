"""Mobile package exporter: iOS Xcode workspace tarball + Android APK/AAB manifest.

Packages ``ios/`` as a clean ``.tar.gz`` workspace archive ready for macOS
code signing (verifying ``DEVELOPMENT_TEAM``), collects or optionally builds
Android ``.apk``/``.aab`` bundles, and emits schema-clean JSON manifests.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tarfile
import time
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
from tools.mobile_builder.mobile_scaffold import (
    DEFAULT_LOCALE_TAG,
    DEFAULT_TEAM_ID,
    build_flutter_env,
    detect_framework,
    extract_development_team,
    find_flutter_bin,
    inject_development_team,
    run_tool_subprocess,
)

_IOS_EXCLUDED_PARTS = {"Pods", "DerivedData", "build", ".symlinks"}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_pubspec_meta(project_dir: Path) -> dict[str, str]:
    pubspec = project_dir / "pubspec.yaml"
    if not pubspec.is_file():
        return {}
    text = pubspec.read_text(encoding="utf-8", errors="replace")
    meta: dict[str, str] = {}
    name_m = re.search(r"(?m)^name:\s*([^\s#]+)", text)
    ver_m = re.search(r"(?m)^version:\s*([^\s#]+)", text)
    if name_m:
        meta["app_name"] = name_m.group(1).strip()
    if ver_m:
        raw_ver = ver_m.group(1).strip()
        meta["version"] = raw_ver
        if "+" in raw_ver:
            v_name, v_code = raw_ver.split("+", 1)
            meta["version_name"] = v_name
            meta["version_code"] = v_code
        else:
            meta["version_name"] = raw_ver
            meta["version_code"] = "1"
    return meta


def _parse_android_application_id(project_dir: Path) -> Optional[str]:
    for rel in ("android/app/build.gradle.kts", "android/app/build.gradle"):
        gradle = project_dir / rel
        if gradle.is_file():
            text = gradle.read_text(encoding="utf-8", errors="replace")
            m = re.search(r'applicationId\s*=?\s*["\']([^"\']+)["\']', text)
            if m:
                return m.group(1).strip()
    app_json = project_dir / "app.json"
    if app_json.is_file():
        try:
            data = json.loads(app_json.read_text(encoding="utf-8"))
            pkg = ((data.get("expo") or {}).get("android") or {}).get("package")
            if pkg:
                return str(pkg)
        except Exception:
            pass
    return None


def _discover_android_bundles(project_dir: Path) -> list[Path]:
    """Locate compiled .apk and .aab binaries under standard Flutter/Android paths."""
    search_roots = [
        project_dir / "build" / "app" / "outputs",
        project_dir / "android" / "app" / "build" / "outputs",
    ]
    found: list[Path] = []
    seen: set[Path] = set()
    for root in search_roots:
        if not root.is_dir():
            continue
        for ext in ("*.apk", "*.aab"):
            for path in sorted(root.rglob(ext)):
                resolved = path.resolve()
                if resolved.is_file() and resolved not in seen:
                    seen.add(resolved)
                    found.append(resolved)
    return found


def _create_ios_tarball(
    ios_dir: Path,
    tarball_path: Path,
    *,
    include_pods: bool = False,
) -> int:
    """Create a .tar.gz archive of ios/ excluding transient Pods/build caches."""
    tarball_path.parent.mkdir(parents=True, exist_ok=True)
    file_count = 0
    with tarfile.open(tarball_path, "w:gz") as tar:
        for item in sorted(ios_dir.rglob("*")):
            rel = item.relative_to(ios_dir)
            if not include_pods and any(part in _IOS_EXCLUDED_PARTS for part in rel.parts):
                continue
            arcname = Path("ios") / rel
            tar.add(item, arcname=str(arcname), recursive=False)
            if item.is_file():
                file_count += 1
    return file_count


class MobilePackageExport(BaseTool):
    name = "mobile_package_export"
    version = "0.1.0"
    tier = ToolTier.PUBLISH
    capability = "mobile_builder"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies: list[str] = []
    install_instructions = "Runs locally with Python stdlib (and Flutter CLI if build_apk/build_aab=True)."

    capabilities = [
        "ios_xcode_workspace_tarball",
        "android_bundle_manifest",
        "mac_signing_handoff",
    ]
    supports = {
        "ios_tarball": True,
        "android_apk_manifest": True,
        "android_aab_manifest": True,
        "mac_signing_handoff": True,
    }
    best_for = [
        "Exporting ios/ Xcode workspace tarball ready for macOS signing",
        "Producing Android .apk/.aab bundle manifest and consolidated export artifacts",
    ]
    not_good_for = [
        "Signing iOS binaries on Linux (transfer the exported tarball to macOS)",
    ]

    input_schema = {
        "type": "object",
        "required": ["project_dir"],
        "properties": {
            "project_dir": {"type": "string"},
            "export_dir": {
                "type": "string",
                "description": "Output directory for tarball and manifests. Defaults to '<project_dir>/exports'.",
            },
            "team_id": {"type": "string", "default": DEFAULT_TEAM_ID},
            "build_apk": {"type": "boolean", "default": False},
            "build_aab": {"type": "boolean", "default": False},
            "apk_mode": {"type": "string", "enum": ["release", "debug"], "default": "release"},
            "include_pods": {"type": "boolean", "default": False},
            "timestamp": {"type": "string", "description": "Optional ISO-8601 timestamp override."},
            "flutter_bin": {"type": "string"},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "export_dir": {"type": "string"},
            "ios_tarball_path": {"type": "string"},
            "ios_tarball_sha256": {"type": "string"},
            "ios_file_count": {"type": "integer"},
            "ios_signing_info": {"type": "object"},
            "android_manifest_path": {"type": "string"},
            "android_artifacts": {"type": "array", "items": {"type": "object"}},
            "export_manifest_path": {"type": "string"},
            "files_written": {"type": "array", "items": {"type": "string"}},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=1024, vram_mb=0, disk_mb=200, network_required=False
    )
    side_effects = ["writes iOS tarball, Android bundle manifest, and export manifest to disk"]
    user_visible_verification = [
        "Inspect ios_xcode_workspace.tar.gz and android_bundle_manifest.json in export_dir",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        raw_dir = inputs.get("project_dir")
        if not raw_dir:
            return ToolResult(success=False, error="project_dir is required")

        project_dir = Path(str(raw_dir)).expanduser().resolve()
        if not project_dir.is_dir():
            return ToolResult(success=False, error=f"project_dir not found: {project_dir}")

        export_dir_raw = inputs.get("export_dir")
        export_dir = (
            Path(str(export_dir_raw)).expanduser().resolve()
            if export_dir_raw
            else (project_dir / "exports")
        )
        export_dir.mkdir(parents=True, exist_ok=True)

        framework = detect_framework(project_dir)
        team_id = str(inputs.get("team_id") or DEFAULT_TEAM_ID).strip()
        build_apk = bool(inputs.get("build_apk", False))
        build_aab = bool(inputs.get("build_aab", False))
        apk_mode = str(inputs.get("apk_mode", "release")).strip().lower()
        include_pods = bool(inputs.get("include_pods", False))
        timestamp = str(
            inputs.get("timestamp")
            or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        )

        # Optional Flutter Android builds prior to manifest creation
        if framework == "flutter" and (build_apk or build_aab):
            flutter_path = find_flutter_bin(inputs.get("flutter_bin"))
            if flutter_path is None:
                return ToolResult(
                    success=False,
                    error="Flutter CLI not found for build_apk/build_aab",
                )
            flutter_env = build_flutter_env(flutter_path)
            if build_apk:
                apk_cmd = [str(flutter_path), "build", "apk"]
                if apk_mode == "debug":
                    apk_cmd.append("--debug")
                proc = run_tool_subprocess(apk_cmd, cwd=project_dir, env=flutter_env, timeout=600)
                if proc.returncode != 0:
                    detail = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
                    return ToolResult(success=False, error=f"flutter build apk failed: {detail}")
            if build_aab:
                proc = run_tool_subprocess(
                    [str(flutter_path), "build", "appbundle"],
                    cwd=project_dir,
                    env=flutter_env,
                    timeout=600,
                )
                if proc.returncode != 0:
                    detail = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
                    return ToolResult(success=False, error=f"flutter build appbundle failed: {detail}")

        files_written: list[str] = []

        # 1. iOS Xcode workspace tarball
        ios_dir = project_dir / "ios"
        ios_tarball_path: Optional[Path] = None
        ios_tarball_sha256: Optional[str] = None
        ios_tarball_size = 0
        ios_file_count = 0
        detected_team_id: Optional[str] = None

        if ios_dir.is_dir():
            pbxproj = ios_dir / "Runner.xcodeproj" / "project.pbxproj"
            if pbxproj.is_file():
                detected_team_id = extract_development_team(pbxproj)
                if not detected_team_id and team_id:
                    inject_development_team(pbxproj, team_id)
                    detected_team_id = extract_development_team(pbxproj)

            ios_tarball_path = export_dir / "ios_xcode_workspace.tar.gz"
            ios_file_count = _create_ios_tarball(
                ios_dir, ios_tarball_path, include_pods=include_pods
            )
            ios_tarball_sha256 = _sha256_file(ios_tarball_path)
            ios_tarball_size = ios_tarball_path.stat().st_size
            files_written.append(str(ios_tarball_path))

        ios_signing_info = {
            "ios_present": ios_dir.is_dir(),
            "tarball_path": str(ios_tarball_path) if ios_tarball_path else None,
            "sha256": ios_tarball_sha256,
            "size_bytes": ios_tarball_size,
            "file_count": ios_file_count,
            "development_team": detected_team_id or team_id,
            "signing_ready": bool(ios_tarball_path and (detected_team_id or team_id)),
            "has_xcworkspace": (ios_dir / "Runner.xcworkspace").is_dir(),
            "has_xcodeproj": (ios_dir / "Runner.xcodeproj").is_dir(),
            "mac_signing_commands": [
                "tar -xzf ios_xcode_workspace.tar.gz",
                "cd ios && pod install",
                (
                    "xcodebuild -workspace Runner.xcworkspace -scheme Runner "
                    "-configuration Release -archivePath build/Runner.xcarchive archive"
                ),
            ],
        }

        # 2. Android .apk / .aab discovery & manifest
        pub_meta = _parse_pubspec_meta(project_dir)
        app_name = pub_meta.get("app_name") or project_dir.name
        application_id = _parse_android_application_id(project_dir)
        version_name = pub_meta.get("version_name", "1.0.0")
        version_code = pub_meta.get("version_code", "1")

        android_export_dir = export_dir / "android"
        discovered_bundles = _discover_android_bundles(project_dir)
        android_artifacts: list[dict[str, Any]] = []
        for src_bundle in discovered_bundles:
            android_export_dir.mkdir(parents=True, exist_ok=True)
            dest_bundle = android_export_dir / src_bundle.name
            if src_bundle != dest_bundle:
                shutil.copy2(src_bundle, dest_bundle)
            files_written.append(str(dest_bundle))
            bundle_type = src_bundle.suffix.lstrip(".").lower()
            android_artifacts.append(
                {
                    "type": bundle_type,
                    "filename": dest_bundle.name,
                    "source_path": str(src_bundle),
                    "export_path": str(dest_bundle),
                    "size_bytes": dest_bundle.stat().st_size,
                    "sha256": _sha256_file(dest_bundle),
                }
            )

        android_manifest = {
            "schema_version": "1.0",
            "generated_at": timestamp,
            "framework": framework,
            "app_name": app_name,
            "application_id": application_id,
            "version_name": version_name,
            "version_code": version_code,
            "locale_policy": DEFAULT_LOCALE_TAG,
            "latin_digits_only": True,
            "bundles_count": len(android_artifacts),
            "has_apk": any(item["type"] == "apk" for item in android_artifacts),
            "has_aab": any(item["type"] == "aab" for item in android_artifacts),
            "artifacts": android_artifacts,
            "expected_build_outputs": {
                "apk": "build/app/outputs/flutter-apk/app-release.apk",
                "aab": "build/app/outputs/bundle/release/app-release.aab",
            },
        }
        android_manifest_path = export_dir / "android_bundle_manifest.json"
        android_manifest_path.write_text(
            json.dumps(android_manifest, indent=2) + "\n", encoding="utf-8"
        )
        files_written.append(str(android_manifest_path))

        # 3. Consolidated export manifest
        export_manifest = {
            "schema_version": "1.0",
            "generated_at": timestamp,
            "project_dir": str(project_dir),
            "export_dir": str(export_dir),
            "framework": framework,
            "app_name": app_name,
            "locale_policy": DEFAULT_LOCALE_TAG,
            "ios": ios_signing_info,
            "android_manifest_path": str(android_manifest_path),
            "android_bundles_count": len(android_artifacts),
        }
        export_manifest_path = export_dir / "mobile_export_manifest.json"
        export_manifest_path.write_text(
            json.dumps(export_manifest, indent=2) + "\n", encoding="utf-8"
        )
        files_written.append(str(export_manifest_path))

        return ToolResult(
            success=True,
            data={
                "export_dir": str(export_dir),
                "framework": framework,
                "ios_tarball_path": str(ios_tarball_path) if ios_tarball_path else None,
                "ios_tarball_sha256": ios_tarball_sha256,
                "ios_file_count": ios_file_count,
                "ios_signing_info": ios_signing_info,
                "android_manifest_path": str(android_manifest_path),
                "android_artifacts": android_artifacts,
                "export_manifest_path": str(export_manifest_path),
                "files_written": files_written,
            },
            artifacts=files_written,
            duration_seconds=round(time.monotonic() - started, 3),
        )
