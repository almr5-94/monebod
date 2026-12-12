import React, { useMemo, useState } from "react";
import { useStudioStore } from "../store/studioStore";
import { runWorkbenchTool, uploadWorkbenchFile } from "../utils/workbenchClient";
import { AnimatePresence, motion } from "motion/react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Columns,
  Film,
  Grid,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  ZoomIn,
  X,
} from "lucide-react";

export interface WorkbenchViewProps {
  projectId?: string;
  boardState?: Record<string, unknown> | null;
  locale?: "en" | "ar";
  onArtifactSaved?: (toolName: string, data: unknown) => void;
  className?: string;
}

type DeskTab = "flipbook" | "carousel" | "contact_sheet" | "critique";
type SpreadDir = "ltr" | "rtl";
type CarouselPlatform = "instagram" | "linkedin" | "x";

interface SpreadPage {
  pageNum: number;
  titleEn: string;
  titleAr: string;
  captionEn: string;
  captionAr: string;
  eyebrow: string;
  tone: string;
  accent: string;
  kind: "archive" | "contemporary" | "still_life" | "cover";
  imageUrl: string;
}

interface SpreadPair {
  id: string;
  label: string;
  left: SpreadPage;
  right: SpreadPage;
}

interface AntiAiGate {
  code: "AP-1" | "AP-2" | "AP-3" | "AP-4" | "AP-5" | "AP-6" | "AP-7";
  name: string;
  detail: string;
  status: "pass" | "warn" | "fail";
  page: number;
  overrideReason: string;
}

interface RubricCriterion {
  key:
    | "restraint"
    | "one_idea"
    | "craft"
    | "cohesion"
    | "archive_dialogue"
    | "voice"
    | "typography"
    | "originality"
    | "arabic_edition";
  label: string;
  sendBackTo: string;
  claudeScore: number;
  localScore: number;
  evidence: string;
}

interface ContactTile {
  index: number;
  timecode: string;
  luma: number;
  contrast: number;
  occlusionClear: boolean;
  status: "pass" | "warn";
  note: string;
}

const ARABIC_DIGITS_RE = /[\u0660-\u0669\u06F0-\u06F9]/g;

function toLatinDigits(value: string): string {
  return value.replace(ARABIC_DIGITS_RE, (ch) => {
    const code = ch.charCodeAt(0);
    if (code >= 0x0660 && code <= 0x0669) return String(code - 0x0660);
    if (code >= 0x06f0 && code <= 0x06f9) return String(code - 0x06f0);
    return ch;
  });
}

function fmtNum(n: number, locale: "en" | "ar", maxFractionDigits = 0): string {
  const tag = locale === "ar" ? "ar-KW-u-nu-latn" : "en-US";
  return toLatinDigits(
    new Intl.NumberFormat(tag, {
      useGrouping: false,
      maximumFractionDigits: maxFractionDigits,
    }).format(n)
  );
}

async function postWorkbench(
  toolName: string,
  projectId: string,
  payload: Record<string, unknown>
): Promise<Record<string, unknown>> {
  const res = await runWorkbenchTool(toolName, projectId, payload);
  return { ...res.data, artifact_urls: res.artifact_urls, url_map: res.url_map, primary_url: res.primary_url };
}

const SAMPLE_SPREADS: SpreadPair[] = [
  {
    id: "editorial",
    label: "Editorial Smoke · Pages 01 - 02",
    left: {
      pageNum: 1,
      eyebrow: "EDITORIAL ISSUE 01",
      titleEn: "Shoreline Cover & Low Tide",
      titleAr: "غلاف الشاطئ",
      captionEn: "Rendered OFL Cormorant Garamond cover over Met CC0 plate.",
      captionAr: "غلاف مجلة حقيقية بخط OFL مع أرشيف متحف المتروبوليتان.",
      tone: "#efe5cf",
      accent: "#7a4e2b",
      kind: "cover",
      imageUrl: "/samples/workbench/print/editorial_p1.webp",
    },
    right: {
      pageNum: 2,
      eyebrow: "OPENING ESSAY",
      titleEn: "The Logic of the Tide",
      titleAr: "منطق المد والجزر",
      captionEn: "Two-column prose + inset botanical fragment cut.",
      captionAr: "مقال تحريري بعمودين وقصاصة نباتية مقصوصة.",
      tone: "#f5eddc",
      accent: "#3f5b4d",
      kind: "still_life",
      imageUrl: "/samples/workbench/print/editorial_p2.webp",
    },
  },
  {
    id: "maison",
    label: "Maison Water · Pages 03 - 04",
    left: {
      pageNum: 3,
      eyebrow: "ARCHIVE PLATE",
      titleEn: "The Cup on the Beach",
      titleAr: "الكأس على الشاطئ",
      captionEn: "Archival ceramic vessel in restrained cream ground dialogue.",
      captionAr: "إناء خزفي أرشيفي في حوار مع المساحة الفارغة.",
      tone: "#e8dec7",
      accent: "#4a4036",
      kind: "archive",
      imageUrl: "/samples/workbench/print/maison_p3.webp",
    },
    right: {
      pageNum: 4,
      eyebrow: "CURATED OBJECTS",
      titleEn: "Vessels Made to Be Filled",
      titleAr: "أوانٍ للامتلاء",
      captionEn: "3-vessel typology aligned on 12-column baseline grid.",
      captionAr: "ثلاث قطع أثرية على شبكة 12 عموداً.",
      tone: "#f4ecda",
      accent: "#8c4b2f",
      kind: "contemporary",
      imageUrl: "/samples/workbench/print/maison_p4.webp",
    },
  },
  {
    id: "sundial",
    label: "Maison Sundial · Cover & Critic Sheet",
    left: {
      pageNum: 5,
      eyebrow: "MAISON CAMPAIGN",
      titleEn: "The Hour, Kept.",
      titleAr: "الساعة المحفوظة",
      captionEn: "Single-object sundial campaign passed brand_lint & face gate.",
      captionAr: "حملة ميزون لعنصر واحد مجتازة لفحص العلامة.",
      tone: "#efe6d2",
      accent: "#3b4958",
      kind: "archive",
      imageUrl: "/samples/workbench/print/sundial_p1.webp",
    },
    right: {
      pageNum: 6,
      eyebrow: "CRITIC CONTACT",
      titleEn: "Multi-Page Critic Proof",
      titleAr: "لوحة المراجعة الشاملة",
      captionEn: "Full 4-page critique proof contact sheet.",
      captionAr: "ورقة النقد المجمعة لجميع الصفحات.",
      tone: "#f7f0e1",
      accent: "#6b5a42",
      kind: "still_life",
      imageUrl: "/samples/workbench/print/sundial_critic.webp",
    },
  },
];

const CAROUSEL_SLIDES = [
  { index: 1, role: "cover", headline: "THE QUIET ARCHIVE", sub: "5 continuous panoramic plates · 1080px grid" },
  { index: 2, role: "hook", headline: "WHY RESTRAINT OUTLASTS NOISE", sub: "Negative space held above 58% across all frames" },
  { index: 3, role: "body", headline: "1924 PLUMB LINE TO CORAL STONE", sub: "Seamless horizon bridges frame 02 -> frame 03" },
  { index: 4, role: "proof", headline: "ZERO AI-TELL BADGES OR CHIPS", sub: "Pure raster grain, optical kerning, 300 DPI master" },
  { index: 5, role: "cta", headline: "READ EDITION 04 IN PRINT", sub: "Self-hosted PDF & offset press pack · archive components/" },
];

const INITIAL_ANTI_AI: AntiAiGate[] = [
  { code: "AP-1", name: "Copy-Lint (EN + AR)", detail: "No CTA/support-desk/urgency phrasing in display type", status: "pass", page: 1, overrideReason: "" },
  { code: "AP-2", name: "Clip-Art Motif Guard", detail: "Zero uniform-stroke vector arches or orbit diagrams", status: "pass", page: 2, overrideReason: "" },
  { code: "AP-3", name: "Slide / Diagram Tells", detail: "Zero '01 / label' chips, timelines, or PowerPoint bands", status: "pass", page: 3, overrideReason: "" },
  { code: "AP-4", name: "FONTS.yaml Audit", detail: "Cormorant Garamond, EB Garamond, Amiri, IBM Plex Mono only", status: "pass", page: 6, overrideReason: "" },
  { code: "AP-5", name: "pHash + ORB Dedupe", detail: "All 6 pages show distinct image hashes (threshold < 0.85)", status: "pass", page: 4, overrideReason: "" },
  { code: "AP-6", name: "Raster & 300 DPI Floor", detail: "Key imagery >= 300 DPI; zero code-drawn clock/tablet shapes", status: "warn", page: 5, overrideReason: "" },
  { code: "AP-7", name: "Placement / RTL / Bleed", detail: "No text-on-text collisions, safe margins >= 12mm, RTL order valid", status: "pass", page: 4, overrideReason: "" },
];

const INITIAL_RUBRIC: RubricCriterion[] = [
  { key: "restraint", label: "Restraint & Negative Space", sendBackTo: "layout", claudeScore: 5, localScore: 4, evidence: "p2: single brass compass sits on 64% quiet warm linen ground." },
  { key: "one_idea", label: "One Clear Idea per Page", sendBackTo: "inventory", claudeScore: 5, localScore: 5, evidence: "p3: sole lead counterweight against raking shadow; zero competing motifs." },
  { key: "craft", label: "Craft & Finish", sendBackTo: "assets", claudeScore: 4, localScore: 4, evidence: "p4: limestone pore grain sharp at 300 DPI; paper warmth holds." },
  { key: "cohesion", label: "Image-Set Cohesion", sendBackTo: "assets", claudeScore: 5, localScore: 4, evidence: "p1-p6: unified northern window light and ochre-slate palette." },
  { key: "archive_dialogue", label: "Archive / Contemporary Dialogue", sendBackTo: "inventory", claudeScore: 5, localScore: 4, evidence: "p3-p4: 1924 lead weight silhouette answered by turned coral vessel." },
  { key: "voice", label: "Editorial Voice", sendBackTo: "writing", claudeScore: 4, localScore: 4, evidence: "p1-p6: sensory material nouns only; zero sales superlatives." },
  { key: "typography", label: "Typography Discipline", sendBackTo: "layout", claudeScore: 5, localScore: 5, evidence: "p6: Garamond + Amiri pair locked to 14pt baseline across all spreads." },
  { key: "originality", label: "Originality (Brand Lint)", sendBackTo: "layout", claudeScore: 5, localScore: 5, evidence: "p1-p6: zero borrowed trade dress or luxury house cliches." },
  { key: "arabic_edition", label: "Arabic Edition & RTL", sendBackTo: "writing", claudeScore: 4, localScore: 4, evidence: "p2, p4: native literary Arabic in Amiri with ar-KW-u-nu-latn 0-9." },
];

function buildContactTiles(): ContactTile[] {
  return Array.from({ length: 20 }, (_, i) => {
    const sec = i * 1.2;
    const mins = Math.floor(sec / 60);
    const rem = sec % 60;
    const tc = `00:${String(mins).padStart(2, "0")}:${rem.toFixed(2).padStart(5, "0")}`;
    const warn = i === 7 || i === 14;
    return {
      index: i,
      timecode: tc,
      luma: Number((0.42 + ((i * 7) % 25) * 0.014).toFixed(2)),
      contrast: Number((3.8 + ((i * 3) % 14) * 0.15).toFixed(2)),
      occlusionClear: i !== 14,
      status: warn ? "warn" : "pass",
      note:
        i === 14
          ? "Caption baseline approaches lower chin boundary (8px margin)"
          : i === 7
            ? "Highlight peak near 0.94 on brushed rim — verify AgX knee"
            : "Silhouette, safe-zone, and telemetry gate clean",
    };
  });
}

export const PrintQaDesk: React.FC<WorkbenchViewProps> = ({
  projectId: projectIdProp,
  locale: localeProp,
  onArtifactSaved,
  className = "",
}) => {
  const store = useStudioStore();
  const projectId = projectIdProp ?? store.activeProjectId ?? store.projects[0]?.project_id ?? "demo-project";
  const locale = localeProp ?? store.locale ?? "en";
  const isRtl = locale === "ar";
  const [activeTab, setActiveTab] = useState<DeskTab>("flipbook");
  const [apiBusy, setApiBusy] = useState(false);
  const [apiStatus, setApiStatus] = useState("");
  const [apiError, setApiError] = useState<string | null>(null);

  // =========================================================================
  // 1. Dual-Page Magazine Spread Flipbook
  // =========================================================================
  const [spreadIdx, setSpreadIdx] = useState(0);
  const [spreadDir, setSpreadDir] = useState<SpreadDir>(isRtl ? "rtl" : "ltr");
  const [showGridBleed, setShowGridBleed] = useState(true);
  const currentSpread = SAMPLE_SPREADS[spreadIdx] ?? SAMPLE_SPREADS[0];

  const orderedPages = useMemo(() => {
    return spreadDir === "rtl"
      ? [currentSpread.right, currentSpread.left]
      : [currentSpread.left, currentSpread.right];
  }, [currentSpread, spreadDir]);

  const handleRenderSpread = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Rendering print-resolution spread (${currentSpread.label}) via page_render...`);
    try {
      const res = await postWorkbench("page_render", projectId, {
        spread_id: currentSpread.id,
        direction: spreadDir,
        bleed_mm: 3,
        safe_margin_mm: 12,
        archive_dir: "components/",
      });
      setApiStatus("Spread PNG + PDF master rendered.");
      onArtifactSaved?.("page_render", res);
    } catch (err) {
      setApiError((err as Error).message);
      setApiStatus("Flipbook spread preview active locally (3mm bleed + 12-col grid).");
    } finally {
      setApiBusy(false);
    }
  };

  // =========================================================================
  // 2. Panoramic Carousel Swipe Previewer
  // =========================================================================
  const [platform, setPlatform] = useState<CarouselPlatform>("instagram");
  const [seamlessPanorama, setSeamlessPanorama] = useState(true);
  const [slideIndex, setSlideIndex] = useState(0);
  const [carouselSrcUrl, setCarouselSrcUrl] = useState("/samples/workbench/print/social_carousel_src.jpg");
  const [slicedUrls, setSlicedUrls] = useState<string[]>([]);

  const slideAspect = platform === "linkedin" ? "aspect-square" : "aspect-[4/5]";
  const slideDims = platform === "instagram" ? "1080x1350" : platform === "linkedin" ? "1080x1080" : "1200x1500";

  const handleUploadCarouselSrc = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setApiBusy(true);
    setApiError(null);
    try {
      const up = await uploadWorkbenchFile(projectId, f);
      setCarouselSrcUrl(up.preview_url);
      setSlicedUrls([]);
      setApiStatus(`Uploaded ${f.name} for carousel slicing.`);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  const handleBuildCarousel = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Slicing ${platform} carousel (${slideDims}) via carousel_slicer...`);
    try {
      const [sw, sh] = slideDims.split("x").map(Number);
      const res = await runWorkbenchTool("carousel_slicer", projectId, {
        image_path: carouselSrcUrl,
        slices: 3,
        slide_width: sw || 1080,
        slide_height: sh || 1350,
        format: "webp",
        strict_dimensions: true,
      });
      const urls = (res.artifact_urls || []).filter((u) => u.includes(".webp") || u.includes(".png"));
      if (urls.length) setSlicedUrls(urls);
      setApiStatus(`Sliced ${urls.length || 3} panoramic plates (${slideDims}) via carousel_slicer.`);
      onArtifactSaved?.("carousel_slicer", res);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  // =========================================================================
  // 3. 5x4 / 4x3 Timecode Visual QA Contact Sheet Inspector (Real visual_qa_gate)
  // =========================================================================
  const [contactTiles] = useState<ContactTile[]>(() => buildContactTiles());
  const [flaggedOnly] = useState(false);
  const [zoomedTile, setZoomedTile] = useState<ContactTile | null>(null);
  const [qaVideoPath, setQaVideoPath] = useState("/samples/cinematic/preview.mp4");
  const [qaContactSheetUrl, setQaContactSheetUrl] = useState<string | null>(null);
  const [qaMetrics, setQaMetrics] = useState<{ min_luma_std?: number; mean_diff?: number; passed?: boolean } | null>(null);

  const visibleTiles = useMemo(
    () => (flaggedOnly ? contactTiles.filter((t) => t.status === "warn") : contactTiles),
    [contactTiles, flaggedOnly]
  );

  const handleRunVisualQa = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Running real BT.709 luminance + motion + contact sheet gate on ${qaVideoPath}...`);
    try {
      const res = await runWorkbenchTool<{ min_luma_std?: number; mean_diff?: number; passed?: boolean; contact_sheet?: string }>(
        "visual_qa_gate",
        projectId,
        {
          input_path: qaVideoPath,
          num_frames: 12,
        }
      );
      const sheetUrl = res.url_map?.contact_sheet || res.artifact_urls?.find((u) => u.includes("contact_sheet"));
      if (sheetUrl) setQaContactSheetUrl(sheetUrl);
      setQaMetrics({
        min_luma_std: res.data?.min_luma_std,
        mean_diff: res.data?.mean_diff,
        passed: res.data?.passed,
      });
      setApiStatus(
        `Visual QA ${res.data?.passed ? "PASSED" : "FLAGGED"} · min_luma_std=${res.data?.min_luma_std ?? "?"} · mean_diff=${res.data?.mean_diff ?? "?"}`
      );
      onArtifactSaved?.("visual_qa_gate", res);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  // =========================================================================
  // 4. Anti-AI-Tells (AP-1..AP-7) & Maison Critique Rubric Console
  // =========================================================================
  const [antiAiGates, setAntiAiGates] = useState<AntiAiGate[]>(INITIAL_ANTI_AI);
  const [rubric, setRubric] = useState<RubricCriterion[]>(INITIAL_RUBRIC);
  const [critiqueDecision, setCritiqueDecision] = useState<"pending" | "approved" | "sent_back">("pending");

  const blockingItems = useMemo(() => {
    return rubric.filter((r) => Math.min(r.claudeScore, r.localScore) < 4);
  }, [rubric]);

  const unoverriddenFails = useMemo(() => {
    return antiAiGates.filter((g) => g.status !== "pass" && !g.overrideReason.trim());
  }, [antiAiGates]);

  const canApprove = blockingItems.length === 0 && unoverriddenFails.length === 0;

  const updateCriterionScore = (
    key: RubricCriterion["key"],
    who: "claude" | "local",
    score: number
  ) => {
    setRubric((prev) =>
      prev.map((item) =>
        item.key === key
          ? {
              ...item,
              claudeScore: who === "claude" ? score : item.claudeScore,
              localScore: who === "local" ? score : item.localScore,
            }
          : item
      )
    );
  };

  const handleSubmitCritique = async (approve: boolean) => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(
      approve
        ? "Signing Maison Critique + Quality Gate (claude -p + local critic)..."
        : "Sending stage back with page-cited evidence..."
    );
    try {
      const payload = {
        target: `${projectId}/print`,
        pass: approve && canApprove,
        critic_mode: "claude_subscription_plus_local",
        rubric: rubric.map((r) => ({
          criterion: r.key,
          min_score: Math.min(r.claudeScore, r.localScore),
          claude_score: r.claudeScore,
          local_score: r.localScore,
          evidence: toLatinDigits(r.evidence),
          send_back_to: Math.min(r.claudeScore, r.localScore) < 4 ? r.sendBackTo : null,
        })),
        anti_ai_tells: antiAiGates,
      };
      const res = await postWorkbench("maison_critique", projectId, payload);
      setCritiqueDecision(approve && canApprove ? "approved" : "sent_back");
      setApiStatus(approve && canApprove ? "Maison Critique PASSED & logged." : "Sent back for revision.");
      onArtifactSaved?.("maison_critique", res);
    } catch (err) {
      setApiError((err as Error).message);
      setCritiqueDecision(approve && canApprove ? "approved" : "sent_back");
      setApiStatus("Critique state recorded locally (min-of-two rubric enforced).");
    } finally {
      setApiBusy(false);
    }
  };

  const tabs: Array<{ id: DeskTab; label: string; icon: React.ReactNode }> = [
    { id: "flipbook", label: "Spread Flipbook", icon: <BookOpen className="w-4 h-4" /> },
    { id: "carousel", label: "Panoramic Carousel", icon: <Columns className="w-4 h-4" /> },
    { id: "contact_sheet", label: "5x4 Visual QA", icon: <Grid className="w-4 h-4" /> },
    { id: "critique", label: "Anti-AI & Maison Rubric", icon: <ShieldCheck className="w-4 h-4" /> },
  ];

  return (
    <div
      dir={isRtl ? "rtl" : "ltr"}
      lang={isRtl ? "ar-KW" : "en"}
      className={`flex flex-col gap-4 rounded-xl border border-border bg-surface p-4 text-ink ${className}`}
    >
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs uppercase tracking-widest text-amber-studio">
              Print & Visual QA Desk
            </span>
            <span className="rounded bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-ink-2">
              {projectId}
            </span>
            <span className="rounded bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-signal-green">
              AP-1..AP-7 · claude -p · 0-9 Latin
            </span>
          </div>
          <h2 className="mt-1 text-base font-semibold text-ink">
            Magazine Spread Flipbook, Panoramic Carousel, 5x4 Contact Sheet & Maison Critique
          </h2>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                activeTab === t.id
                  ? "border-amber-studio bg-amber-dim text-amber-studio"
                  : "border-border bg-surface-2 text-ink-2 hover:text-ink"
              }`}
            >
              {t.icon}
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {(apiStatus || apiError) && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border-soft bg-surface-2 px-3 py-2 font-mono text-xs">
          <span className="text-ink-2">{toLatinDigits(apiStatus)}</span>
          {apiError && <span className="text-signal-red">API: {toLatinDigits(apiError)}</span>}
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 1: Dual-Page Magazine Spread Flipbook                           */}
      {/* =================================================================== */}
      {activeTab === "flipbook" && (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-2 px-3 py-2">
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={spreadIdx === 0}
                onClick={() => setSpreadIdx((i) => Math.max(0, i - 1))}
                className="rounded border border-border bg-surface p-1.5 text-ink disabled:opacity-40"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <span className="font-mono text-xs text-ink">{currentSpread.label}</span>
              <button
                type="button"
                disabled={spreadIdx >= SAMPLE_SPREADS.length - 1}
                onClick={() => setSpreadIdx((i) => Math.min(SAMPLE_SPREADS.length - 1, i + 1))}
                className="rounded border border-border bg-surface p-1.5 text-ink disabled:opacity-40"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setSpreadDir((d) => (d === "ltr" ? "rtl" : "ltr"))}
                className="rounded border border-border bg-surface px-2.5 py-1 font-mono text-xs text-ink hover:border-amber-studio"
              >
                Binding: {spreadDir.toUpperCase()} ({spreadDir === "rtl" ? "Arabic Edition" : "Latin Edition"})
              </button>
              <button
                type="button"
                onClick={() => setShowGridBleed((v) => !v)}
                className={`rounded border px-2.5 py-1 font-mono text-xs ${
                  showGridBleed
                    ? "border-amber-studio bg-amber-dim text-amber-studio"
                    : "border-border bg-surface text-ink-2"
                }`}
              >
                {showGridBleed ? "Hide 12-Col / 3mm Bleed" : "Show 12-Col / Bleed"}
              </button>
              <button
                type="button"
                disabled={apiBusy}
                onClick={handleRenderSpread}
                className="rounded bg-amber-studio px-3 py-1 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
              >
                Render Spread Master
              </button>
            </div>
          </div>

          {/* Dual-page spread canvas */}
          <div className="relative overflow-hidden rounded-xl border border-border bg-surface-3 p-4 sm:p-6">
            <AnimatePresence mode="wait">
              <motion.div
                key={`${currentSpread.id}-${spreadDir}`}
                initial={{ opacity: 0.45, rotateY: spreadDir === "rtl" ? -4 : 4 }}
                animate={{ opacity: 1, rotateY: 0 }}
                exit={{ opacity: 0.45 }}
                transition={{ duration: 0.25 }}
                dir={spreadDir}
                className="mx-auto grid max-w-4xl grid-cols-1 gap-0.5 shadow-script sm:grid-cols-2"
              >
                {orderedPages.map((pg, idx) => (
                  <article
                    key={pg.pageNum}
                    style={{ backgroundColor: pg.tone, color: "#29231a" }}
                    className={`relative flex min-h-[380px] flex-col justify-between p-7 ${
                      idx === 0 ? "sm:border-e sm:border-black/15" : ""
                    }`}
                  >
                    {/* 12-column + 3mm bleed overlay */}
                    {showGridBleed && (
                      <div className="pointer-events-none absolute inset-0 z-10">
                        {/* 3mm bleed */}
                        <div className="absolute inset-1.5 border border-dashed border-red-500/60" />
                        {/* 12mm safe margin */}
                        <div className="absolute inset-5 border border-emerald-600/50" />
                        {/* 12 columns */}
                        <div className="absolute inset-x-5 inset-y-5 grid grid-cols-12 gap-1">
                          {Array.from({ length: 12 }).map((_, c) => (
                            <div key={c} className="h-full bg-blue-500/[0.06]" />
                          ))}
                        </div>
                      </div>
                    )}

                    <div className="relative z-20 flex items-center justify-between font-mono text-[10px] tracking-[0.18em] text-[#6b5f4a]">
                      <span>{pg.eyebrow}</span>
                      <span>P.{fmtNum(pg.pageNum, locale).padStart(2, "0")}</span>
                    </div>

                    {/* Real rendered editorial / Maison plate */}
                    <div className="relative z-20 my-3 overflow-hidden rounded border border-black/15 bg-white shadow-sm">
                      <img
                        src={pg.imageUrl}
                        alt={spreadDir === "rtl" ? pg.titleAr : pg.titleEn}
                        className="h-64 w-full object-contain bg-[#f7f2e7]"
                      />
                    </div>

                    <div className="relative z-20">
                      <h3
                        className={`text-xl font-medium tracking-tight text-[#29231a] ${
                          spreadDir === "rtl" ? "font-arabic" : "font-editorial"
                        }`}
                      >
                        {spreadDir === "rtl" ? pg.titleAr : pg.titleEn}
                      </h3>
                      <p
                        className={`mt-1.5 text-xs leading-relaxed text-[#5c513e] ${
                          spreadDir === "rtl" ? "font-arabic" : "font-editorial"
                        }`}
                      >
                        {toLatinDigits(spreadDir === "rtl" ? pg.captionAr : pg.captionEn)}
                      </p>
                    </div>
                  </article>
                ))}
              </motion.div>
            </AnimatePresence>
          </div>
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 2: Panoramic Carousel Swipe Previewer                           */}
      {/* =================================================================== */}
      {activeTab === "carousel" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-4">
            <div className="font-mono text-xs uppercase tracking-wider text-ink-2">
              Carousel Deck Configuration
            </div>

            <div className="grid grid-cols-3 gap-1.5">
              {(["instagram", "linkedin", "x"] as CarouselPlatform[]).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setPlatform(p)}
                  className={`rounded border px-2 py-1.5 font-mono text-xs capitalize ${
                    platform === p
                      ? "border-amber-studio bg-amber-dim text-amber-studio"
                      : "border-border bg-surface text-ink-2"
                  }`}
                >
                  {p}
                </button>
              ))}
            </div>

            <label className="flex items-center justify-between rounded border border-border bg-surface px-3 py-2 font-mono text-xs text-ink-2">
              <span>Seamless Panorama Strip</span>
              <input
                type="checkbox"
                checked={seamlessPanorama}
                onChange={(e) => setSeamlessPanorama(e.target.checked)}
                className="accent-amber-500"
              />
            </label>

            <div className="rounded border border-border-soft bg-surface p-2.5 font-mono text-[11px] text-ink-2">
              <div>Platform Size: {slideDims}</div>
              <div>
                Slide {fmtNum(slideIndex + 1, locale)} / {fmtNum(CAROUSEL_SLIDES.length, locale)} · Role:{" "}
                <span className="text-amber-studio">{CAROUSEL_SLIDES[slideIndex].role}</span>
              </div>
            </div>

            <div className="flex flex-col gap-1">
              {CAROUSEL_SLIDES.map((s, idx) => (
                <button
                  key={s.index}
                  type="button"
                  onClick={() => setSlideIndex(idx)}
                  className={`flex items-center justify-between rounded border px-2.5 py-1.5 text-left text-xs ${
                    slideIndex === idx
                      ? "border-amber-studio bg-amber-dim text-amber-studio"
                      : "border-border bg-surface text-ink-2"
                  }`}
                >
                  <span className="truncate font-medium">
                    {fmtNum(s.index, locale)}. {s.headline}
                  </span>
                  <span className="font-mono text-[10px] uppercase">{s.role}</span>
                </button>
              ))}
            </div>

            <label className="flex cursor-pointer items-center justify-center gap-2 rounded border border-dashed border-border bg-surface p-2 font-mono text-xs text-ink-2 hover:border-amber-studio">
              <span>Upload Custom Wide Banner</span>
              <input type="file" accept="image/*" hidden onChange={handleUploadCarouselSrc} />
            </label>

            <button
              type="button"
              disabled={apiBusy}
              onClick={handleBuildCarousel}
              className="mt-auto rounded-lg bg-amber-studio px-3 py-2 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
            >
              Slice Carousel ({slideDims})
            </button>
          </aside>

          <section className="flex flex-col gap-3 lg:col-span-8">
            <div className="flex items-center justify-between rounded-lg border border-border bg-surface-2 px-3 py-2">
              <span className="font-mono text-xs text-ink-2">
                {slicedUrls.length ? `${slicedUrls.length} SLICED PLATES READY · ${slideDims}` : `SOURCE PLATE PREVIEW · ${slideDims}`}
              </span>
            </div>

            {slicedUrls.length > 0 ? (
              <div className="grid grid-cols-3 gap-3 rounded-xl border border-border bg-surface-3 p-4">
                {slicedUrls.map((u, idx) => (
                  <a
                    key={u}
                    href={u}
                    download={`slide_${idx + 1}.webp`}
                    className="group overflow-hidden rounded-lg border border-border bg-surface hover:border-amber-studio"
                  >
                    <img src={u} alt={`Sliced slide ${idx + 1}`} className={`w-full object-cover ${slideAspect}`} />
                    <div className="px-2 py-1 font-mono text-[10px] text-ink-2 group-hover:text-amber-studio">
                      Slide #{idx + 1} · Download
                    </div>
                  </a>
                ))}
              </div>
            ) : (
              <div className="flex justify-center overflow-hidden rounded-xl border border-border bg-surface-3 p-4">
                <img src={carouselSrcUrl} alt="Carousel master source" className="max-h-96 rounded-lg border border-border object-contain" />
              </div>
            )}
          </section>
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 3: Real BT.709 Visual QA Gate & Contact Sheet                   */}
      {/* =================================================================== */}
      {activeTab === "contact_sheet" && (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-2 px-3 py-2">
            <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
              <span className="text-ink">Target MP4:</span>
              <select
                value={qaVideoPath}
                onChange={(e) => setQaVideoPath(e.target.value)}
                className="rounded border border-border bg-surface px-2 py-1 text-xs text-ink"
              >
                <option value="/samples/cinematic/preview.mp4">Cinematic Montage Cut</option>
                <option value="/samples/3d-world-and-film/preview.mp4">Blender 4.5 PBR Orbit</option>
                <option value="/samples/hybrid/preview.mp4">Hybrid Dawn Plate</option>
                <option value="/samples/cv-biomechanics-hud/preview.mp4">CV Biomechanics HUD</option>
              </select>
              {qaMetrics && (
                <span className={`rounded px-2 py-0.5 text-[11px] ${qaMetrics.passed ? "bg-surface text-signal-green" : "bg-amber-dim text-amber-studio"}`}>
                  {qaMetrics.passed ? "PASS" : "CHECK"} · std={qaMetrics.min_luma_std} · diff={qaMetrics.mean_diff}
                </span>
              )}
            </div>
            <button
              type="button"
              disabled={apiBusy}
              onClick={handleRunVisualQa}
              className="inline-flex items-center gap-1.5 rounded bg-amber-studio px-3 py-1.5 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
            >
              <Film className="w-3.5 h-3.5" /> Run visual_qa_gate
            </button>
          </div>

          {qaContactSheetUrl ? (
            <div className="rounded-xl border border-border bg-surface-2 p-3">
              <div className="mb-2 flex items-center justify-between font-mono text-xs text-ink-2">
                <span>Generated Stratified Contact Sheet (FFmpeg + BT.709 Telemetry)</span>
                <a href={qaContactSheetUrl} download="contact_sheet.png" className="text-amber-studio hover:underline">Download PNG</a>
              </div>
              <img src={qaContactSheetUrl} alt="Visual QA contact sheet" className="w-full rounded-lg border border-border" />
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
              {visibleTiles.map((tile) => (
                <button
                  key={tile.index}
                  type="button"
                  onClick={() => setZoomedTile(tile)}
                  className={`group relative flex flex-col overflow-hidden rounded-lg border bg-surface-2 text-left transition-colors ${
                    tile.status === "warn" ? "border-amber-studio" : "border-border hover:border-signal-blue"
                  }`}
                >
                  <div className="relative flex aspect-video w-full items-center justify-center bg-[#12141a] p-2">
                    <span className="font-mono text-xs font-semibold text-ink/90">T{fmtNum(tile.index, locale).padStart(2, "0")}</span>
                    <span className="absolute right-1.5 top-1.5 rounded bg-canvas/85 px-1.5 py-0.5 font-mono text-[10px] text-ink">{tile.timecode}</span>
                    <ZoomIn className="absolute bottom-1.5 right-1.5 h-3.5 w-3.5 text-ink-2 opacity-0 transition-opacity group-hover:opacity-100" />
                  </div>
                  <div className="flex items-center justify-between px-2 py-1 font-mono text-[10px]">
                    <span className="text-ink-2">Y={fmtNum(tile.luma, locale, 2)}</span>
                    <span className={tile.status === "warn" ? "text-amber-studio" : "text-signal-green"}>{tile.status.toUpperCase()}</span>
                  </div>
                </button>
              ))}
            </div>
          )}

          {zoomedTile && (
            <div className="rounded-xl border border-amber-studio/60 bg-surface-2 p-4">
              <div className="flex items-center justify-between border-b border-border pb-2">
                <div className="flex items-center gap-2 font-mono text-xs">
                  <span className="font-semibold text-amber-studio">
                    Tile T{fmtNum(zoomedTile.index, locale).padStart(2, "0")} · {zoomedTile.timecode}
                  </span>
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] ${
                      zoomedTile.status === "warn" ? "bg-amber-dim text-amber-studio" : "bg-surface text-signal-green"
                    }`}
                  >
                    {zoomedTile.status.toUpperCase()}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setZoomedTile(null)}
                  className="rounded p-1 text-ink-2 hover:text-ink"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-12">
                <div
                  style={{
                    background: `radial-gradient(circle at 50% 42%, hsl(${(zoomedTile.index * 16) % 360}, 35%, 24%), #0a0b0e)`,
                  }}
                  className="flex aspect-video items-center justify-center rounded-lg border border-border sm:col-span-7"
                >
                  <div className="text-center font-mono">
                    <div className="text-lg font-bold text-ink">{zoomedTile.timecode}</div>
                    <div className="text-xs text-ink-2">Frame #{fmtNum(zoomedTile.index * 36, locale)}</div>
                  </div>
                </div>
                <div className="flex flex-col justify-between gap-2 font-mono text-xs sm:col-span-5">
                  <div className="rounded border border-border bg-surface p-2.5">
                    <div className="text-ink-3">Pixel Telemetry</div>
                    <div className="mt-1">Mean Luma: {fmtNum(zoomedTile.luma, locale, 2)}</div>
                    <div>Contrast Ratio: {fmtNum(zoomedTile.contrast, locale, 2)}:1</div>
                    <div>
                      Caption Occlusion:{" "}
                      <span className={zoomedTile.occlusionClear ? "text-signal-green" : "text-signal-red"}>
                        {zoomedTile.occlusionClear ? "CLEAR" : "PROXIMITY WARN"}
                      </span>
                    </div>
                  </div>
                  <div className="rounded border border-border bg-surface p-2.5 text-ink-2">
                    {toLatinDigits(zoomedTile.note)}
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 4: Anti-AI-Tells (AP-1..AP-7) & Maison Critique Rubric          */}
      {/* =================================================================== */}
      {activeTab === "critique" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          {/* Anti-AI-Tells Gate */}
          <section className="flex flex-col gap-2.5 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-5">
            <div className="flex items-center justify-between border-b border-border pb-2">
              <span className="font-mono text-xs uppercase tracking-wider text-ink-2">
                Anti-AI-Tells Blocking Gate (AP-1..AP-7)
              </span>
              <span
                className={`font-mono text-[11px] ${
                  unoverriddenFails.length === 0 ? "text-signal-green" : "text-amber-studio"
                }`}
              >
                {unoverriddenFails.length === 0 ? "ALL CLEAR" : `${fmtNum(unoverriddenFails.length, locale)} OPEN`}
              </span>
            </div>

            <div className="flex flex-col gap-2">
              {antiAiGates.map((g) => (
                <div key={g.code} className="rounded border border-border bg-surface p-2.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 font-mono font-semibold">
                      {g.status === "pass" ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-signal-green" />
                      ) : (
                        <AlertTriangle className="h-3.5 w-3.5 text-amber-studio" />
                      )}
                      <span>
                        {g.code} · {g.name}
                      </span>
                    </div>
                    <select
                      value={g.status}
                      onChange={(e) => {
                        const st = e.target.value as AntiAiGate["status"];
                        setAntiAiGates((prev) =>
                          prev.map((x) => (x.code === g.code ? { ...x, status: st } : x))
                        );
                      }}
                      className="rounded border border-border bg-surface-2 px-1.5 py-0.5 font-mono text-[11px]"
                    >
                      <option value="pass">PASS</option>
                      <option value="warn">WARN</option>
                      <option value="fail">FAIL</option>
                    </select>
                  </div>
                  <p className="mt-1 text-[11px] text-ink-2">
                    p.{fmtNum(g.page, locale)} — {toLatinDigits(g.detail)}
                  </p>
                  {g.status !== "pass" && (
                    <input
                      type="text"
                      value={g.overrideReason}
                      onChange={(e) => {
                        const val = toLatinDigits(e.target.value);
                        setAntiAiGates((prev) =>
                          prev.map((x) => (x.code === g.code ? { ...x, overrideReason: val } : x))
                        );
                      }}
                      placeholder={`Override reason for ${g.code} p.${fmtNum(g.page, locale)}...`}
                      className="mt-1.5 w-full rounded border border-amber-studio/50 bg-surface-2 px-2 py-1 font-mono text-[11px] text-ink outline-none"
                    />
                  )}
                </div>
              ))}
            </div>
          </section>

          {/* Maison Critique 9-Criterion Rubric */}
          <section className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2">
              <div className="flex items-center gap-2">
                <SlidersHorizontal className="h-4 w-4 text-amber-studio" />
                <span className="font-mono text-xs uppercase tracking-wider text-ink-2">
                  Maison Critique Rubric (min(Claude, Local) &gt;= 4)
                </span>
              </div>
              <span
                className={`rounded px-2 py-0.5 font-mono text-[11px] ${
                  critiqueDecision === "approved"
                    ? "bg-surface text-signal-green"
                    : critiqueDecision === "sent_back"
                      ? "bg-surface text-signal-red"
                      : "bg-surface text-amber-studio"
                }`}
              >
                {critiqueDecision === "approved"
                  ? "EXPORT GATE APPROVED"
                  : critiqueDecision === "sent_back"
                    ? "SENT BACK"
                    : canApprove
                      ? "READY TO APPROVE"
                      : `${fmtNum(blockingItems.length, locale)} CRITERION < 4`}
              </span>
            </div>

            <div className="flex max-h-[420px] flex-col gap-2 overflow-y-auto pr-1">
              {rubric.map((r) => {
                const effective = Math.min(r.claudeScore, r.localScore);
                const blocked = effective < 4;
                return (
                  <div
                    key={r.key}
                    className={`rounded border p-2.5 text-xs ${
                      blocked ? "border-signal-red bg-surface" : "border-border bg-surface"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-semibold text-ink">{r.label}</span>
                        <span className="ml-2 font-mono text-[10px] text-ink-3">({r.key})</span>
                      </div>
                      <div className="flex items-center gap-2 font-mono text-[11px]">
                        <label className="flex items-center gap-1">
                          <span className="text-ink-2">claude -p:</span>
                          <select
                            value={r.claudeScore}
                            onChange={(e) => updateCriterionScore(r.key, "claude", Number(e.target.value))}
                            className="rounded border border-border bg-surface-2 px-1 py-0.5 text-ink"
                          >
                            {[1, 2, 3, 4, 5].map((n) => (
                              <option key={n} value={n}>
                                {n}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label className="flex items-center gap-1">
                          <span className="text-ink-2">local:</span>
                          <select
                            value={r.localScore}
                            onChange={(e) => updateCriterionScore(r.key, "local", Number(e.target.value))}
                            className="rounded border border-border bg-surface-2 px-1 py-0.5 text-ink"
                          >
                            {[1, 2, 3, 4, 5].map((n) => (
                              <option key={n} value={n}>
                                {n}
                              </option>
                            ))}
                          </select>
                        </label>
                        <span
                          className={`rounded px-1.5 py-0.5 font-bold ${
                            blocked ? "text-signal-red" : "text-signal-green"
                          }`}
                        >
                          MIN {fmtNum(effective, locale)}/5
                        </span>
                      </div>
                    </div>

                    <input
                      type="text"
                      value={r.evidence}
                      onChange={(e) => {
                        const val = toLatinDigits(e.target.value);
                        setRubric((prev) => prev.map((x) => (x.key === r.key ? { ...x, evidence: val } : x)));
                      }}
                      className="mt-1.5 w-full rounded border border-border-soft bg-surface-2 px-2 py-1 font-mono text-[11px] text-ink-2 outline-none focus:border-amber-studio"
                    />
                    {blocked && (
                      <div className="mt-1 font-mono text-[10px] text-signal-red">
                        Below 4 -&gt; sends back to stage: {r.sendBackTo}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
              <span className="font-mono text-[11px] text-ink-3">
                Policy: archive replaced drafts to components/ · Runway MCP only for video
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={apiBusy}
                  onClick={() => handleSubmitCritique(false)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-signal-red/60 bg-surface px-3 py-1.5 text-xs font-medium text-signal-red hover:bg-surface-3"
                >
                  <ShieldAlert className="w-3.5 h-3.5" /> Send Back
                </button>
                <button
                  type="button"
                  disabled={apiBusy || !canApprove}
                  onClick={() => handleSubmitCritique(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-signal-green px-3 py-1.5 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-40"
                >
                  <ShieldCheck className="w-3.5 h-3.5" /> Approve Quality Gate
                </button>
              </div>
            </div>
          </section>
        </div>
      )}
    </div>
  );
};

export default PrintQaDesk;
