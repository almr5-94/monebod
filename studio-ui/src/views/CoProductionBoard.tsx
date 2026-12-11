import React, { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Coins,
  FileText,
  Film,
  Layers,
  Loader2,
  Play,
  RefreshCw,
  RotateCcw,
  Save,
  Sparkles,
  Video,
} from "lucide-react";
import { CopilotRail } from "../components/CopilotRail";
import { NleTimeline, type ReplaySnapshot } from "../components/NleTimeline";
import {
  RunwayElectionModal,
  type RunwayElectionResult,
} from "../components/RunwayElectionModal";
import {
  fetchProjectState,
  studioActions,
  useStudioStore,
  type BoardStage,
  type BoardState,
} from "../store/studioStore";
import {
  formatCurrency,
  formatDate,
  formatNumber,
  formatTimecode,
  mediaURL,
  thumbURL,
  type StudioLocale,
} from "../utils/formatters";

type WorkspaceTab = "storyboard" | "script" | "archive";

interface TakeAsset {
  id?: string;
  type?: string;
  path?: string;
  exists?: boolean;
  renderable?: boolean;
  prompt?: string;
  model?: string;
  source_tool?: string;
  provider?: string;
  cost_usd?: number;
  quality_score?: number;
  duration_seconds?: number;
  resolution?: string;
  snapshot?: boolean;
  archived?: boolean;
  [key: string]: unknown;
}

interface StoryboardScene {
  id: string;
  type?: string;
  description?: string;
  start_seconds?: number;
  end_seconds?: number;
  duration_seconds?: number | null;
  hero_moment?: boolean;
  shot_language?: string;
  shot_intent?: string;
  framing?: string;
  movement?: string;
  narration?: string;
  section_label?: string;
  required_assets?: unknown[];
  visual?: TakeAsset | null;
  takes?: TakeAsset[];
  audio?: TakeAsset[];
  generating?: boolean;
  generating_tool?: string | null;
}

interface ScriptSection {
  id?: string;
  label?: string;
  text?: string;
  speaker?: string;
  start_seconds?: number;
  end_seconds?: number;
  [key: string]: unknown;
}

const KNOWN_ARTIFACTS = [
  "script",
  "scene_plan",
  "brief",
  "proposal_packet",
  "asset_manifest",
  "edit_decisions",
  "research_brief",
  "render_report",
  "final_review",
  "publish_log",
] as const;

function isVideoPath(path?: string): boolean {
  return Boolean(path && /\.(mp4|webm|mov)$/i.test(path));
}

function strOr(val: unknown, fallback = ""): string {
  return typeof val === "string" ? val : fallback;
}

async function postProjectAction(
  projectId: string,
  action: "approve" | "revise" | "execute",
  body: Record<string, unknown>
): Promise<Record<string, unknown>> {
  const res = await fetch(`/api/project/${encodeURIComponent(projectId)}/${action}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(body),
  });
  let payload: Record<string, unknown> = {};
  try {
    payload = (await res.json()) as Record<string, unknown>;
  } catch {
    // non-json
  }
  if (!res.ok) {
    const detail = strOr(payload.detail) || strOr(payload.error) || `HTTP ${res.status}`;
    throw new Error(detail);
  }
  return payload;
}

async function putProjectArtifact(
  projectId: string,
  artifactName: string,
  data: Record<string, unknown>
): Promise<Record<string, unknown>> {
  const res = await fetch(
    `/api/project/${encodeURIComponent(projectId)}/artifact/${encodeURIComponent(artifactName)}`,
    {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(data),
    }
  );
  let payload: Record<string, unknown> = {};
  try {
    payload = (await res.json()) as Record<string, unknown>;
  } catch {
    // non-json
  }
  if (!res.ok) {
    const detail = strOr(payload.detail) || strOr(payload.error) || `HTTP ${res.status}`;
    throw new Error(detail);
  }
  return payload;
}

function EmptyProjectSelector({ locale }: { locale: StudioLocale }) {
  const { projects } = useStudioStore();
  const isAr = locale === "ar";
  return (
    <div className="studio-panel rounded-xl p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-xl font-medium text-[var(--text)]">
            {isAr ? "لوحة الإنتاج المشترك" : "Co-Production Board"}
          </h2>
          <p className="mt-1 text-xs text-[var(--text-2)]">
            {isAr
              ? "اختر مشروعاً من القائمة أدناه لفتح مسار المراحل والمونتاج وبوابات الاعتماد."
              : "Select an active project to inspect its stage rail, screenplay editor, storyboard takes, NLE timeline, and co-pilot rail."}
          </p>
        </div>
        <button
          type="button"
          onClick={() => studioActions.setWorkbench("command-hub", null)}
          className="rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-1.5 font-mono text-xs text-[var(--text-2)] hover:border-[var(--amber)] hover:text-[var(--text)]"
        >
          {isAr ? "مركز القيادة" : "Command Hub"}
        </button>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {projects.map((p) => (
          <button
            key={p.project_id}
            type="button"
            onClick={() => studioActions.openProject(p.project_id, "co-production")}
            className="flex items-center justify-between rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-4 py-3 text-start transition-colors hover:border-[var(--amber)]"
          >
            <div className="min-w-0">
              <div className="truncate text-sm font-medium text-[var(--text)]">{p.title}</div>
              <div className="mt-0.5 font-mono text-[11px] text-[var(--text-3)]">
                {p.pipeline_type} · {p.active_stage || "ready"}
              </div>
            </div>
            <span className="shrink-0 font-mono text-[11px] text-[var(--amber)] tnum">
              {formatNumber(p.scene_count, locale)} sc
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}

export function CoProductionBoard() {
  const {
    locale,
    activeProjectId,
    activeProject,
    activeProjectLoading,
    activeProjectError,
  } = useStudioStore();
  const isAr = locale === "ar";

  const [selectedStageName, setSelectedStageName] = useState<string>("");
  const [stageBusy, setStageBusy] = useState<"approve" | "revise" | "execute" | null>(null);
  const [stageNotice, setStageNotice] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [revisionOpen, setRevisionOpen] = useState<boolean>(false);
  const [revisionNote, setRevisionNote] = useState<string>("");
  const [executeTool, setExecuteTool] = useState<string>("");
  const [electionIdInput, setElectionIdInput] = useState<string>("");

  // Workspace sub-tabs & timeline sync
  const [workspaceTab, setWorkspaceTab] = useState<WorkspaceTab>("storyboard");
  const [selectedSceneId, setSelectedSceneId] = useState<string | null>(null);
  const [playheadSeconds, setPlayheadSeconds] = useState<number>(0);
  const [activeTakeByScene, setActiveTakeByScene] = useState<Record<string, number>>({});
  const [replaySnapshot, setReplaySnapshot] = useState<ReplaySnapshot | null>(null);

  // Artifact & Screenplay editor
  const [selectedArtifact, setSelectedArtifact] = useState<string>("script");
  const [editorMode, setEditorMode] = useState<"structured" | "json">("structured");
  const [artifactJsonText, setArtifactJsonText] = useState<string>("{}");
  const [artifactDirty, setArtifactDirty] = useState<boolean>(false);
  const [artifactSaving, setArtifactSaving] = useState<boolean>(false);
  const [artifactNotice, setArtifactNotice] = useState<{ kind: "ok" | "err"; text: string } | null>(
    null
  );

  // Runway MCP Election modal
  const [runwayModalOpen, setRunwayModalOpen] = useState<boolean>(false);
  const [runwayDefaultPrompt, setRunwayDefaultPrompt] = useState<string>("");
  const [runwayDefaultSceneId, setRunwayDefaultSceneId] = useState<string>("");

  const project: BoardState | null = activeProject;

  // Auto-select the awaiting_human or in_progress or first stage
  useEffect(() => {
    if (!project || !project.stages.length) return;
    if (selectedStageName && project.stages.some((s) => s.name === selectedStageName)) return;
    const priority =
      project.stages.find((s) => s.status === "awaiting_human") ||
      project.stages.find((s) => s.status === "in_progress") ||
      project.stages.find((s) => s.status !== "completed") ||
      project.stages[0];
    setSelectedStageName(priority.name);
  }, [project, selectedStageName]);

  const stages = project?.stages || [];
  const selectedStage: BoardStage | null = useMemo(
    () => stages.find((s) => s.name === selectedStageName) || stages[0] || null,
    [stages, selectedStageName]
  );

  const scenes: StoryboardScene[] = useMemo(() => {
    const raw = project?.storyboard?.scenes;
    return Array.isArray(raw) ? (raw as unknown as StoryboardScene[]) : [];
  }, [project]);

  useEffect(() => {
    if (scenes.length > 0 && (!selectedSceneId || !scenes.some((s) => s.id === selectedSceneId))) {
      setSelectedSceneId(scenes[0].id);
    }
  }, [scenes, selectedSceneId]);

  const availableArtifacts = useMemo(() => {
    const keys = new Set<string>(KNOWN_ARTIFACTS);
    if (project?.artifacts) {
      for (const k of Object.keys(project.artifacts)) keys.add(k);
    }
    return Array.from(keys);
  }, [project]);

  // Sync editor buffer when switching artifact or project updates (if not dirty)
  useEffect(() => {
    if (!project || artifactDirty) return;
    const current = project.artifacts?.[selectedArtifact];
    setArtifactJsonText(JSON.stringify(current ?? {}, null, 2));
  }, [project, selectedArtifact, artifactDirty]);

  const parsedEditorObj = useMemo<Record<string, unknown> | null>(() => {
    try {
      const parsed = JSON.parse(artifactJsonText);
      return parsed && typeof parsed === "object" && !Array.isArray(parsed)
        ? (parsed as Record<string, unknown>)
        : null;
    } catch {
      return null;
    }
  }, [artifactJsonText]);

  const scriptSections: ScriptSection[] = useMemo(() => {
    if (selectedArtifact !== "script" || !parsedEditorObj) return [];
    const secs = parsedEditorObj.sections;
    return Array.isArray(secs) ? (secs as ScriptSection[]) : [];
  }, [selectedArtifact, parsedEditorObj]);

  // Archive inventory (components/ assets + non-active superseded takes — never deleted)
  const archiveEntries = useMemo(() => {
    const manifest = project?.artifacts?.asset_manifest as
      | { assets?: TakeAsset[] }
      | undefined;
    const allAssets = Array.isArray(manifest?.assets) ? manifest.assets : [];
    const activePaths = new Set(
      scenes.map((sc) => sc.visual?.path).filter((p): p is string => Boolean(p))
    );

    const archivedInComponents = allAssets.filter(
      (a) =>
        (typeof a.path === "string" && a.path.includes("components/")) ||
        a.archived === true
    );
    const supersededTakes: Array<{ sceneId: string; take: TakeAsset }> = [];
    for (const sc of scenes) {
      const takes = Array.isArray(sc.takes) ? sc.takes : [];
      for (const t of takes) {
        if (t.path && !activePaths.has(t.path)) {
          supersededTakes.push({ sceneId: sc.id, take: t });
        }
      }
    }
    return { archivedInComponents, supersededTakes };
  }, [project, scenes]);

  if (!activeProjectId) {
    return <EmptyProjectSelector locale={locale} />;
  }

  if (activeProjectLoading && !project) {
    return (
      <div className="studio-panel rounded-xl p-8 text-center font-mono text-xs text-[var(--text-2)]">
        {isAr ? "جاري تحميل لوحة الإنتاج..." : `Loading ${activeProjectId}...`}
      </div>
    );
  }

  if (activeProjectError || !project) {
    return (
      <div className="studio-panel rounded-xl p-8 text-center">
        <p className="font-mono text-sm font-semibold text-[var(--red)]">
          {activeProjectError || "PROJECT NOT FOUND"}
        </p>
        <button
          type="button"
          onClick={() => studioActions.setWorkbench("command-hub", null)}
          className="mt-4 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-4 py-2 font-mono text-xs text-[var(--text)] hover:border-[var(--amber)]"
        >
          {isAr ? "العودة لمركز القيادة" : "Back to Command Hub"}
        </button>
      </div>
    );
  }

  const totalSec = project.storyboard?.total_duration_seconds;
  const completedCount = stages.filter((s) => s.status === "completed").length;

  async function handleApproveGate() {
    if (!project || !selectedStage) return;
    setStageBusy("approve");
    setStageNotice(null);
    try {
      await postProjectAction(project.project_id, "approve", {
        stage: selectedStage.name,
        human_approved: true,
        reason: `Approved stage ${selectedStage.name} in Backlot Studio`,
      });
      setStageNotice({
        kind: "ok",
        text: isAr
          ? `تم اعتماد المرحلة: ${selectedStage.name}`
          : `Gate approved for ${selectedStage.name}`,
      });
      void fetchProjectState(project.project_id);
    } catch (err) {
      setStageNotice({
        kind: "err",
        text: err instanceof Error ? err.message : "Approve gate failed",
      });
    } finally {
      setStageBusy(null);
    }
  }

  async function handleRequestRevision(e: React.FormEvent) {
    e.preventDefault();
    if (!project || !selectedStage) return;
    setStageBusy("revise");
    setStageNotice(null);
    try {
      await postProjectAction(project.project_id, "revise", {
        stage: selectedStage.name,
        reason: revisionNote.trim() || "Revision requested from Co-Production Board",
        notes: revisionNote.trim(),
      });
      setRevisionOpen(false);
      setRevisionNote("");
      setStageNotice({
        kind: "ok",
        text: isAr
          ? `تم إرسال طلب تعديل للمرحلة: ${selectedStage.name}`
          : `Revision requested for ${selectedStage.name}`,
      });
      void fetchProjectState(project.project_id);
    } catch (err) {
      setStageNotice({
        kind: "err",
        text: err instanceof Error ? err.message : "Revision request failed",
      });
    } finally {
      setStageBusy(null);
    }
  }

  async function handleExecuteStage() {
    if (!project || !selectedStage) return;
    setStageBusy("execute");
    setStageNotice(null);
    try {
      await postProjectAction(project.project_id, "execute", {
        stage: selectedStage.name,
        tool: executeTool.trim() || undefined,
        election_id: electionIdInput.trim() || undefined,
        reason: `Execute ${selectedStage.name} from Backlot Studio`,
      });
      setStageNotice({
        kind: "ok",
        text: isAr
          ? `تم تشغيل المرحلة: ${selectedStage.name}`
          : `Stage execution dispatched: ${selectedStage.name}`,
      });
      void fetchProjectState(project.project_id);
    } catch (err) {
      setStageNotice({
        kind: "err",
        text: err instanceof Error ? err.message : "Stage execution failed",
      });
    } finally {
      setStageBusy(null);
    }
  }

  async function handleSaveArtifact() {
    if (!project || !parsedEditorObj) {
      setArtifactNotice({
        kind: "err",
        text: isAr ? "صيغة JSON غير صالحة" : "Invalid JSON object — fix syntax before saving",
      });
      return;
    }
    setArtifactSaving(true);
    setArtifactNotice(null);
    try {
      await putProjectArtifact(project.project_id, selectedArtifact, parsedEditorObj);
      setArtifactDirty(false);
      setArtifactNotice({
        kind: "ok",
        text: isAr
          ? `تم حفظ ${selectedArtifact}`
          : `Saved ${selectedArtifact}.json`,
      });
      void fetchProjectState(project.project_id);
    } catch (err) {
      setArtifactNotice({
        kind: "err",
        text: err instanceof Error ? err.message : `Failed to save ${selectedArtifact}`,
      });
    } finally {
      setArtifactSaving(false);
    }
  }

  function updateScriptSection(index: number, patch: Partial<ScriptSection>) {
    if (!parsedEditorObj) return;
    const nextSections = [...scriptSections];
    nextSections[index] = { ...nextSections[index], ...patch };
    const nextObj = { ...parsedEditorObj, sections: nextSections };
    setArtifactJsonText(JSON.stringify(nextObj, null, 2));
    setArtifactDirty(true);
  }

  async function handlePersistActiveTake(sceneId: string, take: TakeAsset) {
    if (!project) return;
    const manifest = (project.artifacts?.asset_manifest as Record<string, unknown>) || {
      version: "1.0",
      assets: [],
    };
    const assets = Array.isArray(manifest.assets)
      ? ([...manifest.assets] as TakeAsset[])
      : [];

    const idx = assets.findIndex(
      (a) =>
        (take.id && a.id === take.id) ||
        (take.path && a.path === take.path && String(a.scene_id) === sceneId)
    );
    if (idx !== -1) {
      // Move selected take to end so _build_storyboard renderable[-1] treats it as active take
      const [chosen] = assets.splice(idx, 1);
      assets.push({ ...chosen, archived: false });
    }

    try {
      await putProjectArtifact(project.project_id, "asset_manifest", {
        ...manifest,
        assets,
      });
      setStageNotice({
        kind: "ok",
        text: isAr
          ? `تم تفعيل اللقطة للمشهد ${sceneId}`
          : `Promoted take for Scene ${sceneId}`,
      });
      void fetchProjectState(project.project_id);
    } catch (err) {
      setStageNotice({
        kind: "err",
        text: err instanceof Error ? err.message : "Failed to switch active take",
      });
    }
  }

  async function handleArchiveTakeToComponents(sceneId: string, take: TakeAsset) {
    if (!project) return;
    const manifest = (project.artifacts?.asset_manifest as Record<string, unknown>) || {
      version: "1.0",
      assets: [],
    };
    const assets = Array.isArray(manifest.assets)
      ? ([...manifest.assets] as TakeAsset[])
      : [];

    const updated = assets.map((a) => {
      if ((take.id && a.id === take.id) || (take.path && a.path === take.path)) {
        const fileName = strOr(a.path).split("/").pop() || "take";
        const archivePath = strOr(a.path).startsWith("components/")
          ? a.path
          : `components/takes/sc_${sceneId}_${fileName}`;
        return {
          ...a,
          archived: true,
          archived_from: a.path,
          archive_path: archivePath,
        };
      }
      return a;
    });

    try {
      await putProjectArtifact(project.project_id, "asset_manifest", {
        ...manifest,
        assets: updated,
      });
      setStageNotice({
        kind: "ok",
        text: isAr
          ? `تمت أرشفة اللقطة في components/ بدون حذف`
          : `Archived take metadata to components/ (media preserved)`,
      });
      void fetchProjectState(project.project_id);
    } catch (err) {
      setStageNotice({
        kind: "err",
        text: err instanceof Error ? err.message : "Archive to components/ failed",
      });
    }
  }

  function handleRunwayElected(res: RunwayElectionResult) {
    setElectionIdInput(res.election_id);
    setStageNotice({
      kind: "ok",
      text: isAr
        ? `تم تسجيل انتخاب Runway: ${res.election_id}`
        : `Runway election recorded: ${res.election_id}`,
    });
  }

  return (
    <div className="space-y-6">
      {/* Top Production Header & Stage Rail */}
      <section className="studio-panel rounded-xl p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-[var(--text-2)]">
              <span className="rounded bg-[var(--surface-2)] px-2 py-0.5 text-[var(--amber)]">
                {project.pipeline.pipeline_type}
              </span>
              <span>{project.project_id}</span>
              {totalSec !== undefined && (
                <span dir="ltr" className="tnum">
                  TRT {formatTimecode(totalSec, 24, locale)}
                </span>
              )}
              {project.cost?.total_spent_usd !== undefined && (
                <span className="tnum">
                  {formatCurrency(project.cost.total_spent_usd, locale)}
                </span>
              )}
              <span className="rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 tnum">
                {formatNumber(completedCount, locale)}/{formatNumber(stages.length, locale)}{" "}
                {isAr ? "مراحل" : "stages"}
              </span>
            </div>
            <h1 className="mt-2 font-display text-2xl font-medium text-[var(--text)]">
              {project.title}
            </h1>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {project.created_at && (
              <span className="font-mono text-[11px] text-[var(--text-3)] tnum">
                {formatDate(project.created_at, locale)}
              </span>
            )}
            <button
              type="button"
              onClick={() => {
                setRunwayDefaultPrompt("");
                setRunwayDefaultSceneId(selectedSceneId || "");
                setRunwayModalOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--amber)] bg-[var(--amber-dim)] px-3 py-1.5 font-mono text-xs font-medium text-[var(--amber)] transition-colors hover:bg-[var(--amber)] hover:text-[#0a0a0c]"
            >
              <Coins className="h-3.5 w-3.5" />
              <span>{isAr ? "انتخاب Runway MCP" : "Runway MCP Quote / Elect"}</span>
            </button>
            <button
              type="button"
              onClick={() => void fetchProjectState(project.project_id)}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-1.5 font-mono text-xs text-[var(--text-2)] hover:border-[var(--amber)] hover:text-[var(--text)]"
              title="Refresh BoardState"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* Interactive Pipeline Stage Rail */}
        <div className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
          {stages.map((st, idx) => {
            const effectiveStatus = replaySnapshot?.stageStatuses?.[st.name] ?? st.status;
            const isSelected = selectedStage?.name === st.name;
            const tone =
              effectiveStatus === "completed"
                ? "border-[var(--green)]/45 bg-[var(--green-dim)] text-[var(--green)]"
                : effectiveStatus === "awaiting_human"
                  ? "border-[var(--amber)] bg-[var(--amber-dim)] text-[var(--amber)]"
                  : effectiveStatus === "in_progress"
                    ? "border-[var(--blue)]/55 bg-[var(--surface-2)] text-[var(--blue)]"
                    : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--text-3)]";

            return (
              <button
                key={st.name}
                type="button"
                onClick={() => setSelectedStageName(st.name)}
                className={`rounded-md border px-2.5 py-2 text-start transition-all ${tone} ${
                  isSelected ? "ring-2 ring-[var(--amber)] ring-offset-1 ring-offset-[var(--bg)]" : "hover:border-[var(--amber)]/60"
                }`}
              >
                <div className="flex items-center justify-between font-mono text-[10px] tnum">
                  <span>
                    {idx + 1 < 10 ? `0${formatNumber(idx + 1, locale)}` : formatNumber(idx + 1, locale)}
                  </span>
                  <div className="flex items-center gap-1">
                    {Boolean(st.gated) && (
                      <span className="rounded bg-[var(--bg)]/50 px-1 text-[8px] uppercase">
                        GATE
                      </span>
                    )}
                    {effectiveStatus === "completed" ? (
                      <CheckCircle2 className="h-3 w-3" />
                    ) : effectiveStatus === "awaiting_human" ? (
                      <AlertTriangle className="h-3 w-3" />
                    ) : null}
                  </div>
                </div>
                <div className="mt-1 truncate font-mono text-[11px] font-medium text-[var(--text)]">
                  {st.name}
                </div>
                <div className="mt-0.5 truncate font-mono text-[9px] opacity-80">
                  {effectiveStatus}
                  {st.stalled ? ` · stalled ${formatNumber(st.stalled_minutes ?? 0, locale)}m` : ""}
                </div>
              </button>
            );
          })}
        </div>

        {/* Selected Stage Gate Controls */}
        {selectedStage && (
          <div className="mt-4 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-3.5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
                  <span className="font-semibold text-[var(--text)]">{selectedStage.name}</span>
                  <span className="rounded border border-[var(--border)] bg-[var(--surface)] px-2 py-0.5 text-[10px] text-[var(--amber)]">
                    {selectedStage.status}
                  </span>
                  {selectedStage.human_approved && (
                    <span className="rounded border border-[var(--green)]/40 bg-[var(--green-dim)] px-2 py-0.5 text-[10px] text-[var(--green)]">
                      HUMAN APPROVED
                    </span>
                  )}
                  {Boolean(selectedStage.gate_skipped) && (
                    <span className="rounded border border-[var(--red)]/50 bg-[var(--red-dim)] px-2 py-0.5 text-[10px] text-[var(--red)]">
                      GATE SKIPPED AUDIT
                    </span>
                  )}
                  {typeof selectedStage.versions === "number" && (
                    <span className="text-[10px] text-[var(--text-3)] tnum">
                      v{formatNumber(selectedStage.versions, locale)}
                    </span>
                  )}
                </div>
                {Array.isArray(selectedStage.produces) && selectedStage.produces.length > 0 && (
                  <div className="font-mono text-[10px] text-[var(--text-3)]">
                    produces: {(selectedStage.produces as string[]).join(", ")}
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="text"
                  value={executeTool}
                  onChange={(e) => setExecuteTool(e.target.value)}
                  placeholder={isAr ? "أداة اختيارية..." : "optional tool"}
                  className="w-32 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--amber)] focus:outline-none"
                />
                <input
                  type="text"
                  value={electionIdInput}
                  onChange={(e) => setElectionIdInput(e.target.value)}
                  placeholder="election_id"
                  className="w-32 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--amber)] focus:outline-none"
                />

                <button
                  type="button"
                  disabled={stageBusy !== null}
                  onClick={() => void handleExecuteStage()}
                  className="inline-flex items-center gap-1.5 rounded-md border border-[var(--blue)]/50 bg-[var(--surface)] px-3 py-1.5 font-mono text-xs text-[var(--blue)] transition-colors hover:bg-[var(--blue)] hover:text-[#0a0a0c] disabled:opacity-50"
                >
                  {stageBusy === "execute" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Play className="h-3.5 w-3.5" />
                  )}
                  <span>{isAr ? "تشغيل المرحلة" : "Execute Stage"}</span>
                </button>

                <button
                  type="button"
                  disabled={stageBusy !== null}
                  onClick={() => setRevisionOpen((v) => !v)}
                  className="inline-flex items-center gap-1.5 rounded-md border border-[var(--amber)]/50 bg-[var(--amber-dim)] px-3 py-1.5 font-mono text-xs text-[var(--amber)] transition-colors hover:bg-[var(--amber)] hover:text-[#0a0a0c] disabled:opacity-50"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  <span>{isAr ? "طلب تعديل" : "Request Revision"}</span>
                </button>

                <button
                  type="button"
                  disabled={stageBusy !== null}
                  onClick={() => void handleApproveGate()}
                  className="inline-flex items-center gap-1.5 rounded-md border border-[var(--green)] bg-[var(--green-dim)] px-3 py-1.5 font-mono text-xs font-semibold text-[var(--green)] transition-colors hover:bg-[var(--green)] hover:text-[#0a0a0c] disabled:opacity-50"
                >
                  {stageBusy === "approve" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  )}
                  <span>{isAr ? "اعتماد البوابة" : "Approve Gate"}</span>
                </button>
              </div>
            </div>

            {revisionOpen && (
              <form onSubmit={handleRequestRevision} className="mt-3 flex flex-wrap gap-2 border-t border-[var(--border)] pt-3">
                <input
                  type="text"
                  value={revisionNote}
                  onChange={(e) => setRevisionNote(e.target.value)}
                  placeholder={
                    isAr
                      ? "اكتب ملاحظات التعديل المطلوبة لهذه المرحلة..."
                      : "Specify revision feedback for this stage..."
                  }
                  className="flex-1 rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--amber)] focus:outline-none"
                />
                <button
                  type="submit"
                  disabled={stageBusy !== null}
                  className="rounded-md border border-[var(--amber)] bg-[var(--amber)] px-3.5 py-1.5 font-mono text-xs font-medium text-[#0a0a0c]"
                >
                  {isAr ? "إرسال المراجعة" : "Submit Revision"}
                </button>
              </form>
            )}

            {stageNotice && (
              <div
                className={`mt-2.5 rounded border px-3 py-1.5 font-mono text-[11px] ${
                  stageNotice.kind === "ok"
                    ? "border-[var(--green)]/40 bg-[var(--green-dim)] text-[var(--green)]"
                    : "border-[var(--red)]/40 bg-[var(--red-dim)] text-[var(--red)]"
                }`}
              >
                {stageNotice.text}
              </div>
            )}
          </div>
        )}
      </section>

      {/* Main Split Workspace: 8-col Studio Canvas + 4-col Copilot & Audit Rail */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="space-y-6 xl:col-span-8">
          {/* Sub-workspace Navigation */}
          <div className="studio-panel overflow-hidden rounded-xl">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] bg-[var(--surface-2)] px-4 py-2.5">
              <div className="flex items-center gap-1 font-mono text-xs">
                <button
                  type="button"
                  onClick={() => setWorkspaceTab("storyboard")}
                  className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 transition-colors ${
                    workspaceTab === "storyboard"
                      ? "bg-[var(--amber-dim)] font-medium text-[var(--amber)]"
                      : "text-[var(--text-2)] hover:text-[var(--text)]"
                  }`}
                >
                  <Film className="h-3.5 w-3.5" />
                  <span className="tnum">
                    {isAr ? "اللوحة القصصية واللقطات" : "Storyboard & Takes"} (
                    {formatNumber(scenes.length, locale)})
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => setWorkspaceTab("script")}
                  className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 transition-colors ${
                    workspaceTab === "script"
                      ? "bg-[var(--amber-dim)] font-medium text-[var(--amber)]"
                      : "text-[var(--text-2)] hover:text-[var(--text)]"
                  }`}
                >
                  <FileText className="h-3.5 w-3.5" />
                  <span>{isAr ? "السيناريو والمحرر" : "Screenplay & Artifacts"}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setWorkspaceTab("archive")}
                  className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 transition-colors ${
                    workspaceTab === "archive"
                      ? "bg-[var(--amber-dim)] font-medium text-[var(--amber)]"
                      : "text-[var(--text-2)] hover:text-[var(--text)]"
                  }`}
                >
                  <Archive className="h-3.5 w-3.5" />
                  <span className="tnum">
                    {isAr ? "أرشيف components/" : "components/ Archive"} (
                    {formatNumber(
                      archiveEntries.archivedInComponents.length +
                        archiveEntries.supersededTakes.length,
                      locale
                    )}
                    )
                  </span>
                </button>
              </div>
            </div>

            {/* Tab A: Storyboard Filmstrip + Multi-Take Switcher */}
            {workspaceTab === "storyboard" && (
              <div className="p-4">
                {scenes.length === 0 ? (
                  <div className="rounded-lg border border-dashed border-[var(--border)] p-8 text-center font-mono text-xs text-[var(--text-3)]">
                    {isAr
                      ? "لا توجد مشاهد في scene_plan.json بعد."
                      : "No scenes in scene_plan.json yet. Execute scene_plan stage or open Screenplay & Artifacts."}
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                    {scenes.map((sc, i) => {
                      const takes = Array.isArray(sc.takes) ? sc.takes : [];
                      const takeCount = takes.length;
                      const currentTakeIdx =
                        activeTakeByScene[sc.id] !== undefined
                          ? Math.min(Math.max(0, activeTakeByScene[sc.id]), Math.max(0, takeCount - 1))
                          : Math.max(0, takeCount - 1);
                      const displayedVisual =
                        takeCount > 0 ? takes[currentTakeIdx] : sc.visual || null;
                      const visualPath = displayedVisual?.path;
                      const isVid = isVideoPath(visualPath);
                      const isSelected = selectedSceneId === sc.id;
                      const dur =
                        typeof sc.duration_seconds === "number" ? sc.duration_seconds : null;

                      return (
                        <article
                          key={sc.id || i}
                          onClick={() => {
                            setSelectedSceneId(sc.id);
                            if (typeof sc.start_seconds === "number") {
                              setPlayheadSeconds(sc.start_seconds);
                            }
                          }}
                          className={`overflow-hidden rounded-lg border bg-[var(--surface-2)] transition-all ${
                            isSelected
                              ? "border-[var(--amber)] ring-1 ring-[var(--amber)]"
                              : "border-[var(--border)] hover:border-[var(--amber)]/50"
                          }`}
                        >
                          {/* Media Viewport */}
                          <div className="relative aspect-video w-full bg-[var(--bg)]">
                            {displayedVisual?.exists && visualPath ? (
                              isVid ? (
                                <video
                                  controls
                                  preload="metadata"
                                  poster={thumbURL(project.project_id, visualPath, 640)}
                                  src={mediaURL(project.project_id, visualPath)}
                                  className="h-full w-full object-cover"
                                />
                              ) : (
                                <img
                                  src={thumbURL(project.project_id, visualPath, 640)}
                                  alt={sc.description || `Scene ${sc.id}`}
                                  className="h-full w-full object-cover"
                                />
                              )
                            ) : (
                              <div className="flex h-full w-full flex-col items-center justify-center gap-1.5 px-4 text-center">
                                <Video className="h-5 w-5 text-[var(--text-3)]" />
                                <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-3)]">
                                  {sc.shot_language || sc.type || "SHOT SPEC"}
                                </span>
                                {sc.framing && (
                                  <span className="text-[11px] text-[var(--text-2)]">
                                    {sc.framing} {sc.movement ? `· ${sc.movement}` : ""}
                                  </span>
                                )}
                              </div>
                            )}

                            {/* Generating / Take Counter Badges */}
                            <div className="pointer-events-none absolute start-2 top-2 flex items-center gap-1.5 font-mono text-[10px] tnum">
                              <span className="rounded bg-black/75 px-2 py-0.5 text-white">
                                SC {formatNumber(i + 1, locale)}
                              </span>
                              {sc.hero_moment && (
                                <span className="rounded bg-[var(--amber)] px-1.5 py-0.5 font-semibold text-[#0a0a0c]">
                                  HERO
                                </span>
                              )}
                              {sc.generating && (
                                <span className="inline-flex items-center gap-1 rounded bg-black/80 px-2 py-0.5 text-[var(--amber)]">
                                  <span className="h-1.5 w-1.5 rounded-full bg-[var(--amber)] tally-pulse" />
                                  {sc.generating_tool || "GEN"}
                                </span>
                              )}
                            </div>

                            {dur !== null && (
                              <span
                                dir="ltr"
                                className="pointer-events-none absolute end-2 top-2 rounded bg-black/75 px-2 py-0.5 font-mono text-[10px] text-white tnum"
                              >
                                {formatTimecode(dur, 24, locale, false)}
                              </span>
                            )}
                          </div>

                          {/* Scene Card Details + Multi-Take Switcher */}
                          <div className="space-y-2.5 p-3.5">
                            <div className="flex items-start justify-between gap-2">
                              <div className="min-w-0">
                                <div className="truncate text-sm font-medium text-[var(--text)]">
                                  {sc.section_label || `Scene ${sc.id}`}
                                </div>
                                {sc.description && (
                                  <p className="mt-0.5 line-clamp-2 text-xs text-[var(--text-2)]">
                                    {sc.description}
                                  </p>
                                )}
                              </div>
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setRunwayDefaultSceneId(sc.id);
                                  setRunwayDefaultPrompt(
                                    displayedVisual?.prompt || sc.description || ""
                                  );
                                  setRunwayModalOpen(true);
                                }}
                                className="shrink-0 rounded border border-[var(--border)] bg-[var(--surface)] px-2 py-1 font-mono text-[10px] text-[var(--amber)] hover:border-[var(--amber)]"
                                title="Quote Runway MCP for this scene"
                              >
                                <Sparkles className="inline h-3 w-3" /> Runway
                              </button>
                            </div>

                            {sc.narration && (
                              <p className="rounded border border-[var(--border-soft)] bg-[var(--surface)] px-2.5 py-1.5 font-editorial text-xs italic text-[var(--text-2)]">
                                “{sc.narration}”
                              </p>
                            )}

                            {/* Multi-Take Switcher Controls */}
                            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-soft)] pt-2 font-mono text-[10px]">
                              <div className="flex items-center gap-1 tnum">
                                <Layers className="h-3 w-3 text-[var(--text-3)]" />
                                <span className="text-[var(--text-2)]">
                                  {takeCount > 0
                                    ? `${isAr ? "لقطة" : "Take"} ${formatNumber(currentTakeIdx + 1, locale)}/${formatNumber(takeCount, locale)}`
                                    : isAr
                                      ? "بلا لقطات"
                                      : "No takes"}
                                </span>
                                {takeCount > 1 && (
                                  <>
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        setActiveTakeByScene((prev) => ({
                                          ...prev,
                                          [sc.id]: (currentTakeIdx - 1 + takeCount) % takeCount,
                                        }));
                                      }}
                                      className="rounded border border-[var(--border)] bg-[var(--surface)] p-0.5 text-[var(--text-2)] hover:border-[var(--amber)]"
                                      aria-label="Previous take"
                                    >
                                      <ChevronLeft className="h-3 w-3" />
                                    </button>
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        setActiveTakeByScene((prev) => ({
                                          ...prev,
                                          [sc.id]: (currentTakeIdx + 1) % takeCount,
                                        }));
                                      }}
                                      className="rounded border border-[var(--border)] bg-[var(--surface)] p-0.5 text-[var(--text-2)] hover:border-[var(--amber)]"
                                      aria-label="Next take"
                                    >
                                      <ChevronRight className="h-3 w-3" />
                                    </button>
                                  </>
                                )}
                              </div>

                              {displayedVisual && (
                                <div className="flex items-center gap-1.5">
                                  {takeCount > 1 && currentTakeIdx !== takeCount - 1 && (
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        void handlePersistActiveTake(sc.id, displayedVisual);
                                      }}
                                      className="rounded border border-[var(--green)]/40 bg-[var(--green-dim)] px-2 py-0.5 text-[var(--green)] hover:bg-[var(--green)] hover:text-[#0a0a0c]"
                                    >
                                      {isAr ? "اعتماد اللقطة" : "Set Active"}
                                    </button>
                                  )}
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      void handleArchiveTakeToComponents(sc.id, displayedVisual);
                                    }}
                                    className="inline-flex items-center gap-1 rounded border border-[var(--border)] bg-[var(--surface)] px-2 py-0.5 text-[var(--text-2)] hover:border-[var(--amber)] hover:text-[var(--amber)]"
                                    title="Archive to components/ (never delete)"
                                  >
                                    <Archive className="h-3 w-3" />
                                    <span>{isAr ? "أرشفة" : "Archive"}</span>
                                  </button>
                                </div>
                              )}
                            </div>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* Tab B: Screenplay & Artifact Editor (PUT /api/project/{id}/artifact/{name}) */}
            {workspaceTab === "script" && (
              <div className="space-y-4 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      value={selectedArtifact}
                      onChange={(e) => {
                        setSelectedArtifact(e.target.value);
                        setArtifactDirty(false);
                        setArtifactNotice(null);
                      }}
                      className="rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-1.5 font-mono text-xs text-[var(--text)] focus:border-[var(--amber)] focus:outline-none"
                    >
                      {availableArtifacts.map((name) => (
                        <option key={name} value={name}>
                          {name}.json
                        </option>
                      ))}
                    </select>

                    {selectedArtifact === "script" && (
                      <div className="flex rounded-md border border-[var(--border)] bg-[var(--surface-2)] p-0.5 font-mono text-[10px]">
                        <button
                          type="button"
                          onClick={() => setEditorMode("structured")}
                          className={`rounded px-2.5 py-1 ${
                            editorMode === "structured"
                              ? "bg-[var(--amber-dim)] text-[var(--amber)]"
                              : "text-[var(--text-2)]"
                          }`}
                        >
                          {isAr ? "ورقة السيناريو" : "Screenplay Paper"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditorMode("json")}
                          className={`rounded px-2.5 py-1 ${
                            editorMode === "json"
                              ? "bg-[var(--amber-dim)] text-[var(--amber)]"
                              : "text-[var(--text-2)]"
                          }`}
                        >
                          JSON
                        </button>
                      </div>
                    )}

                    {artifactDirty && (
                      <span className="rounded border border-[var(--amber)]/50 bg-[var(--amber-dim)] px-2 py-0.5 font-mono text-[10px] text-[var(--amber)]">
                        {isAr ? "غير محفوظ" : "UNSAVED"}
                      </span>
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={!artifactDirty}
                      onClick={() => {
                        setArtifactDirty(false);
                        setArtifactJsonText(
                          JSON.stringify(project.artifacts?.[selectedArtifact] ?? {}, null, 2)
                        );
                      }}
                      className="rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-1.5 font-mono text-xs text-[var(--text-2)] disabled:opacity-40"
                    >
                      {isAr ? "تراجع" : "Revert"}
                    </button>
                    <button
                      type="button"
                      disabled={artifactSaving || !parsedEditorObj}
                      onClick={() => void handleSaveArtifact()}
                      className="inline-flex items-center gap-1.5 rounded-md border border-[var(--green)] bg-[var(--green-dim)] px-3.5 py-1.5 font-mono text-xs font-semibold text-[var(--green)] transition-colors hover:bg-[var(--green)] hover:text-[#0a0a0c] disabled:opacity-45"
                    >
                      {artifactSaving ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Save className="h-3.5 w-3.5" />
                      )}
                      <span>{isAr ? "حفظ الملف" : "Save Artifact"}</span>
                    </button>
                  </div>
                </div>

                {artifactNotice && (
                  <div
                    className={`rounded border px-3 py-2 font-mono text-xs ${
                      artifactNotice.kind === "ok"
                        ? "border-[var(--green)]/40 bg-[var(--green-dim)] text-[var(--green)]"
                        : "border-[var(--red)]/40 bg-[var(--red-dim)] text-[var(--red)]"
                    }`}
                  >
                    {artifactNotice.text}
                  </div>
                )}

                {selectedArtifact === "script" && editorMode === "structured" && scriptSections.length > 0 ? (
                  <div className="paper-card space-y-4 rounded-xl p-5">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-black/10 pb-3">
                      <div>
                        <div className="font-mono text-[10px] uppercase tracking-[0.2em] text-[var(--cream-ink-2)]">
                          PRODUCTION SCRIPT · {project.project_id}
                        </div>
                        <h3 className="mt-1 font-display text-xl font-semibold text-[var(--cream-ink)]">
                          {strOr(parsedEditorObj?.title, project.title)}
                        </h3>
                      </div>
                      <span dir="ltr" className="font-mono text-xs text-[var(--cream-ink-2)] tnum">
                        {formatTimecode(
                          typeof parsedEditorObj?.total_duration_seconds === "number"
                            ? parsedEditorObj.total_duration_seconds
                            : 0,
                          24,
                          locale
                        )}
                      </span>
                    </div>

                    <div className="space-y-3">
                      {scriptSections.map((sec, sIdx) => (
                        <div
                          key={sec.id || sIdx}
                          className="rounded-lg border border-black/10 bg-white/50 p-3.5"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px] text-[var(--cream-ink-2)] tnum">
                            <input
                              type="text"
                              value={strOr(sec.label, `Section ${sIdx + 1}`)}
                              onChange={(e) =>
                                updateScriptSection(sIdx, { label: e.target.value })
                              }
                              className="rounded border border-black/10 bg-white/80 px-2 py-0.5 font-mono text-xs font-semibold text-[var(--cream-ink)] focus:outline-none"
                            />
                            <div dir="ltr" className="flex items-center gap-1.5">
                              <span>
                                {formatTimecode(sec.start_seconds ?? 0, 24, locale, false)}
                              </span>
                              <span>→</span>
                              <span>
                                {formatTimecode(sec.end_seconds ?? 0, 24, locale, false)}
                              </span>
                            </div>
                          </div>
                          <textarea
                            rows={3}
                            value={strOr(sec.text)}
                            onChange={(e) =>
                              updateScriptSection(sIdx, { text: e.target.value })
                            }
                            className="mt-2 w-full rounded border border-black/10 bg-white/80 p-2.5 font-editorial text-sm leading-relaxed text-[var(--cream-ink)] focus:outline-none"
                          />
                        </div>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="space-y-2">
                    <textarea
                      dir="ltr"
                      rows={18}
                      value={artifactJsonText}
                      onChange={(e) => {
                        setArtifactJsonText(e.target.value);
                        setArtifactDirty(true);
                      }}
                      className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3.5 font-mono text-xs leading-relaxed text-[var(--text)] focus:border-[var(--amber)] focus:outline-none"
                      spellCheck={false}
                    />
                    {!parsedEditorObj && (
                      <div className="font-mono text-[11px] text-[var(--red)]">
                        {isAr ? "خطأ في صيغة JSON" : "JSON syntax error — must be a JSON object."}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            {/* Tab C: components/ Take Archive Viewer (never delete media) */}
            {workspaceTab === "archive" && (
              <div className="space-y-4 p-4">
                <div className="flex items-center justify-between rounded-lg border border-[var(--border)] bg-[var(--surface-2)] px-3.5 py-2.5 text-xs">
                  <div>
                    <span className="font-semibold text-[var(--amber)]">
                      {isAr ? "سياسة عدم حذف الوسائط:" : "Media Preservation Policy:"}
                    </span>{" "}
                    <span className="text-[var(--text-2)]">
                      {isAr
                        ? "جميع اللقطات المستبدلة والمكونات المؤرشفة محفوظة في components/ ويمكن استعادتها في أي وقت."
                        : "Superseded takes and archived variants are preserved under components/ — never deleted."}
                    </span>
                  </div>
                </div>

                {archiveEntries.supersededTakes.length === 0 &&
                archiveEntries.archivedInComponents.length === 0 ? (
                  <div className="rounded-lg border border-dashed border-[var(--border)] p-8 text-center font-mono text-xs text-[var(--text-3)]">
                    {isAr
                      ? "لا توجد لقطات مؤرشفة في components/ بعد."
                      : "No superseded or archived takes in components/ yet."}
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {archiveEntries.supersededTakes.map(({ sceneId, take }, idx) => (
                      <div
                        key={`${sceneId}-${take.id || idx}`}
                        className="flex gap-3 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-3"
                      >
                        <div className="h-16 w-24 shrink-0 overflow-hidden rounded bg-[var(--bg)]">
                          {take.path && take.exists ? (
                            <img
                              src={thumbURL(project.project_id, take.path, 320)}
                              alt={take.id || "Archived take"}
                              className="h-full w-full object-cover"
                            />
                          ) : (
                            <div className="flex h-full w-full items-center justify-center font-mono text-[9px] text-[var(--text-3)]">
                              ARCHIVE
                            </div>
                          )}
                        </div>
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex items-center justify-between gap-2 font-mono text-[10px]">
                            <span className="text-[var(--amber)]">SC {sceneId}</span>
                            <span className="truncate text-[var(--text-3)]">
                              {take.source_tool || take.model || "take"}
                            </span>
                          </div>
                          <div className="truncate font-mono text-[11px] text-[var(--text)]">
                            {take.path}
                          </div>
                          <div className="flex items-center gap-2 pt-1">
                            <button
                              type="button"
                              onClick={() => void handlePersistActiveTake(sceneId, take)}
                              className="rounded border border-[var(--green)]/40 bg-[var(--green-dim)] px-2 py-0.5 font-mono text-[10px] text-[var(--green)] hover:bg-[var(--green)] hover:text-[#0a0a0c]"
                            >
                              {isAr ? "استعادة كنشط" : "Restore Active"}
                            </button>
                          </div>
                        </div>
                      </div>
                    ))}

                    {archiveEntries.archivedInComponents.map((asset, idx) => (
                      <div
                        key={`comp-${asset.id || idx}`}
                        className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-3 font-mono text-xs"
                      >
                        <div className="flex items-center justify-between text-[10px] text-[var(--amber)]">
                          <span>components/</span>
                          <span>{asset.type || "asset"}</span>
                        </div>
                        <div className="mt-1 truncate text-[var(--text)]">
                          {strOr(asset.archive_path) || strOr(asset.path)}
                        </div>
                        {asset.archived_from ? (
                          <div className="mt-0.5 truncate text-[10px] text-[var(--text-3)]">
                            from: {String(asset.archived_from)}
                          </div>
                        ) : null}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Multi-Track NLE Timeline + Run-Replay Scrubber */}
          <NleTimeline
            boardState={project}
            locale={locale}
            selectedSceneId={selectedSceneId}
            onSelectScene={(sid) => {
              setSelectedSceneId(sid);
              setWorkspaceTab("storyboard");
            }}
            playheadSeconds={playheadSeconds}
            onPlayheadChange={setPlayheadSeconds}
            onReplaySnapshotChange={setReplaySnapshot}
          />
        </div>

        {/* Right 4-Col Co-Pilot & Append-Only Audit Rail */}
        <CopilotRail
          boardState={project}
          locale={locale}
          selectedStage={selectedStage?.name || null}
          className="xl:col-span-4 xl:sticky xl:top-20 xl:max-h-[calc(100vh-6rem)]"
        />
      </div>

      {/* Runway MCP Quote & Human Election Modal */}
      <RunwayElectionModal
        open={runwayModalOpen}
        projectId={project.project_id}
        locale={locale}
        defaultStage={selectedStage?.name || "assets"}
        stages={stages.map((s) => s.name)}
        scenes={scenes.map((s) => ({ id: s.id, description: s.description }))}
        defaultSceneId={runwayDefaultSceneId}
        defaultPrompt={runwayDefaultPrompt}
        onClose={() => setRunwayModalOpen(false)}
        onElected={handleRunwayElected}
      />
    </div>
  );
}

export default CoProductionBoard;
