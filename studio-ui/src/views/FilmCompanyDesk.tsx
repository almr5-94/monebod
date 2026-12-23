/**
 * Film Company desk: run a whole campaign film like a production company.
 *
 * Reads everything through /api/film/* (backlot/api_routes.py -> lib/studio_api.py -> lib/film_company/api.py).
 * GET routes never write; "Quote" only prices a shot (it spends nothing). Paid generation still needs the
 * human's election through the existing election flow (Co-Production / record_election).
 * Every number goes through utils/formatters (Latin digits, ar-KW-u-nu-latn).
 */
import React, { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  Building2,
  Calculator,
  CalendarDays,
  Check,
  CheckCircle2,
  Clapperboard,
  Coins,
  Eye,
  Copy,
  FileCheck2,
  ImageOff,
  Info,
  ListChecks,
  Loader2,
  Package,
  Printer,
  RefreshCw,
  Sparkles,
  Users,
  X,
  XCircle,
} from "lucide-react";
import { studioActions, useStudioStore } from "../store/studioStore";
import { formatCurrency, formatNumber, type StudioLocale } from "../utils/formatters";

type DeskTab = "overview" | "company" | "bible" | "shots" | "office" | "deliverables" | "qc";
type Json = Record<string, unknown>;

// ---------------------------------------------------------------------------
// API types (loose on purpose: the artifacts grow; unknown fields still render)
// ---------------------------------------------------------------------------

interface RosterResponse {
  installed: boolean;
  divisions: unknown[];
  departments: Json[];
  count: number;
  reason?: string;
}

interface ShotReport {
  provenance: Record<string, string>;
  defaulted: string[];
  atomic_gaps: string[];
  directed_share: number;
}

interface ResolvedShot extends Json {
  id: string;
  order?: number;
  beat?: string;
  priority?: string;
  duration_s?: number;
  description?: string;
  scene_id?: string;
  _refs?: { location_id?: string | null; cast?: string[]; props?: string[]; images?: string[]; characters?: string[]; people_visible?: boolean };
  _report?: ShotReport;
}

interface ResolveResponse {
  shots: ResolvedShot[];
  summary: { shots: number; total_duration_s: number; directed_share: number };
  files: Record<string, string | null>;
  keyframes: Record<string, string>;
}

interface FilmRequest {
  provider: string;
  purpose: string;
  prepare: string | null;
  args: Json;
  needs?: string;
  free?: boolean;
}

interface CompiledShot {
  shot_id: string;
  order?: number;
  route: string;
  duration_s: number;
  aspect: string;
  blocks: Record<string, string>;
  prompts: { keyframe: string; video: string };
  references: { images: string[]; characters: string[] };
  requests: FilmRequest[];
  alternates: FilmRequest[];
  face_gate: boolean;
  warnings: string[];
  atomic_gaps: string[];
  directed_share?: number;
}

interface CompileResponse {
  shots: CompiledShot[];
  providers: string[];
}

interface Finding {
  severity: "blocker" | "warning" | "note";
  rule: string;
  shots: string[];
  message: string;
  fix: string;
}

interface ContinuityReport {
  passed: boolean;
  checked_shots: number;
  findings: Finding[];
  metadata?: { blockers?: number; warnings?: number; notes?: number };
}

interface QuoteEntry {
  purpose: string;
  quote_id?: string;
  quote?: { provider?: string; model?: string; operation?: string; credits?: number; usd?: number; billing?: string };
  status?: string;
  ask_human?: string;
  needs_first?: string;
  free?: boolean;
  how?: string | null;
}

interface QuoteResponse {
  shot_id: string;
  route: string;
  warnings: string[];
  quotes: QuoteEntry[];
  ask_human: string;
}

interface BudgetLine {
  shot_id: string;
  department: string;
  item: string;
  provider: string;
  model?: string;
  operation?: string;
  count?: number;
  flow_credits: number;
  runway_credits: number;
  usd: number;
  free: boolean;
  unpriced?: string;
}

interface OfficeResponse {
  budget: {
    lines: BudgetLine[];
    totals: { flow_credits: number; runway_credits: number; usd: number; free_items: number; paid_items: number };
    ceiling: Partial<Record<"flow_credits" | "runway_credits" | "usd", number>>;
    within_ceiling: boolean;
  };
  schedule: { days: Array<{ day: number; label: string; shots: string[]; location_id?: string; cast: string[]; why_grouped: string }> };
  call_sheets: Array<{
    day: number;
    location: string;
    time_of_day: string;
    cast: Array<{ cast_id: string; wardrobe_set: string; references: string[] }>;
    props: string[];
    shots: Array<{ shot_id: string; route: string; model?: string | null; duration_s: number; references: string[] }>;
    notes: string[];
  }>;
  elections_needed: Array<{ capability: string; shots: string[]; options: string[]; why: string }>;
  metadata?: { shots?: number; providers_planned?: string[]; directed_share?: number; summary?: string };
}

interface DeliverablesResponse extends Json {
  deliverables?: Json[];
  skipped?: unknown[];
  notes?: unknown[];
  counts?: Record<string, number>;
  rendered?: unknown[];
  source?: "planned" | "saved";
  planner_note?: string;
}

interface AnimaticSegment {
  shot_id: string;
  order?: number;
  start_s: number;
  duration_s: number;
  frame: string | null;
  band?: string;
}

interface AnimaticResponse {
  aspect: string;
  width: number;
  height: number;
  fps: number;
  total_duration_s: number;
  segments: AnimaticSegment[];
  summary: string;
  path?: string;
  video: { url: string; rel_path: string; bytes: number; modified: number } | null;
}

interface QcCheck {
  name: string;
  passed: boolean;
  severity: string;
  measured: unknown;
  expected: unknown;
  message: string;
  at_s?: number[];
}

interface QcReport extends Json {
  passed: boolean;
  file?: string;
  checks: QcCheck[];
  summary?: { checks_run?: number; blockers?: number; warnings?: number; notes?: number };
  probe?: Json;
}

interface QcLatestResponse {
  report: QcReport | null;
  renders: string[];
}

// ---------------------------------------------------------------------------
// Fetch helpers
// ---------------------------------------------------------------------------

class FilmApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function filmRequest<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  const text = await res.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = { detail: text };
    }
  }
  if (!res.ok) {
    const detail =
      body && typeof body === "object" && "detail" in (body as Json)
        ? String((body as Json).detail)
        : `HTTP ${res.status}`;
    throw new FilmApiError(detail, res.status);
  }
  return body as T;
}

interface Resource<T> {
  data: T | null;
  error: FilmApiError | null;
  loading: boolean;
  reload: () => void;
}

function useFilmResource<T>(url: string | null): Resource<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<FilmApiError | null>(null);
  const [loading, setLoading] = useState(false);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    setData(null);
    setError(null);
  }, [url]);

  useEffect(() => {
    if (!url) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    filmRequest<T>(url)
      .then((d) => {
        if (!cancelled) setData(d);
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        setData(null);
        setError(e instanceof FilmApiError ? e : new FilmApiError(e instanceof Error ? e.message : String(e), 0));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [url, nonce]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  return { data, error, loading, reload };
}

const enc = encodeURIComponent;

// ---------------------------------------------------------------------------
// Formatting helpers (all digits Latin via formatters.ts)
// ---------------------------------------------------------------------------

function humanize(s: string): string {
  return s.replace(/_/g, " ");
}

function isPrimitive(v: unknown): boolean {
  return v === null || ["string", "number", "boolean"].includes(typeof v);
}

function fmtNum(v: number | null | undefined, locale: StudioLocale, digits = 2): string {
  return formatNumber(v ?? 0, locale, { useGrouping: false, maximumFractionDigits: digits });
}

function fmtValue(v: unknown, locale: StudioLocale): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "number") return fmtNum(v, locale, 3);
  if (typeof v === "boolean") return v ? (locale === "ar" ? "نعم" : "yes") : locale === "ar" ? "لا" : "no";
  if (typeof v === "string") return /^[a-z0-9_]+$/.test(v) && v.includes("_") ? humanize(v) : v;
  if (Array.isArray(v)) return v.length ? v.map((x) => fmtValue(x, locale)).join(", ") : "—";
  if (typeof v === "object") {
    return Object.entries(v as Json)
      .map(([k, x]) => `${humanize(k)}: ${fmtValue(x, locale)}`)
      .join(" · ");
  }
  return String(v);
}

function fmtSeconds(v: number | null | undefined, locale: StudioLocale): string {
  return `${fmtNum(v ?? 0, locale, 2)} s`;
}

function fmtCredits(v: number | null | undefined, locale: StudioLocale): string {
  return fmtNum(v ?? 0, locale, 2);
}

function fmtPercent(share: number | null | undefined, locale: StudioLocale): string {
  return `${formatNumber(Math.round((share ?? 0) * 100), locale, { useGrouping: false })}%`;
}

function tint(color: string, pct = 12): React.CSSProperties {
  return {
    color,
    backgroundColor: `color-mix(in srgb, ${color} ${pct}%, transparent)`,
    borderColor: `color-mix(in srgb, ${color} ${Math.min(100, pct * 3)}%, transparent)`,
  };
}

// ---------------------------------------------------------------------------
// Provenance legend
// ---------------------------------------------------------------------------

const PROVENANCE: Record<string, { en: string; ar: string; hintEn: string; hintAr: string; color: string }> = {
  shot: {
    en: "Shot",
    ar: "اللقطة",
    hintEn: "written on the shot itself",
    hintAr: "مكتوب في اللقطة نفسها",
    color: "var(--amber)",
  },
  scene: {
    en: "Scene",
    ar: "المشهد",
    hintEn: "inherited from the scene",
    hintAr: "موروث من المشهد",
    color: "var(--blue)",
  },
  location: {
    en: "Location",
    ar: "الموقع",
    hintEn: "the location's light baseline and ambience",
    hintAr: "إضاءة الموقع وأجواؤه الأساسية",
    color: "var(--green)",
  },
  bible: {
    en: "Bible",
    ar: "دليل الإنتاج",
    hintEn: "the production bible's look and camera package",
    hintAr: "شكل الفيلم وعدّة الكاميرا في دليل الإنتاج",
    color: "#8b6cf0",
  },
  derived: {
    en: "Derived",
    ar: "مستنتج",
    hintEn: "worked out from the other decisions",
    hintAr: "مستنتج من القرارات الأخرى",
    color: "#2aa79b",
  },
  studio_default: {
    en: "Studio default",
    ar: "افتراضي الاستوديو",
    hintEn: "nobody decided it; the studio assumed it",
    hintAr: "لم يقرره أحد؛ افترضه الاستوديو",
    color: "var(--text-3)",
  },
};

function provColor(source: string | undefined): string {
  return (PROVENANCE[source ?? "shot"] ?? PROVENANCE.shot).color;
}

// ---------------------------------------------------------------------------
// Atomic field groups (one per department of the camera floor and post)
// ---------------------------------------------------------------------------

const DEPARTMENTS: ReadonlyArray<{ id: string; en: string; ar: string; prefixes: string[] }> = [
  { id: "camera", en: "Camera", ar: "الكاميرا", prefixes: ["camera."] },
  { id: "composition", en: "Composition", ar: "التكوين", prefixes: ["composition."] },
  { id: "blocking", en: "Blocking & Performance", ar: "الحركة والأداء", prefixes: ["blocking."] },
  { id: "lighting", en: "Lighting", ar: "الإضاءة", prefixes: ["lighting."] },
  { id: "atmosphere", en: "Atmosphere", ar: "الأجواء", prefixes: ["atmosphere."] },
  { id: "design", en: "Design", ar: "التصميم", prefixes: ["production_design.", "vfx.", "text."] },
  { id: "sound", en: "Sound", ar: "الصوت", prefixes: ["sound."] },
  { id: "edit", en: "Edit", ar: "المونتاج", prefixes: ["edit."] },
  { id: "grade", en: "Grade", ar: "تصحيح الألوان", prefixes: ["grade."] },
  { id: "generation", en: "Generation", ar: "التوليد", prefixes: ["generation."] },
  { id: "qc", en: "QC", ar: "ضبط الجودة", prefixes: ["qc.", "continuity."] },
];

const SHOT_META_KEYS = new Set([
  "id",
  "scene_id",
  "order",
  "description",
  "story_purpose",
  "beat",
  "priority",
  "duration_s",
  "_refs",
  "_report",
  "blocking",
]);

interface AtomicRow {
  path: string;
  label: string;
  value: unknown;
  source: string;
}

function flattenInto(obj: Json, prefix: string, out: Array<[string, unknown]>): void {
  for (const [k, v] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === "object" && !Array.isArray(v) && Object.keys(v as Json).length && k !== "wardrobe") {
      flattenInto(v as Json, path, out);
    } else {
      out.push([path, v]);
    }
  }
}

function atomicRows(shot: ResolvedShot): AtomicRow[] {
  const prov = shot._report?.provenance ?? {};
  const rows: AtomicRow[] = [];
  const flat: Array<[string, unknown]> = [];
  for (const [k, v] of Object.entries(shot)) {
    if (SHOT_META_KEYS.has(k)) continue;
    if (v && typeof v === "object" && !Array.isArray(v)) flattenInto(v as Json, k, flat);
    else flat.push([k, v]);
  }
  for (const [path, value] of flat) {
    rows.push({ path, label: path, value, source: prov[path] ?? "shot" });
  }
  const blocking = (shot.blocking ?? {}) as Json;
  const characters = Array.isArray(blocking.characters) ? (blocking.characters as Json[]) : [];
  for (const c of characters) {
    const cid = String(c.cast_id ?? "?");
    for (const [k, v] of Object.entries(c)) {
      if (k === "cast_id") continue;
      const path = `blocking.${cid}.${k}`;
      rows.push({ path, label: `${cid} · ${humanize(k)}`, value: v, source: prov[path] ?? "shot" });
    }
  }
  const restBlocking: Array<[string, unknown]> = [];
  flattenInto(
    Object.fromEntries(Object.entries(blocking).filter(([k]) => k !== "characters")),
    "blocking",
    restBlocking
  );
  for (const [path, value] of restBlocking) {
    rows.push({ path, label: path, value, source: prov[path] ?? "shot" });
  }
  return rows;
}

function groupRows(rows: AtomicRow[]): Array<{ id: string; en: string; ar: string; rows: AtomicRow[] }> {
  const used = new Set<string>();
  const groups = DEPARTMENTS.map((dept) => {
    const picked: AtomicRow[] = [];
    for (const row of rows) {
      const prefix = dept.prefixes.find((p) => row.path.startsWith(p));
      if (!prefix || used.has(row.path)) continue;
      used.add(row.path);
      const rest = row.label.startsWith(prefix) ? row.label.slice(prefix.length) : row.label;
      const lead = prefix === dept.prefixes[0] ? "" : `${humanize(prefix.slice(0, -1))} `;
      picked.push({ ...row, label: `${lead}${rest.split(".").map(humanize).join(" ")}` });
    }
    return { id: dept.id, en: dept.en, ar: dept.ar, rows: picked };
  });
  const other = rows
    .filter((r) => !used.has(r.path))
    .map((r) => ({ ...r, label: r.path.split(".").map(humanize).join(" ") }));
  if (other.length) groups.push({ id: "other", en: "Other", ar: "أخرى", rows: other });
  return groups.filter((g) => g.rows.length > 0);
}

// ---------------------------------------------------------------------------
// Small shared pieces
// ---------------------------------------------------------------------------

function CopyButton({ text, isAr, label }: { text: string; isAr: boolean; label?: string }) {
  const [done, setDone] = useState(false);
  const onCopy = async () => {
    try {
      if (!navigator.clipboard) throw new Error("no clipboard");
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy");
      } finally {
        ta.remove();
      }
    }
    setDone(true);
    window.setTimeout(() => setDone(false), 1500);
  };
  return (
    <button
      type="button"
      onClick={() => void onCopy()}
      className="film-no-print inline-flex items-center gap-1 rounded border border-border bg-surface px-2 py-0.5 font-mono text-[10px] text-ink-2 hover:text-ink"
    >
      {done ? <Check className="h-3 w-3 text-signal-green" /> : <Copy className="h-3 w-3" />}
      {done ? (isAr ? "نُسخ" : "Copied") : (label ?? (isAr ? "نسخ" : "Copy"))}
    </button>
  );
}

/**
 * A friendly help bubble. It opens when the pointer rests on its child for a moment and at once
 * when the child gets keyboard focus; Escape, scrolling or leaving closes it. It is drawn on the
 * page itself, so a panel that clips its contents never cuts it off.
 */
function Hint({
  text,
  children,
  block = false,
  className = "",
}: {
  text: React.ReactNode;
  children: React.ReactElement;
  block?: boolean;
  className?: string;
}) {
  const wrap = useRef<HTMLSpanElement>(null);
  const timer = useRef<number | undefined>(undefined);
  const id = useId();
  const [at, setAt] = useState<{ x: number; y: number; below: boolean } | null>(null);

  const clear = () => {
    if (timer.current !== undefined) window.clearTimeout(timer.current);
    timer.current = undefined;
  };
  /** Places the bubble above the item (below it near the top of the window); closes it once the item scrolls away. */
  const place = () => {
    const r = wrap.current?.getBoundingClientRect();
    if (!r || r.bottom < 0 || r.top > window.innerHeight) {
      setAt(null);
      return;
    }
    const below = r.top < 96;
    const x = Math.min(Math.max(r.left + r.width / 2, 160), window.innerWidth - 160);
    setAt({ x, y: below ? r.bottom + 10 : r.top - 10, below });
  };
  const show = (delay: number) => {
    clear();
    timer.current = window.setTimeout(place, delay);
  };
  const hide = () => {
    clear();
    setAt(null);
  };

  const open = at !== null;
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") hide();
    };
    // Tabbing onto an item scrolls the page; the bubble follows the item instead of vanishing.
    window.addEventListener("keydown", onKey);
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  }, [open]);
  useEffect(() => () => clear(), []);

  const dir = typeof document !== "undefined" ? document.documentElement.dir || "ltr" : "ltr";
  return (
    <span
      ref={wrap}
      className={`${block ? "block" : "inline-flex"} ${className}`}
      onMouseEnter={() => show(250)}
      onMouseLeave={hide}
      onFocus={() => show(0)}
      onBlur={hide}
    >
      {React.cloneElement(children as React.ReactElement<Record<string, unknown>>, { "aria-describedby": at ? id : undefined })}
      {at &&
        typeof document !== "undefined" &&
        createPortal(
          <span
            id={id}
            role="tooltip"
            data-film-hint
            dir={dir}
            className="pointer-events-none fixed z-[1000] block max-w-[300px] rounded-lg border border-amber-studio bg-surface-3 px-3 py-2 text-start text-[12.5px] leading-snug text-ink shadow-console"
            style={{ left: at.x, top: at.y, transform: at.below ? "translate(-50%, 0)" : "translate(-50%, -100%)" }}
          >
            {text}
          </span>,
          document.body,
        )}
    </span>
  );
}

function HelpDot({ text }: { text: React.ReactNode }) {
  const rtl = typeof document !== "undefined" && document.documentElement.dir === "rtl";
  return (
    <Hint text={text}>
      <button
        type="button"
        aria-label={rtl ? "ما هذا؟" : "What is this?"}
        className="rounded-full text-ink-3 transition-colors hover:text-amber-studio focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-studio"
      >
        <Info className="h-3.5 w-3.5" />
      </button>
    </Hint>
  );
}

function Panel({
  title,
  icon,
  right,
  children,
  className = "",
  hint,
}: {
  title: string;
  icon?: React.ReactNode;
  right?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  hint?: React.ReactNode;
}) {
  return (
    <section className={`rounded-xl border border-border bg-surface p-4 ${className}`}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.16em] text-ink-2">
          {icon}
          {title}
          {hint && <HelpDot text={hint} />}
        </h3>
        {right}
      </div>
      {children}
    </section>
  );
}

function CalmNotice({
  tone = "info",
  title,
  children,
}: {
  tone?: "info" | "warn" | "error";
  title: string;
  children?: React.ReactNode;
}) {
  const color = tone === "error" ? "var(--red)" : tone === "warn" ? "var(--amber)" : "var(--blue)";
  return (
    <div className="flex items-start gap-3 rounded-xl border p-4 text-sm" style={tint(color, 8)}>
      {tone === "info" ? <Info className="mt-0.5 h-4 w-4 shrink-0" /> : <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />}
      <div className="min-w-0 space-y-1.5">
        <div className="font-medium text-ink">{title}</div>
        {children && <div className="text-xs leading-relaxed text-ink-2">{children}</div>}
      </div>
    </div>
  );
}

function Loading({ isAr }: { isAr: boolean }) {
  return (
    <div className="flex items-center gap-2 rounded-xl border border-border bg-surface p-4 font-mono text-xs text-ink-2">
      <Loader2 className="h-4 w-4 animate-spin text-amber-studio" />
      {isAr ? "جارٍ التحميل..." : "Loading..."}
    </div>
  );
}

function Chip({ children, color, title }: { children: React.ReactNode; color?: string; title?: string }) {
  return (
    <span
      title={title}
      className="inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[10px]"
      style={color ? tint(color, 12) : undefined}
    >
      {children}
    </span>
  );
}

/** Renders any nested JSON value as readable label/value pairs. */
function ValueTree({ value, locale, depth = 0 }: { value: unknown; locale: StudioLocale; depth?: number }) {
  if (isPrimitive(value) || value === undefined) {
    return <span className="text-ink">{fmtValue(value, locale)}</span>;
  }
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="text-ink-3">—</span>;
    if (value.every(isPrimitive)) {
      return (
        <span className="flex flex-wrap gap-1">
          {value.map((v, i) => (
            <span key={i} className="rounded bg-surface-2 px-1.5 py-0.5 text-[11px] text-ink">
              {fmtValue(v, locale)}
            </span>
          ))}
        </span>
      );
    }
    return (
      <div className="space-y-1.5">
        {value.map((v, i) => (
          <div key={i} className="rounded-lg border border-border bg-surface-2 p-2">
            <ValueTree value={v} locale={locale} depth={depth + 1} />
          </div>
        ))}
      </div>
    );
  }
  const entries = Object.entries(value as Json);
  if (!entries.length) return <span className="text-ink-3">—</span>;
  return (
    <dl className="grid grid-cols-[minmax(84px,max-content)_1fr] gap-x-3 gap-y-1 text-xs">
      {entries.map(([k, v]) => (
        <React.Fragment key={k}>
          <dt className="font-mono text-[10px] uppercase tracking-wide text-ink-3">{humanize(k)}</dt>
          <dd className="min-w-0 break-words">
            {k === "hex" && typeof v === "string" ? (
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-block h-3 w-3 rounded-sm border border-border" style={{ backgroundColor: v }} />
                <span className="font-mono text-ink">{v}</span>
              </span>
            ) : (
              <ValueTree value={v} locale={locale} depth={depth + 1} />
            )}
          </dd>
        </React.Fragment>
      ))}
    </dl>
  );
}

function RefImage({ path, url, isAr }: { path: string; url: string | null | undefined; isAr: boolean }) {
  const name = path.split("/").pop() || path;
  if (url) {
    return (
      <figure className="w-24 shrink-0">
        <img src={url} alt={name} className="h-24 w-24 rounded-lg border border-border object-cover" />
        <figcaption className="mt-1 truncate font-mono text-[9px] text-ink-3" title={path}>
          {name}
        </figcaption>
      </figure>
    );
  }
  return (
    <figure className="w-24 shrink-0" title={path}>
      <div className="flex h-24 w-24 flex-col items-center justify-center gap-1 rounded-lg border border-dashed border-border bg-surface-2 text-ink-3">
        <ImageOff className="h-4 w-4" />
        <span className="px-1 text-center text-[9px] leading-tight">{isAr ? "ليست على القرص بعد" : "not on disk yet"}</span>
      </div>
      <figcaption className="mt-1 truncate font-mono text-[9px] text-ink-3">{name}</figcaption>
    </figure>
  );
}

// ---------------------------------------------------------------------------
// Minimal, safe markdown (role cards): headings, lists, tables, quotes, code, bold/italic/code spans
// ---------------------------------------------------------------------------

function renderInline(text: string, keyBase: string): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)\s]+\)|\*[^*\s][^*]*\*)/g;
  let last = 0;
  let i = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    const k = `${keyBase}-${i++}`;
    if (tok.startsWith("**")) {
      out.push(
        <strong key={k} className="font-semibold text-ink">
          {tok.slice(2, -2)}
        </strong>
      );
    } else if (tok.startsWith("`")) {
      out.push(
        <code key={k} className="rounded bg-surface-3 px-1 font-mono text-[0.85em] text-ink">
          {tok.slice(1, -1)}
        </code>
      );
    } else if (tok.startsWith("[")) {
      const mm = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(tok);
      out.push(
        <span key={k} className="underline decoration-dotted" title={mm?.[2]}>
          {mm?.[1] ?? tok}
        </span>
      );
    } else {
      out.push(<em key={k}>{tok.slice(1, -1)}</em>);
    }
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

const LIST_RE = /^(\s*)(?:[-*+]|\d+[.)])\s+(.*)$/;
const BLOCK_START_RE = /^(#{1,6}\s|\s*```|\s*\||\s*>|\s*[-*+]\s+|\s*\d+[.)]\s+)/;

function Markdown({ text }: { text: string }) {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let key = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (/^\s*```/.test(line)) {
      const buf: string[] = [];
      i++;
      while (i < lines.length && !/^\s*```/.test(lines[i])) buf.push(lines[i++]);
      i++;
      blocks.push(
        <pre key={key++} className="overflow-x-auto rounded-lg border border-border bg-surface-2 p-3 font-mono text-[11px] text-ink">
          {buf.join("\n")}
        </pre>
      );
      continue;
    }
    if (!line.trim()) {
      i++;
      continue;
    }
    const h = /^(#{1,6})\s+(.*)$/.exec(line);
    if (h) {
      const level = h[1].length;
      const cls =
        level === 1
          ? "font-display text-xl text-ink"
          : level === 2
            ? "mt-3 text-base font-semibold text-ink"
            : "mt-2 font-mono text-[11px] uppercase tracking-wider text-amber-studio";
      blocks.push(
        <div key={key++} className={cls} role="heading" aria-level={level}>
          {renderInline(h[2], `h${key}`)}
        </div>
      );
      i++;
      continue;
    }
    if (/^\s*(---|\*\*\*|___)\s*$/.test(line)) {
      blocks.push(<hr key={key++} className="border-border" />);
      i++;
      continue;
    }
    if (/^\s*\|/.test(line)) {
      const rows: string[][] = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) {
        const raw = lines[i++].trim().replace(/^\|/, "").replace(/\|$/, "");
        if (/^\s*:?-{2,}/.test(raw.split("|")[0] ?? "")) continue;
        rows.push(raw.split("|").map((c) => c.trim()));
      }
      const [head, ...body] = rows;
      blocks.push(
        <div key={key++} className="overflow-x-auto">
          <table className="w-full border-collapse text-xs">
            {head && (
              <thead>
                <tr>
                  {head.map((c, ci) => (
                    <th key={ci} className="border-b border-border px-2 py-1 text-start font-mono text-[10px] uppercase text-ink-3">
                      {renderInline(c, `th${key}-${ci}`)}
                    </th>
                  ))}
                </tr>
              </thead>
            )}
            <tbody>
              {body.map((r, ri) => (
                <tr key={ri} className="border-b border-border-soft">
                  {r.map((c, ci) => (
                    <td key={ci} className="px-2 py-1 align-top text-ink-2">
                      {renderInline(c, `td${key}-${ri}-${ci}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }
    if (/^\s*>\s?/.test(line)) {
      const buf: string[] = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^\s*>\s?/, ""));
      blocks.push(
        <blockquote key={key++} className="border-s-2 border-amber-studio ps-3 text-ink-2">
          {renderInline(buf.join(" "), `q${key}`)}
        </blockquote>
      );
      continue;
    }
    if (LIST_RE.test(line)) {
      const ordered = /^\s*\d+[.)]\s+/.test(line);
      const items: Array<{ indent: number; text: string }> = [];
      while (i < lines.length) {
        const l = lines[i];
        const mm = LIST_RE.exec(l);
        if (mm) {
          items.push({ indent: mm[1].length, text: mm[2] });
        } else if (items.length && /^\s{2,}\S/.test(l)) {
          items[items.length - 1].text += ` ${l.trim()}`;
        } else {
          break;
        }
        i++;
      }
      const ListTag = ordered ? "ol" : "ul";
      blocks.push(
        <ListTag key={key++} className={`space-y-1 ps-5 text-ink-2 ${ordered ? "list-decimal" : "list-disc"}`}>
          {items.map((it, ii) => {
            const box = /^\[( |x|X)\]\s+/.exec(it.text);
            const body = box ? it.text.slice(box[0].length) : it.text;
            return (
              <li key={ii} style={{ marginInlineStart: `${Math.min(it.indent, 8) * 6}px` }}>
                {box && <span className="me-1 font-mono">{box[1].trim() ? "☑" : "☐"}</span>}
                {renderInline(body, `li${key}-${ii}`)}
              </li>
            );
          })}
        </ListTag>
      );
      continue;
    }
    const buf = [line];
    i++;
    while (i < lines.length && lines[i].trim() && !BLOCK_START_RE.test(lines[i])) buf.push(lines[i++]);
    blocks.push(
      <p key={key++} className="leading-relaxed text-ink-2">
        {renderInline(buf.join(" "), `p${key}`)}
      </p>
    );
  }
  return <div className="space-y-2 text-sm">{blocks}</div>;
}

// ---------------------------------------------------------------------------
// "No bible yet" helper with the worked example to copy
// ---------------------------------------------------------------------------

function NeedsFilmArtifacts({ error, isAr }: { error: FilmApiError; isAr: boolean }) {
  const [showTemplates, setShowTemplates] = useState(false);
  const templates = useFilmResource<{ production_bible: Json; shot_specs: Json }>(
    showTemplates ? "/api/film/templates" : null
  );
  const missingArtifact = /production_bible|shot_specs/.test(error.message);
  return (
    <div className="space-y-3">
      <CalmNotice
        tone={missingArtifact ? "info" : "error"}
        title={
          missingArtifact
            ? isAr
              ? "هذا المشروع لا يحتوي على دليل إنتاج أو جدول لقطات بعد"
              : "This project has no production bible or shot sheet yet"
            : isAr
              ? "تعذّر تحميل هذا الجزء"
              : "This part could not load"
        }
      >
        <p className="font-mono">{error.message}</p>
        {missingArtifact && (
          <p className="mt-1">
            {isAr
              ? "مرحلة الدليل تكتب production_bible ومرحلة القصة المصورة تكتب shot_specs. يمكنك البدء من المثال الجاهز."
              : "The bible stage writes production_bible and the storyboard stage writes shot_specs. Start from the worked example."}
          </p>
        )}
      </CalmNotice>
      {missingArtifact && (
        <button
          type="button"
          onClick={() => setShowTemplates((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-2 px-3 py-1.5 text-xs text-ink hover:border-amber-studio"
        >
          <BookOpen className="h-3.5 w-3.5 text-amber-studio" />
          {showTemplates
            ? isAr
              ? "إخفاء المثال"
              : "Hide the worked example"
            : isAr
              ? "عرض المثال الجاهز"
              : "Show the worked example"}
        </button>
      )}
      {showTemplates && templates.loading && <Loading isAr={isAr} />}
      {showTemplates && templates.data && (
        <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
          {(["production_bible", "shot_specs"] as const).map((name) => {
            const text = JSON.stringify(templates.data?.[name] ?? {}, null, 2);
            return (
              <Panel key={name} title={`${name}.json`} right={<CopyButton text={text} isAr={isAr} />}>
                <pre className="max-h-96 overflow-auto rounded-lg bg-surface-2 p-3 font-mono text-[11px] text-ink">{text}</pre>
              </Panel>
            );
          })}
        </div>
      )}
    </div>
  );
}

function ChooseProject({ isAr }: { isAr: boolean }) {
  const { projects } = useStudioStore();
  const sorted = useMemo(
    () =>
      [...projects].sort(
        (a, b) => Number(b.pipeline_type === "campaign-film") - Number(a.pipeline_type === "campaign-film")
      ),
    [projects]
  );
  return (
    <div className="space-y-3">
      <CalmNotice
        title={isAr ? "اختر مشروع فيلم" : "Choose a film project"}
      >
        {isAr
          ? "الدليل واللقطات والمكتب والتسليمات والجودة تُقرأ من مشروع. أنشئ مشروعاً بخط إنتاج campaign-film من مركز القيادة، أو اختر واحداً هنا."
          : "The bible, shots, office, deliverables and QC are read from a project. Create one with the campaign-film pipeline from Command Hub, or pick one here."}
      </CalmNotice>
      {sorted.length > 0 && (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {sorted.slice(0, 12).map((p) => (
            <button
              key={p.project_id}
              type="button"
              onClick={() => studioActions.setWorkbench("film-company", p.project_id)}
              className="flex flex-col items-start rounded-lg border border-border bg-surface-2 px-3 py-2 text-start hover:border-amber-studio"
            >
              <span className="text-sm font-medium text-ink">{p.title}</span>
              <span className="font-mono text-[10px] text-ink-3">
                {p.project_id} · {p.pipeline_type}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tab: Company (divisions as columns, department cards, role card reader)
// ---------------------------------------------------------------------------

function divisionKey(d: unknown): { id: string; label: string; summary?: string } {
  if (typeof d === "string") return { id: d, label: humanize(d) };
  const o = (d ?? {}) as Json;
  const id = String(o.id ?? o.key ?? o.name ?? "division");
  const label = String(o.name ?? o.title ?? o.label ?? humanize(id));
  const summary = o.summary ?? o.description ?? o.purpose;
  return { id, label, summary: typeof summary === "string" ? summary : undefined };
}

function deptName(d: Json): string {
  return String(d.name ?? d.title ?? d.label ?? humanize(String(d.id ?? "")));
}

function deptSummary(d: Json): string | undefined {
  const s = d.mission ?? d.purpose ?? d.summary ?? d.description ?? d.role;
  return typeof s === "string" ? s : undefined;
}

function RoleCardModal({ deptId, onClose, locale }: { deptId: string; onClose: () => void; locale: StudioLocale }) {
  const isAr = locale === "ar";
  const res = useFilmResource<{ department: Json }>(`/api/film/roster/${enc(deptId)}`);
  const dept = res.data?.department;
  const cardText = typeof dept?.card_text === "string" ? dept.card_text : "";
  const meta = dept
    ? Object.fromEntries(Object.entries(dept).filter(([k]) => !["card_text", "id", "name", "title", "label"].includes(k)))
    : {};
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto px-4 py-10"
      style={{ backgroundColor: "var(--modal-backdrop)" }}
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={isAr ? "بطاقة الدور" : "Role card"}
    >
      <div
        className="w-full max-w-3xl rounded-xl border border-border bg-surface shadow-console"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div>
            <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-amber-studio">
              {isAr ? "بطاقة الدور" : "Role card"} · {deptId}
            </div>
            <div className="mt-1 font-display text-xl text-ink">{dept ? deptName(dept) : deptId}</div>
          </div>
          <button type="button" onClick={onClose} className="rounded p-1 text-ink-3 hover:text-ink" aria-label="Close role card">
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="space-y-4 px-5 py-4">
          {res.loading && <Loading isAr={isAr} />}
          {res.error && (
            <CalmNotice tone="warn" title={isAr ? "تعذّر فتح بطاقة الدور" : "The role card could not open"}>
              <span className="font-mono">{res.error.message}</span>
            </CalmNotice>
          )}
          {dept && Object.keys(meta).length > 0 && (
            <div className="rounded-lg border border-border bg-surface-2 p-3">
              <ValueTree value={meta} locale={locale} />
            </div>
          )}
          {dept && (cardText ? <Markdown text={cardText} /> : <p className="text-xs text-ink-3">{isAr ? "لا يوجد نص لبطاقة الدور." : "This department has no role card text."}</p>)}
        </div>
      </div>
    </div>
  );
}

function CompanyTab({ locale }: { locale: StudioLocale }) {
  const isAr = locale === "ar";
  const roster = useFilmResource<RosterResponse>("/api/film/roster");
  const [stage, setStage] = useState<string>("");
  const [openDept, setOpenDept] = useState<string | null>(null);
  const closeDept = useCallback(() => setOpenDept(null), []);

  const departments = roster.data?.departments ?? [];
  const stages = useMemo(() => {
    const seen: string[] = [];
    for (const d of departments) {
      for (const s of (Array.isArray(d.stages) ? d.stages : []) as unknown[]) {
        const v = String(s);
        if (!seen.includes(v)) seen.push(v);
      }
    }
    return seen;
  }, [departments]);

  const columns = useMemo(() => {
    const divs = (roster.data?.divisions ?? []).map(divisionKey);
    for (const d of departments) {
      const id = String(d.division ?? "other");
      if (!divs.some((x) => x.id === id)) divs.push({ id, label: humanize(id) });
    }
    const visible = departments.filter(
      (d) => !stage || (Array.isArray(d.stages) && (d.stages as unknown[]).map(String).includes(stage))
    );
    return divs.map((div) => ({ ...div, departments: visible.filter((d) => String(d.division ?? "other") === div.id) }));
  }, [roster.data, departments, stage]);

  if (roster.loading && !roster.data) return <Loading isAr={isAr} />;
  if (roster.error) {
    return (
      <CalmNotice tone="error" title={isAr ? "تعذّر تحميل قائمة الأقسام" : "The department roster could not load"}>
        <span className="font-mono">{roster.error.message}</span>
      </CalmNotice>
    );
  }
  if (roster.data && !roster.data.installed) {
    return (
      <CalmNotice title={isAr ? "قائمة أقسام الشركة لم تُثبَّت بعد" : "The company roster is not installed yet"}>
        <p>
          {isAr
            ? "قائمة الأقسام (skills/studio/roster.yaml) تحدد كل قسم وشعبته والمراحل التي يعمل فيها وبطاقة دوره. حين تُضاف ستظهر الشركة هنا."
            : "The roster (skills/studio/roster.yaml) lists every department, its division, the stages it acts in and its role card. Once it is installed the company appears here."}
        </p>
        {roster.data.reason && <p className="mt-1 font-mono">{roster.data.reason}</p>}
      </CalmNotice>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="font-mono text-xs text-ink-2">
          {isAr ? "الأقسام" : "Departments"}: <span className="text-ink">{formatNumber(departments.length, locale)}</span>
          {" · "}
          {isAr ? "الشُّعب" : "Divisions"}: <span className="text-ink">{formatNumber(columns.length, locale)}</span>
        </div>
        <label className="flex items-center gap-2 font-mono text-[11px] text-ink-2">
          {isAr ? "المرحلة" : "Stage"}
          <select
            value={stage}
            onChange={(e) => setStage(e.target.value)}
            className="rounded-md border border-border bg-surface-2 px-2 py-1 text-xs text-ink"
          >
            <option value="">{isAr ? "كل المراحل" : "All stages"}</option>
            {stages.map((s) => (
              <option key={s} value={s}>
                {humanize(s)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="grid auto-cols-[minmax(210px,1fr)] grid-flow-col gap-3 overflow-x-auto pb-2">
        {columns.map((col) => (
          <div key={col.id} className="flex min-w-[210px] flex-col gap-2 rounded-xl border border-border bg-surface p-3">
            <div>
              <div className="font-mono text-[10px] uppercase tracking-[0.18em] text-amber-studio">{col.label}</div>
              {col.summary && <p className="mt-1 text-[11px] leading-snug text-ink-3">{col.summary}</p>}
            </div>
            {col.departments.length === 0 && (
              <p className="text-[11px] text-ink-3">{isAr ? "لا أقسام في هذه المرحلة" : "No department in this stage"}</p>
            )}
            {col.departments.map((d) => {
              const id = String(d.id ?? "");
              const summary = deptSummary(d);
              const ds = (Array.isArray(d.stages) ? d.stages : []) as unknown[];
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => setOpenDept(id)}
                  className="flex flex-col items-start gap-1.5 rounded-lg border border-border bg-surface-2 p-2.5 text-start transition-colors hover:border-amber-studio"
                >
                  <span className="text-sm font-medium text-ink">{deptName(d)}</span>
                  <span className="font-mono text-[10px] text-ink-3">{id}</span>
                  {summary && <span className="line-clamp-3 text-[11px] leading-snug text-ink-2">{summary}</span>}
                  {Array.isArray(d.owns) && (d.owns as unknown[]).length > 0 && (
                    <span className="w-full text-[10px] leading-snug text-ink-3 [overflow-wrap:anywhere]">
                      {isAr ? "يملك" : "owns"}:{" "}
                      <span className="text-ink-2">
                        {(d.owns as unknown[]).slice(0, 3).map(String).join(", ")}
                        {(d.owns as unknown[]).length > 3 && ` +${formatNumber((d.owns as unknown[]).length - 3, locale)}`}
                      </span>
                    </span>
                  )}
                  {ds.length > 0 && (
                    <span className="flex flex-wrap gap-1">
                      {ds.map((s) => (
                        <span key={String(s)} className="rounded bg-surface px-1.5 py-0.5 font-mono text-[9px] text-ink-2">
                          {humanize(String(s))}
                        </span>
                      ))}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        ))}
      </div>
      {openDept && <RoleCardModal deptId={openDept} onClose={closeDept} locale={locale} />}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tab: Bible
// ---------------------------------------------------------------------------

function BibleTab({ projectId, locale }: { projectId: string; locale: StudioLocale }) {
  const isAr = locale === "ar";
  const res = useFilmResource<{ bible: Json; files: Record<string, string | null>; has_shot_specs: boolean }>(
    `/api/film/${enc(projectId)}/bible`
  );
  if (res.loading && !res.data) return <Loading isAr={isAr} />;
  if (res.error) return <NeedsFilmArtifacts error={res.error} isAr={isAr} />;
  if (!res.data) return null;
  const b = res.data.bible;
  const files = res.data.files;
  const list = (k: string) => (Array.isArray(b[k]) ? (b[k] as Json[]) : []);
  const obj = (k: string) => (b[k] && typeof b[k] === "object" && !Array.isArray(b[k]) ? (b[k] as Json) : null);
  const omit = (o: Json, keys: string[]) => Object.fromEntries(Object.entries(o).filter(([k]) => !keys.includes(k)));
  const refs = (o: Json) => (Array.isArray(o.reference_images) ? (o.reference_images as unknown[]).map(String) : []);
  const story = obj("story");
  const brand = obj("brand");
  const look = obj("look");
  const sound = obj("sound");
  const deliverables = obj("deliverables");
  const rules = obj("rules");
  const production = obj("production");

  return (
    <div className="space-y-4">
      <section className="rounded-xl border border-border bg-surface p-5">
        <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-amber-studio">
          {isAr ? "دليل الإنتاج" : "Production bible"}
        </div>
        <h2 className="mt-1 font-display text-2xl text-ink">{String(b.title ?? projectId)}</h2>
        {story?.logline !== undefined && <p className="mt-2 max-w-3xl text-sm leading-relaxed text-ink-2">{String(story.logline)}</p>}
        {!res.data.has_shot_specs && (
          <p className="mt-2 font-mono text-[11px] text-amber-studio">
            {isAr ? "لا يوجد جدول لقطات بعد (shot_specs)." : "No shot sheet yet (shot_specs)."}
          </p>
        )}
      </section>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        {story && (
          <Panel title={isAr ? "القصة" : "Story"} icon={<BookOpen className="h-3.5 w-3.5" />}>
            <ValueTree value={omit(story, ["logline"])} locale={locale} />
          </Panel>
        )}
        {brand && (
          <Panel title={isAr ? "العلامة" : "Brand"} icon={<Package className="h-3.5 w-3.5" />}>
            <ValueTree value={brand} locale={locale} />
          </Panel>
        )}
      </div>

      {list("cast").length > 0 && (
        <Panel title={isAr ? "الممثلون" : "Cast"} icon={<Users className="h-3.5 w-3.5" />}>
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            {list("cast").map((m) => (
              <article key={String(m.id)} className="space-y-2 rounded-lg border border-border bg-surface-2 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-ink">{String(m.name ?? m.id)}</div>
                    <div className="text-[11px] text-ink-2">{String(m.role ?? "")}</div>
                  </div>
                  {typeof m.flow_character_id === "string" && <Chip color="var(--amber)">{m.flow_character_id}</Chip>}
                </div>
                {refs(m).length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {refs(m).map((r) => (
                      <RefImage key={r} path={r} url={files[r]} isAr={isAr} />
                    ))}
                  </div>
                )}
                <ValueTree value={omit(m, ["id", "name", "role", "reference_images", "flow_character_id"])} locale={locale} />
              </article>
            ))}
          </div>
        </Panel>
      )}

      {list("locations").length > 0 && (
        <Panel title={isAr ? "المواقع" : "Locations"} icon={<Building2 className="h-3.5 w-3.5" />}>
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            {list("locations").map((loc) => {
              const lb = (loc.light_baseline ?? {}) as Json;
              return (
                <article key={String(loc.id)} className="space-y-2 rounded-lg border border-border bg-surface-2 p-3">
                  <div className="text-sm font-semibold text-ink">{String(loc.name ?? loc.id)}</div>
                  {typeof loc.description === "string" && <p className="text-[11px] leading-snug text-ink-2">{loc.description}</p>}
                  <div className="flex flex-wrap gap-1.5">
                    <Chip color={PROVENANCE.location.color}>
                      {isAr ? "الإضاءة الأساسية" : "Light baseline"}
                    </Chip>
                    {lb.key_direction !== undefined && <Chip>{isAr ? "اتجاه المفتاح" : "key"}: {fmtValue(lb.key_direction, locale)}</Chip>}
                    {typeof lb.color_temp_k === "number" && <Chip>{fmtNum(lb.color_temp_k, locale, 0)}K</Chip>}
                    {lb.quality !== undefined && <Chip>{fmtValue(lb.quality, locale)}</Chip>}
                    {lb.motivation !== undefined && <Chip>{isAr ? "مصدره" : "motivated by"}: {fmtValue(lb.motivation, locale)}</Chip>}
                  </div>
                  {refs(loc).length > 0 && (
                    <div className="flex flex-wrap gap-2">
                      {refs(loc).map((r) => (
                        <RefImage key={r} path={r} url={files[r]} isAr={isAr} />
                      ))}
                    </div>
                  )}
                  <ValueTree value={omit(loc, ["id", "name", "description", "reference_images", "light_baseline"])} locale={locale} />
                  {Array.isArray(lb.practicals) && (
                    <div className="text-[11px] text-ink-2">
                      {isAr ? "مصادر عملية" : "Practicals"}: {fmtValue(lb.practicals, locale)}
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        </Panel>
      )}

      {list("props").length > 0 && (
        <Panel title={isAr ? "الإكسسوارات" : "Props"} icon={<Package className="h-3.5 w-3.5" />}>
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            {list("props").map((p) => (
              <article key={String(p.id)} className="space-y-2 rounded-lg border border-border bg-surface-2 p-3">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-semibold text-ink">{String(p.name ?? p.id)}</span>
                  {p.hero === true && <Chip color="var(--amber)">{isAr ? "بطل" : "hero"}</Chip>}
                </div>
                {typeof p.description === "string" && <p className="text-[11px] text-ink-2">{p.description}</p>}
                {refs(p).length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {refs(p).map((r) => (
                      <RefImage key={r} path={r} url={files[r]} isAr={isAr} />
                    ))}
                  </div>
                )}
                <ValueTree value={omit(p, ["id", "name", "description", "hero", "reference_images"])} locale={locale} />
              </article>
            ))}
          </div>
        </Panel>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        {look && (
          <Panel title={isAr ? "الشكل وعدّة الكاميرا" : "Look & camera package"} icon={<Clapperboard className="h-3.5 w-3.5" />}>
            <ValueTree value={look} locale={locale} />
          </Panel>
        )}
        {sound && (
          <Panel title={isAr ? "توجيه الصوت" : "Sound direction"}>
            <ValueTree value={sound} locale={locale} />
          </Panel>
        )}
        {deliverables && (
          <Panel title={isAr ? "التسليمات" : "Deliverables"} icon={<FileCheck2 className="h-3.5 w-3.5" />}>
            <ValueTree value={deliverables} locale={locale} />
          </Panel>
        )}
        {(rules || production) && (
          <Panel title={isAr ? "القواعد والميزانية" : "Rules & budget ceiling"} icon={<ListChecks className="h-3.5 w-3.5" />}>
            <div className="space-y-3">
              {rules && <ValueTree value={rules} locale={locale} />}
              {production && <ValueTree value={production} locale={locale} />}
            </div>
          </Panel>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tab: Shot Board
// ---------------------------------------------------------------------------

const PROVIDER_LABEL: Record<string, string> = {
  google_flow: "Google Flow",
  runway_mcp: "Runway MCP",
  free: "Free source",
  in_house: "In-house",
};

const SEVERITY_COLOR: Record<string, string> = {
  blocker: "var(--red)",
  warning: "var(--amber)",
  note: "var(--blue)",
};

function RequestRow({ req, isAr, locale, alternate }: { req: FilmRequest; isAr: boolean; locale: StudioLocale; alternate?: boolean }) {
  const a = req.args ?? {};
  const prompt = typeof a.prompt === "string" ? a.prompt : typeof a.query === "string" ? a.query : typeof a.brief === "string" ? a.brief : "";
  const refsList = Array.isArray(a.reference_images) ? (a.reference_images as unknown[]).map(String) : [];
  const chars = Array.isArray(a.character_ids) ? (a.character_ids as unknown[]).map(String) : [];
  const secs = Number(a.duration ?? a.seconds ?? 0);
  return (
    <div className="space-y-1.5 rounded-lg border border-border bg-surface-2 p-2.5">
      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
        <Chip color={req.provider === "runway_mcp" ? "var(--blue)" : req.provider === "google_flow" ? "var(--green)" : "var(--text-3)"}>
          {PROVIDER_LABEL[req.provider] ?? req.provider}
        </Chip>
        <span className="font-medium text-ink">{humanize(req.purpose)}</span>
        {alternate && <Chip>{isAr ? "بديل" : "alternate"}</Chip>}
        {typeof a.operation === "string" && <span className="font-mono text-ink-2">{a.operation}</span>}
        {typeof a.model === "string" && <span className="font-mono text-ink-2">{a.model}</span>}
        {secs > 0 && <span className="font-mono text-ink-2">{fmtSeconds(secs, locale)}</span>}
        {typeof a.aspect === "string" && <span className="font-mono text-ink-3">{a.aspect}</span>}
        {typeof a.ratio === "string" && <span className="font-mono text-ink-3">{a.ratio}</span>}
        {typeof a.resolution === "string" && <span className="font-mono text-ink-3">{a.resolution}</span>}
        {req.needs && (
          <span className="font-mono text-amber-studio">
            {isAr ? "بعد" : "after"} {req.needs}
          </span>
        )}
        {req.free && <Chip color="var(--green)">{isAr ? "مجاني" : "free"}</Chip>}
        <span className="ms-auto">{prompt && <CopyButton text={prompt} isAr={isAr} label={isAr ? "نسخ الطلب" : "Copy prompt"} />}</span>
      </div>
      {(refsList.length > 0 || chars.length > 0) && (
        <div className="flex flex-wrap gap-1">
          {chars.map((c) => (
            <Chip key={c} color="var(--amber)">
              {c}
            </Chip>
          ))}
          {refsList.map((r) => (
            <span
              key={r}
              className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${r.startsWith("<") ? "text-amber-studio" : "text-ink-2"} bg-surface`}
            >
              {r}
            </span>
          ))}
        </div>
      )}
      {prompt && (
        <details className="text-[11px]">
          <summary className="cursor-pointer font-mono text-[10px] text-ink-3">
            {isAr ? "الطلب الحرفي المرسل" : "exact prompt sent"} · {req.prepare ?? "—"}
          </summary>
          <p className="mt-1 whitespace-pre-wrap leading-relaxed text-ink-2">{prompt}</p>
        </details>
      )}
    </div>
  );
}

interface QuoteState {
  loading: boolean;
  data?: QuoteResponse;
  error?: string;
}

function QuotePanel({ state, isAr, locale }: { state: QuoteState; isAr: boolean; locale: StudioLocale }) {
  if (state.loading) return <Loading isAr={isAr} />;
  if (state.error) {
    return (
      <CalmNotice tone="warn" title={isAr ? "تعذّر التسعير" : "The quote could not be made"}>
        <span className="font-mono">{state.error}</span>
      </CalmNotice>
    );
  }
  const q = state.data;
  if (!q) return null;
  return (
    <div className="space-y-2 rounded-lg border p-3" style={tint("var(--amber)", 7)}>
      <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] uppercase tracking-wider">
        <Coins className="h-3.5 w-3.5" />
        {isAr ? "تسعير فقط - لم يُصرف شيء" : "Quote only - nothing was spent"}
      </div>
      <div className="space-y-1.5">
        {q.quotes.map((e, i) => (
          <div key={e.quote_id ?? i} className="flex flex-wrap items-center gap-2 rounded bg-surface px-2.5 py-1.5 text-[11px]">
            <span className="font-medium text-ink">{humanize(e.purpose)}</span>
            {e.quote?.provider && <Chip>{PROVIDER_LABEL[e.quote.provider] ?? e.quote.provider}</Chip>}
            {e.quote?.model && <span className="font-mono text-ink-2">{e.quote.model}</span>}
            {e.quote && (
              <span className="font-mono text-ink">
                {fmtCredits(e.quote.credits, locale)} {isAr ? "رصيد" : "credits"}
                {typeof e.quote.usd === "number" && e.quote.usd > 0 ? ` · ${formatCurrency(e.quote.usd, locale)}` : ""}
              </span>
            )}
            {e.free && <Chip color="var(--green)">{isAr ? "مجاني" : "free"}</Chip>}
            {e.status && <span className="font-mono text-[10px] text-ink-3">{humanize(e.status)}</span>}
            {e.quote_id && <span className="font-mono text-[10px] text-ink-3">{e.quote_id}</span>}
            {e.needs_first && <span className="w-full text-[10px] text-amber-studio">{e.needs_first}</span>}
          </div>
        ))}
      </div>
      <div className="rounded bg-surface px-2.5 py-2 text-xs text-ink">
        <span className="me-1 font-mono text-[10px] uppercase text-ink-3">{isAr ? "السؤال للإنسان" : "Ask the human"}</span>
        {q.ask_human}
      </div>
      <p className="text-[11px] text-ink-2">
        {isAr
          ? "التوليد المدفوع ينتظر اختيار الإنسان عبر مسار الانتخاب (الإنتاج المشترك / record_election)."
          : "Paid generation waits for the human's election through the election flow (Co-Production / record_election)."}
      </p>
    </div>
  );
}

function ShotCard({
  shot,
  compiled,
  findings,
  keyframe,
  projectId,
  locale,
}: {
  shot: ResolvedShot;
  compiled?: CompiledShot;
  findings: Finding[];
  keyframe?: string;
  projectId: string;
  locale: StudioLocale;
}) {
  const isAr = locale === "ar";
  const [useAlternates, setUseAlternates] = useState(false);
  const [quote, setQuote] = useState<QuoteState | null>(null);
  const report = shot._report;
  const defaulted = new Set(report?.defaulted ?? []);
  const groups = useMemo(() => groupRows(atomicRows(shot)), [shot]);
  const gaps = report?.atomic_gaps ?? [];
  const refs = shot._refs ?? {};
  const camera = (shot.camera ?? {}) as Json;

  const runQuote = async () => {
    setQuote({ loading: true });
    try {
      const data = await filmRequest<QuoteResponse>(`/api/film/${enc(projectId)}/quote/${enc(shot.id)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ use_alternates: useAlternates }),
      });
      setQuote({ loading: false, data });
    } catch (e) {
      setQuote({ loading: false, error: e instanceof Error ? e.message : String(e) });
    }
  };

  return (
    <article className="overflow-hidden rounded-xl border border-border bg-surface" data-shot-id={shot.id}>
      <header className="grid grid-cols-1 gap-4 border-b border-border p-4 md:grid-cols-[220px_1fr_auto]">
        <div className="relative aspect-video w-full overflow-hidden rounded-lg border border-border bg-surface-3">
          {keyframe ? (
            <img src={keyframe} alt={`${shot.id} keyframe`} className="h-full w-full object-cover" />
          ) : (
            <div className="flex h-full w-full flex-col items-center justify-center gap-1 text-ink-3">
              <Clapperboard className="h-5 w-5" />
              <span className="font-mono text-[10px]">{fmtValue(camera.shot_size, locale)}</span>
              <span className="text-[10px]">{isAr ? "لا توجد صورة مفتاحية بعد" : "no keyframe yet"}</span>
            </div>
          )}
          <span className="absolute start-2 top-2 rounded bg-canvas/85 px-1.5 py-0.5 font-mono text-[10px] text-amber-studio">
            #{formatNumber(shot.order ?? 0, locale)} · {shot.id}
          </span>
        </div>

        <div className="min-w-0 space-y-2">
          <div className="flex flex-wrap items-center gap-1.5">
            {shot.beat && <Chip color="var(--amber)">{fmtValue(shot.beat, locale)}</Chip>}
            {shot.priority && <Chip color="var(--blue)">{fmtValue(shot.priority, locale)}</Chip>}
            <Chip>{fmtSeconds(shot.duration_s, locale)}</Chip>
            {compiled && <Chip>{fmtValue(compiled.route, locale)}</Chip>}
            {compiled?.face_gate && <Chip color="var(--green)">{isAr ? "بوابة الوجوه" : "face gate"}</Chip>}
            {shot.scene_id && <span className="font-mono text-[10px] text-ink-3">{shot.scene_id}</span>}
          </div>
          {shot.description && <p className="text-sm leading-relaxed text-ink">{shot.description}</p>}
          <div className="flex flex-wrap gap-x-4 gap-y-1 font-mono text-[10px] text-ink-3">
            {refs.location_id && (
              <span>
                {isAr ? "الموقع" : "location"}: <span className="text-ink-2">{refs.location_id}</span>
              </span>
            )}
            {refs.cast && refs.cast.length > 0 && (
              <span>
                {isAr ? "الممثلون" : "cast"}: <span className="text-ink-2">{refs.cast.join(", ")}</span>
              </span>
            )}
            {refs.props && refs.props.length > 0 && (
              <span>
                {isAr ? "الإكسسوارات" : "props"}: <span className="text-ink-2">{refs.props.join(", ")}</span>
              </span>
            )}
          </div>
          {report && (
            <div className="flex items-center gap-2">
              <div className="h-1.5 w-40 overflow-hidden rounded-full bg-surface-3">
                <div className="h-full rounded-full bg-[var(--green)]" style={{ width: `${Math.round(report.directed_share * 100)}%` }} />
              </div>
              <span className="font-mono text-[10px] text-ink-2">
                {fmtPercent(report.directed_share, locale)} {isAr ? "مُوجَّه" : "directed"}
              </span>
            </div>
          )}
        </div>

        <div className="flex flex-col items-stretch gap-2 md:w-44">
          <button
            type="button"
            onClick={() => void runQuote()}
            disabled={quote?.loading}
            className="inline-flex items-center justify-center gap-1.5 rounded-md bg-amber-studio px-3 py-1.5 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
          >
            {quote?.loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Calculator className="h-3.5 w-3.5" />}
            {isAr ? "تسعير" : "Quote"}
          </button>
          <label className="flex items-center gap-1.5 font-mono text-[10px] text-ink-2">
            <input type="checkbox" checked={useAlternates} onChange={(e) => setUseAlternates(e.target.checked)} />
            {isAr ? "سعّر البدائل" : "quote the alternates"}
          </label>
          <span className="text-[10px] leading-snug text-ink-3">
            {isAr ? "التسعير لا يصرف شيئاً." : "Quoting spends nothing."}
          </span>
        </div>
      </header>

      <div className="space-y-4 p-4">
        {quote && <QuotePanel state={quote} isAr={isAr} locale={locale} />}

        {gaps.length > 0 && (
          <div className="rounded-lg border p-3" style={tint("var(--amber)", 8)}>
            <div className="mb-1.5 flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider">
              <AlertTriangle className="h-3.5 w-3.5" />
              {isAr ? "ما زال ينتظر القرار" : "Still to decide"}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {gaps.map((g) => (
                <span key={g} className="rounded bg-surface px-1.5 py-0.5 font-mono text-[10px] text-ink">
                  {g.split(".").map(humanize).join(" · ")}
                </span>
              ))}
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {groups.map((g) => (
            <div key={g.id} className="rounded-lg border border-border bg-surface-2 p-2.5">
              <div className="mb-1.5 font-mono text-[10px] uppercase tracking-[0.16em] text-ink-3">{isAr ? g.ar : g.en}</div>
              <div className="space-y-1">
                {g.rows.map((row) => {
                  const src = PROVENANCE[row.source] ?? PROVENANCE.shot;
                  return (
                    <div key={row.path} className="flex items-start justify-between gap-2 text-[11px]">
                      <span className="pt-0.5 font-mono text-[10px] text-ink-3">{row.label}</span>
                      <span className="flex flex-wrap items-center justify-end gap-1 text-end">
                        <span
                          className="rounded border px-1.5 py-0.5"
                          style={tint(provColor(row.source), 12)}
                          title={`${isAr ? "قرّره" : "decided by"}: ${isAr ? src.ar : src.en}`}
                        >
                          {fmtValue(row.value, locale)}
                        </span>
                        {defaulted.has(row.path) && (
                          <span className="font-mono text-[9px] uppercase text-ink-3">{isAr ? "افتراضي الاستوديو" : "studio default"}</span>
                        )}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>

        {compiled && (
          <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
            {(["keyframe", "video"] as const).map((k) => (
              <div key={k} className="rounded-lg border border-border bg-surface-2 p-3">
                <div className="mb-1.5 flex items-center justify-between gap-2">
                  <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-ink-3">
                    {k === "keyframe" ? (isAr ? "طلب الصورة المفتاحية" : "Keyframe prompt") : isAr ? "طلب الفيديو" : "Video prompt"}
                  </span>
                  <CopyButton text={compiled.prompts[k]} isAr={isAr} />
                </div>
                <p className="max-h-48 overflow-y-auto whitespace-pre-wrap text-[11px] leading-relaxed text-ink">{compiled.prompts[k]}</p>
              </div>
            ))}
          </div>
        )}

        {compiled && (
          <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
            <div className="space-y-2">
              <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-ink-3">{isAr ? "الطلبات" : "Requests"}</div>
              {compiled.requests.map((r, i) => (
                <RequestRow key={`r${i}`} req={r} isAr={isAr} locale={locale} />
              ))}
            </div>
            <div className="space-y-2">
              <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-ink-3">{isAr ? "البدائل" : "Alternates"}</div>
              {compiled.alternates.length === 0 && <p className="text-[11px] text-ink-3">—</p>}
              {compiled.alternates.map((r, i) => (
                <RequestRow key={`a${i}`} req={r} isAr={isAr} locale={locale} alternate />
              ))}
            </div>
          </div>
        )}

        {compiled && (
          <details className="rounded-lg border border-border bg-surface-2 p-2.5 text-[11px]">
            <summary className="cursor-pointer font-mono text-[10px] uppercase tracking-[0.16em] text-ink-3">
              {isAr ? "أجزاء الطلب" : "Prompt blocks"}
            </summary>
            <dl className="mt-2 grid grid-cols-[minmax(90px,max-content)_1fr] gap-x-3 gap-y-1">
              {Object.entries(compiled.blocks).map(([k, v]) => (
                <React.Fragment key={k}>
                  <dt className="font-mono text-[10px] uppercase text-ink-3">{humanize(k)}</dt>
                  <dd className="text-ink-2">{fmtValue(v, locale)}</dd>
                </React.Fragment>
              ))}
            </dl>
          </details>
        )}

        {((compiled?.warnings.length ?? 0) > 0 || findings.length > 0) && (
          <div className="space-y-1.5">
            {compiled?.warnings.map((w, i) => (
              <div key={`w${i}`} className="flex items-start gap-2 rounded border px-2.5 py-1.5 text-[11px]" style={tint("var(--amber)", 7)}>
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span className="text-ink">{w}</span>
              </div>
            ))}
            {findings.map((f, i) => (
              <div key={`f${i}`} className="rounded border px-2.5 py-1.5 text-[11px]" style={tint(SEVERITY_COLOR[f.severity] ?? "var(--blue)", 7)}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-[10px] uppercase">{f.severity}</span>
                  <span className="font-mono text-[10px]">{humanize(f.rule)}</span>
                  <span className="font-mono text-[10px] text-ink-3">{f.shots.join(" -> ")}</span>
                </div>
                <div className="mt-0.5 text-ink">{f.message}</div>
                <div className="text-ink-2">
                  {isAr ? "الحل" : "Fix"}: {f.fix}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </article>
  );
}

function AnimaticPanel({ projectId, locale }: { projectId: string; locale: StudioLocale }) {
  const isAr = locale === "ar";
  const res = useFilmResource<AnimaticResponse>(`/api/film/${enc(projectId)}/animatic`);
  const [rendering, setRendering] = useState(false);
  const [renderError, setRenderError] = useState<string | null>(null);
  const [rendered, setRendered] = useState<AnimaticResponse | null>(null);
  const data = rendered ?? res.data;

  const render = async () => {
    setRendering(true);
    setRenderError(null);
    try {
      const d = await filmRequest<AnimaticResponse>(`/api/film/${enc(projectId)}/animatic`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      setRendered(d);
    } catch (e) {
      setRenderError(e instanceof Error ? e.message : String(e));
    } finally {
      setRendering(false);
    }
  };

  const total = data?.total_duration_s || 0;
  return (
    <Panel
      title={isAr ? "الأنيماتيك" : "Animatic"}
      icon={<Clapperboard className="h-3.5 w-3.5" />}
      right={
        <button
          type="button"
          onClick={() => void render()}
          disabled={rendering || !!res.error}
          className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-2 px-2.5 py-1 font-mono text-[11px] text-ink hover:border-amber-studio disabled:opacity-50"
        >
          {rendering ? <Loader2 className="h-3.5 w-3.5 animate-spin text-amber-studio" /> : <RefreshCw className="h-3.5 w-3.5 text-amber-studio" />}
          {rendering
            ? isAr
              ? "جارٍ الإخراج..."
              : "Rendering..."
            : data?.video
              ? isAr
                ? "أعد إخراج الأنيماتيك"
                : "Render the animatic again"
              : isAr
                ? "أخرج الأنيماتيك"
                : "Render the animatic"}
        </button>
      }
    >
      {res.loading && !data && <Loading isAr={isAr} />}
      {res.error && (
        <CalmNotice tone="warn" title={isAr ? "تعذّر تخطيط الأنيماتيك" : "The animatic could not be planned"}>
          <span className="font-mono">{res.error.message}</span>
        </CalmNotice>
      )}
      {data && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,420px)_1fr]">
          <div>
            {data.video ? (
              <video
                key={data.video.url}
                src={data.video.url}
                controls
                preload="auto"
                className="aspect-video w-full rounded-lg border border-border bg-black"
              />
            ) : (
              <div className="flex aspect-video w-full flex-col items-center justify-center gap-1 rounded-lg border border-dashed border-border bg-surface-2 text-ink-3">
                <Clapperboard className="h-5 w-5" />
                <span className="text-[11px]">{isAr ? "لم يُخرج أنيماتيك بعد" : "No animatic rendered yet"}</span>
              </div>
            )}
            {data.video && (
              <div className="mt-1 font-mono text-[10px] text-ink-3">
                {data.video.rel_path} · {formatNumber(Math.round(data.video.bytes / 1024), locale)} KB
              </div>
            )}
          </div>
          <div className="min-w-0 space-y-2">
            <p className="text-xs text-ink-2">{data.summary}</p>
            <div className="flex h-9 w-full overflow-hidden rounded-md border border-border">
              {data.segments.map((s) => (
                <div
                  key={s.shot_id}
                  title={s.band ?? s.shot_id}
                  className="flex items-center justify-center border-e border-border font-mono text-[10px] last:border-e-0"
                  style={{
                    width: `${total ? (s.duration_s / total) * 100 : 0}%`,
                    ...tint(s.frame ? "var(--green)" : "var(--text-3)", 14),
                  }}
                >
                  {s.shot_id}
                </div>
              ))}
            </div>
            <div className="flex flex-wrap gap-x-4 gap-y-1 font-mono text-[10px] text-ink-3">
              <span>
                {data.width}x{data.height} · {formatNumber(data.fps, locale)} fps · {data.aspect}
              </span>
              <span>{fmtSeconds(total, locale)}</span>
              <span>{isAr ? "الأخضر: إطار قصة مصورة · الرمادي: بطاقة لوحة" : "green: storyboard frame · grey: slate card"}</span>
            </div>
            <p className="text-[11px] text-ink-3">
              {isAr
                ? "مجاني عبر FFmpeg؛ كل لقطة بمدتها الفعلية. النسخة السابقة تُنقل إلى components/."
                : "Free with FFmpeg; every shot holds for its own duration. An earlier animatic moves to components/."}
            </p>
          </div>
        </div>
      )}
      {renderError && (
        <div className="mt-2">
          <CalmNotice tone="warn" title={isAr ? "تعذّر إخراج الأنيماتيك" : "The animatic could not render"}>
            <span className="font-mono">{renderError}</span>
          </CalmNotice>
        </div>
      )}
    </Panel>
  );
}

function ShotBoardTab({ projectId, locale, focusShot }: { projectId: string; locale: StudioLocale; focusShot?: string | null }) {
  const isAr = locale === "ar";
  const base = `/api/film/${enc(projectId)}`;
  const resolved = useFilmResource<ResolveResponse>(`${base}/resolve`);
  const compiled = useFilmResource<CompileResponse>(`${base}/compile`);
  const continuity = useFilmResource<ContinuityReport>(`${base}/continuity`);

  const compiledById = useMemo(() => {
    const m = new Map<string, CompiledShot>();
    for (const c of compiled.data?.shots ?? []) m.set(c.shot_id, c);
    return m;
  }, [compiled.data]);

  // Opened from a shot on the Overview: bring that shot into view and mark it for a moment.
  const ready = Boolean(resolved.data);
  useEffect(() => {
    if (!ready || !focusShot) return;
    const el = document.querySelector<HTMLElement>(`[data-shot-id="${CSS.escape(focusShot)}"]`);
    if (!el) return;
    el.scrollIntoView({ behavior: "smooth", block: "start" });
    el.classList.add("ring-2", "ring-amber-studio");
    const t = window.setTimeout(() => el.classList.remove("ring-2", "ring-amber-studio"), 2400);
    return () => window.clearTimeout(t);
  }, [ready, focusShot]);

  if (resolved.loading && !resolved.data) return <Loading isAr={isAr} />;
  if (resolved.error) return <NeedsFilmArtifacts error={resolved.error} isAr={isAr} />;
  if (!resolved.data) return null;

  const summary = resolved.data.summary;
  const report = continuity.data;
  const filmWide = (report?.findings ?? []).filter((f) => f.shots.length === 0);

  return (
    <div className="space-y-4">
      <section className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
        {[
          { k: isAr ? "اللقطات" : "Shots", v: formatNumber(summary.shots, locale) },
          { k: isAr ? "المدة" : "Runtime", v: fmtSeconds(summary.total_duration_s, locale) },
          { k: isAr ? "نسبة التوجيه" : "Directed", v: fmtPercent(summary.directed_share, locale) },
          {
            k: isAr ? "الاستمرارية" : "Continuity",
            v: report ? (report.passed ? (isAr ? "سليمة" : "passes") : isAr ? "متوقفة" : "blocked") : "—",
          },
          {
            k: isAr ? "تحذيرات / ملاحظات" : "Warnings / notes",
            v: report
              ? `${formatNumber(report.metadata?.warnings ?? 0, locale)} / ${formatNumber(report.metadata?.notes ?? 0, locale)}`
              : "—",
          },
          { k: isAr ? "المزوّدون" : "Providers", v: (compiled.data?.providers ?? []).map((p) => PROVIDER_LABEL[p] ?? p).join(", ") || "—" },
        ].map((tile) => (
          <div key={tile.k} className="rounded-lg border border-border bg-surface p-3">
            <div className="font-mono text-[10px] uppercase tracking-wider text-ink-3">{tile.k}</div>
            <div className="mt-1 truncate text-sm font-semibold text-ink">{tile.v}</div>
          </div>
        ))}
      </section>

      <AnimaticPanel projectId={projectId} locale={locale} />

      <section className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-surface px-3 py-2">
        <span className="font-mono text-[10px] uppercase tracking-wider text-ink-3">
          {isAr ? "من أين جاء كل قرار" : "Where each decision came from"}
        </span>
        {Object.entries(PROVENANCE).map(([id, p]) => (
          <span key={id} className="inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px]" style={tint(p.color, 12)} title={isAr ? p.hintAr : p.hintEn}>
            {isAr ? p.ar : p.en}
            <span className="text-ink-3">· {isAr ? p.hintAr : p.hintEn}</span>
          </span>
        ))}
      </section>

      {compiled.error && (
        <CalmNotice tone="warn" title={isAr ? "تعذّر تجميع الطلبات" : "The shot compiler could not run"}>
          <span className="font-mono">{compiled.error.message}</span>
        </CalmNotice>
      )}
      {continuity.error && (
        <CalmNotice tone="warn" title={isAr ? "تعذّر فحص الاستمرارية" : "The continuity check could not run"}>
          <span className="font-mono">{continuity.error.message}</span>
        </CalmNotice>
      )}
      {filmWide.length > 0 && (
        <div className="space-y-1.5">
          {filmWide.map((f, i) => (
            <div key={i} className="rounded border px-3 py-2 text-xs" style={tint(SEVERITY_COLOR[f.severity] ?? "var(--blue)", 7)}>
              <span className="me-2 font-mono text-[10px] uppercase">{f.severity}</span>
              <span className="text-ink">{f.message}</span>
              <span className="text-ink-2"> — {f.fix}</span>
            </div>
          ))}
        </div>
      )}

      <div className="space-y-4">
        {resolved.data.shots.map((shot) => (
          <ShotCard
            key={shot.id}
            shot={shot}
            compiled={compiledById.get(shot.id)}
            findings={(report?.findings ?? []).filter((f) => f.shots.includes(shot.id))}
            keyframe={resolved.data?.keyframes[shot.id]}
            projectId={projectId}
            locale={locale}
          />
        ))}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tab: Office (budget, shoot days, call sheets, elections owed)
// ---------------------------------------------------------------------------

function BudgetMeter({
  label,
  total,
  ceiling,
  usd,
  locale,
}: {
  label: string;
  total: number;
  ceiling?: number;
  usd?: boolean;
  locale: StudioLocale;
}) {
  const isAr = locale === "ar";
  const fmt = (v: number) => (usd ? formatCurrency(v, locale) : fmtCredits(v, locale));
  const has = typeof ceiling === "number";
  const over = has && total > (ceiling as number);
  const pct = has && (ceiling as number) > 0 ? Math.min(100, (total / (ceiling as number)) * 100) : total > 0 ? 100 : 0;
  const color = !has ? "var(--text-3)" : over ? "var(--red)" : "var(--green)";
  return (
    <div className="rounded-lg border border-border bg-surface-2 p-3">
      <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-ink-3">
        <span>{label}</span>
        <span style={{ color }}>
          {!has
            ? isAr
              ? "لا سقف"
              : "no ceiling set"
            : over
              ? `${isAr ? "تجاوز بمقدار" : "over by"} ${fmt(total - (ceiling as number))}`
              : `${isAr ? "متبقٍ" : "under by"} ${fmt((ceiling as number) - total)}`}
        </span>
      </div>
      <div className="mt-1.5 text-lg font-semibold text-ink">
        {fmt(total)}
        {has && <span className="text-xs font-normal text-ink-3"> / {fmt(ceiling as number)}</span>}
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-3">
        <div className="h-full rounded-full" style={{ width: `${pct}%`, backgroundColor: color }} />
      </div>
    </div>
  );
}

function OfficeTab({ projectId, locale }: { projectId: string; locale: StudioLocale }) {
  const isAr = locale === "ar";
  const [alternates, setAlternates] = useState(false);
  const res = useFilmResource<OfficeResponse>(`/api/film/${enc(projectId)}/office?include_alternates=${alternates}`);

  const printCallSheets = () => {
    document.body.classList.add("film-print");
    const done = () => document.body.classList.remove("film-print");
    window.addEventListener("afterprint", done, { once: true });
    window.print();
    window.setTimeout(done, 1000);
  };

  if (res.loading && !res.data) return <Loading isAr={isAr} />;
  if (res.error) return <NeedsFilmArtifacts error={res.error} isAr={isAr} />;
  if (!res.data) return null;
  const { budget, schedule, call_sheets, elections_needed, metadata } = res.data;

  return (
    <div className="space-y-4">
      <style>{`
        @media print {
          body.film-print * { visibility: hidden !important; }
          body.film-print .film-print-area, body.film-print .film-print-area * { visibility: visible !important; }
          body.film-print .film-print-area { position: absolute; inset: 0 auto auto 0; width: 100%; background: #fff; color: #111; }
          body.film-print .film-no-print { display: none !important; }
          body.film-print .film-callsheet { break-after: page; border-color: #999 !important; }
        }
      `}</style>

      <Panel
        title={isAr ? "الميزانية مقابل السقف" : "Budget against the ceiling"}
        icon={<Coins className="h-3.5 w-3.5" />}
        right={
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-1.5 font-mono text-[10px] text-ink-2">
              <input type="checkbox" checked={alternates} onChange={(e) => setAlternates(e.target.checked)} />
              {isAr ? "احسب البدائل" : "include alternates"}
            </label>
            <span
              className="inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[10px] uppercase"
              style={tint(budget.within_ceiling ? "var(--green)" : "var(--red)", 12)}
            >
              {budget.within_ceiling ? <CheckCircle2 className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}
              {budget.within_ceiling ? (isAr ? "ضمن السقف" : "within the ceiling") : isAr ? "فوق السقف" : "over the ceiling"}
            </span>
          </div>
        }
      >
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <BudgetMeter label={isAr ? "رصيد Flow" : "Flow credits"} total={budget.totals.flow_credits} ceiling={budget.ceiling.flow_credits} locale={locale} />
          <BudgetMeter label={isAr ? "رصيد Runway" : "Runway credits"} total={budget.totals.runway_credits} ceiling={budget.ceiling.runway_credits} locale={locale} />
          <BudgetMeter label={isAr ? "دولار" : "USD"} total={budget.totals.usd} ceiling={budget.ceiling.usd} usd locale={locale} />
        </div>
        <p className="mt-3 font-mono text-[11px] text-ink-2">
          {metadata?.summary ?? (
            <>
              {formatNumber(budget.totals.free_items, locale)} {isAr ? "بنود مجانية" : "free items"} ·{" "}
              {formatNumber(budget.totals.paid_items, locale)} {isAr ? "بنود مدفوعة" : "paid items"}
            </>
          )}
        </p>
      </Panel>

      <Panel title={isAr ? "بنود الميزانية" : "Budget lines"} icon={<Calculator className="h-3.5 w-3.5" />}>
        <div className="max-h-96 overflow-auto">
          <table className="w-full border-collapse text-[11px]">
            <thead className="sticky top-0 bg-surface">
              <tr className="border-b border-border font-mono text-[10px] uppercase text-ink-3">
                {[
                  isAr ? "اللقطة" : "Shot",
                  isAr ? "القسم" : "Department",
                  isAr ? "البند" : "Item",
                  isAr ? "النموذج" : "Model",
                  isAr ? "العملية" : "Op",
                  "Flow",
                  "Runway",
                  "USD",
                  "",
                ].map((h, i) => (
                  <th key={i} className="px-2 py-1.5 text-start font-normal">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {budget.lines.map((l, i) => (
                <tr key={i} className="border-b border-border-soft">
                  <td className="px-2 py-1 font-mono text-ink">{l.shot_id}</td>
                  <td className="px-2 py-1 text-ink-2">{l.department}</td>
                  <td className="px-2 py-1 text-ink">{l.item}</td>
                  <td className="px-2 py-1 font-mono text-ink-2">{l.model ?? "—"}</td>
                  <td className="px-2 py-1 font-mono text-ink-2">{l.operation ?? "—"}</td>
                  <td className="px-2 py-1 font-mono text-ink">{fmtCredits(l.flow_credits, locale)}</td>
                  <td className="px-2 py-1 font-mono text-ink">{fmtCredits(l.runway_credits, locale)}</td>
                  <td className="px-2 py-1 font-mono text-ink">{formatCurrency(l.usd, locale)}</td>
                  <td className="px-2 py-1">
                    {l.unpriced ? (
                      <Chip color="var(--red)" title={l.unpriced}>
                        {isAr ? "غير مسعّر" : "unpriced"}
                      </Chip>
                    ) : l.free ? (
                      <Chip color="var(--green)">{isAr ? "مجاني" : "free"}</Chip>
                    ) : (
                      <Chip color="var(--amber)">{isAr ? "مدفوع" : "paid"}</Chip>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title={isAr ? "أيام التصوير" : "Shoot days"} icon={<CalendarDays className="h-3.5 w-3.5" />}>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-4">
          {schedule.days.map((d) => (
            <div key={d.day} className="rounded-lg border border-border bg-surface-2 p-3">
              <div className="font-mono text-[10px] uppercase tracking-wider text-amber-studio">
                {isAr ? "اليوم" : "Day"} {formatNumber(d.day, locale)}
              </div>
              <div className="mt-1 text-xs font-medium text-ink">{d.label}</div>
              <div className="mt-1.5 flex flex-wrap gap-1">
                {d.shots.map((s) => (
                  <Chip key={s}>{s}</Chip>
                ))}
              </div>
              <p className="mt-1.5 text-[10px] leading-snug text-ink-3">{d.why_grouped}</p>
            </div>
          ))}
        </div>
      </Panel>

      <Panel
        title={isAr ? "أوراق الاستدعاء" : "Call sheets"}
        icon={<Printer className="h-3.5 w-3.5" />}
        right={
          <button
            type="button"
            onClick={printCallSheets}
            className="film-no-print inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-2 px-2.5 py-1 font-mono text-[11px] text-ink hover:border-amber-studio"
          >
            <Printer className="h-3.5 w-3.5" />
            {isAr ? "طباعة أوراق الاستدعاء" : "Print call sheets"}
          </button>
        }
      >
        <div className="film-print-area grid grid-cols-1 gap-3 xl:grid-cols-2">
          {call_sheets.map((cs) => (
            <article key={cs.day} className="film-callsheet space-y-2 rounded-lg border border-border bg-surface-2 p-3 text-[11px]">
              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-border pb-1.5">
                <span className="font-display text-base text-ink">
                  {isAr ? "اليوم" : "Day"} {formatNumber(cs.day, locale)} · {cs.location}
                </span>
                <span className="font-mono text-[10px] text-ink-2">{fmtValue(cs.time_of_day, locale)}</span>
              </div>
              <div>
                <div className="font-mono text-[10px] uppercase text-ink-3">{isAr ? "الممثلون" : "Cast"}</div>
                {cs.cast.length === 0 && <div className="text-ink-3">—</div>}
                {cs.cast.map((c) => (
                  <div key={c.cast_id} className="text-ink">
                    <span className="font-medium">{c.cast_id}</span>
                    {c.wardrobe_set && <span className="text-ink-2"> · {isAr ? "الأزياء" : "wardrobe"}: {c.wardrobe_set}</span>}
                    {c.references.length > 0 && <div className="font-mono text-[10px] text-ink-3">{c.references.join(", ")}</div>}
                  </div>
                ))}
              </div>
              {cs.props.length > 0 && (
                <div>
                  <span className="font-mono text-[10px] uppercase text-ink-3">{isAr ? "الإكسسوارات" : "Props"}: </span>
                  <span className="text-ink">{cs.props.join(", ")}</span>
                </div>
              )}
              <table className="w-full border-collapse">
                <thead>
                  <tr className="border-b border-border font-mono text-[10px] uppercase text-ink-3">
                    <th className="py-1 text-start font-normal">{isAr ? "اللقطة" : "Shot"}</th>
                    <th className="py-1 text-start font-normal">{isAr ? "المسار" : "Route"}</th>
                    <th className="py-1 text-start font-normal">{isAr ? "النموذج" : "Model"}</th>
                    <th className="py-1 text-start font-normal">{isAr ? "المدة" : "Length"}</th>
                  </tr>
                </thead>
                <tbody>
                  {cs.shots.map((s) => (
                    <tr key={s.shot_id} className="border-b border-border-soft">
                      <td className="py-1 font-mono text-ink">{s.shot_id}</td>
                      <td className="py-1 text-ink-2">{fmtValue(s.route, locale)}</td>
                      <td className="py-1 font-mono text-ink-2">{s.model ?? "—"}</td>
                      <td className="py-1 font-mono text-ink-2">{fmtSeconds(s.duration_s, locale)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <ul className="list-disc space-y-0.5 ps-4 text-ink-2">
                {cs.notes.map((n, i) => (
                  <li key={i}>{n}</li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      </Panel>

      <Panel title={isAr ? "اختيارات ما زالت مطلوبة من الإنسان" : "Elections still owed"} icon={<ListChecks className="h-3.5 w-3.5" />}>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
          {elections_needed.map((e, i) => (
            <div key={i} className="rounded-lg border border-border bg-surface-2 p-3 text-[11px]">
              <div className="text-sm font-medium text-ink">{e.capability}</div>
              {e.shots.length > 0 && (
                <div className="mt-1 flex flex-wrap gap-1">
                  {e.shots.map((s) => (
                    <Chip key={s}>{s}</Chip>
                  ))}
                </div>
              )}
              <ul className="mt-1.5 list-disc space-y-0.5 ps-4 text-ink-2">
                {e.options.map((o, oi) => (
                  <li key={oi}>{o}</li>
                ))}
              </ul>
              <p className="mt-1.5 text-[10px] text-ink-3">{e.why}</p>
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tab: Deliverables
// ---------------------------------------------------------------------------

function DeliverablesTab({ projectId, locale }: { projectId: string; locale: StudioLocale }) {
  const isAr = locale === "ar";
  const res = useFilmResource<DeliverablesResponse>(`/api/film/${enc(projectId)}/deliverables`);
  if (res.loading && !res.data) return <Loading isAr={isAr} />;
  if (res.error) {
    if (/production_bible|shot_specs/.test(res.error.message)) return <NeedsFilmArtifacts error={res.error} isAr={isAr} />;
    return (
      <CalmNotice title={isAr ? "لا توجد خطة تسليمات بعد" : "No deliverables plan yet"}>
        <p className="font-mono">{res.error.message}</p>
        <p className="mt-1">
          {isAr
            ? "مخطِّط التسليمات (deliverables_planner) يكتب النسخ الرئيسية والمقاطع المختصرة ونسخ المنصات. حين يُثبَّت أو تُحفظ خطة ستظهر هنا."
            : "The deliverables planner writes the masters, cutdowns and platform versions. Once it is installed, or a plan is saved, it appears here."}
        </p>
      </CalmNotice>
    );
  }
  if (!res.data) return null;
  const rows = res.data.deliverables ?? [];
  const cols: Array<{ key: string; en: string; ar: string }> = [
    { key: "id", en: "ID", ar: "المعرّف" },
    { key: "kind", en: "Kind", ar: "النوع" },
    { key: "platform", en: "Platform", ar: "المنصة" },
    { key: "aspect_ratio", en: "Aspect", ar: "النسبة" },
    { key: "resolution", en: "Resolution", ar: "الدقة" },
    { key: "fps", en: "FPS", ar: "الإطارات" },
    { key: "codec", en: "Codec", ar: "الترميز" },
    { key: "target_duration_s", en: "Target", ar: "المستهدف" },
    { key: "actual_duration_s", en: "Actual", ar: "الفعلي" },
    { key: "shots", en: "Shots", ar: "اللقطات" },
    { key: "captions", en: "Captions", ar: "الترجمة" },
    { key: "filename", en: "File", ar: "الملف" },
  ];
  const cell = (row: Json, key: string): string => {
    const v = row[key];
    if (key === "shots" && Array.isArray(v)) return formatNumber(v.length, locale);
    if ((key === "target_duration_s" || key === "actual_duration_s") && typeof v === "number") return fmtSeconds(v, locale);
    // Sidecar caption paths are absolute on the server; the file name is what a person needs to read.
    if (key === "captions") return fmtValue(v, locale).replace(/(?:[A-Za-z]:)?[\\/][^\s,]*[\\/]([^\s\\/,]+)/g, "$1");
    return fmtValue(v, locale);
  };
  return (
    <div className="space-y-4">
      <Panel
        title={isAr ? "خطة التسليمات" : "Deliverables plan"}
        icon={<Package className="h-3.5 w-3.5" />}
        right={
          <Chip color={res.data.source === "saved" ? "var(--blue)" : "var(--green)"}>
            {res.data.source === "saved" ? (isAr ? "خطة محفوظة" : "saved plan") : isAr ? "مخطط الآن" : "planned now"}
          </Chip>
        }
      >
        {res.data.planner_note && <p className="mb-2 font-mono text-[10px] text-ink-3">{res.data.planner_note}</p>}
        {res.data.counts && Object.keys(res.data.counts).length > 0 && (
          <div className="mb-3 flex flex-wrap gap-1.5">
            {Object.entries(res.data.counts).map(([k, v]) => (
              <Chip key={k} color={k === "skipped" ? "var(--amber)" : "var(--blue)"}>
                {humanize(k)} · {formatNumber(v, locale)}
              </Chip>
            ))}
            {Array.isArray(res.data.rendered) && (
              <Chip color="var(--text-3)">
                {isAr ? "مُخرَج" : "rendered"} · {formatNumber(res.data.rendered.length, locale)}
              </Chip>
            )}
          </div>
        )}
        {rows.length === 0 ? (
          <p className="text-xs text-ink-3">{isAr ? "الخطة لا تحتوي على تسليمات." : "The plan lists no deliverables."}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-[11px]">
              <thead>
                <tr className="border-b border-border font-mono text-[10px] uppercase text-ink-3">
                  {cols.map((c) => (
                    <th key={c.key} className="px-2 py-1.5 text-start font-normal">
                      {isAr ? c.ar : c.en}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={String(r.id ?? i)} className="border-b border-border-soft">
                    {cols.map((c) => (
                      <td key={c.key} className={`px-2 py-1 ${c.key === "filename" || c.key === "id" ? "font-mono" : ""} text-ink`}>
                        {cell(r, c.key)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
      {Array.isArray(res.data.skipped) && res.data.skipped.length > 0 && (
        <Panel title={isAr ? "ما تم تخطيه" : "Skipped"}>
          <ValueTree value={res.data.skipped} locale={locale} />
        </Panel>
      )}
      {Array.isArray(res.data.notes) && res.data.notes.length > 0 && (
        <Panel title={isAr ? "ملاحظات" : "Notes"}>
          <ValueTree value={res.data.notes} locale={locale} />
        </Panel>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tab: QC
// ---------------------------------------------------------------------------

function QcReportView({ report, locale }: { report: QcReport; locale: StudioLocale }) {
  const isAr = locale === "ar";
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <span
          className="inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[11px] uppercase"
          style={tint(report.passed ? "var(--green)" : "var(--red)", 12)}
        >
          {report.passed ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
          {report.passed ? (isAr ? "ناجح" : "passed") : isAr ? "لم ينجح" : "failed"}
        </span>
        {report.file && <span className="truncate font-mono text-[10px] text-ink-3">{report.file}</span>}
        {report.summary && (
          <span className="font-mono text-[10px] text-ink-2">
            {formatNumber(report.summary.checks_run ?? report.checks.length, locale)} {isAr ? "فحوص" : "checks"} ·{" "}
            {formatNumber(report.summary.blockers ?? 0, locale)} {isAr ? "حاجبة" : "blockers"} · {formatNumber(report.summary.warnings ?? 0, locale)}{" "}
            {isAr ? "تحذيرات" : "warnings"}
          </span>
        )}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-[11px]">
          <thead>
            <tr className="border-b border-border font-mono text-[10px] uppercase text-ink-3">
              <th className="px-2 py-1.5 text-start font-normal">{isAr ? "الفحص" : "Check"}</th>
              <th className="px-2 py-1.5 text-start font-normal">{isAr ? "النتيجة" : "Result"}</th>
              <th className="px-2 py-1.5 text-start font-normal">{isAr ? "الشدة" : "Severity"}</th>
              <th className="px-2 py-1.5 text-start font-normal">{isAr ? "المقاس" : "Measured"}</th>
              <th className="px-2 py-1.5 text-start font-normal">{isAr ? "المتوقع" : "Expected"}</th>
              <th className="px-2 py-1.5 text-start font-normal">{isAr ? "الرسالة" : "Message"}</th>
            </tr>
          </thead>
          <tbody>
            {report.checks.map((c, i) => (
              <tr key={`${c.name}-${i}`} className="border-b border-border-soft align-top">
                <td className="px-2 py-1 font-mono text-ink">{humanize(c.name)}</td>
                <td className="px-2 py-1">
                  <Chip color={c.passed ? "var(--green)" : SEVERITY_COLOR[c.severity] ?? "var(--red)"}>
                    {c.passed ? (isAr ? "ناجح" : "pass") : isAr ? "فشل" : "fail"}
                  </Chip>
                </td>
                <td className="px-2 py-1 font-mono text-ink-2">{c.severity}</td>
                <td className="px-2 py-1 font-mono text-ink-2">{fmtValue(c.measured, locale)}</td>
                <td className="px-2 py-1 font-mono text-ink-2">{fmtValue(c.expected, locale)}</td>
                <td className="px-2 py-1 text-ink">
                  {c.message}
                  {c.at_s && c.at_s.length > 0 && (
                    <span className="block font-mono text-[10px] text-ink-3">
                      @ {c.at_s.map((t) => fmtSeconds(t, locale)).join(", ")}
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function QcTab({ projectId, locale }: { projectId: string; locale: StudioLocale }) {
  const isAr = locale === "ar";
  const latest = useFilmResource<QcLatestResponse>(`/api/film/${enc(projectId)}/qc`);
  const [file, setFile] = useState("");
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const { reload } = latest;

  useEffect(() => {
    if (!file && latest.data?.renders.length) setFile(latest.data.renders[latest.data.renders.length - 1]);
  }, [latest.data, file]);

  const run = async () => {
    setRunning(true);
    setRunError(null);
    try {
      await filmRequest<QcReport>(`/api/film/${enc(projectId)}/qc`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ file }),
      });
      reload();
    } catch (e) {
      setRunError(e instanceof Error ? e.message : String(e));
    } finally {
      setRunning(false);
    }
  };

  if (latest.loading && !latest.data) return <Loading isAr={isAr} />;
  if (latest.error) return <NeedsFilmArtifacts error={latest.error} isAr={isAr} />;
  const renders = latest.data?.renders ?? [];
  const report = latest.data?.report;

  return (
    <div className="space-y-4">
      <Panel title={isAr ? "فحص الجودة التقني" : "Technical QC of a render"} icon={<FileCheck2 className="h-3.5 w-3.5" />}>
        <div className="flex flex-wrap items-center gap-2">
          <input
            list="film-qc-renders"
            value={file}
            onChange={(e) => setFile(e.target.value)}
            placeholder="renders/final.mp4"
            className="min-w-[260px] flex-1 rounded-md border border-border bg-surface-2 px-2.5 py-1.5 font-mono text-xs text-ink"
          />
          <datalist id="film-qc-renders">
            {renders.map((r) => (
              <option key={r} value={r} />
            ))}
          </datalist>
          <button
            type="button"
            disabled={!file.trim() || running}
            onClick={() => void run()}
            className="inline-flex items-center gap-1.5 rounded-md bg-amber-studio px-3 py-1.5 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
          >
            {running ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileCheck2 className="h-3.5 w-3.5" />}
            {isAr ? "شغّل الفحص" : "Run QC"}
          </button>
        </div>
        <p className="mt-2 text-[11px] text-ink-3">
          {isAr
            ? "يفحص المواصفات وعلو الصوت وذروته والإطارات السوداء والمتجمدة والصمت والوميض. يعمل محلياً ومجاناً، ويقبل الملفات داخل مجلد المشروع فقط."
            : "Checks the spec, loudness and true peak, black and frozen frames, silence and flashes. Local and free; only files inside the project folder."}
        </p>
        {renders.length === 0 && (
          <p className="mt-1 text-[11px] text-ink-3">{isAr ? "لا توجد ملفات فيديو في renders/ بعد." : "No video files in renders/ yet."}</p>
        )}
        {runError && (
          <div className="mt-2">
            <CalmNotice tone="warn" title={isAr ? "تعذّر تشغيل الفحص" : "QC could not run"}>
              <span className="font-mono">{runError}</span>
            </CalmNotice>
          </div>
        )}
      </Panel>

      <Panel title={isAr ? "آخر تقرير جودة" : "Latest QC report"} icon={<ListChecks className="h-3.5 w-3.5" />}>
        {report ? (
          <QcReportView report={report} locale={locale} />
        ) : (
          <p className="text-xs text-ink-3">{isAr ? "لم يُفحص أي ملف بعد." : "No file has been checked yet."}</p>
        )}
      </Panel>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tab: Overview (the simple view: the film at a glance, in plain words)
// ---------------------------------------------------------------------------

const PLAIN_SIZE: Record<string, { en: string; ar: string }> = {
  extreme_wide: { en: "Very wide", ar: "واسعة جداً" },
  wide: { en: "Wide", ar: "واسعة" },
  full: { en: "Full body", ar: "الجسم كاملاً" },
  medium_wide: { en: "Medium wide", ar: "متوسطة واسعة" },
  medium: { en: "Medium", ar: "متوسطة" },
  medium_close_up: { en: "Medium close-up", ar: "متوسطة قريبة" },
  close_up: { en: "Close-up", ar: "قريبة" },
  extreme_close_up: { en: "Extreme close-up", ar: "قريبة جداً" },
  insert: { en: "Detail", ar: "تفصيل" },
  over_the_shoulder: { en: "Over the shoulder", ar: "من فوق الكتف" },
  pov: { en: "Point of view", ar: "من عين الشخصية" },
  two_shot: { en: "Two people", ar: "شخصان" },
  group: { en: "Group", ar: "مجموعة" },
};

const PLAIN_MOVE: Record<string, { en: string; ar: string }> = {
  static: { en: "still camera", ar: "كاميرا ثابتة" },
  rack_focus: { en: "focus shifts", ar: "تنتقل البؤرة" },
  push_in: { en: "moves in", ar: "تقترب" },
  dolly_in: { en: "moves in", ar: "تقترب" },
  zoom_in: { en: "zooms in", ar: "تكبير" },
  pull_out: { en: "moves back", ar: "تبتعد" },
  dolly_out: { en: "moves back", ar: "تبتعد" },
  zoom_out: { en: "zooms out", ar: "تصغير" },
  dolly_zoom: { en: "the room stretches", ar: "تمدد المكان" },
  pan: { en: "turns across", ar: "تلتفّ أفقياً" },
  whip_pan: { en: "whips across", ar: "التفاف سريع" },
  tilt: { en: "tilts", ar: "تميل رأسياً" },
  truck_left: { en: "slides left", ar: "تنزلق يساراً" },
  truck_right: { en: "slides right", ar: "تنزلق يميناً" },
  tracking: { en: "follows", ar: "تتبع" },
  pedestal_up: { en: "rises", ar: "ترتفع" },
  pedestal_down: { en: "lowers", ar: "تنخفض" },
  crane_up: { en: "rises", ar: "ترتفع" },
  crane_down: { en: "lowers", ar: "تنخفض" },
  orbit: { en: "circles", ar: "تدور حول" },
  drone: { en: "from the air", ar: "من الجو" },
  handheld: { en: "handheld", ar: "محمولة باليد" },
  steadicam: { en: "glides", ar: "تنساب" },
  gimbal: { en: "glides", ar: "تنساب" },
};

const PLAIN_DELIVERABLE: Record<string, { en: string; ar: string; hintEn: string; hintAr: string }> = {
  master: {
    en: "full-length masters",
    ar: "نسخ كاملة",
    hintEn: "The complete film, finished at full quality.",
    hintAr: "الفيلم كاملاً بأعلى جودة.",
  },
  cutdown: {
    en: "short versions",
    ar: "نسخ مختصرة",
    hintEn: "Shorter edits of the same film, for quick ads.",
    hintAr: "نسخ أقصر من الفيلم نفسه للإعلانات السريعة.",
  },
  platform_version: {
    en: "versions sized for each platform",
    ar: "نسخ بمقاس كل منصة",
    hintEn: "The film framed to fit each social platform's screen shape.",
    hintAr: "الفيلم مؤطَّراً ليناسب شكل شاشة كل منصة.",
  },
  still: {
    en: "stills",
    ar: "صور ثابتة",
    hintEn: "Single pictures from the film, for posts and thumbnails.",
    hintAr: "صور مفردة من الفيلم للمنشورات والصور المصغّرة.",
  },
};

/** Plain words for each choice the office says is waiting on the owner (matched on the start of its name). */
const FRIENDLY_CHOICE: Array<{ match: string; en: string; ar: string; whyEn: string; whyAr: string }> = [
  {
    match: "image generation",
    en: "Choose who draws the pictures",
    ar: "اختر من يرسم الصور",
    whyEn: "You pick the image tool before the first picture is drawn.",
    whyAr: "تختار أداة الصور قبل رسم أول صورة.",
  },
  {
    match: "video generation",
    en: "Choose who films the shots",
    ar: "اختر من يصوّر اللقطات",
    whyEn: "Each paid shot waits for your yes, and you see its price first.",
    whyAr: "كل لقطة مدفوعة تنتظر موافقتك، وترى سعرها أولاً.",
  },
  {
    match: "voice",
    en: "Choose the voice",
    ar: "اختر الصوت",
    whyEn: "The voice is part of casting, so the choice is yours.",
    whyAr: "الصوت جزء من اختيار الممثلين، فالقرار لك.",
  },
  {
    match: "music",
    en: "Choose the music",
    ar: "اختر الموسيقى",
    whyEn: "Free music is tried first. Paid music only if you want it.",
    whyAr: "تُجرَّب الموسيقى المجانية أولاً، والمدفوعة فقط إن أردتها.",
  },
  {
    match: "dual provider",
    en: "Share the shots between Flow and Runway",
    ar: "وزّع اللقطات بين Flow وRunway",
    whyEn: "Your AI films use Google Flow and Runway together.",
    whyAr: "أفلامك بالذكاء الاصطناعي تستخدم Google Flow وRunway معاً.",
  },
  {
    match: "face gate",
    en: "Choose how faces are checked",
    ar: "اختر طريقة فحص الوجوه",
    whyEn: "Every picture with a person is checked so faces look natural. The check on this computer is free.",
    whyAr: "كل صورة فيها شخص تُفحص ليبدو الوجه طبيعياً. الفحص على هذا الجهاز مجاني.",
  },
];

const ASPECT_WORDS: Record<string, { en: string; ar: string }> = {
  "16:9": { en: "wide screen", ar: "شاشة عريضة" },
  "21:9": { en: "cinema wide", ar: "سينمائي عريض" },
  "9:16": { en: "tall, for phones", ar: "طولي للجوال" },
  "1:1": { en: "square", ar: "مربع" },
  "4:5": { en: "portrait", ar: "عمودي" },
};

function plainShot(shot: ResolvedShot, isAr: boolean): string {
  const cam = (shot.camera ?? {}) as Json;
  const size = String(cam.shot_size ?? "");
  const move = String(((cam.movement ?? {}) as Json).type ?? "static");
  const s = PLAIN_SIZE[size] ? (isAr ? PLAIN_SIZE[size].ar : PLAIN_SIZE[size].en) : humanize(size);
  const m = PLAIN_MOVE[move] ? (isAr ? PLAIN_MOVE[move].ar : PLAIN_MOVE[move].en) : humanize(move);
  return [s, m].filter(Boolean).join(" · ");
}

function StatusCard({
  label,
  value,
  sub,
  tone,
  hint,
  onClick,
}: {
  label: string;
  value: string;
  sub?: React.ReactNode;
  tone?: "good" | "bad" | "plain";
  hint?: React.ReactNode;
  onClick?: () => void;
}) {
  const color = tone === "good" ? "var(--green)" : tone === "bad" ? "var(--red)" : undefined;
  const body = (
    <>
      <div className="flex w-full items-center justify-between gap-2 text-xs font-medium text-ink-3">
        <span className="flex items-center gap-1.5">
          {label}
          {hint && <Info className="h-3.5 w-3.5 text-ink-3 transition-colors group-hover:text-amber-studio" />}
        </span>
        {onClick && (
          <ArrowRight className="h-3.5 w-3.5 text-amber-studio opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100 rtl:rotate-180" />
        )}
      </div>
      <div className="mt-1.5 text-lg font-semibold leading-snug text-ink" style={color ? { color } : undefined}>
        {value}
      </div>
      {sub && <div className="mt-1 text-xs text-ink-2">{sub}</div>}
    </>
  );
  const card = onClick ? (
    <button
      type="button"
      onClick={onClick}
      data-overview-card={label}
      className="group flex h-full w-full flex-col rounded-xl border border-border bg-surface p-4 text-start transition duration-150 hover:-translate-y-0.5 hover:border-amber-studio hover:bg-surface-2 hover:shadow-console focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-studio"
    >
      {body}
    </button>
  ) : (
    <div className="group h-full rounded-xl border border-border bg-surface p-4" data-overview-card={label}>
      {body}
    </div>
  );
  return hint ? (
    <Hint block className="h-full" text={hint}>
      {card}
    </Hint>
  ) : (
    card
  );
}

function OverviewTab({
  projectId,
  locale,
  onOpen,
}: {
  projectId: string;
  locale: StudioLocale;
  onOpen: (tab: DeskTab, shotId?: string) => void;
}) {
  const isAr = locale === "ar";
  const base = `/api/film/${enc(projectId)}`;
  const bible = useFilmResource<{ bible: Json }>(`${base}/bible`);
  const resolved = useFilmResource<ResolveResponse & { storyboard?: Record<string, string> }>(`${base}/resolve`);
  const office = useFilmResource<OfficeResponse>(`${base}/office`);
  const continuity = useFilmResource<ContinuityReport>(`${base}/continuity`);
  const deliverables = useFilmResource<DeliverablesResponse>(`${base}/deliverables`);
  const animatic = useFilmResource<AnimaticResponse>(`${base}/animatic`);
  const [rendering, setRendering] = useState(false);
  const [renderError, setRenderError] = useState<string | null>(null);
  const [video, setVideo] = useState<AnimaticResponse["video"]>(null);
  const waitingRef = useRef<HTMLDivElement>(null);
  const [flashWaiting, setFlashWaiting] = useState(false);

  useEffect(() => {
    if (!flashWaiting) return;
    const t = window.setTimeout(() => setFlashWaiting(false), 2400);
    return () => window.clearTimeout(t);
  }, [flashWaiting]);

  if (resolved.loading && !resolved.data) return <Loading isAr={isAr} />;
  if (resolved.error) return <NeedsFilmArtifacts error={resolved.error} isAr={isAr} />;
  if (!resolved.data) return null;

  const b = bible.data?.bible ?? {};
  const story = (b.story ?? {}) as Json;
  const look = (b.look ?? {}) as Json;
  const shots = resolved.data.shots;
  const summary = resolved.data.summary;
  const frames = { ...(resolved.data.keyframes ?? {}), ...(resolved.data.storyboard ?? {}) };
  const drawn = shots.filter((s) => frames[s.id]).length;
  const aspect = look.aspect_ratio ? String(look.aspect_ratio) : "";
  const aspectWords = ASPECT_WORDS[aspect];

  const totals = office.data?.budget.totals;
  const ceiling = office.data?.budget.ceiling ?? {};
  const within = office.data?.budget.within_ceiling;
  const money = totals
    ? [
        totals.flow_credits ? `${fmtCredits(totals.flow_credits, locale)} ${isAr ? "رصيد Flow" : "Flow credits"}` : "",
        totals.runway_credits ? `${fmtCredits(totals.runway_credits, locale)} ${isAr ? "رصيد Runway" : "Runway credits"}` : "",
      ]
        .filter(Boolean)
        .join(" + ") || (isAr ? "مجاني" : "Free")
    : "—";
  const limits = [
    typeof ceiling.flow_credits === "number" ? `${fmtCredits(ceiling.flow_credits, locale)} Flow` : "",
    typeof ceiling.runway_credits === "number" ? `${fmtCredits(ceiling.runway_credits, locale)} Runway` : "",
  ]
    .filter(Boolean)
    .join(", ");

  const report = continuity.data;
  const toLook = (report?.metadata?.warnings ?? 0) + (report?.metadata?.blockers ?? 0);
  const waiting = office.data?.elections_needed ?? [];
  const counts = deliverables.data?.counts ?? {};
  const shownVideo = video ?? animatic.data?.video ?? null;

  const makeAnimatic = async () => {
    setRendering(true);
    setRenderError(null);
    try {
      const d = await filmRequest<AnimaticResponse>(`${base}/animatic`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      setVideo(d.video);
    } catch (e) {
      setRenderError(e instanceof Error ? e.message : String(e));
    } finally {
      setRendering(false);
    }
  };

  const animaticHint = shownVideo
    ? isAr
      ? "يصنع أنيماتيك جديداً من أحدث الرسومات. القديم يبقى محفوظاً."
      : "Makes a fresh animatic from the latest drawings. The old one is kept."
    : isAr
      ? "يعرض قصتك المصوّرة بتوقيت كل لقطة الحقيقي لتشعر بالإيقاع. مجاني، لا يُستخدم أي رصيد."
      : "Plays your storyboard with each shot's real timing, so you can feel the pace. Free: no credits are used.";

  const next = !shownVideo
    ? {
        title: isAr ? "ابدأ من هنا: شاهد إيقاع فيلمك" : "Start here: watch your film's pace",
        body: isAr
          ? "اصنع الأنيماتيك، وهو لقطاتك معروضة بتوقيتها الحقيقي. مجاني ويستغرق لحظات."
          : "Make the animatic: your shots played at their real timing. It's free and only takes a moment.",
        action: isAr ? "اصنع الأنيماتيك" : "Make the animatic",
        hint: animaticHint,
        run: () => void makeAnimatic(),
      }
    : waiting.length > 0
      ? {
          title: isAr ? "التالي: بعض الخيارات لك" : "Next: a few choices for you",
          body: isAr
            ? "انظر ما ينتظر قرارك في الأسفل. لا يُدفع شيء قبل موافقتك."
            : "Have a look at what's waiting on you below. Nothing is paid for until you say yes.",
          action: isAr ? "أرني" : "Show me",
          hint: isAr ? "ينقلك إلى قائمة الخيارات التي تنتظر قرارك." : "Takes you to the list of choices waiting on you.",
          run: () => {
            waitingRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
            setFlashWaiting(true);
          },
        }
      : {
          title: isAr ? "كل شيء جاهز" : "You're all set",
          body: isAr ? "شاهد كل نسخة ستحصل عليها." : "Have a look at every version you'll get.",
          action: isAr ? "شاهد كل النسخ" : "See every version",
          hint: isAr ? "يفتح قائمة كل الملفات التي ستستلمها." : "Opens the list of every file you'll receive.",
          run: () => onOpen("deliverables"),
        };

  const buttonClass =
    "inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-sm font-medium transition duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-studio disabled:cursor-wait disabled:opacity-60";
  const primaryButton = `${buttonClass} bg-amber-studio text-black shadow-sm hover:-translate-y-0.5 hover:shadow-console hover:brightness-110`;
  const quietButton = `${buttonClass} border border-border bg-surface-2 text-ink hover:border-amber-studio hover:bg-amber-dim`;

  return (
    <div className="space-y-5" data-film-overview>
      <section className="rounded-xl border border-border bg-surface p-5">
        <div className="flex items-center gap-1.5 text-sm text-amber-studio">
          <Sparkles className="h-4 w-4" />
          {isAr ? "هذا فيلمك" : "Here's your film"}
        </div>
        <h2 className="mt-1 text-2xl font-semibold tracking-tight text-ink">{String(b.title ?? projectId)}</h2>
        {typeof story.logline === "string" && <p className="mt-2 max-w-3xl text-base leading-relaxed text-ink-2">{story.logline}</p>}
        {typeof story.cta === "string" && (
          <p className="mt-2 text-sm text-ink-3">
            {isAr ? "ينتهي بالدعوة: " : "It ends by inviting people to: "}
            <span className="text-ink">{story.cta}</span>
          </p>
        )}
      </section>

      <section
        className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-studio bg-amber-dim p-4"
        data-film-next
      >
        <div className="min-w-0">
          <div className="text-base font-semibold text-ink">{next.title}</div>
          <p className="mt-0.5 text-sm text-ink-2">{next.body}</p>
        </div>
        <Hint text={next.hint}>
          <button type="button" onClick={next.run} disabled={rendering} className={primaryButton} data-film-next-action>
            {rendering ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowRight className="h-4 w-4 rtl:rotate-180" />}
            {rendering ? (isAr ? "جارٍ الإعداد..." : "Making it...") : next.action}
          </button>
        </Hint>
      </section>

      <section className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <StatusCard
          label={isAr ? "مدة الفيلم" : "How long it runs"}
          value={`${fmtNum(summary.total_duration_s, locale, 1)} ${isAr ? "ثانية" : "seconds"}`}
          sub={`${formatNumber(summary.shots, locale)} ${isAr ? "لقطات" : "shots"}${aspect ? ` · ${aspect}${aspectWords ? ` (${isAr ? aspectWords.ar : aspectWords.en})` : ""}` : ""}`}
          hint={
            isAr
              ? "المدة الكاملة للفيلم، مجموع كل اللقطات. اضغط لرؤية كل لقطة."
              : "The full running time, added up from every shot. Click to see each shot."
          }
          onClick={() => onOpen("shots")}
        />
        <StatusCard
          label={isAr ? "التكلفة المتوقعة" : "What it will cost"}
          value={money}
          tone={within === undefined ? "plain" : within ? "good" : "bad"}
          sub={
            within === undefined
              ? isAr
                ? "جارٍ الحساب..."
                : "Working it out..."
              : `${within ? (isAr ? "ضمن الميزانية" : "Within budget") : isAr ? "فوق الميزانية" : "Over budget"}${limits ? ` (${isAr ? "الحد" : "limit"}: ${limits})` : ""}. ${isAr ? "لا يُصرف شيء قبل موافقتك." : "Nothing is spent before you say yes."}`
          }
          hint={
            isAr
              ? "ما ستستهلكه اللقطات إن وافقت عليها كلها. هذه خطة، ولم يُصرف شيء. اضغط لرؤية الميزانية بنداً بنداً."
              : "What the shots would use if you approve them all. It's a plan: nothing has been spent. Click for the budget line by line."
          }
          onClick={() => onOpen("office")}
        />
        <StatusCard
          label={isAr ? "هل اللقطات متناسقة؟" : "Do the shots match?"}
          value={
            !report
              ? "—"
              : report.passed
                ? isAr
                  ? "نعم، كلها متناسقة"
                  : "Yes, all consistent"
                : isAr
                  ? "شيء يحتاج إصلاحاً"
                  : "Something needs fixing"
          }
          tone={!report ? "plain" : report.passed ? "good" : "bad"}
          sub={
            report
              ? toLook
                ? `${formatNumber(toLook, locale)} ${isAr ? "ملاحظات صغيرة تستحق النظر" : toLook === 1 ? "small note worth a look" : "small notes worth a look"}`
                : isAr
                  ? "لا ملاحظات"
                  : "No notes at all"
              : undefined
          }
          hint={
            isAr
              ? "يتأكد Monebod من أن الأشخاص والملابس والأدوات والإضاءة تبقى نفسها من لقطة لأخرى. اضغط لقراءة الملاحظات."
              : "Monebod checks that people, clothes, props and light stay the same from shot to shot. Click to read the notes."
          }
          onClick={() => onOpen("shots")}
        />
      </section>

      <Panel
        title={isAr ? "فيلمك لقطة لقطة" : "Your film, shot by shot"}
        icon={<Clapperboard className="h-3.5 w-3.5" />}
        hint={
          isAr
            ? "كل بطاقة لقطة واحدة، بترتيب عرضها. مرّر المؤشر لملخص سريع، واضغط لرؤية كل التفاصيل."
            : "Each card is one shot, in the order they play. Hover for a quick summary, click to see every detail."
        }
        right={
          <Hint text={isAr ? "عدد اللقطات التي رُسمت لها صورة حتى الآن." : "How many shots have a storyboard drawing so far."}>
            <span tabIndex={0} className="cursor-help rounded text-xs text-ink-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-studio">
              {isAr
                ? `${formatNumber(drawn, locale)} من ${formatNumber(shots.length, locale)} مرسومة`
                : `${formatNumber(drawn, locale)} of ${formatNumber(shots.length, locale)} drawn`}
            </span>
          </Hint>
        }
      >
        <ol className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {shots.map((shot, i) => {
            const url = frames[shot.id];
            const n = formatNumber(i + 1, locale);
            const secs = `${fmtNum(shot.duration_s ?? 0, locale, 1)} ${isAr ? "ث" : "s"}`;
            return (
              <li key={shot.id}>
                <Hint
                  block
                  className="h-full"
                  text={
                    <>
                      <span className="block font-semibold">
                        {isAr ? `اللقطة ${n}` : `Shot ${n}`} · {secs}
                      </span>
                      <span className="block">{plainShot(shot, isAr)}</span>
                      {!url && (
                        <span className="mt-1 block text-ink-2">
                          {isAr ? "لم تُرسم بعد؛ ستظهر صورتها هنا بعد رسمها." : "Not drawn yet: its picture shows here once it's drawn."}
                        </span>
                      )}
                      <span className="mt-1 block text-amber-studio">
                        {isAr ? "اضغط لرؤية كل تفاصيل هذه اللقطة." : "Click to see every detail of this shot."}
                      </span>
                    </>
                  }
                >
                  <button
                    type="button"
                    onClick={() => onOpen("shots", shot.id)}
                    data-film-shot={shot.id}
                    className="group flex h-full w-full flex-col overflow-hidden rounded-xl border border-border bg-surface-2 text-start transition duration-150 hover:-translate-y-0.5 hover:border-amber-studio hover:shadow-console focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-studio"
                  >
                    <div className="relative aspect-video w-full bg-black/40">
                      {url ? (
                        <img
                          src={url}
                          alt={shot.description ?? shot.id}
                          className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                          loading="lazy"
                        />
                      ) : (
                        <div className="flex h-full w-full flex-col items-center justify-center gap-1 text-ink-3">
                          <span className="text-3xl font-semibold text-ink-2 transition-colors group-hover:text-amber-studio">{n}</span>
                          <span className="text-[11px]">{isAr ? "لم تُرسم بعد" : "not drawn yet"}</span>
                        </div>
                      )}
                      <span className="absolute start-2 top-2 rounded bg-black/70 px-1.5 py-0.5 font-mono text-[10px] text-white">
                        {n} · {secs}
                      </span>
                      <span className="pointer-events-none absolute bottom-2 end-2 inline-flex items-center gap-1 rounded-full bg-amber-studio px-2.5 py-1 text-[11px] font-medium text-black opacity-0 transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:opacity-100">
                        {isAr ? "شاهد التفاصيل" : "See details"}
                        <ArrowRight className="h-3 w-3 rtl:rotate-180" />
                      </span>
                    </div>
                    <div className="space-y-1 p-3">
                      <div className="text-[11px] text-amber-studio">{plainShot(shot, isAr)}</div>
                      <p className="line-clamp-2 text-sm leading-snug text-ink">{shot.description}</p>
                    </div>
                  </button>
                </Hint>
              </li>
            );
          })}
        </ol>
      </Panel>

      <Panel
        title={isAr ? "الأنيماتيك: معاينة سريعة" : "Animatic: a quick preview"}
        icon={<Clapperboard className="h-3.5 w-3.5" />}
        hint={
          isAr
            ? "نسخة أولية مصنوعة من رسومات القصة المصوّرة. تُظهر التوقيت، لا الشكل النهائي."
            : "A rough cut made from the storyboard drawings. It shows the timing, not the final look."
        }
        right={
          <Hint text={animaticHint}>
            <button
              type="button"
              onClick={() => void makeAnimatic()}
              disabled={rendering}
              data-film-make-animatic
              className={shownVideo ? quietButton : primaryButton}
            >
              {rendering ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
              {rendering
                ? isAr
                  ? "جارٍ الإعداد..."
                  : "Making it..."
                : shownVideo
                  ? isAr
                    ? "أعد صنعه"
                    : "Make it again"
                  : isAr
                    ? "اصنع الأنيماتيك (مجاناً)"
                    : "Make the animatic (free)"}
            </button>
          </Hint>
        }
      >
        <p className="mb-3 text-sm text-ink-2">
          {isAr
            ? "معاينة سريعة لفيلمك من القصة المصوّرة بتوقيته الحقيقي، لتحكم على الإيقاع قبل صرف أي رصيد."
            : "A quick preview of your film from the storyboard, at its real timing, so you can judge the pace before any credit is spent."}
        </p>
        {shownVideo ? (
          <video
            key={shownVideo.url}
            src={shownVideo.url}
            controls
            preload="auto"
            className="aspect-video w-full max-w-3xl rounded-lg border border-border bg-black"
          />
        ) : (
          <button
            type="button"
            onClick={() => void makeAnimatic()}
            disabled={rendering}
            className="flex aspect-video w-full max-w-3xl flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-border bg-surface-2 text-ink-3 transition-colors hover:border-amber-studio hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-studio disabled:cursor-wait"
          >
            {rendering ? <Loader2 className="h-6 w-6 animate-spin text-amber-studio" /> : <Clapperboard className="h-6 w-6" />}
            <span className="text-sm">
              {rendering
                ? isAr
                  ? "جارٍ صنع الأنيماتيك..."
                  : "Making your animatic..."
                : isAr
                  ? "لم يُصنع بعد. اضغط هنا لصنعه مجاناً."
                  : "Not made yet. Click here to make it, for free."}
            </span>
          </button>
        )}
        {renderError && (
          <div className="mt-2">
            <CalmNotice tone="warn" title={isAr ? "تعذّر صنع الأنيماتيك" : "The animatic could not be made"}>
              <span className="font-mono">{renderError}</span>
            </CalmNotice>
          </div>
        )}
      </Panel>

      <section className="grid grid-cols-1 gap-3 lg:grid-cols-2">
        <div ref={waitingRef} className={`rounded-xl transition-shadow duration-300 ${flashWaiting ? "ring-2 ring-amber-studio" : ""}`}>
          <Panel
            className="h-full"
            title={isAr ? "ينتظر قرارك" : "Waiting on you"}
            icon={<ListChecks className="h-3.5 w-3.5" />}
            hint={
              isAr
                ? "خيارات لا يتخذها غيرك، مثل الأداة المدفوعة التي تُستخدم. لا يُدفع شيء قبل إجابتك."
                : "Choices only you can make, like which paid tool to use. Nothing is paid for until you answer."
            }
          >
            {office.loading && !office.data ? (
              <Loading isAr={isAr} />
            ) : waiting.length === 0 ? (
              <p className="flex items-center gap-2 text-sm text-ink-2">
                <CheckCircle2 className="h-4 w-4 text-signal-green" />
                {isAr ? "لا شيء ينتظرك الآن." : "Nothing is waiting on you right now."}
              </p>
            ) : (
              <ul className="space-y-1">
                {waiting.map((w, i) => {
                  const friendly = FRIENDLY_CHOICE.find((f) => w.capability.toLowerCase().startsWith(f.match));
                  const name = friendly
                    ? isAr
                      ? friendly.ar
                      : friendly.en
                    : w.capability.charAt(0).toUpperCase() + w.capability.slice(1);
                  const why = friendly ? (isAr ? friendly.whyAr : friendly.whyEn) : w.why;
                  const options = w.options ?? [];
                  return (
                    <li key={i}>
                      <Hint
                        block
                        text={
                          <>
                            {!isAr && w.why && <span className="block">{w.why.charAt(0).toUpperCase() + w.why.slice(1)}.</span>}
                            {!isAr && options.length > 0 && <span className="mt-1 block">Options: {options.join(" or ")}.</span>}
                            <span className="mt-1 block text-amber-studio">
                              {isAr
                                ? "سيسألك Monebod عن هذا قبل أن يصنع أي شيء، وسترى الخيارات وأسعارها حينها."
                                : "Monebod will ask you about this before it makes anything, and you'll see the options and their prices then."}
                            </span>
                          </>
                        }
                      >
                        <div
                          tabIndex={0}
                          className="flex cursor-help gap-2 rounded-lg px-2 py-1.5 text-sm transition-colors hover:bg-surface-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-studio"
                        >
                          <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-studio" />
                          <span>
                            <span className="font-medium text-ink">{name}</span>
                            {w.shots.length > 0 && (
                              <span className="text-ink-3">
                                {" "}
                                · {formatNumber(w.shots.length, locale)} {isAr ? "لقطات" : w.shots.length === 1 ? "shot" : "shots"}
                              </span>
                            )}
                            <span className="block text-xs text-ink-2">{why}</span>
                          </span>
                        </div>
                      </Hint>
                    </li>
                  );
                })}
              </ul>
            )}
          </Panel>
        </div>

        <Panel
          title={isAr ? "ما ستحصل عليه" : "What you'll get"}
          icon={<Package className="h-3.5 w-3.5" />}
          hint={
            isAr
              ? "الملفات النهائية التي تسلّمها هذه الحملة بعد صنعها. اضغط أي سطر لرؤية كل النسخ."
              : "The finished files this campaign delivers once it's made. Click any line to see every version."
          }
        >
          {deliverables.loading && !deliverables.data ? (
            <Loading isAr={isAr} />
          ) : Object.keys(counts).length === 0 ? (
            <p className="text-sm text-ink-3">{isAr ? "لا توجد خطة تسليمات بعد." : "No deliverables plan yet."}</p>
          ) : (
            <ul className="space-y-1">
              {Object.entries(PLAIN_DELIVERABLE)
                .filter(([k]) => (counts[k] ?? 0) > 0)
                .map(([k, words]) => (
                  <li key={k}>
                    <Hint block text={isAr ? words.hintAr : words.hintEn}>
                      <button
                        type="button"
                        onClick={() => onOpen("deliverables")}
                        className="group flex w-full items-baseline gap-2 rounded-lg px-2 py-1.5 text-start text-sm transition-colors hover:bg-surface-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-studio"
                      >
                        <span className="min-w-[2.5rem] text-end text-xl font-semibold tabular-nums text-ink">{formatNumber(counts[k], locale)}</span>
                        <span className="text-ink-2 group-hover:text-ink">{isAr ? words.ar : words.en}</span>
                        <ArrowRight className="ms-auto h-3.5 w-3.5 self-center text-amber-studio opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100 rtl:rotate-180" />
                      </button>
                    </Hint>
                  </li>
                ))}
            </ul>
          )}
        </Panel>
      </section>

      <section className="flex flex-wrap gap-2">
        {(
          [
            [
              "shots",
              isAr ? "كل تفاصيل اللقطات" : "Every shot detail",
              isAr ? "يفتح لوحة اللقطات: الكاميرا والإضاءة والصوت لكل لقطة." : "Opens the Shot Board: camera, light and sound for every shot.",
            ],
            [
              "office",
              isAr ? "الميزانية وأيام التصوير" : "Budget and shoot days",
              isAr ? "يفتح مكتب الإنتاج: الميزانية بنداً بنداً وخطة أيام التصوير." : "Opens the Office: the budget line by line and the shoot-day plan.",
            ],
            [
              "deliverables",
              isAr ? "كل النسخ" : "Every version",
              isAr ? "يفتح التسليمات: كل ملف ستستلمه، حسب المنصة والمقاس." : "Opens Deliverables: every file you'll receive, by platform and size.",
            ],
            [
              "company",
              isAr ? "فريق العمل" : "The crew",
              isAr ? "يفتح الشركة: الأقسام التي تصنع فيلمك." : "Opens the Company: the departments that make your film.",
            ],
          ] as Array<[DeskTab, string, string]>
        ).map(([id, label, hint]) => (
          <Hint key={id} text={hint}>
            <button type="button" onClick={() => onOpen(id)} data-film-open={id} className={`group ${quietButton}`}>
              {label}
              <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5 rtl:rotate-180 rtl:group-hover:-translate-x-0.5" />
            </button>
          </Hint>
        ))}
      </section>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Desk shell
// ---------------------------------------------------------------------------

const TABS: ReadonlyArray<{
  id: DeskTab;
  en: string;
  ar: string;
  icon: React.ReactNode;
  needsProject: boolean;
  hintEn: string;
  hintAr: string;
}> = [
  { id: "overview", en: "Overview", ar: "نظرة عامة", icon: <Eye className="h-3.5 w-3.5" />, needsProject: true,
    hintEn: "Your whole film at a glance, in plain words.", hintAr: "فيلمك كله في نظرة واحدة، بكلمات بسيطة." },
  { id: "company", en: "Company", ar: "الشركة", icon: <Building2 className="h-3.5 w-3.5" />, needsProject: false,
    hintEn: "The crew: every department and what each one does for your film.", hintAr: "فريق العمل: كل قسم وما يقدّمه لفيلمك." },
  { id: "bible", en: "Bible", ar: "الدليل", icon: <BookOpen className="h-3.5 w-3.5" />, needsProject: true,
    hintEn: "The film's guide book: story, look, cast, places and sound.", hintAr: "مرجع الفيلم: القصة والشكل والممثلون والأماكن والصوت." },
  { id: "shots", en: "Shot Board", ar: "لوحة اللقطات", icon: <Clapperboard className="h-3.5 w-3.5" />, needsProject: true,
    hintEn: "Every detail of every shot, and the checks that the shots match.", hintAr: "كل تفاصيل كل لقطة، وفحص تناسق اللقطات." },
  { id: "office", en: "Office", ar: "مكتب الإنتاج", icon: <Coins className="h-3.5 w-3.5" />, needsProject: true,
    hintEn: "Budget line by line, shoot days and call sheets.", hintAr: "الميزانية بنداً بنداً، وأيام التصوير وجداول الحضور." },
  { id: "deliverables", en: "Deliverables", ar: "التسليمات", icon: <Package className="h-3.5 w-3.5" />, needsProject: true,
    hintEn: "Every version you'll get, sized for each platform.", hintAr: "كل نسخة ستحصل عليها، بمقاس كل منصة." },
  { id: "qc", en: "QC", ar: "الجودة", icon: <FileCheck2 className="h-3.5 w-3.5" />, needsProject: true,
    hintEn: "Final quality checks on the finished videos.", hintAr: "فحوص الجودة النهائية على الفيديوهات الجاهزة." },
];

function readInitialTab(): DeskTab {
  if (typeof window === "undefined") return "overview";
  const t = new URLSearchParams(window.location.search).get("film_tab");
  return TABS.some((x) => x.id === t) ? (t as DeskTab) : "overview";
}

export function FilmCompanyDesk() {
  const { locale, projects, activeProjectId } = useStudioStore();
  const isAr = locale === "ar";
  const [tab, setTab] = useState<DeskTab>(readInitialTab);
  const [focusShot, setFocusShot] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const openTab = (next: DeskTab, shotId?: string) => {
    setFocusShot(shotId ?? null);
    setTab(next);
  };
  const projectId = activeProjectId;
  const current = TABS.find((x) => x.id === tab) ?? TABS[0];
  const knownProject = projects.find((p) => p.project_id === projectId);

  return (
    <div dir={isAr ? "rtl" : "ltr"} lang={isAr ? "ar-KW" : "en"} className="space-y-4">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.2em] text-amber-studio">
            <Clapperboard className="h-3.5 w-3.5" />
            <span>{isAr ? "فيلم الحملة كشركة إنتاج" : "CAMPAIGN FILM · PRODUCTION COMPANY"}</span>
          </div>
          <h1 className="mt-1 font-display text-2xl font-medium tracking-tight text-ink sm:text-3xl">
            {isAr ? "شركة الإنتاج" : "Film Company"}
          </h1>
          <p className="mt-1 max-w-3xl text-sm text-ink-2">
            {isAr
              ? "فيلم حملتك، مُخطَّط كما تفعل شركة إنتاج حقيقية: شاهد كل لقطة وتكلفتها وما ينتظر قرارك. لا يُدفع شيء قبل موافقتك."
              : "Your campaign film, planned the way a real production company would: see every shot, what it costs and what's waiting on you. Nothing is paid for until you say yes."}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Hint text={isAr ? "اختر الفيلم الذي تريد رؤيته." : "Pick which film to look at."}>
          <select
            aria-label={isAr ? "المشروع" : "Project"}
            value={projectId ?? ""}
            onChange={(e) => studioActions.setWorkbench("film-company", e.target.value || null)}
            className="max-w-[320px] rounded-md border border-border bg-surface-2 px-3 py-1.5 font-mono text-xs text-ink"
          >
            <option value="">{isAr ? "اختر مشروعاً..." : "Choose a project..."}</option>
            {projectId && !knownProject && <option value={projectId}>{projectId}</option>}
            {projects.map((p) => (
              <option key={p.project_id} value={p.project_id}>
                {p.title} · {p.pipeline_type}
              </option>
            ))}
          </select>
          </Hint>
          <Hint text={isAr ? "أعد قراءة أحدث نسخة من خطة الفيلم." : "Load the latest version of the film's plan."}>
            <button
              type="button"
              onClick={() => setRefreshKey((k) => k + 1)}
              className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-2 px-2.5 py-1.5 font-mono text-[11px] text-ink-2 transition-colors hover:border-amber-studio hover:bg-amber-dim hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-studio"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              {isAr ? "تحديث" : "Refresh"}
            </button>
          </Hint>
        </div>
      </section>

      <nav
        aria-label={isAr ? "أقسام شركة الإنتاج" : "Film Company tabs"}
        className="flex items-center gap-1 overflow-x-auto rounded-lg border border-border bg-surface p-1"
      >
        {TABS.map((t) => {
          const active = t.id === tab;
          return (
            <Hint key={t.id} className="shrink-0" text={isAr ? t.hintAr : t.hintEn}>
              <button
                type="button"
                role="tab"
                aria-selected={active}
                data-film-tab={t.id}
                onClick={() => openTab(t.id)}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-mono text-[11px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-studio ${
                  active ? "bg-amber-dim font-medium text-amber-studio" : "text-ink-2 hover:bg-surface-2 hover:text-ink"
                }`}
              >
                {t.icon}
                {isAr ? t.ar : t.en}
              </button>
            </Hint>
          );
        })}
      </nav>

      <div key={`${projectId ?? "none"}-${refreshKey}`}>
        {current.needsProject && !projectId ? (
          <ChooseProject isAr={isAr} />
        ) : tab === "overview" ? (
          <OverviewTab projectId={projectId as string} locale={locale} onOpen={openTab} />
        ) : tab === "company" ? (
          <CompanyTab locale={locale} />
        ) : tab === "bible" ? (
          <BibleTab projectId={projectId as string} locale={locale} />
        ) : tab === "shots" ? (
          <ShotBoardTab projectId={projectId as string} locale={locale} focusShot={focusShot} />
        ) : tab === "office" ? (
          <OfficeTab projectId={projectId as string} locale={locale} />
        ) : tab === "deliverables" ? (
          <DeliverablesTab projectId={projectId as string} locale={locale} />
        ) : (
          <QcTab projectId={projectId as string} locale={locale} />
        )}
      </div>
    </div>
  );
}

export default FilmCompanyDesk;
