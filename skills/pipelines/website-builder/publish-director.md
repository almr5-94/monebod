# Publish Director — Website Builder Pipeline

## Goal

Package the self-hosted `dist/` tarball, nginx/Docker/systemd deployment files, and SHA-256 checksum manifest (`publish_log`).

## Process

1. Run `web_package_deploy` (strictly zero Vercel!) to emit the static `dist/` tarball and local server config.
2. Run `export_bundle` to record SHA-256 checksums across all deliverables.
3. Checkpoint `publish` as `completed`.
