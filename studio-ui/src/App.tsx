import "./styles/index.css";
import React, { StrictMode, useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Box,
  Clapperboard,
  Command,
  Film,
  Globe,
  MonitorSmartphone,
  Moon,
  Printer,
  Search,
  Sparkles,
  Sun,
  Terminal,
  X,
} from "lucide-react";
import {
  WORKBENCH_META,
  runDoctorProbe,
  startStudioSync,
  studioActions,
  useStudioStore,
  type WorkbenchId,
} from "./store/studioStore";
import { AppGameMapSimulator } from "./views/AppGameMapSimulator";
import { CommandHub } from "./views/CommandHub";
import { CoProductionBoard } from "./views/CoProductionBoard";
import { FilmCompanyDesk } from "./views/FilmCompanyDesk";
import { NanoBananaLab } from "./views/NanoBananaLab";
import { PrintQaDesk } from "./views/PrintQaDesk";
import { ThreeDRelightViewport } from "./views/ThreeDRelightViewport";

const WORKBENCH_VIEWS: Record<WorkbenchId, React.ComponentType> = {
  "command-hub": CommandHub,
  "co-production": CoProductionBoard,
  "nanobanana-lab": NanoBananaLab,
  "3d-relight": ThreeDRelightViewport,
  "print-qa": PrintQaDesk,
  "app-simulator": AppGameMapSimulator,
  "film-company": FilmCompanyDesk,
};

const WORKBENCH_ICONS: Record<WorkbenchId, React.ReactNode> = {
  "command-hub": <Terminal className="h-3.5 w-3.5" />,
  "co-production": <Film className="h-3.5 w-3.5" />,
  "nanobanana-lab": <Sparkles className="h-3.5 w-3.5" />,
  "3d-relight": <Box className="h-3.5 w-3.5" />,
  "print-qa": <Printer className="h-3.5 w-3.5" />,
  "app-simulator": <MonitorSmartphone className="h-3.5 w-3.5" />,
  "film-company": <Clapperboard className="h-3.5 w-3.5" />,
};

function CommandPaletteModal() {
  const { commandPaletteOpen, projects, pipelines, locale, theme } = useStudioStore();
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  useEffect(() => {
    if (commandPaletteOpen) {
      setQuery("");
      setActiveIndex(0);
    }
  }, [commandPaletteOpen]);

  const items = useMemo(() => {
    const q = query.trim().toLowerCase();
    const entries: Array<{
      id: string;
      group: string;
      label: string;
      hint: string;
      run: () => void;
    }> = [];

    for (const wb of WORKBENCH_META) {
      entries.push({
        id: `wb:${wb.id}`,
        group: locale === "ar" ? "مساحات العمل" : "Workbenches",
        label: locale === "ar" ? wb.labelAr : wb.label,
        hint: wb.shortCode,
        run: () => studioActions.setWorkbench(wb.id),
      });
    }

    for (const pr of projects) {
      entries.push({
        id: `proj:${pr.project_id}`,
        group: locale === "ar" ? "المشاريع" : "Projects",
        label: pr.title,
        hint: `${pr.project_id} · ${pr.pipeline_type}`,
        run: () => studioActions.openProject(pr.project_id, "co-production"),
      });
    }

    for (const pipe of pipelines) {
      entries.push({
        id: `pipe:${pipe.id}`,
        group: locale === "ar" ? "خطوط الإنتاج (30)" : "30 Pipelines",
        label: locale === "ar" ? pipe.titleAr : pipe.title,
        hint: pipe.id,
        run: () => {
          studioActions.setWorkbench("command-hub");
          studioActions.openLauncher(pipe.id);
        },
      });
    }

    entries.push(
      {
        id: "act:theme",
        group: locale === "ar" ? "إجراءات" : "Actions",
        label:
          theme === "dark"
            ? locale === "ar"
              ? "التبديل إلى وضع الورق الأرشيفي"
              : "Switch to Warm Archival Paper Theme"
            : locale === "ar"
              ? "التبديل إلى وضع الغرفة المظلمة"
              : "Switch to Cinema Dark-Room Theme",
        hint: "THEME",
        run: () => studioActions.toggleTheme(),
      },
      {
        id: "act:locale",
        group: locale === "ar" ? "إجراءات" : "Actions",
        label:
          locale === "en"
            ? "Switch to Arabic RTL (ar-KW-u-nu-latn)"
            : "Switch to English LTR (en-US)",
        hint: locale === "en" ? "AR" : "EN",
        run: () => studioActions.toggleLocale(),
      },
      {
        id: "act:doctor",
        group: locale === "ar" ? "إجراءات" : "Actions",
        label: locale === "ar" ? "إعادة فحص العتاد" : "Re-probe Toolchain Doctor",
        hint: "DOCTOR",
        run: () => void runDoctorProbe(),
      }
    );

    if (!q) return entries.slice(0, 18);
    return entries
      .filter(
        (item) =>
          item.label.toLowerCase().includes(q) ||
          item.hint.toLowerCase().includes(q) ||
          item.group.toLowerCase().includes(q)
      )
      .slice(0, 20);
  }, [query, projects, pipelines, locale, theme]);

  if (!commandPaletteOpen) return null;

  const executeItem = (idx: number) => {
    const picked = items[idx];
    if (!picked) return;
    studioActions.setCommandPaletteOpen(false);
    picked.run();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center px-4 pt-20"
      style={{ backgroundColor: "var(--modal-backdrop)" }}
      onClick={() => studioActions.setCommandPaletteOpen(false)}
      role="dialog"
      aria-modal="true"
      aria-label="Command Palette"
    >
      <div
        className="w-full max-w-xl overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--surface)] shadow-console"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2.5 border-b border-[var(--border)] px-4 py-3">
          <Search className="h-4 w-4 text-[var(--amber)]" />
          <input
            type="text"
            autoFocus
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActiveIndex(0);
            }}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") {
                e.preventDefault();
                setActiveIndex((prev) => Math.min(items.length - 1, prev + 1));
              } else if (e.key === "ArrowUp") {
                e.preventDefault();
                setActiveIndex((prev) => Math.max(0, prev - 1));
              } else if (e.key === "Enter") {
                e.preventDefault();
                executeItem(activeIndex);
              } else if (e.key === "Escape") {
                studioActions.setCommandPaletteOpen(false);
              }
            }}
            placeholder={
              locale === "ar"
                ? "اكتب للانتقال إلى مساحة عمل أو مشروع أو خط إنتاج..."
                : "Jump to workbench, project, or any of the 30 pipelines..."
            }
            className="w-full bg-transparent text-sm text-[var(--text)] placeholder:text-[var(--text-3)] focus:outline-none"
          />
          <button
            type="button"
            onClick={() => studioActions.setCommandPaletteOpen(false)}
            className="keycap"
          >
            ESC
          </button>
        </div>

        <div className="max-h-80 overflow-y-auto p-2">
          {items.length === 0 ? (
            <div className="px-3 py-6 text-center font-mono text-xs text-[var(--text-3)]">
              {locale === "ar" ? "لا توجد نتائج" : "No matching commands"}
            </div>
          ) : (
            items.map((item, idx) => (
              <button
                key={item.id}
                type="button"
                onMouseEnter={() => setActiveIndex(idx)}
                onClick={() => executeItem(idx)}
                className={`flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-start text-xs transition-colors ${
                  idx === activeIndex
                    ? "bg-[var(--surface-3)] text-[var(--text)]"
                    : "text-[var(--text-2)] hover:bg-[var(--surface-2)]"
                }`}
              >
                <div className="min-w-0">
                  <span className="me-2 font-mono text-[10px] uppercase tracking-wider text-[var(--amber)]">
                    {item.group}
                  </span>
                  <span className="truncate font-medium">{item.label}</span>
                </div>
                <span className="shrink-0 font-mono text-[10px] text-[var(--text-3)]">
                  {item.hint}
                </span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
}

export function App() {
  const { workbench, theme, locale, sseStatus, activeProjectId } = useStudioStore();

  useEffect(() => {
    return startStudioSync();
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        studioActions.setCommandPaletteOpen(true);
      } else if (e.key === "Escape") {
        studioActions.setCommandPaletteOpen(false);
        studioActions.closeLauncher();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const sseLabel =
    sseStatus === "connected"
      ? locale === "ar"
        ? "مباشر"
        : "LIVE"
      : sseStatus === "static"
        ? "STATIC"
        : sseStatus === "reconnecting"
          ? locale === "ar"
            ? "إعادة اتصال"
            : "SYNCING"
          : locale === "ar"
            ? "اتصال..."
            : "CONNECTING";

  // When the rail is wider than the header, keep the active workbench in view instead of clipping it.
  useEffect(() => {
    const btn = document.querySelector<HTMLElement>(`nav[aria-label='Studio Workbenches'] button[data-workbench="${workbench}"]`);
    btn?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [workbench]);

  const ActiveView = WORKBENCH_VIEWS[workbench];

  return (
    <div className="min-h-screen text-[var(--text)]">
      {/* Top Navigation Rail */}
      <header className="sticky top-0 z-40 border-b border-[var(--border)] bg-[var(--bg)]/90 backdrop-blur-md">
        <div className="clapper-bar h-1.5 w-full" />
        <div className="mx-auto flex max-w-[1480px] flex-wrap items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
          {/* Brand + Active Project Chip */}
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => studioActions.setWorkbench("command-hub", null)}
              className="flex items-center gap-2.5 text-start"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-md border border-[var(--border)] bg-[var(--surface-2)] text-[var(--amber)]">
                <Clapperboard className="h-4 w-4" />
              </span>
              <div>
                <div className="font-mono text-[11px] font-semibold tracking-[0.2em] text-[var(--amber)]">
                  MONEBOD
                </div>
                <div className="font-mono text-[10px] text-[var(--text-3)]">
                  OMNIMEDIA STUDIO
                </div>
              </div>
            </button>

            {activeProjectId && (
              <div className="hidden items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1 font-mono text-[11px] sm:inline-flex">
                <span className="text-[var(--text-3)]">/p/</span>
                <span className="max-w-[140px] truncate text-[var(--text)]">{activeProjectId}</span>
                <button
                  type="button"
                  onClick={() => studioActions.setWorkbench("command-hub", null)}
                  className="text-[var(--text-3)] hover:text-[var(--amber)]"
                  aria-label="Clear active project"
                >
                  <X className="h-3 w-3" />
                </button>
              </div>
            )}
          </div>

          {/* 6 Workbench Switcher Buttons */}
          <nav
            aria-label="Studio Workbenches"
            className="flex flex-1 items-center gap-1 overflow-x-auto py-0.5 lg:[justify-content:safe_center]"
          >
            {WORKBENCH_META.map((wb) => {
              const active = workbench === wb.id;
              return (
                <button
                  key={wb.id}
                  type="button"
                  data-workbench={wb.id}
                  aria-pressed={active}
                  onClick={() => studioActions.setWorkbench(wb.id)}
                  className={`inline-flex shrink-0 items-center gap-1.5 rounded-md border px-2.5 py-1.5 font-mono text-[11px] transition-colors ${
                    active
                      ? "border-[var(--amber)] bg-[var(--amber-dim)] font-medium text-[var(--amber)]"
                      : "border-transparent bg-transparent text-[var(--text-2)] hover:border-[var(--border)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
                  }`}
                >
                  {WORKBENCH_ICONS[wb.id]}
                  <span>{locale === "ar" ? wb.labelAr : wb.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Right Controls: Command Palette, SSE Badge, Locale, Theme */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => studioActions.setCommandPaletteOpen(true)}
              className="inline-flex items-center gap-2 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--text-2)] transition-colors hover:border-[var(--amber)] hover:text-[var(--text)]"
              title="Open Command Palette (Cmd/Ctrl+K)"
            >
              <Command className="h-3 w-3 text-[var(--amber)]" />
              <span className="hidden sm:inline">{locale === "ar" ? "الأوامر" : "Palette"}</span>
              <span className="keycap">⌘K</span>
            </button>

            <span
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 font-mono text-[10px] tracking-wider ${
                sseStatus === "connected"
                  ? "border-[var(--green)]/40 bg-[var(--green-dim)] text-[var(--green)]"
                  : sseStatus === "static"
                    ? "border-[var(--border)] bg-[var(--surface-2)] text-[var(--text-3)]"
                    : "border-[var(--amber)]/40 bg-[var(--amber-dim)] text-[var(--amber)]"
              }`}
              title="SSE live feed (/api/library/events)"
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  sseStatus === "connected"
                    ? "bg-[var(--green)] tally-pulse"
                    : sseStatus === "static"
                      ? "bg-[var(--text-3)]"
                      : "bg-[var(--amber)] tally-pulse"
                }`}
              />
              {sseLabel}
            </span>

            <button
              type="button"
              onClick={() => studioActions.toggleLocale()}
              className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--text-2)] hover:border-[var(--amber)] hover:text-[var(--text)]"
              title="Toggle English / Arabic (ar-KW-u-nu-latn)"
            >
              <Globe className="h-3.5 w-3.5" />
              <span>{locale === "en" ? "EN" : "AR"}</span>
            </button>

            <button
              type="button"
              onClick={() => studioActions.toggleTheme()}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
              aria-pressed={theme === "light"}
              className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-[var(--border)] bg-[var(--surface-2)] text-[var(--text-2)] transition-colors hover:border-[var(--amber)] hover:text-[var(--amber)]"
              title={
                theme === "dark"
                  ? "Switch to Warm Archival Paper theme"
                  : "Switch to Cinema Dark-Room theme"
              }
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </header>

      {/* Main Workbench Canvas */}
      <main className="mx-auto max-w-[1480px] px-4 py-6 sm:px-6 lg:py-8">
        <ActiveView />
      </main>

      <CommandPaletteModal />
    </div>
  );
}

export default App;

if (typeof document !== "undefined") {
  const rootEl = document.getElementById("root");
  if (rootEl && !rootEl.dataset.mounted) {
    rootEl.dataset.mounted = "true";
    createRoot(rootEl).render(
      <StrictMode>
        <App />
      </StrictMode>
    );
  }
}
