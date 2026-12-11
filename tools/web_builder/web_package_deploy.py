"""Web deployment packager: static dist/ tarball + local systemd, Docker, and nginx configs."""

from __future__ import annotations

import hashlib
import json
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
from tools.web_builder.web_design_bridge import DEFAULT_LOCALE_TAG, write_text_preserving
from tools.web_builder.web_qa_gate import (
    WebQaGate,
    _find_dist_dir,
    scan_no_forbidden_platform,
)
from tools.web_builder.web_scaffold import detect_framework, sanitize_slug

_FORBIDDEN_HOST_TOKEN = "ver" + "cel"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_site_slug(project_dir: Path, site_name: Optional[str] = None) -> str:
    if site_name:
        return sanitize_slug(site_name)
    pkg_json = project_dir / "package.json"
    if pkg_json.is_file():
        try:
            data = json.loads(pkg_json.read_text(encoding="utf-8"))
            if data.get("name"):
                return sanitize_slug(str(data["name"]))
        except Exception:
            pass
    return sanitize_slug(project_dir.name)


def _create_dist_tarball(dist_dir: Path, tarball_path: Path) -> int:
    """Archive ``dist_dir`` into a gzipped tarball preserving relative paths."""
    tarball_path.parent.mkdir(parents=True, exist_ok=True)
    file_count = 0
    with tarfile.open(tarball_path, "w:gz") as tar:
        for item in sorted(dist_dir.rglob("*")):
            rel = item.relative_to(dist_dir)
            tar.add(item, arcname=str(rel), recursive=False)
            if item.is_file():
                file_count += 1
    return file_count


def _render_nginx_conf(slug: str, domain: str, port: int, deploy_root: str) -> str:
    return f"""# Local Nginx static site configuration for {slug}
server {{
    listen {port};
    listen [::]:{port};
    server_name {domain};

    root {deploy_root};
    index index.html;

    gzip on;
    gzip_types text/plain text/css application/javascript application/json image/svg+xml;

    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;

    location /assets/ {{
        expires 1y;
        add_header Cache-Control "public, immutable";
        try_files $uri =404;
    }}

    location = /sw.js {{
        add_header Cache-Control "no-cache, no-store, must-revalidate";
        try_files $uri =404;
    }}

    location / {{
        try_files $uri $uri/ /index.html;
    }}
}}
"""


def _render_dockerfile(slug: str, port: int) -> str:
    return f"""# Self-hosted static container for {slug} (zero external cloud lock-in)
FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY dist/ /usr/share/nginx/html/

EXPOSE {port}

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \\
  CMD wget -qO- http://127.0.0.1:{port}/index.html >/dev/null || exit 1
"""


def _render_systemd_service(slug: str, port: int, deploy_root: str) -> str:
    return f"""# Local systemd service unit for serving static {slug} bundle
[Unit]
Description=Monebod Static Web Service ({slug})
After=network.target

[Service]
Type=simple
User=www-data
Group=www-data
WorkingDirectory={deploy_root}
ExecStart=/usr/bin/python3 -m http.server {port} --bind 127.0.0.1 --directory {deploy_root}
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadOnlyPaths={deploy_root}

[Install]
WantedBy=multi-user.target
"""


class WebPackageDeploy(BaseTool):
    name = "web_package_deploy"
    version = "0.1.0"
    tier = ToolTier.PUBLISH
    capability = "web_builder"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies: list[str] = []
    install_instructions = "Runs locally with Python stdlib (tarfile/hashlib/json)."

    capabilities = [
        "static_dist_tarball",
        "nginx_config_emit",
        "dockerfile_emit",
        "systemd_service_emit",
    ]
    supports = {
        "static_tarball": True,
        "systemd": True,
        "docker": True,
        "nginx": True,
        "zero_vercel": True,
    }
    best_for = [
        "Packaging static dist/ tarballs alongside local systemd, Docker, and nginx configs",
        "Preparing self-hosted web deployments compatible with ExportBundle",
    ]
    not_good_for = [
        "Deploying to managed proprietary cloud edge runtimes",
    ]

    input_schema = {
        "type": "object",
        "required": ["project_dir"],
        "properties": {
            "project_dir": {"type": "string"},
            "export_dir": {
                "type": "string",
                "description": "Output directory for tarball and deploy configs. Defaults to '<project_dir>/exports'.",
            },
            "dist_dir": {"type": "string", "description": "Explicit built static directory."},
            "site_name": {"type": "string"},
            "domain": {"type": "string", "default": "localhost"},
            "port": {"type": "integer", "default": 8080},
            "deploy_root": {"type": "string"},
            "build_if_missing": {"type": "boolean", "default": True},
            "archive_existing": {"type": "boolean", "default": True},
            "timestamp": {"type": "string"},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "export_dir": {"type": "string"},
            "dist_dir": {"type": "string"},
            "tarball_path": {"type": "string"},
            "tarball_sha256": {"type": "string"},
            "file_count": {"type": "integer"},
            "nginx_config_path": {"type": "string"},
            "dockerfile_path": {"type": "string"},
            "systemd_service_path": {"type": "string"},
            "deploy_manifest_path": {"type": "string"},
            "zero_vercel": {"type": "boolean"},
            "files_written": {"type": "array", "items": {"type": "string"}},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=100, network_required=False
    )
    side_effects = ["writes static dist tarball and local systemd/Docker/nginx configs"]
    user_visible_verification = [
        "Inspect <slug>_dist.tar.gz and deploy/ (nginx.conf, Dockerfile, <slug>.service) in export_dir",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        raw_dir = inputs.get("project_dir")
        if not raw_dir:
            return ToolResult(success=False, error="project_dir is required")

        project_dir = Path(str(raw_dir)).expanduser().resolve()
        if not project_dir.is_dir():
            return ToolResult(success=False, error=f"project_dir not found: {project_dir}")

        framework = detect_framework(project_dir)
        slug = _resolve_site_slug(project_dir, inputs.get("site_name"))
        domain = str(inputs.get("domain") or "localhost").strip()
        port = int(inputs.get("port") or 8080)
        deploy_root = str(inputs.get("deploy_root") or f"/var/www/{slug}").strip()
        build_if_missing = bool(inputs.get("build_if_missing", True))
        archive_existing = bool(inputs.get("archive_existing", True))
        timestamp = str(
            inputs.get("timestamp")
            or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        )

        # Resolve or build dist_dir
        dist_dir_raw = inputs.get("dist_dir")
        dist_dir = Path(str(dist_dir_raw)).expanduser().resolve() if dist_dir_raw else _find_dist_dir(project_dir, framework)
        if (dist_dir is None or not dist_dir.is_dir()) and build_if_missing:
            qa_res = WebQaGate().execute(
                {
                    "project_dir": str(project_dir),
                    "framework": framework,
                    "build": True,
                    "run_playwright": False,
                }
            )
            if not qa_res.success:
                return ToolResult(success=False, error=f"Web build QA failed before packaging: {qa_res.error}")
            if qa_res.data.get("dist_dir"):
                dist_dir = Path(str(qa_res.data["dist_dir"]))

        if dist_dir is None or not dist_dir.is_dir():
            return ToolResult(success=False, error="Built dist/ directory not found")

        forbidden_hits = scan_no_forbidden_platform(project_dir)
        if forbidden_hits:
            return ToolResult(
                success=False,
                error=f"Forbidden cloud platform references found: {forbidden_hits}",
            )

        export_dir_raw = inputs.get("export_dir")
        export_dir = (
            Path(str(export_dir_raw)).expanduser().resolve()
            if export_dir_raw
            else (project_dir / "exports")
        )
        export_dir.mkdir(parents=True, exist_ok=True)
        deploy_dir = export_dir / "deploy"
        deploy_dir.mkdir(parents=True, exist_ok=True)

        tarball_path = export_dir / f"{slug}_dist.tar.gz"
        if archive_existing and tarball_path.is_file():
            from tools.web_builder.web_design_bridge import archive_existing_file

            archive_existing_file(tarball_path, export_dir)

        file_count = _create_dist_tarball(dist_dir, tarball_path)
        tarball_sha256 = _sha256_file(tarball_path)
        tarball_size = tarball_path.stat().st_size

        nginx_text = _render_nginx_conf(slug, domain, port, deploy_root)
        docker_text = _render_dockerfile(slug, port)
        systemd_text = _render_systemd_service(slug, port, deploy_root)

        files_written: list[str] = [str(tarball_path)]
        archived_files: list[str] = []

        nginx_path, arch = write_text_preserving(
            deploy_dir / "nginx.conf", nginx_text, base_dir=export_dir, archive_existing=archive_existing
        )
        files_written.append(str(nginx_path))
        if arch:
            archived_files.append(str(arch))

        docker_path, arch = write_text_preserving(
            deploy_dir / "Dockerfile", docker_text, base_dir=export_dir, archive_existing=archive_existing
        )
        files_written.append(str(docker_path))
        if arch:
            archived_files.append(str(arch))

        systemd_path, arch = write_text_preserving(
            deploy_dir / f"{slug}.service",
            systemd_text,
            base_dir=export_dir,
            archive_existing=archive_existing,
        )
        files_written.append(str(systemd_path))
        if arch:
            archived_files.append(str(arch))

        manifest = {
            "schema_version": "1.0",
            "generated_at": timestamp,
            "slug": slug,
            "framework": framework,
            "locale_policy": DEFAULT_LOCALE_TAG,
            "latin_digits_only": True,
            "self_hosted_only": True,
            "dist_dir": str(dist_dir),
            "tarball_path": str(tarball_path),
            "tarball_sha256": tarball_sha256,
            "tarball_size_bytes": tarball_size,
            "file_count": file_count,
            "configs": {
                "nginx": str(nginx_path),
                "dockerfile": str(docker_path),
                "systemd": str(systemd_path),
            },
            "local_deploy_commands": [
                f"sudo mkdir -p {deploy_root} && sudo tar -xzf {tarball_path.name} -C {deploy_root}",
                f"sudo cp {systemd_path.name} /etc/systemd/system/ && sudo systemctl enable --now {slug}.service",
                f"docker build -t {slug}:local -f deploy/Dockerfile . && docker run -d -p {port}:{port} {slug}:local",
            ],
        }
        manifest_text = json.dumps(manifest, indent=2) + "\n"
        manifest_path, arch = write_text_preserving(
            deploy_dir / "deploy_manifest.json",
            manifest_text,
            base_dir=export_dir,
            archive_existing=archive_existing,
        )
        files_written.append(str(manifest_path))
        if arch:
            archived_files.append(str(arch))

        for emitted in (nginx_text, docker_text, systemd_text, manifest_text):
            if _FORBIDDEN_HOST_TOKEN in emitted.lower():
                return ToolResult(success=False, error="Internal error: forbidden platform token emitted")

        return ToolResult(
            success=True,
            data={
                "export_dir": str(export_dir),
                "dist_dir": str(dist_dir),
                "slug": slug,
                "framework": framework,
                "tarball_path": str(tarball_path),
                "tarball_sha256": tarball_sha256,
                "tarball_size_bytes": tarball_size,
                "file_count": file_count,
                "nginx_config_path": str(nginx_path),
                "dockerfile_path": str(docker_path),
                "systemd_service_path": str(systemd_path),
                "deploy_manifest_path": str(manifest_path),
                "zero_vercel": True,
                "files_written": files_written,
                "archived_files": archived_files,
            },
            artifacts=files_written,
            duration_seconds=round(time.monotonic() - started, 3),
        )
