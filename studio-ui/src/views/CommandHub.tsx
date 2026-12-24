import React, { useEffect, useMemo, useState } from "react";
import { motion } from "motion/react";
import {
  Activity,
  ArrowUpRight,
  Box,
  Check,
  Clapperboard,
  Copy,
  Cpu,
  Eye,
  Film,
  Layers,
  MonitorSmartphone,
  Play,
  Plus,
  Printer,
  RefreshCw,
  Search,
  Sparkles,
  Terminal,
  X,
} from "lucide-react";
import {
  STUDIO_PILLARS,
  createProject,
  runDoctorProbe,
  studioActions,
  useStudioStore,
  type DoctorToolStatus,
  type PipelineSpec,
  type ProjectSummary,
  type StudioPillarId,
  type WorkbenchId,
} from "../store/studioStore";
import {
  formatDate,
  formatNumber,
  formatRelativeTime,
  thumbURL,
} from "../utils/formatters";

const STYLE_PLAYBOOKS = [
  "clean-professional",
  "premium-minimalist",
  "handdrawn-incise",
  "handdrawn-biotext",
  "handdrawn-paperfolk",
  "anime-ghibli",
  "flat-motion-graphics",
  "minimalist-diagram",
] as const;

const PILLAR_ICONS: Record<StudioPillarId, React.ReactNode> = {
  orchestration: <Terminal className="h-4 w-4" />,
  "video-cinema": <Film className="h-4 w-4" />,
  nanobanana: <Sparkles className="h-4 w-4" />,
  "worlds-3d": <Box className="h-4 w-4" />,
  "print-maison": <Printer className="h-4 w-4" />,
  "app-device": <MonitorSmartphone className="h-4 w-4" />,
};

function DoctorChip({
  tool,
  locale,
}: {
  tool: DoctorToolStatus;
  locale: "en" | "ar";
}) {
  const statusStyles: Record<DoctorToolStatus["status"], string> = {
    ready: "bg-[var(--green)] text-[var(--green)]",
    standby: "bg-[var(--amber)] text-[var(--amber)]",
    offline: "bg-[var(--red)] text-[var(--red)]",
    probing: "bg-[var(--blue)] text-[var(--blue)] tally-pulse",
  };

  const statusText: Record<DoctorToolStatus["status"], string> = {
    ready: locale === "ar" ? "جاهز" : "READY",
    standby: locale === "ar" ? "استعداد" : "STANDBY",
    offline: locale === "ar" ? "غير متصل" : "OFFLINE",
    probing: locale === "ar" ? "فحص" : "PROBING",
  };

  return (
    <div
      title={`${tool.label} (${tool.version}) — ${tool.detail}`}
      className="group flex items-center gap-2.5 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 transition-colors hover:border-[var(--amber)]/50"
    >
      <span
        className={`h-2 w-2 shrink-0 rounded-full ${statusStyles[tool.status].split(" ")[0]} ${
          tool.status === "probing" ? "tally-pulse" : ""
        }`}
      />
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className="truncate font-mono text-xs font-medium text-[var(--text)]">
            {locale === "ar" ? tool.labelAr : tool.label}
          </span>
          <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-3)] tnum">
            {tool.version}
          </span>
        </div>
        <div className="mt-0.5 flex items-center justify-between gap-2">
          <span className="truncate text-[11px] text-[var(--text-2)]">{tool.detail}</span>
          <span
            className={`shrink-0 font-mono text-[9px] font-medium tracking-wider ${
              tool.status === "ready"
                ? "text-[var(--green)]"
                : tool.status === "offline"
                  ? "text-[var(--red)]"
                  : tool.status === "probing"
                    ? "text-[var(--blue)]"
                    : "text-[var(--amber)]"
            }`}
          >
            {statusText[tool.status]}
          </span>
        </div>
      </div>
    </div>
  );
}

function ProjectCard({
  project,
  locale,
}: {
  project: ProjectSummary;
  locale: "en" | "ar";
}) {
  const [imgFailed, setImgFailed] = useState(false);

  return (
    <a
      href={`/p/${encodeURIComponent(project.project_id)}`}
      onClick={(e) => {
        if (!e.metaKey && !e.ctrlKey && !e.shiftKey) {
          e.preventDefault();
          studioActions.openProject(project.project_id, "co-production");
        }
      }}
      className="lib-card group flex flex-col overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)] transition-all duration-200 hover:-translate-y-0.5 hover:border-[var(--amber)]/60 hover:shadow-console"
    >
      <div className="relative aspect-video w-full overflow-hidden bg-[var(--surface-2)]">
        {project.poster && !imgFailed ? (
          <img
            src={thumbURL(project.project_id, project.poster, 640)}
            alt={project.title}
            loading="lazy"
            onError={() => setImgFailed(true)}
            className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]"
          />
        ) : (
          <div className="flex h-full w-full flex-col items-center justify-center gap-2 bg-[var(--surface-2)] text-[var(--text-3)]">
            <div className="clapper-bar h-2 w-24 rounded-sm opacity-75" />
            <span className="font-mono text-[10px] tracking-[0.18em]">
              {locale === "ar" ? "لا توجد وسائط بعد" : "NO MEDIA YET"}
            </span>
          </div>
        )}

        {(project.live || project.awaiting_human) && (
          <span
            className={`absolute start-2.5 top-2.5 inline-flex items-center gap-1.5 rounded px-2 py-0.5 font-mono text-[10px] font-medium tracking-wider backdrop-blur-md ${
              project.awaiting_human
                ? "border border-[var(--amber)]/50 bg-[var(--bg)]/85 text-[var(--amber)]"
                : "border border-[var(--green)]/50 bg-[var(--bg)]/85 text-[var(--green)]"
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full tally-pulse ${
                project.awaiting_human ? "bg-[var(--amber)]" : "bg-[var(--green)]"
              }`}
            />
            {project.awaiting_human
              ? locale === "ar"
                ? "بانتظار موافقتك"
                : "AWAITING YOU"
              : `LIVE · ${(project.active_stage || "ACTIVE").toUpperCase()}`}
          </span>
        )}

        <span className="absolute bottom-2 end-2 rounded bg-[var(--bg)]/80 px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-2)] backdrop-blur-sm">
          {project.pipeline_type}
        </span>
      </div>

      <div className="flex flex-1 flex-col justify-between gap-3 p-3.5">
        <div>
          <div className="flex items-start justify-between gap-2">
            <h3 className="line-clamp-1 text-sm font-semibold text-[var(--text)] group-hover:text-[var(--amber)]">
              {project.title}
            </h3>
            <ArrowUpRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--text-3)] transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-[var(--amber)]" />
          </div>
          <p className="mt-0.5 truncate font-mono text-[11px] text-[var(--text-3)]">
            {project.project_id}
          </p>
        </div>

        {/* Mini stage rail */}
        {project.stage_states.length > 0 && (
          <div className="flex items-center gap-1" aria-label="Stage progress">
            {project.stage_states.map((st) => {
              const color =
                st.status === "completed"
                  ? "bg-[var(--green)]"
                  : st.status === "in_progress"
                    ? "bg-[var(--blue)]"
                    : st.status === "awaiting_human"
                      ? "bg-[var(--amber)]"
                      : "bg-[var(--border)]";
              return (
                <span
                  key={st.name}
                  title={`${st.name}: ${st.status}`}
                  className={`h-1.5 flex-1 rounded-full ${color}`}
                />
              );
            })}
          </div>
        )}

        <div className="flex items-center justify-between border-t border-[var(--border-soft)] pt-2.5 font-mono text-[11px] text-[var(--text-2)] tnum">
          <div className="flex items-center gap-2.5">
            <span>
              {formatNumber(project.scene_count, locale)}{" "}
              <span className="text-[var(--text-3)]">{locale === "ar" ? "مشاهد" : "sc"}</span>
            </span>
            <span>
              {formatNumber(project.render_count, locale)}{" "}
              <span className="text-[var(--text-3)]">{locale === "ar" ? "تصيير" : "rnd"}</span>
            </span>
          </div>
          <span
            title={formatDate(project.last_activity, locale)}
            className="text-[10px] text-[var(--text-3)]"
          >
            {formatRelativeTime(project.last_activity, locale)}
          </span>
        </div>
      </div>
    </a>
  );
}

function PipelineLauncherModal({
  open,
  preselectedPipeline,
  pipelines,
  locale,
  onClose,
}: {
  open: boolean;
  preselectedPipeline: string | null;
  pipelines: PipelineSpec[];
  locale: "en" | "ar";
  onClose: () => void;
}) {
  const [pipelineType, setPipelineType] = useState(preselectedPipeline || pipelines[0]?.id || "cinematic");
  const [title, setTitle] = useState("");
  const [projectId, setProjectId] = useState("");
  const [idEdited, setIdEdited] = useState(false);
  const [playbook, setPlaybook] = useState<string>("clean-professional");
  const [brief, setBrief] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [fallbackCmd, setFallbackCmd] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (open) {
      setPipelineType(preselectedPipeline || pipelines[0]?.id || "cinematic");
      setErrorMsg(null);
      setFallbackCmd(null);
      setCopied(false);
    }
  }, [open, preselectedPipeline, pipelines]);

  if (!open) return null;

  const selectedSpec = pipelines.find((p) => p.id === pipelineType) || pipelines[0];

  const handleTitleChange = (val: string) => {
    setTitle(val);
    if (!idEdited) {
      const slug = val
        .toLowerCase()
        .trim()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-+|-+$/g, "");
      setProjectId(slug);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setErrorMsg(null);
    setFallbackCmd(null);

    const effectiveId =
      projectId.trim() ||
      `${pipelineType}-${formatNumber(Math.floor(Date.now() / 1000) % 10000, "en")}`;

    const res = await createProject({
      project_id: effectiveId,
      title: title.trim() || effectiveId,
      pipeline_type: pipelineType,
      style_playbook: playbook,
      brief,
    });

    setSubmitting(false);
    if (!res.ok) {
      setErrorMsg(res.error || "Could not create project via API");
      setFallbackCmd(res.fallbackCommand || null);
    }
  };

  const handleCopyFallback = async () => {
    if (!fallbackCmd) return;
    try {
      await navigator.clipboard.writeText(fallbackCmd);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard restrictions
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ backgroundColor: "var(--modal-backdrop)" }}
      role="dialog"
      aria-modal="true"
      aria-label={locale === "ar" ? "إطلاق خط إنتاج جديد" : "Launch New Production"}
    >
      <div className="w-full max-w-2xl overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--surface)] shadow-console">
        <div className="clapper-bar h-2 w-full" />
        <div className="flex items-center justify-between border-b border-[var(--border)] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Clapperboard className="h-4 w-4 text-[var(--amber)]" />
            <div>
              <h2 className="text-sm font-semibold text-[var(--text)]">
                {locale === "ar" ? "إطلاق إنتاج جديد" : "Launch New Production"}
              </h2>
              <p className="font-mono text-[11px] text-[var(--text-3)]">
                POST /api/projects · {formatNumber(pipelines.length, locale)}{" "}
                {locale === "ar" ? "مسار متاح" : "pipelines available"}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1.5 text-[var(--text-2)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
            aria-label="Close launcher"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 p-5">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block font-mono text-[11px] uppercase tracking-wider text-[var(--text-2)]">
                {locale === "ar" ? "خط الإنتاج (30 مسار)" : "Pipeline (30 catalog)"}
              </label>
              <select
                value={pipelineType}
                onChange={(e) => setPipelineType(e.target.value)}
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-sm text-[var(--text)] focus:border-[var(--amber)] focus:outline-none"
              >
                {pipelines.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.id} — {locale === "ar" ? p.titleAr : p.title}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1.5 block font-mono text-[11px] uppercase tracking-wider text-[var(--text-2)]">
                {locale === "ar" ? "الأسلوب البصري" : "Style Playbook"}
              </label>
              <select
                value={playbook}
                onChange={(e) => setPlaybook(e.target.value)}
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 font-mono text-xs text-[var(--text)] focus:border-[var(--amber)] focus:outline-none"
              >
                {STYLE_PLAYBOOKS.map((sb) => (
                  <option key={sb} value={sb}>
                    {sb}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {selectedSpec && (
            <div className="rounded-md border border-[var(--border-soft)] bg-[var(--surface-2)] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-[11px] font-medium text-[var(--amber)]">
                  {selectedSpec.engineBadge}
                </span>
                <span className="font-mono text-[10px] text-[var(--text-3)] tnum">
                  {formatNumber(selectedSpec.stages.length, locale)}{" "}
                  {locale === "ar" ? "مراحل" : "stages"}:{" "}
                  {selectedSpec.stages.join(" → ")}
                </span>
              </div>
              <p className="mt-1 text-xs text-[var(--text-2)]">{selectedSpec.description}</p>
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block font-mono text-[11px] uppercase tracking-wider text-[var(--text-2)]">
                {locale === "ar" ? "عنوان المشروع" : "Production Title"}
              </label>
              <input
                type="text"
                required
                value={title}
                onChange={(e) => handleTitleChange(e.target.value)}
                placeholder={locale === "ar" ? "مثال: إعلان خريف ميزون" : "e.g. Autumn Maison Film"}
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-sm text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--amber)] focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1.5 block font-mono text-[11px] uppercase tracking-wider text-[var(--text-2)]">
                {locale === "ar" ? "معرف المشروع (Slug)" : "Project ID (Slug)"}
              </label>
              <input
                type="text"
                required
                value={projectId}
                onChange={(e) => {
                  setIdEdited(true);
                  setProjectId(e.target.value);
                }}
                placeholder="autumn-maison-film"
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 font-mono text-xs text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--amber)] focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block font-mono text-[11px] uppercase tracking-wider text-[var(--text-2)]">
              {locale === "ar" ? "الملخص الإبداعي" : "Creative Brief / Intent"}
            </label>
            <textarea
              rows={3}
              value={brief}
              onChange={(e) => setBrief(e.target.value)}
              placeholder={
                locale === "ar"
                  ? "صف المشهد أو الأسلوب أو معايير الجودة المطلوبة..."
                  : "Describe visual language, aspect ratio, Runway MCP constraints, or editorial direction..."
              }
              className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-sm text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--amber)] focus:outline-none"
            />
          </div>

          {errorMsg && (
            <div className="rounded-md border border-[var(--red)]/40 bg-[var(--red-dim)] p-3 text-xs text-[var(--text)]">
              <div className="font-medium text-[var(--red)]">{errorMsg}</div>
              {fallbackCmd && (
                <div className="mt-2 flex items-center justify-between gap-2 rounded bg-[var(--bg)]/70 px-2.5 py-1.5 font-mono text-[11px]">
                  <code className="truncate text-[var(--amber)]">{fallbackCmd}</code>
                  <button
                    type="button"
                    onClick={handleCopyFallback}
                    className="inline-flex shrink-0 items-center gap-1 rounded border border-[var(--border)] px-2 py-0.5 text-[10px] hover:border-[var(--amber)]"
                  >
                    {copied ? <Check className="h-3 w-3 text-[var(--green)]" /> : <Copy className="h-3 w-3" />}
                    {copied ? "Copied" : "Copy CLI"}
                  </button>
                </div>
              )}
            </div>
          )}

          <div className="flex items-center justify-between border-t border-[var(--border)] pt-4">
            <span className="font-mono text-[11px] text-[var(--text-3)]">
              {locale === "ar"
                ? "بوابة Runway MCP تتطلب موافقة قبل الصرف"
                : "Runway MCP quote gate enforced before paid gen"}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-md border border-[var(--border)] px-3.5 py-2 text-xs font-medium text-[var(--text-2)] hover:text-[var(--text)]"
              >
                {locale === "ar" ? "إلغاء" : "Cancel"}
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-1.5 rounded-md bg-[var(--amber)] px-4 py-2 text-xs font-semibold text-[#111] transition-opacity hover:opacity-90 disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5" />
                {submitting
                  ? locale === "ar"
                    ? "جاري الإنشاء..."
                    : "Creating..."
                  : locale === "ar"
                    ? "إنشاء وفتح اللوحة"
                    : "Create & Open Stage"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}

function PipelineSampleModal({
  pipeline,
  locale,
  onClose,
  onLaunch,
  onOpenWorkbench,
}: {
  pipeline: PipelineSpec | null;
  locale: "en" | "ar";
  onClose: () => void;
  onLaunch: (id: string) => void;
  onOpenWorkbench: (wb: WorkbenchId) => void;
}) {
  useEffect(() => {
    if (!pipeline) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey, true);
    return () => document.removeEventListener("keydown", onKey, true);
  }, [pipeline, onClose]);

  if (!pipeline) return null;
  // Only pipelines with a recorded sample have a poster; never invent a path that 404s.
  const poster = pipeline.sample?.poster || undefined;
  const video = pipeline.sample?.video;
  const showcase = pipeline.sample?.showcase;
  const mediaKind = pipeline.sample?.mediaKind || pipeline.engineBadge;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`${pipeline.title} Sample Preview`}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="flex w-full max-w-3xl flex-col overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--surface)] shadow-console"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[var(--border)] px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-wider text-[var(--amber)]">
              <span>{pipeline.id}</span>
              <span className="rounded border border-[var(--border)] bg-[var(--surface-2)] px-1.5 py-0.5 text-[10px] text-[var(--text-2)]">
                {mediaKind}
              </span>
            </div>
            <h3 className="mt-0.5 text-base font-semibold text-[var(--text)]">
              {locale === "ar" ? pipeline.titleAr : pipeline.title}
            </h3>
          </div>
          <button
            type="button"
            aria-label="Close sample preview"
            onClick={onClose}
            className="rounded-md p-1.5 text-[var(--text-2)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="bg-black">
          {video ? (
            <video
              key={video}
              src={video}
              poster={poster}
              controls
              autoPlay
              loop
              muted
              playsInline
              className="aspect-video w-full object-contain"
            />
          ) : showcase || poster ? (
            <img
              src={showcase || poster}
              alt={pipeline.title}
              className="aspect-video w-full object-contain"
            />
          ) : (
            <div className="flex aspect-video w-full items-center justify-center font-mono text-xs text-[var(--text-3)]">
              {locale === "ar" ? "لا توجد عينة لهذا الخط بعد" : "No sample for this pipeline yet"}
            </div>
          )}
        </div>

        <div className="space-y-3 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-mono text-xs text-[var(--text-2)]">
              {pipeline.sample?.outputSpec || pipeline.engineBadge}
            </span>
            <span className="font-mono text-[11px] text-[var(--text-3)]">
              {formatNumber(pipeline.stages.length, locale)} stages · {pipeline.category}
            </span>
          </div>

          <p className="text-xs leading-relaxed text-[var(--text-2)]">
            {locale === "ar"
              ? pipeline.sample?.captionAr || pipeline.description
              : pipeline.sample?.caption || pipeline.description}
          </p>

          <div className="flex flex-wrap gap-1.5">
            {pipeline.stages.map((st, idx) => (
              <span
                key={`${st}-${idx}`}
                className="rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 font-mono text-[10px] text-[var(--text-2)]"
              >
                {idx + 1}. {st}
              </span>
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[var(--border-soft)] pt-3">
            {pipeline.workbench !== "command-hub" && (
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onOpenWorkbench(pipeline.workbench);
                }}
                className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-1.5 font-mono text-xs text-[var(--text)] hover:border-[var(--amber)]"
              >
                <ArrowUpRight className="h-3.5 w-3.5" />
                {locale === "ar" ? "فتح مساحة العمل" : "Open Workbench"}
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                onClose();
                onLaunch(pipeline.id);
              }}
              className="inline-flex items-center gap-1.5 rounded-md bg-[var(--amber)] px-4 py-1.5 text-xs font-semibold text-[#111] hover:opacity-90"
            >
              <Plus className="h-3.5 w-3.5" />
              {locale === "ar" ? "إطلاق خط الإنتاج" : "Launch This Pipeline"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function PipelineCard({
  pipe,
  locale,
  onPreview,
  onLaunch,
}: {
  pipe: PipelineSpec;
  locale: "en" | "ar";
  onPreview: (p: PipelineSpec) => void;
  onLaunch: (id: string) => void;
}) {
  const [hovered, setHovered] = useState(false);
  // Only pipelines with a recorded sample have a poster; never invent a path that 404s.
  const posterUrl = pipe.sample?.poster || undefined;
  const videoUrl = pipe.sample?.video;
  const mediaKind = pipe.sample?.mediaKind || pipe.engineBadge;

  return (
    <div
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      className="group flex flex-col justify-between overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)] transition-colors hover:border-[var(--amber)]/60"
    >
      <div>
        <div
          onClick={() => onPreview(pipe)}
          className="relative aspect-video w-full cursor-pointer overflow-hidden bg-[#0c0d12]"
        >
          {posterUrl ? (
            <img
              src={posterUrl}
              alt={pipe.title}
              loading="lazy"
              className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.03]"
            />
          ) : (
            <div className="flex h-full w-full items-center justify-center px-4 text-center font-mono text-[11px] text-[var(--text-3)]">
              {locale === "ar" ? "لا توجد عينة بعد" : "No sample yet"}
            </div>
          )}
          {hovered && videoUrl && (
            <video
              src={videoUrl}
              poster={posterUrl}
              autoPlay
              muted
              loop
              playsInline
              className="absolute inset-0 h-full w-full object-cover"
            />
          )}
          <span className="absolute start-2 top-2 inline-flex items-center gap-1 rounded border border-white/15 bg-black/75 px-2 py-0.5 font-mono text-[10px] font-medium text-[var(--amber)] backdrop-blur-sm">
            {videoUrl ? <Play className="h-2.5 w-2.5" /> : <Eye className="h-2.5 w-2.5" />}
            {mediaKind}
          </span>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onPreview(pipe);
            }}
            className="absolute bottom-2 end-2 inline-flex items-center gap-1 rounded border border-white/20 bg-black/80 px-2 py-0.5 font-mono text-[10px] text-[#f3efe6] opacity-90 backdrop-blur-sm transition-colors hover:border-[var(--amber)] hover:text-[var(--amber)]"
          >
            <Eye className="h-3 w-3" />
            {locale === "ar" ? "معاينة" : "Preview"}
          </button>
        </div>

        <div className="p-4 pb-3">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono text-xs font-semibold text-[var(--amber)]">
              {pipe.id}
            </span>
            <span className="rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 font-mono text-[10px] text-[var(--text-2)]">
              {pipe.engineBadge}
            </span>
          </div>
          <h3 className="mt-1.5 text-sm font-medium text-[var(--text)]">
            {locale === "ar" ? pipe.titleAr : pipe.title}
          </h3>
          <p className="mt-1 line-clamp-2 text-xs text-[var(--text-2)]">
            {pipe.description}
          </p>
        </div>
      </div>

      <div className="flex items-center justify-between border-t border-[var(--border-soft)] px-4 py-3">
        <span className="font-mono text-[10px] text-[var(--text-3)] tnum">
          {formatNumber(pipe.stages.length, locale)}{" "}
          {locale === "ar" ? "مراحل" : "stages"} · {pipe.category}
        </span>
        <button
          type="button"
          onClick={() => onLaunch(pipe.id)}
          className="inline-flex items-center gap-1 rounded border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1 font-mono text-[11px] font-medium text-[var(--text)] transition-colors hover:border-[var(--amber)] hover:text-[var(--amber)]"
        >
          <Plus className="h-3 w-3" />
          {locale === "ar" ? "إطلاق" : "Launch"}
        </button>
      </div>
    </div>
  );
}

export function CommandHub() {
  const {
    locale,
    projects,
    projectsLoading,
    projectsError,
    pipelines,
    doctor,
    doctorLastChecked,
    doctorProbing,
    launcherOpen,
    launcherPreselectedPipeline,
  } = useStudioStore();

  const [pipelineSearch, setPipelineSearch] = useState("");
  const [selectedPillar, setSelectedPillar] = useState<StudioPillarId | "all">("all");
  const [previewPipeline, setPreviewPipeline] = useState<PipelineSpec | null>(null);
  const [projectSearch, setProjectSearch] = useState("");
  const [projectFilter, setProjectFilter] = useState<"all" | "live" | "awaiting" | "print">("all");

  const filteredPipelines = useMemo(() => {
    const q = pipelineSearch.trim().toLowerCase();
    return pipelines.filter((p) => {
      if (selectedPillar !== "all" && p.pillar !== selectedPillar) return false;
      if (!q) return true;
      return (
        p.id.toLowerCase().includes(q) ||
        p.title.toLowerCase().includes(q) ||
        p.titleAr.toLowerCase().includes(q) ||
        p.category.toLowerCase().includes(q) ||
        p.engineBadge.toLowerCase().includes(q) ||
        p.description.toLowerCase().includes(q)
      );
    });
  }, [pipelines, pipelineSearch, selectedPillar]);

  const filteredProjects = useMemo(() => {
    const q = projectSearch.trim().toLowerCase();
    return projects.filter((p) => {
      if (projectFilter === "live" && !p.live) return false;
      if (projectFilter === "awaiting" && !p.awaiting_human) return false;
      if (
        projectFilter === "print" &&
        !["editorial-magazine", "magazine", "image-studio", "maison-issue", "maison-campaign", "maison-drawing-series", "family-tree"].includes(
          p.pipeline_type
        )
      ) {
        return false;
      }
      if (!q) return true;
      return (
        p.project_id.toLowerCase().includes(q) ||
        p.title.toLowerCase().includes(q) ||
        p.pipeline_type.toLowerCase().includes(q)
      );
    });
  }, [projects, projectSearch, projectFilter]);

  const liveCount = useMemo(() => projects.filter((p) => p.live).length, [projects]);
  const awaitingCount = useMemo(() => projects.filter((p) => p.awaiting_human).length, [projects]);

  const jumpWorkbench = (wb: WorkbenchId) => {
    studioActions.setWorkbench(wb);
  };

  return (
    <div className="space-y-8">
      {/* 1. Hardware & Toolchain Doctor Strip */}
      <section aria-label="Toolchain Doctor" className="studio-panel rounded-xl p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Cpu className="h-4 w-4 text-[var(--amber)]" />
            <span className="font-mono text-xs font-semibold uppercase tracking-[0.14em] text-[var(--text)]">
              {locale === "ar" ? "فحص العتاد وسلسلة الأدوات" : "Hardware & Toolchain Doctor"}
            </span>
            <span className="rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 font-mono text-[10px] text-[var(--text-2)] tnum">
              {formatNumber(doctor.length, locale)}{" "}
              {locale === "ar" ? "أنظمة فرعية" : "subsystems"}
            </span>
          </div>

          <div className="flex items-center gap-3">
            {doctorLastChecked && (
              <span className="font-mono text-[11px] text-[var(--text-3)] tnum">
                {locale === "ar" ? "آخر فحص:" : "Checked"}{" "}
                {formatDate(doctorLastChecked, locale, {
                  hour: "2-digit",
                  minute: "2-digit",
                  second: "2-digit",
                  hour12: false,
                })}
              </span>
            )}
            <button
              type="button"
              onClick={() => void runDoctorProbe()}
              disabled={doctorProbing}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1 font-mono text-[11px] text-[var(--text-2)] transition-colors hover:border-[var(--amber)] hover:text-[var(--text)] disabled:opacity-50"
            >
              <RefreshCw className={`h-3 w-3 ${doctorProbing ? "animate-spin" : ""}`} />
              {locale === "ar" ? "إعادة الفحص" : "Re-probe"}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
          {doctor.map((tool) => (
            <DoctorChip key={tool.id} tool={tool} locale={locale} />
          ))}
        </div>
      </section>

      {/* 2. Hero Slate + 6 Omnimedia Studio Pillars */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.2em] text-[var(--amber)]">
              <Activity className="h-3.5 w-3.5" />
              <span>{locale === "ar" ? "استوديو الوسائط المتعددة" : "OMNIMEDIA PRODUCTION CONSOLE"}</span>
            </div>
            <h1 className="mt-1 font-display text-2xl font-medium tracking-tight text-[var(--text)] sm:text-3xl">
              {locale === "ar"
                ? "مركز قيادة أوبن مونتاج"
                : "Every Workbench. Every Deterministic Pipeline."}
            </h1>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => studioActions.openLauncher(null)}
              className="inline-flex items-center gap-2 rounded-md bg-[var(--amber)] px-4 py-2 text-xs font-semibold text-[#111] shadow-sm transition-opacity hover:opacity-90"
            >
              <Plus className="h-4 w-4" />
              {locale === "ar" ? "إطلاق إنتاج جديد" : "New Production"}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {STUDIO_PILLARS.map((pillar, idx) => {
            const isSelected = selectedPillar === pillar.id;
            const accentColor =
              pillar.accent === "amber"
                ? "text-[var(--amber)] border-[var(--amber)]/40"
                : pillar.accent === "green"
                  ? "text-[var(--green)] border-[var(--green)]/40"
                  : pillar.accent === "blue"
                    ? "text-[var(--blue)] border-[var(--blue)]/40"
                    : "text-[var(--red)] border-[var(--red)]/40";

            return (
              <motion.div
                key={pillar.id}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.24, delay: idx * 0.03 }}
                className={`group flex flex-col justify-between rounded-xl border p-4 transition-colors ${
                  isSelected
                    ? "border-[var(--amber)] bg-[var(--surface-2)]"
                    : "border-[var(--border)] bg-[var(--surface)] hover:border-[var(--text-3)]"
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-[10px] font-medium ${accentColor}`}
                    >
                      {PILLAR_ICONS[pillar.id]}
                      <span>0{formatNumber(idx + 1, locale)}</span>
                    </span>
                    <span className="font-mono text-[10px] tracking-wider text-[var(--text-3)]">
                      {pillar.metricsLabel}
                    </span>
                  </div>

                  <h2 className="mt-3 text-base font-semibold text-[var(--text)]">
                    {locale === "ar" ? pillar.titleAr : pillar.title}
                  </h2>
                  <p className="mt-1 text-xs leading-relaxed text-[var(--text-2)]">
                    {pillar.subtitle}
                  </p>
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-[var(--border-soft)] pt-3">
                  <button
                    type="button"
                    onClick={() =>
                      setSelectedPillar((prev) => (prev === pillar.id ? "all" : pillar.id))
                    }
                    className="font-mono text-[11px] text-[var(--text-2)] hover:text-[var(--amber)] tnum"
                  >
                    {isSelected
                      ? locale === "ar"
                        ? "عرض كل المسارات"
                        : "Clear filter"
                      : `${formatNumber(pillar.pipelineCount, locale)} ${
                          locale === "ar" ? "مسارات" : "pipelines"
                        }`}
                  </button>

                  {pillar.workbench !== "command-hub" && (
                    <button
                      type="button"
                      onClick={() => jumpWorkbench(pillar.workbench)}
                      className="inline-flex items-center gap-1 font-mono text-[11px] font-medium text-[var(--amber)] hover:underline"
                    >
                      {locale === "ar" ? "فتح مساحة العمل" : "Open Workbench"}
                      <ArrowUpRight className="h-3 w-3" />
                    </button>
                  )}
                </div>
              </motion.div>
            );
          })}
        </div>
      </section>

      {/* 3. Live Project Deck */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <Layers className="h-4 w-4 text-[var(--amber)]" />
            <h2 className="text-base font-semibold text-[var(--text)]">
              {locale === "ar" ? "المشاريع النشطة والأرشيف" : "Live Project Deck"}
            </h2>
            <span className="rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 font-mono text-[11px] text-[var(--text-2)] tnum">
              {formatNumber(projects.length, locale)}
            </span>
            {liveCount > 0 && (
              <span className="rounded border border-[var(--green)]/40 bg-[var(--green-dim)] px-2 py-0.5 font-mono text-[10px] text-[var(--green)] tnum">
                {formatNumber(liveCount, locale)} {locale === "ar" ? "مباشر" : "LIVE"}
              </span>
            )}
            {awaitingCount > 0 && (
              <span className="rounded border border-[var(--amber)]/40 bg-[var(--amber-dim)] px-2 py-0.5 font-mono text-[10px] text-[var(--amber)] tnum">
                {formatNumber(awaitingCount, locale)} {locale === "ar" ? "بانتظار المراجعة" : "AWAITING"}
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute start-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-3)]" />
              <input
                type="search"
                value={projectSearch}
                onChange={(e) => setProjectSearch(e.target.value)}
                placeholder={locale === "ar" ? "بحث في المشاريع..." : "Filter projects..."}
                className="w-52 rounded-md border border-[var(--border)] bg-[var(--surface)] py-1.5 pe-3 ps-8 text-xs text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--amber)] focus:outline-none"
              />
            </div>

            <div className="flex items-center rounded-md border border-[var(--border)] bg-[var(--surface)] p-0.5 font-mono text-[11px]">
              {(
                [
                  ["all", locale === "ar" ? "الكل" : "All"],
                  ["live", locale === "ar" ? "مباشر" : "Live"],
                  ["awaiting", locale === "ar" ? "بانتظارك" : "Awaiting"],
                  ["print", locale === "ar" ? "طباعة" : "Print"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setProjectFilter(key)}
                  className={`rounded px-2.5 py-1 transition-colors ${
                    projectFilter === key
                      ? "bg-[var(--surface-3)] text-[var(--amber)]"
                      : "text-[var(--text-2)] hover:text-[var(--text)]"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {projectsError && (
          <div className="rounded-lg border border-[var(--red)]/40 bg-[var(--red-dim)] px-4 py-3 font-mono text-xs text-[var(--red)]">
            GET /api/projects: {projectsError}
          </div>
        )}

        {projectsLoading ? (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {[0, 1, 2, 3].map((i) => (
              <div
                key={i}
                className="h-64 animate-pulse rounded-lg border border-[var(--border)] bg-[var(--surface)]"
              />
            ))}
          </div>
        ) : filteredProjects.length === 0 ? (
          <div className="paper-card rounded-xl border border-[var(--border)] p-6">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <p className="font-mono text-[11px] uppercase tracking-widest opacity-70">
                  BACKLOT ARCHIVE CARD
                </p>
                <h3 className="mt-1 font-editorial text-xl font-semibold">
                  {projects.length === 0
                    ? locale === "ar"
                      ? "لا توجد مشاريع في الاستوديو بعد"
                      : "No productions in projects/ yet"
                    : locale === "ar"
                      ? "لا توجد مشاريع تطابق التصفية"
                      : "No projects match the current filter"}
                </h3>
                <p className="mt-1 text-xs opacity-80">
                  {locale === "ar"
                    ? "أطلق أول مشروع من كتالوج الـ 30 مسار بالأسفل."
                    : "Launch a new production from the 30-pipeline catalog below to stream live stages here."}
                </p>
              </div>
              <button
                type="button"
                onClick={() => studioActions.openLauncher(null)}
                className="rounded-md bg-[var(--cream-ink)] px-4 py-2 font-mono text-xs font-medium text-[var(--cream)] hover:opacity-90"
              >
                + {locale === "ar" ? "مشروع جديد" : "New Production"}
              </button>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {filteredProjects.map((project) => (
              <ProjectCard key={project.project_id} project={project} locale={locale} />
            ))}
          </div>
        )}
      </section>

      {/* 4. Searchable Pipeline Launcher Catalog */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Clapperboard className="h-4 w-4 text-[var(--amber)]" />
            <h2 className="text-base font-semibold text-[var(--text)]">
              {locale === "ar" ? "مُطلق خطوط الإنتاج" : "Pipeline Launcher"}
            </h2>
            <span className="rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 font-mono text-[11px] text-[var(--text-2)] tnum">
              {formatNumber(filteredPipelines.length, locale)} / {formatNumber(pipelines.length, locale)}
            </span>
          </div>

          <div className="relative w-full sm:w-72">
            <Search className="pointer-events-none absolute start-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-3)]" />
            <input
              type="search"
              value={pipelineSearch}
              onChange={(e) => setPipelineSearch(e.target.value)}
              placeholder={
                locale === "ar" ? "ابحث في خطوط الإنتاج..." : "Search pipelines (e.g. family tree, maison, relight, runway)..."
              }
              className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] py-1.5 pe-3 ps-8 text-xs text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--amber)] focus:outline-none"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setSelectedPillar("all")}
            className={`rounded-md border px-2.5 py-1 font-mono text-[11px] transition-colors tnum ${
              selectedPillar === "all"
                ? "border-[var(--amber)] bg-[var(--amber-dim)] text-[var(--amber)]"
                : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-2)] hover:text-[var(--text)]"
            }`}
          >
            {locale === "ar" ? "الكل" : "All"} ({formatNumber(pipelines.length, locale)})
          </button>
          {STUDIO_PILLARS.map((pl) => (
            <button
              key={pl.id}
              type="button"
              onClick={() => setSelectedPillar(pl.id)}
              className={`rounded-md border px-2.5 py-1 font-mono text-[11px] transition-colors ${
                selectedPillar === pl.id
                  ? "border-[var(--amber)] bg-[var(--amber-dim)] text-[var(--amber)]"
                  : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-2)] hover:text-[var(--text)]"
              }`}
            >
              {locale === "ar" ? pl.titleAr : pl.title}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
          {filteredPipelines.map((pipe) => (
            <PipelineCard
              key={pipe.id}
              pipe={pipe}
              locale={locale}
              onPreview={setPreviewPipeline}
              onLaunch={(id) => studioActions.openLauncher(id)}
            />
          ))}
        </div>
      </section>

      <PipelineSampleModal
        pipeline={previewPipeline}
        locale={locale}
        onClose={() => setPreviewPipeline(null)}
        onLaunch={(id) => studioActions.openLauncher(id)}
        onOpenWorkbench={jumpWorkbench}
      />

      <PipelineLauncherModal
        open={launcherOpen}
        preselectedPipeline={launcherPreselectedPipeline}
        pipelines={pipelines}
        locale={locale}
        onClose={() => studioActions.closeLauncher()}
      />
    </div>
  );
}

export default CommandHub;
