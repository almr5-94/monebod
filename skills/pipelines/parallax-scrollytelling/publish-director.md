# Publish Director — Parallax & Scrollytelling Pipeline

## Goal

Deliver a self-hosted static `dist/` tarball (Docker/nginx/systemd config, zero Vercel) or thumbnail pack with SHA-256 checksums (`publish_log`).

## Process

1. Invoke `web_package_deploy` (for web bundles) and `export_bundle` to record SHA-256 checksums for all HTML/JS/AVIF/WebP/SVG/JPEG outputs.
2. Confirm superseded renders remain archived in `components/`.
3. Checkpoint `publish` as `completed`.
