"""Design-token bridge mapping Monebod styles/*.yaml and maison/houses/*.yaml to CSS & Tailwind."""

from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path
from typing import Any, Optional

import yaml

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

REPO_ROOT = Path(__file__).resolve().parents[2]
STYLES_DIR = REPO_ROOT / "styles"
HOUSES_DIR = REPO_ROOT / "maison" / "houses"
DEFAULT_STYLE_NAME = "premium-minimalist"
DEFAULT_LOCALE_TAG = "ar-KW-u-nu-latn"


def archive_existing_file(path: Path, base_dir: Path) -> Optional[Path]:
    """Move an existing file into ``base_dir/components`` instead of deleting it."""
    if not path.is_file():
        return None
    archive_dir = base_dir / "components"
    archive_dir.mkdir(parents=True, exist_ok=True)
    candidate = archive_dir / path.name
    if candidate.exists():
        stem = path.stem
        suffix = path.suffix
        idx = 1
        while candidate.exists():
            candidate = archive_dir / f"{stem}_{idx}{suffix}"
            idx += 1
    shutil.move(str(path), str(candidate))
    return candidate


def write_text_preserving(
    target: Path,
    content: str,
    *,
    base_dir: Path,
    archive_existing: bool = True,
) -> tuple[Path, Optional[Path]]:
    """Write UTF-8 text to ``target``, optionally archiving any prior file under ``components/``."""
    archived: Optional[Path] = None
    if archive_existing and target.is_file():
        existing = target.read_text(encoding="utf-8", errors="replace")
        if existing != content:
            archived = archive_existing_file(target, base_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target, archived


def resolve_style_path(style: str) -> Optional[Path]:
    """Resolve a style name or YAML path under ``styles/``."""
    raw = Path(style).expanduser()
    if raw.is_file():
        return raw.resolve()
    slug = style.strip().removesuffix(".yaml").removesuffix(".yml")
    for ext in (".yaml", ".yml"):
        candidate = STYLES_DIR / f"{slug}{ext}"
        if candidate.is_file():
            return candidate.resolve()
    return None


def resolve_house_path(house: str) -> Optional[Path]:
    """Resolve a maison house name or ``house.yaml`` path under ``maison/houses/``."""
    raw = Path(house).expanduser()
    if raw.is_file():
        return raw.resolve()
    if raw.is_dir() and (raw / "house.yaml").is_file():
        return (raw / "house.yaml").resolve()
    slug = house.strip().removesuffix(".yaml").removesuffix(".yml")
    for candidate in (
        HOUSES_DIR / slug / "house.yaml",
        HOUSES_DIR / slug / "house.yml",
        HOUSES_DIR / f"{slug}.yaml",
    ):
        if candidate.is_file():
            return candidate.resolve()
    return None


def _as_list(value: Any, fallback: list[str]) -> list[str]:
    if isinstance(value, list) and value:
        return [str(v) for v in value]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return list(fallback)


def _format_font_stack(primary: str, fallbacks: list[str]) -> str:
    quoted = f'"{primary}"' if " " in primary else f'"{primary}"'
    return ", ".join([quoted, *fallbacks])


def _css_radius(value: Any, default: str) -> str:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return f"{int(value)}px" if value == int(value) else f"{value}px"
    text = str(value).strip()
    if text.isdigit():
        return f"{text}px"
    return text or default


def extract_design_tokens(
    *,
    style: Optional[str] = None,
    house: Optional[str] = None,
    rtl: Optional[bool] = None,
    css_prefix: str = "mb",
) -> dict[str, Any]:
    """Load Monebod style and/or maison house YAMLs into normalized CSS + Tailwind tokens."""
    prefix = re.sub(r"[^a-zA-Z0-9_-]+", "-", css_prefix.strip().lower()).strip("-") or "mb"

    style_path: Optional[Path] = None
    style_data: dict[str, Any] = {}
    if style:
        style_path = resolve_style_path(style)
        if style_path is None:
            raise FileNotFoundError(f"Style YAML not found: {style}")
        loaded = yaml.safe_load(style_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            style_data = loaded
    elif not house:
        default_path = resolve_style_path(DEFAULT_STYLE_NAME)
        if default_path is not None:
            style_path = default_path
            loaded = yaml.safe_load(default_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                style_data = loaded

    house_path: Optional[Path] = None
    house_data: dict[str, Any] = {}
    if house:
        house_path = resolve_house_path(house)
        if house_path is None:
            raise FileNotFoundError(f"Maison house YAML not found: {house}")
        loaded = yaml.safe_load(house_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            house_data = loaded

    visual = style_data.get("visual_language") or {}
    palette = visual.get("color_palette") or {}
    typography = style_data.get("typography") or {}
    overlays = style_data.get("overlays") or {}
    stat_card = overlays.get("stat_card") or {}
    key_term = overlays.get("key_term") or {}
    code_block = overlays.get("code_block") or {}

    primary_list = _as_list(palette.get("primary"), ["#111827", "#374151"])
    accent_list = _as_list(palette.get("accent"), ["#2563EB", "#0F766E"])
    chart_palette = _as_list(style_data.get("chart_palette"), accent_list + primary_list)

    colors: dict[str, Any] = {
        "background": str(palette.get("background") or "#F9FAFB"),
        "surface": str(stat_card.get("bg") or "#FFFFFF"),
        "text": str(palette.get("text") or "#111827"),
        "muted": str(palette.get("muted") or "#6B7280"),
        "primary": primary_list[0],
        "primary_alt": primary_list[1] if len(primary_list) > 1 else primary_list[0],
        "accent": accent_list[0],
        "accent_alt": accent_list[1] if len(accent_list) > 1 else accent_list[0],
        "border": str(stat_card.get("border") or "#D1D5DB"),
        "code_bg": str(code_block.get("bg") or "#111827"),
        "code_text": str(code_block.get("text") or "#F9FAFB"),
        "badge_bg": str(key_term.get("bg") or "#EFF6FF"),
        "badge_text": str(key_term.get("text") or accent_list[0]),
        "chart": chart_palette,
    }

    headings = typography.get("headings") or {}
    body = typography.get("body") or {}
    code_typo = typography.get("code") or {}
    weight_matrix = typography.get("weight_matrix") or {}

    typo_tokens: dict[str, Any] = {
        "display_font": str(headings.get("font") or "Inter"),
        "body_font": str(body.get("font") or "Inter"),
        "arabic_display_font": "Amiri",
        "arabic_body_font": "IBM Plex Sans Arabic",
        "mono_font": str(code_typo.get("font") or "IBM Plex Mono"),
        "heading_weight": int(headings.get("weight") or weight_matrix.get("heading") or 700),
        "body_weight": int(body.get("weight") or weight_matrix.get("body") or 400),
        "body_line_height": float(body.get("line_height") or 1.6),
        "heading_tracking": str(headings.get("tracking") or "-0.01em"),
        "scale_system": str(typography.get("scale_system") or "major_third"),
        "baseline_pt": 16,
    }

    grid = house_data.get("grid") or {}
    margins_mm = grid.get("margins_mm") or {"inner": 20, "outer": 18, "top": 20, "bottom": 24}

    layout_tokens: dict[str, Any] = {
        "radius_sm": _css_radius(key_term.get("radius"), "4px"),
        "radius_md": _css_radius(stat_card.get("radius"), "8px"),
        "radius_lg": "16px",
        "shadow_card": str(stat_card.get("shadow") or "0 1px 6px rgba(17, 24, 39, 0.08)"),
        "columns": int(grid.get("columns") or 12),
        "margins_mm": margins_mm,
    }

    # Apply maison house overrides when a house YAML is provided
    house_palette = house_data.get("palette") or {}
    house_type = house_data.get("type") or {}
    if house_palette:
        paper = house_palette.get("paper")
        white = house_palette.get("white")
        ink = house_palette.get("ink")
        ink_soft = house_palette.get("ink_soft")
        accent = house_palette.get("accent")
        rule = house_palette.get("rule")
        green = house_palette.get("green")
        if paper:
            colors["background"] = str(paper)
            colors["surface"] = str(white or paper)
        if ink:
            colors["text"] = str(ink)
            colors["primary"] = str(green or ink)
            colors["primary_alt"] = str(ink)
        if ink_soft:
            colors["muted"] = str(ink_soft)
        if accent:
            colors["accent"] = str(accent)
            colors["badge_text"] = str(accent)
        if rule:
            colors["border"] = str(rule)
        if green:
            colors["accent_alt"] = str(green)

    if house_type:
        if house_type.get("latin_display"):
            typo_tokens["display_font"] = str(house_type["latin_display"])
        if house_type.get("latin_text"):
            typo_tokens["body_font"] = str(house_type["latin_text"])
        if house_type.get("arabic_display"):
            typo_tokens["arabic_display_font"] = str(house_type["arabic_display"])
        if house_type.get("arabic_text"):
            typo_tokens["arabic_body_font"] = str(house_type["arabic_text"])
        if house_type.get("mono"):
            typo_tokens["mono_font"] = str(house_type["mono"])

    if grid.get("baseline_pt"):
        typo_tokens["baseline_pt"] = int(grid["baseline_pt"])

    resolved_rtl = rtl
    if resolved_rtl is None:
        langs = house_data.get("languages") or []
        resolved_rtl = "ar" in [str(x).lower() for x in langs] if langs else True

    css_variables: dict[str, str] = {
        f"--{prefix}-color-bg": colors["background"],
        f"--{prefix}-color-surface": colors["surface"],
        f"--{prefix}-color-text": colors["text"],
        f"--{prefix}-color-muted": colors["muted"],
        f"--{prefix}-color-primary": colors["primary"],
        f"--{prefix}-color-primary-alt": colors["primary_alt"],
        f"--{prefix}-color-accent": colors["accent"],
        f"--{prefix}-color-accent-alt": colors["accent_alt"],
        f"--{prefix}-color-border": colors["border"],
        f"--{prefix}-color-code-bg": colors["code_bg"],
        f"--{prefix}-color-code-text": colors["code_text"],
        f"--{prefix}-color-badge-bg": colors["badge_bg"],
        f"--{prefix}-color-badge-text": colors["badge_text"],
        f"--{prefix}-font-display": _format_font_stack(
            typo_tokens["display_font"], ["Georgia", "serif"]
        ),
        f"--{prefix}-font-body": _format_font_stack(
            typo_tokens["body_font"], ["system-ui", "-apple-system", "sans-serif"]
        ),
        f"--{prefix}-font-arabic-display": _format_font_stack(
            typo_tokens["arabic_display_font"], ["serif"]
        ),
        f"--{prefix}-font-arabic-body": _format_font_stack(
            typo_tokens["arabic_body_font"], ["system-ui", "sans-serif"]
        ),
        f"--{prefix}-font-mono": _format_font_stack(
            typo_tokens["mono_font"], ["ui-monospace", "monospace"]
        ),
        f"--{prefix}-font-weight-heading": str(typo_tokens["heading_weight"]),
        f"--{prefix}-font-weight-body": str(typo_tokens["body_weight"]),
        f"--{prefix}-line-height-body": str(typo_tokens["body_line_height"]),
        f"--{prefix}-tracking-heading": str(typo_tokens["heading_tracking"]),
        f"--{prefix}-radius-sm": layout_tokens["radius_sm"],
        f"--{prefix}-radius-md": layout_tokens["radius_md"],
        f"--{prefix}-radius-lg": layout_tokens["radius_lg"],
        f"--{prefix}-shadow-card": layout_tokens["shadow_card"],
        f"--{prefix}-grid-columns": str(layout_tokens["columns"]),
        f"--{prefix}-baseline-pt": f"{typo_tokens['baseline_pt']}pt",
    }

    for idx, swatch in enumerate(colors["chart"][:6], start=1):
        css_variables[f"--{prefix}-chart-{idx}"] = str(swatch)

    var_lines = "\n".join(f"  {k}: {v};" for k, v in css_variables.items())
    css_text = f"""/* Generated by Monebod WebDesignBridge — CSS Custom Properties */
:root {{
{var_lines}
}}

[dir="rtl"] {{
  font-family: var(--{prefix}-font-arabic-body), var(--{prefix}-font-body);
  font-variant-numeric: lining-nums tabular-nums;
}}

[dir="rtl"] h1,
[dir="rtl"] h2,
[dir="rtl"] h3,
[dir="rtl"] .display-heading {{
  font-family: var(--{prefix}-font-arabic-display), var(--{prefix}-font-display);
}}

.tabular-latin {{
  font-variant-numeric: lining-nums tabular-nums;
  unicode-bidi: isolate;
}}
"""

    tailwind_tokens = {
        "colors": {
            "background": f"var(--{prefix}-color-bg)",
            "surface": f"var(--{prefix}-color-surface)",
            "ink": f"var(--{prefix}-color-text)",
            "muted": f"var(--{prefix}-color-muted)",
            "primary": {
                "DEFAULT": f"var(--{prefix}-color-primary)",
                "alt": f"var(--{prefix}-color-primary-alt)",
            },
            "accent": {
                "DEFAULT": f"var(--{prefix}-color-accent)",
                "alt": f"var(--{prefix}-color-accent-alt)",
            },
            "border": f"var(--{prefix}-color-border)",
        },
        "fontFamily": {
            "display": [f"var(--{prefix}-font-display)"],
            "sans": [f"var(--{prefix}-font-body)"],
            "arabicDisplay": [f"var(--{prefix}-font-arabic-display)"],
            "arabic": [f"var(--{prefix}-font-arabic-body)"],
            "mono": [f"var(--{prefix}-font-mono)"],
        },
        "borderRadius": {
            "sm": f"var(--{prefix}-radius-sm)",
            "md": f"var(--{prefix}-radius-md)",
            "lg": f"var(--{prefix}-radius-lg)",
        },
        "boxShadow": {
            "card": f"var(--{prefix}-shadow-card)",
        },
    }

    tailwind_config_text = (
        'import type { Config } from "tailwindcss";\n\n'
        "const config: Config = {\n"
        '  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx,astro,mdx}"],\n'
        "  theme: {\n"
        "    extend: "
        + json.dumps(tailwind_tokens, indent=6).replace("\n", "\n    ")
        + ",\n"
        "  },\n"
        "  plugins: [],\n"
        "};\n\n"
        "export default config;\n"
    )

    identity = style_data.get("identity") or {}
    meta = {
        "style_name": identity.get("name"),
        "style_category": identity.get("category"),
        "house_id": house_data.get("id"),
        "house_name": house_data.get("name"),
        "masthead": house_data.get("masthead"),
        "masthead_ar": house_data.get("masthead_ar"),
        "rtl": bool(resolved_rtl),
        "locale": DEFAULT_LOCALE_TAG,
    }

    return {
        "meta": meta,
        "colors": colors,
        "typography": typo_tokens,
        "layout": layout_tokens,
        "css_variables": css_variables,
        "css_text": css_text,
        "tailwind_tokens": tailwind_tokens,
        "tailwind_config_text": tailwind_config_text,
        "source_style_path": str(style_path) if style_path else None,
        "source_house_path": str(house_path) if house_path else None,
    }


class WebDesignBridge(BaseTool):
    name = "web_design_bridge"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "web_builder"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies: list[str] = []
    install_instructions = "Runs locally with PyYAML (included in Monebod environment)."

    capabilities = [
        "style_yaml_to_css_variables",
        "maison_house_to_css_variables",
        "tailwind_token_generation",
    ]
    supports = {
        "styles_dir": str(STYLES_DIR),
        "houses_dir": str(HOUSES_DIR),
        "css_custom_properties": True,
        "tailwind_tokens": True,
        "rtl_arabic_typography": True,
    }
    best_for = [
        "Mapping Monebod styles/*.yaml and maison/houses/*/house.yaml into CSS custom properties",
        "Generating Tailwind theme.extend tokens and RTL Arabic typography bindings",
    ]
    not_good_for = [
        "Compiling production CSS bundles (use Vite/Tailwind via web_qa_gate)",
    ]

    input_schema = {
        "type": "object",
        "properties": {
            "style": {
                "type": "string",
                "description": "Style name (e.g. 'clean-professional', 'premium-minimalist') or path to YAML.",
            },
            "house": {
                "type": "string",
                "description": "Maison house ID (e.g. 'sard', 'maison-example') or path to house.yaml.",
            },
            "project_dir": {
                "type": "string",
                "description": "Optional web project directory to write src/styles/tokens.css & tailwind.config.ts.",
            },
            "output_dir": {
                "type": "string",
                "description": "Optional directory to write tokens.css, tailwind.config.ts, design-tokens.json.",
            },
            "rtl": {
                "type": "boolean",
                "description": "Override RTL flag (defaults to True or house.languages).",
            },
            "css_prefix": {"type": "string", "default": "mb"},
            "archive_existing": {"type": "boolean", "default": True},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "meta": {"type": "object"},
            "colors": {"type": "object"},
            "typography": {"type": "object"},
            "layout": {"type": "object"},
            "css_variables": {"type": "object"},
            "css_text": {"type": "string"},
            "tailwind_tokens": {"type": "object"},
            "tailwind_config_text": {"type": "string"},
            "source_style_path": {"type": "string"},
            "source_house_path": {"type": "string"},
            "files_written": {"type": "array", "items": {"type": "string"}},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=128, vram_mb=0, disk_mb=10, network_required=False
    )
    side_effects = ["optionally writes tokens.css, tailwind.config.ts, and design-tokens.json"]
    user_visible_verification = [
        "Inspect css_variables, tailwind_tokens, and generated src/styles/tokens.css",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        style = inputs.get("style")
        house = inputs.get("house")
        rtl = inputs.get("rtl")
        css_prefix = str(inputs.get("css_prefix") or "mb")
        archive_existing = bool(inputs.get("archive_existing", True))

        try:
            bundle = extract_design_tokens(
                style=str(style) if style else None,
                house=str(house) if house else None,
                rtl=bool(rtl) if rtl is not None else None,
                css_prefix=css_prefix,
            )
        except FileNotFoundError as exc:
            return ToolResult(success=False, error=str(exc))
        except Exception as exc:
            return ToolResult(success=False, error=f"Failed to map design tokens: {exc}")

        files_written: list[str] = []
        archived_files: list[str] = []
        project_dir_raw = inputs.get("project_dir")
        output_dir_raw = inputs.get("output_dir")

        target_root: Optional[Path] = None
        if project_dir_raw:
            target_root = Path(str(project_dir_raw)).expanduser().resolve()
            css_target = target_root / "src" / "styles" / "tokens.css"
            tw_target = target_root / "tailwind.config.ts"
            json_target = target_root / "src" / "styles" / "design-tokens.json"
        elif output_dir_raw:
            target_root = Path(str(output_dir_raw)).expanduser().resolve()
            css_target = target_root / "tokens.css"
            tw_target = target_root / "tailwind.config.ts"
            json_target = target_root / "design-tokens.json"

        if target_root is not None:
            target_root.mkdir(parents=True, exist_ok=True)
            tokens_payload = {
                "meta": bundle["meta"],
                "colors": bundle["colors"],
                "typography": bundle["typography"],
                "layout": bundle["layout"],
                "css_variables": bundle["css_variables"],
                "tailwind_tokens": bundle["tailwind_tokens"],
            }
            for dest, content in (
                (css_target, bundle["css_text"]),
                (tw_target, bundle["tailwind_config_text"]),
                (json_target, json.dumps(tokens_payload, indent=2, ensure_ascii=False) + "\n"),
            ):
                written_path, archived = write_text_preserving(
                    dest,
                    content,
                    base_dir=target_root,
                    archive_existing=archive_existing,
                )
                files_written.append(str(written_path))
                if archived is not None:
                    archived_files.append(str(archived))

        return ToolResult(
            success=True,
            data={
                **bundle,
                "files_written": files_written,
                "archived_files": archived_files,
            },
            artifacts=files_written,
            duration_seconds=round(time.monotonic() - started, 3),
        )
