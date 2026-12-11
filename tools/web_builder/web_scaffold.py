"""Web project scaffold tool for Vite+React+TS, Next.js App Router, Astro, and PWA.

Enforces Latin digits (0-9) pinned to ``ar-KW-u-nu-latn``, ``dir="rtl"`` when
``rtl=True``, CSS custom properties + Tailwind tokens via ``WebDesignBridge``,
optional PWA manifest & service worker, and strictly zero Vercel references.
"""

from __future__ import annotations

import json
import re
import time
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
from tools.web_builder.web_design_bridge import (
    DEFAULT_LOCALE_TAG,
    extract_design_tokens,
    write_text_preserving,
)

ARABIC_INDIC_DIGITS_RE = re.compile(r"[\u0660-\u0669\u06F0-\u06F9]")

FRAMEWORK_ALIASES: dict[str, str] = {
    "vite": "vite_react",
    "vite_react": "vite_react",
    "vite-react": "vite_react",
    "react": "vite_react",
    "next": "nextjs",
    "nextjs": "nextjs",
    "next_app": "nextjs",
    "astro": "astro",
    "pwa": "pwa",
}

_PACKAGE_SPECS: dict[str, dict[str, Any]] = {
    "vite_react": {
        "scripts": {
            "dev": "vite",
            "build": "tsc -b && vite build",
            "preview": "vite preview --host 0.0.0.0 --port 4173",
            "typecheck": "tsc --noEmit",
        },
        "dependencies": {
            "react": "^18.3.1",
            "react-dom": "^18.3.1",
        },
        "devDependencies": {
            "@types/react": "^18.3.12",
            "@types/react-dom": "^18.3.5",
            "@vitejs/plugin-react": "^4.3.4",
            "autoprefixer": "^10.4.20",
            "postcss": "^8.4.49",
            "tailwindcss": "^3.4.17",
            "typescript": "^5.7.2",
            "vite": "^6.0.3",
        },
    },
    "pwa": {
        "scripts": {
            "dev": "vite",
            "build": "tsc -b && vite build",
            "preview": "vite preview --host 0.0.0.0 --port 4173",
            "typecheck": "tsc --noEmit",
        },
        "dependencies": {
            "react": "^18.3.1",
            "react-dom": "^18.3.1",
        },
        "devDependencies": {
            "@types/react": "^18.3.12",
            "@types/react-dom": "^18.3.5",
            "@vitejs/plugin-react": "^4.3.4",
            "autoprefixer": "^10.4.20",
            "postcss": "^8.4.49",
            "tailwindcss": "^3.4.17",
            "typescript": "^5.7.2",
            "vite": "^6.0.3",
        },
    },
    "nextjs": {
        "scripts": {
            "dev": "next dev",
            "build": "next build",
            "start": "next start -H 0.0.0.0 -p 3000",
            "typecheck": "tsc --noEmit",
        },
        "dependencies": {
            "next": "^15.1.0",
            "react": "^18.3.1",
            "react-dom": "^18.3.1",
        },
        "devDependencies": {
            "@types/node": "^22.10.1",
            "@types/react": "^18.3.12",
            "@types/react-dom": "^18.3.5",
            "autoprefixer": "^10.4.20",
            "postcss": "^8.4.49",
            "tailwindcss": "^3.4.17",
            "typescript": "^5.7.2",
        },
    },
    "astro": {
        "scripts": {
            "dev": "astro dev",
            "build": "astro build",
            "preview": "astro preview --host 0.0.0.0 --port 4321",
            "typecheck": "astro check",
        },
        "dependencies": {
            "@astrojs/react": "^3.6.2",
            "@astrojs/tailwind": "^5.1.2",
            "astro": "^4.16.16",
            "react": "^18.3.1",
            "react-dom": "^18.3.1",
        },
        "devDependencies": {
            "@types/react": "^18.3.12",
            "@types/react-dom": "^18.3.5",
            "tailwindcss": "^3.4.17",
            "typescript": "^5.7.2",
        },
    },
}


def normalize_framework(raw: Optional[str]) -> str:
    """Normalize a web framework identifier to one of the supported targets."""
    key = (raw or "vite_react").strip().lower()
    if key not in FRAMEWORK_ALIASES:
        supported = ", ".join(sorted(set(FRAMEWORK_ALIASES.values())))
        raise ValueError(f"Unsupported web framework {raw!r}. Supported: {supported}")
    return FRAMEWORK_ALIASES[key]


def sanitize_slug(raw_name: str) -> str:
    """Convert an arbitrary site name into a valid npm package slug."""
    cleaned = re.sub(r"[^a-zA-Z0-9-]+", "-", raw_name.strip().lower()).strip("-")
    return cleaned or "monebod-web"


def detect_framework(project_dir: Path) -> str:
    """Infer web framework from existing files in ``project_dir``."""
    if (project_dir / "astro.config.mjs").is_file() or (project_dir / "astro.config.ts").is_file():
        return "astro"
    if (project_dir / "next.config.mjs").is_file() or (project_dir / "next.config.ts").is_file():
        return "nextjs"
    if (project_dir / "public" / "manifest.webmanifest").is_file():
        return "pwa"
    return "vite_react"


def render_ts_formatters(locale_tag: str = DEFAULT_LOCALE_TAG, rtl: bool = True) -> str:
    """Return TypeScript formatting helpers pinned to ``ar-KW-u-nu-latn`` and Latin 0-9 digits."""
    rtl_literal = "true" if rtl else "false"
    return f"""/**
 * Locale and Latin-digit formatting helpers pinned to {locale_tag}.
 * Guarantees ASCII digits 0-9 everywhere, including Arabic/RTL layouts.
 */

export const DEFAULT_LOCALE = "{locale_tag}";
export const DEFAULT_IS_RTL = {rtl_literal};

const ARABIC_INDIC_MAP: Record<string, string> = {{
  "\\u0660": "0",
  "\\u0661": "1",
  "\\u0662": "2",
  "\\u0663": "3",
  "\\u0664": "4",
  "\\u0665": "5",
  "\\u0666": "6",
  "\\u0667": "7",
  "\\u0668": "8",
  "\\u0669": "9",
  "\\u06F0": "0",
  "\\u06F1": "1",
  "\\u06F2": "2",
  "\\u06F3": "3",
  "\\u06F4": "4",
  "\\u06F5": "5",
  "\\u06F6": "6",
  "\\u06F7": "7",
  "\\u06F8": "8",
  "\\u06F9": "9",
}};

export function toLatinDigits(input: string): string {{
  return input.replace(/[\\u0660-\\u0669\\u06F0-\\u06F9]/g, (ch) => ARABIC_INDIC_MAP[ch] ?? ch);
}}

export function formatNumberLatin(
  value: number,
  decimalDigits = 0,
  locale: string = DEFAULT_LOCALE,
): string {{
  const formatted = new Intl.NumberFormat(locale, {{
    minimumFractionDigits: decimalDigits,
    maximumFractionDigits: decimalDigits,
  }}).format(value);
  return toLatinDigits(formatted);
}}

export function formatCurrencyKwd(
  amount: number,
  decimalDigits = 3,
  locale: string = DEFAULT_LOCALE,
): string {{
  return `${{formatNumberLatin(amount, decimalDigits, locale)}} KWD`;
}}

export function formatDateLatin(
  date: Date,
  locale: string = DEFAULT_LOCALE,
): string {{
  const formatted = new Intl.DateTimeFormat(locale, {{
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }}).format(date);
  return toLatinDigits(formatted);
}}

export function formatPercentLatin(
  value: number,
  decimalDigits = 0,
  isFraction = false,
  locale: string = DEFAULT_LOCALE,
): string {{
  const pct = isFraction ? value * 100 : value;
  return `${{formatNumberLatin(pct, decimalDigits, locale)}}%`;
}}
"""


def _render_app_tsx(
    app_title: str,
    description: str,
    locale_tag: str,
    rtl: bool,
    *,
    is_pwa: bool,
) -> str:
    direction = "rtl" if rtl else "ltr"
    pwa_badge = "PWA Ready" if is_pwa else "Static Ready"
    return f"""import React from "react";
import {{
  DEFAULT_IS_RTL,
  DEFAULT_LOCALE,
  formatCurrencyKwd,
  formatDateLatin,
  formatNumberLatin,
  formatPercentLatin,
}} from "./utils/formatters";

export interface ShowcaseMetric {{
  label: string;
  value: string;
}}

const DEFAULT_METRICS: ShowcaseMetric[] = [
  {{ label: "Release", value: formatNumberLatin(2026) }},
  {{ label: "Allocation", value: formatCurrencyKwd(125.5) }},
  {{ label: "Uptime", value: formatPercentLatin(99.9, 1) }},
  {{ label: "Build Date", value: formatDateLatin(new Date("2026-12-11T00:00:00Z")) }},
];

export function App(): React.ReactElement {{
  const dir = DEFAULT_IS_RTL ? "rtl" : "{direction}";

  return (
    <main
      dir={{dir}}
      lang={{DEFAULT_LOCALE}}
      className="min-h-screen px-6 py-12"
      style={{{{
        backgroundColor: "var(--mb-color-bg)",
        color: "var(--mb-color-text)",
        fontFamily: dir === "rtl" ? "var(--mb-font-arabic-body)" : "var(--mb-font-body)",
      }}}}
    >
      <section className="mx-auto max-w-4xl space-y-8">
        <header className="space-y-3 border-b pb-6" style={{{{ borderColor: "var(--mb-color-border)" }}}}>
          <span
            className="inline-block rounded px-3 py-1 text-xs font-semibold uppercase tracking-wider"
            style={{{{
              backgroundColor: "var(--mb-color-badge-bg)",
              color: "var(--mb-color-badge-text)",
            }}}}
          >
            Monebod • {pwa_badge} • {locale_tag}
          </span>
          <h1
            className="text-4xl font-bold"
            style={{{{
              fontFamily: dir === "rtl" ? "var(--mb-font-arabic-display)" : "var(--mb-font-display)",
            }}}}
          >
            {app_title}
          </h1>
          <p className="text-base" style={{{{ color: "var(--mb-color-muted)" }}}}>
            {description}
          </p>
        </header>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {{DEFAULT_METRICS.map((item) => (
            <article
              key={{item.label}}
              className="rounded-lg border p-4"
              style={{{{
                backgroundColor: "var(--mb-color-surface)",
                borderColor: "var(--mb-color-border)",
                boxShadow: "var(--mb-shadow-card)",
              }}}}
            >
              <div className="text-xs uppercase" style={{{{ color: "var(--mb-color-muted)" }}}}>
                {{item.label}}
              </div>
              <div className="tabular-latin mt-2 text-2xl font-bold">
                {{item.value}}
              </div>
            </article>
          ))}}
        </div>
      </section>
    </main>
  );
}}

export default App;
"""


def _render_pwa_files(slug: str, app_title: str, description: str, locale_tag: str, rtl: bool, tokens: dict[str, Any]) -> dict[str, str]:
    manifest = {
        "name": app_title,
        "short_name": slug[:12] or "Monebod",
        "description": description,
        "start_url": "/",
        "display": "standalone",
        "dir": "rtl" if rtl else "ltr",
        "lang": locale_tag,
        "background_color": tokens["colors"]["background"],
        "theme_color": tokens["colors"]["primary"],
        "icons": [],
    }
    sw_js = f"""// Offline-first cache-first service worker for {app_title}
const CACHE_NAME = "{slug}-v1";
const PRECACHE_URLS = ["/", "/index.html", "/manifest.webmanifest"];

self.addEventListener("install", (event) => {{
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE_URLS))
  );
  self.skipWaiting();
}});

self.addEventListener("activate", (event) => {{
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
}});

self.addEventListener("fetch", (event) => {{
  if (event.request.method !== "GET") return;
  event.respondWith(
    caches.match(event.request).then((cached) => cached || fetch(event.request))
  );
}});
"""
    return {
        "public/manifest.webmanifest": json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        "public/sw.js": sw_js,
    }


def _build_scaffold_files(
    *,
    framework: str,
    slug: str,
    app_title: str,
    description: str,
    locale_tag: str,
    rtl: bool,
    is_pwa: bool,
    tokens: dict[str, Any],
) -> dict[str, str]:
    direction = "rtl" if rtl else "ltr"
    spec = _PACKAGE_SPECS[framework]
    pkg_json = {
        "name": slug,
        "version": "0.1.0",
        "private": True,
        "type": "module",
        "scripts": spec["scripts"],
        "dependencies": spec["dependencies"],
        "devDependencies": spec["devDependencies"],
    }

    tsconfig = {
        "compilerOptions": {
            "target": "ES2022",
            "useDefineForClassFields": True,
            "lib": ["ES2022", "DOM", "DOM.Iterable"],
            "module": "ESNext",
            "skipLibCheck": True,
            "moduleResolution": "bundler",
            "allowImportingTsExtensions": True,
            "resolveJsonModule": True,
            "isolatedModules": True,
            "noEmit": True,
            "jsx": "preserve" if framework == "nextjs" else "react-jsx",
            "strict": True,
        },
        "include": ["src", "next-env.d.ts"] if framework == "nextjs" else ["src"],
    }

    files: dict[str, str] = {
        "package.json": json.dumps(pkg_json, indent=2) + "\n",
        "tsconfig.json": json.dumps(tsconfig, indent=2) + "\n",
        "postcss.config.js": (
            "export default {\n  plugins: {\n    tailwindcss: {},\n    autoprefixer: {},\n  },\n};\n"
        ),
        "tailwind.config.ts": tokens["tailwind_config_text"],
        "src/styles/tokens.css": tokens["css_text"],
        "src/utils/formatters.ts": render_ts_formatters(locale_tag, rtl),
        "src/App.tsx": _render_app_tsx(app_title, description, locale_tag, rtl, is_pwa=is_pwa),
    }

    base_css = """@import "./styles/tokens.css";

@tailwind base;
@tailwind components;
@tailwind utilities;

body {
  margin: 0;
  background-color: var(--mb-color-bg);
  color: var(--mb-color-text);
  font-family: var(--mb-font-body);
  line-height: var(--mb-line-height-body);
}
"""
    manifest_link = (
        '  <link rel="manifest" href="/manifest.webmanifest" />\n'
        f'  <meta name="theme-color" content="{tokens["colors"]["primary"]}" />\n'
        if is_pwa
        else ""
    )
    sw_registration = (
        '\nif ("serviceWorker" in navigator) {\n'
        '  window.addEventListener("load", () => {\n'
        '    navigator.serviceWorker.register("/sw.js").catch(() => {});\n'
        "  });\n"
        "}\n"
        if is_pwa
        else ""
    )

    if framework in ("vite_react", "pwa"):
        files["vite.config.ts"] = (
            'import { defineConfig } from "vite";\n'
            'import react from "@vitejs/plugin-react";\n\n'
            "export default defineConfig({\n"
            "  plugins: [react()],\n"
            '  build: { outDir: "dist", sourcemap: false },\n'
            "});\n"
        )
        files["index.html"] = f"""<!doctype html>
<html lang="{locale_tag}" dir="{direction}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{app_title}</title>
{manifest_link}</head>
<body>
  <div id="root"></div>
  <script type="module" src="/src/main.tsx"></script>
</body>
</html>
"""
        files["src/index.css"] = base_css
        files["src/main.tsx"] = (
            'import React from "react";\n'
            'import ReactDOM from "react-dom/client";\n'
            'import App from "./App";\n'
            'import "./index.css";\n\n'
            'ReactDOM.createRoot(document.getElementById("root")!).render(\n'
            "  <React.StrictMode>\n"
            "    <App />\n"
            "  </React.StrictMode>,\n"
            ");\n"
            + sw_registration
        )
    elif framework == "nextjs":
        files["next.config.mjs"] = (
            "/** @type {import('next').NextConfig} */\n"
            "const nextConfig = {\n"
            '  output: "export",\n'
            "  images: { unoptimized: true },\n"
            "};\n\n"
            "export default nextConfig;\n"
        )
        files["src/app/globals.css"] = base_css.replace('./styles/tokens.css', '../styles/tokens.css')
        files["src/app/layout.tsx"] = f"""import type {{ Metadata }} from "next";
import React from "react";
import "./globals.css";

export const metadata: Metadata = {{
  title: "{app_title}",
  description: "{description}",
}};

export default function RootLayout({{
  children,
}}: {{
  children: React.ReactNode;
}}): React.ReactElement {{
  return (
    <html lang="{locale_tag}" dir="{direction}">
      <body>{{children}}</body>
    </html>
  );
}}
"""
        files["src/app/page.tsx"] = (
            'import React from "react";\n'
            'import App from "../App";\n\n'
            "export default function HomePage(): React.ReactElement {\n"
            "  return <App />;\n"
            "}\n"
        )
    elif framework == "astro":
        files["astro.config.mjs"] = (
            'import { defineConfig } from "astro/config";\n'
            'import react from "@astrojs/react";\n'
            'import tailwind from "@astrojs/tailwind";\n\n'
            "export default defineConfig({\n"
            '  output: "static",\n'
            "  integrations: [react(), tailwind()],\n"
            "});\n"
        )
        files["src/styles/global.css"] = base_css.replace('./styles/tokens.css', './tokens.css')
        files["src/layouts/BaseLayout.astro"] = f"""---
import "../styles/global.css";
interface Props {{
  title?: string;
}}
const {{ title = "{app_title}" }} = Astro.props;
---
<!doctype html>
<html lang="{locale_tag}" dir="{direction}">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{{title}}</title>
{manifest_link}  </head>
  <body>
    <slot />
  </body>
</html>
"""
        files["src/pages/index.astro"] = f"""---
import BaseLayout from "../layouts/BaseLayout.astro";
import App from "../App";
---
<BaseLayout title="{app_title}">
  <App client:load />
</BaseLayout>
"""

    if is_pwa:
        files.update(_render_pwa_files(slug, app_title, description, locale_tag, rtl, tokens))

    return files


class WebScaffold(BaseTool):
    name = "web_scaffold"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "web_builder"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies: list[str] = []
    install_instructions = "Runs locally with Python stdlib + PyYAML (Node.js optional for npm build)."

    capabilities = [
        "vite_react_scaffold",
        "nextjs_app_router_scaffold",
        "astro_scaffold",
        "pwa_scaffold",
        "ar_kw_latin_digit_formatter",
        "rtl_layout_scaffold",
    ]
    supports = {
        "frameworks": ["vite_react", "nextjs", "astro", "pwa"],
        "locale": DEFAULT_LOCALE_TAG,
        "latin_digits_only": True,
        "rtl": True,
        "zero_vercel": True,
    }
    best_for = [
        "Scaffolding Vite+React+TS, Next.js App Router, Astro, or PWA apps with ar-KW-u-nu-latn formatters",
        "Generating RTL-ready web apps wired to Monebod styles and maison design tokens with zero Vercel",
    ]
    not_good_for = [
        "Native iOS/Android mobile binaries (use mobile_scaffold)",
    ]

    input_schema = {
        "type": "object",
        "required": ["project_dir"],
        "properties": {
            "project_dir": {"type": "string", "description": "Target directory for the web app."},
            "name": {"type": "string", "description": "Display/project name."},
            "app_name": {"type": "string", "description": "Alias for name."},
            "description": {"type": "string"},
            "framework": {
                "type": "string",
                "enum": ["vite_react", "nextjs", "astro", "pwa"],
                "default": "vite_react",
            },
            "rtl": {"type": "boolean", "default": True},
            "locale": {"type": "string", "default": DEFAULT_LOCALE_TAG},
            "pwa": {"type": "boolean", "default": False},
            "style": {"type": "string", "description": "Optional Monebod style YAML name/path."},
            "house": {"type": "string", "description": "Optional Maison house YAML name/path."},
            "archive_existing": {"type": "boolean", "default": True},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "project_dir": {"type": "string"},
            "framework": {"type": "string"},
            "name": {"type": "string"},
            "slug": {"type": "string"},
            "locale": {"type": "string"},
            "rtl": {"type": "boolean"},
            "pwa": {"type": "boolean"},
            "formatters_path": {"type": "string"},
            "tokens_css_path": {"type": "string"},
            "tailwind_config_path": {"type": "string"},
            "files_written": {"type": "array", "items": {"type": "string"}},
            "file_count": {"type": "integer"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=50, network_required=False
    )
    side_effects = ["writes scaffolded web project files to project_dir"]
    user_visible_verification = [
        "Inspect package.json, src/utils/formatters.ts, and src/styles/tokens.css in project_dir",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        raw_dir = inputs.get("project_dir") or inputs.get("output_dir")
        if not raw_dir:
            return ToolResult(success=False, error="project_dir is required")

        project_dir = Path(str(raw_dir)).expanduser().resolve()
        project_dir.mkdir(parents=True, exist_ok=True)

        try:
            framework = normalize_framework(inputs.get("framework"))
        except ValueError as exc:
            return ToolResult(success=False, error=str(exc))

        app_title = str(inputs.get("name") or inputs.get("app_name") or project_dir.name).strip()
        slug = sanitize_slug(app_title)
        description = str(
            inputs.get("description") or f"{app_title} — built with Monebod Web Builder"
        ).strip()
        locale_tag = str(inputs.get("locale") or DEFAULT_LOCALE_TAG).strip()
        rtl = bool(inputs.get("rtl", True))
        is_pwa = bool(inputs.get("pwa", False)) or framework == "pwa"
        archive_existing = bool(inputs.get("archive_existing", True))

        try:
            tokens = extract_design_tokens(
                style=str(inputs["style"]) if inputs.get("style") else None,
                house=str(inputs["house"]) if inputs.get("house") else None,
                rtl=rtl,
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"Design token resolution failed: {exc}")

        rendered = _build_scaffold_files(
            framework=framework,
            slug=slug,
            app_title=app_title,
            description=description,
            locale_tag=locale_tag,
            rtl=rtl,
            is_pwa=is_pwa,
            tokens=tokens,
        )

        files_written: list[str] = []
        archived_files: list[str] = []
        for rel_path, content in rendered.items():
            written_path, archived = write_text_preserving(
                project_dir / rel_path,
                content,
                base_dir=project_dir,
                archive_existing=archive_existing,
            )
            files_written.append(str(written_path))
            if archived is not None:
                archived_files.append(str(archived))

        return ToolResult(
            success=True,
            data={
                "project_dir": str(project_dir),
                "framework": framework,
                "name": app_title,
                "slug": slug,
                "locale": locale_tag,
                "rtl": rtl,
                "pwa": is_pwa,
                "formatters_path": str(project_dir / "src" / "utils" / "formatters.ts"),
                "tokens_css_path": str(project_dir / "src" / "styles" / "tokens.css"),
                "tailwind_config_path": str(project_dir / "tailwind.config.ts"),
                "files_written": files_written,
                "archived_files": archived_files,
                "file_count": len(files_written),
            },
            artifacts=files_written,
            duration_seconds=round(time.monotonic() - started, 3),
        )
