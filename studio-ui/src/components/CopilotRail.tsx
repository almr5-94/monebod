import React, { useMemo, useState } from "react";
import {
  Activity,
  AlertCircle,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Lock,
  Radio,
  Search,
  Send,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import {
  fetchProjectState,
  useStudioStore,
  type BoardState,
} from "../store/studioStore";
import {
  formatCurrency,
  formatDate,
  formatNumber,
  formatRelativeTime,
  type StudioLocale,
} from "../utils/formatters";

export interface DecisionEntry {
  decision_id?: string;
  stage?: string;
  category?: string;
  subject?: string;
  options_considered?: Array<{
    option_id?: string;
    label?: string;
    score?: number;
    reason?: string;
  }>;
  selected?: string;
  reason?: string;
  actor?: string;
  user_approved?: boolean;
  election_id?: string;
  cost?: { amount?: number; unit?: string; usd?: number } | number;
  timestamp?: string | number;
  [key: string]: unknown;
}

export interface CopilotDispatchRecord {
  id: string;
  prompt: string;
  stage?: string;
  status: "running" | "completed" | "error";
  output?: string;
  command?: string;
  createdAt: number;
}

export interface CopilotRailProps {
  boardState: BoardState;
  locale?: StudioLocale;
  selectedStage?: string | null;
  className?: string;
}

type RailTab = "decisions" | "events" | "copilot";

const QUICK_PROMPTS = [
  {
    label: "Audit Gates",
    labelAr: "تدقيق البوابات",
    prompt: "Audit all pending approval gates and summarize blockers before final render.",
  },
  {
    label: "Tighten Pacing",
    labelAr: "ضبط الإيقاع",
    prompt: "Review scene durations and script pacing; propose tighter cut points in edit_decisions.",
  },
  {
    label: "Arabic RTL QA",
    labelAr: "فحص العربية RTL",
    prompt: "Verify Arabic RTL captions use ar-KW-u-nu-latn Latin 0-9 digits only.",
  },
];

function strOr(val: unknown, fallback = ""): string {
  return typeof val === "string" ? val : fallback;
}

export function CopilotRail({
  boardState,
  locale = "en",
  selectedStage,
  className = "",
}: CopilotRailProps) {
  const isAr = locale === "ar";
  const { sseStatus, lastSseEventAt } = useStudioStore();

  const [activeTab, setActiveTab] = useState<RailTab>("copilot");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [expandedDecisions, setExpandedDecisions] = useState<Record<string, boolean>>({});
  const [stageFilter, setStageFilter] = useState<string>("all");

  // AI Agent Co-Pilot state
  const [prompt, setPrompt] = useState<string>("");
  const [targetStage, setTargetStage] = useState<string>(selectedStage || "");
  const [dispatching, setDispatching] = useState<boolean>(false);
  const [dispatches, setDispatches] = useState<CopilotDispatchRecord[]>([]);

  const decisions = useMemo<DecisionEntry[]>(() => {
    const raw = (boardState.artifacts?.decision_log as { decisions?: unknown[] } | undefined)?.decisions;
    if (!Array.isArray(raw)) return [];
    return raw.filter((d): d is DecisionEntry => Boolean(d && typeof d === "object"));
  }, [boardState.artifacts]);

  const filteredDecisions = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = decisions.filter((d) => {
      if (stageFilter !== "all" && d.stage !== stageFilter) return false;
      if (!q) return true;
      return [d.decision_id, d.stage, d.category, d.subject, d.selected, d.reason, d.actor, d.election_id]
        .filter(Boolean)
        .some((field) => String(field).toLowerCase().includes(q));
    });
    // Append-only chronological list; show newest at top for fast inspection with index preserved
    return [...list].reverse();
  }, [decisions, searchQuery, stageFilter]);

  const events = useMemo(() => {
    const raw = Array.isArray(boardState.events) ? boardState.events : [];
    const q = searchQuery.trim().toLowerCase();
    const filtered = q
      ? raw.filter((ev) => JSON.stringify(ev).toLowerCase().includes(q))
      : raw;
    return [...filtered].reverse();
  }, [boardState.events, searchQuery]);

  const stageNames = useMemo(
    () => (boardState.stages || []).map((s) => s.name),
    [boardState.stages]
  );

  async function handleDispatchCopilot(e: React.FormEvent) {
    e.preventDefault();
    const cleanPrompt = prompt.trim();
    if (!cleanPrompt || dispatching) return;

    const dispatchId = `cp-${Date.now()}`;
    const effectiveStage = targetStage || selectedStage || undefined;

    setDispatching(true);
    setDispatches((prev) => [
      {
        id: dispatchId,
        prompt: cleanPrompt,
        stage: effectiveStage,
        status: "running",
        createdAt: Date.now(),
      },
      ...prev,
    ]);
    setPrompt("");

    try {
      const res = await fetch(
        `/api/project/${encodeURIComponent(boardState.project_id)}/copilot`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          body: JSON.stringify({
            prompt: cleanPrompt,
            stage: effectiveStage,
            runner: "claude-p",
            subscription_first: true,
          }),
        }
      );

      let payload: Record<string, unknown> = {};
      try {
        payload = (await res.json()) as Record<string, unknown>;
      } catch {
        // non-JSON response
      }

      if (!res.ok) {
        const detail =
          strOr(payload.detail) ||
          strOr(payload.error) ||
          `HTTP ${res.status}`;
        throw new Error(detail);
      }

      const output =
        strOr(payload.output) ||
        strOr(payload.response) ||
        strOr(payload.message) ||
        JSON.stringify(payload, null, 2);

      setDispatches((prev) =>
        prev.map((item) =>
          item.id === dispatchId
            ? {
                ...item,
                status: "completed",
                output,
                command: strOr(payload.command),
              }
            : item
        )
      );
      void fetchProjectState(boardState.project_id);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to dispatch claude -p";
      const escaped = cleanPrompt.replace(/"/g, '\\"');
      const fallbackCli = `claude -p --project ${boardState.project_id} "${escaped}"`;
      setDispatches((prev) =>
        prev.map((item) =>
          item.id === dispatchId
            ? {
                ...item,
                status: "error",
                output: msg,
                command: fallbackCli,
              }
            : item
        )
      );
    } finally {
      setDispatching(false);
    }
  }

  return (
    <aside
      aria-label={isAr ? "مساعد الذكاء الاصطناعي وسجل القرارات" : "Co-Pilot & Audit Rail"}
      className={`studio-panel flex flex-col overflow-hidden rounded-xl ${className}`}
    >
      {/* Rail Header + Live SSE Telemetry */}
      <div className="border-b border-[var(--border)] bg-[var(--surface-2)] px-4 py-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Bot className="h-4 w-4 text-[var(--amber)]" />
            <span className="font-mono text-xs font-semibold tracking-wider text-[var(--text)]">
              {isAr ? "المساعد وسجل التدقيق" : "CO-PILOT & AUDIT RAIL"}
            </span>
          </div>
          <div className="flex items-center gap-1.5 font-mono text-[10px]">
            <Radio
              className={`h-3 w-3 ${
                sseStatus === "connected"
                  ? "text-[var(--green)] tally-pulse"
                  : sseStatus === "static"
                    ? "text-[var(--text-3)]"
                    : "text-[var(--amber)] tally-pulse"
              }`}
            />
            <span className="text-[var(--text-2)] tnum">
              {sseStatus.toUpperCase()}
              {lastSseEventAt
                ? ` · ${formatRelativeTime(Math.floor(lastSseEventAt / 1000), locale)}`
                : ""}
            </span>
          </div>
        </div>

        {/* 3 Rail Mode Tabs */}
        <div className="mt-3 grid grid-cols-3 gap-1 rounded-lg border border-[var(--border)] bg-[var(--bg)] p-1 font-mono text-[11px]">
          <button
            type="button"
            onClick={() => setActiveTab("copilot")}
            className={`flex items-center justify-center gap-1 rounded py-1.5 transition-colors ${
              activeTab === "copilot"
                ? "bg-[var(--surface-2)] font-medium text-[var(--amber)]"
                : "text-[var(--text-2)] hover:text-[var(--text)]"
            }`}
          >
            <Terminal className="h-3 w-3" />
            <span>{isAr ? "المساعد" : "Co-Pilot"}</span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("decisions")}
            className={`flex items-center justify-center gap-1 rounded py-1.5 transition-colors ${
              activeTab === "decisions"
                ? "bg-[var(--surface-2)] font-medium text-[var(--amber)]"
                : "text-[var(--text-2)] hover:text-[var(--text)]"
            }`}
          >
            <Lock className="h-3 w-3" />
            <span className="tnum">
              {isAr ? "القرارات" : "Decisions"} ({formatNumber(decisions.length, locale)})
            </span>
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("events")}
            className={`flex items-center justify-center gap-1 rounded py-1.5 transition-colors ${
              activeTab === "events"
                ? "bg-[var(--surface-2)] font-medium text-[var(--amber)]"
                : "text-[var(--text-2)] hover:text-[var(--text)]"
            }`}
          >
            <Activity className="h-3 w-3" />
            <span className="tnum">
              {isAr ? "الأحداث" : "Events"} ({formatNumber(events.length, locale)})
            </span>
          </button>
        </div>
      </div>

      {/* Tab 1: AI Agent Co-Pilot (subscription claude -p) */}
      {activeTab === "copilot" && (
        <div className="flex flex-1 flex-col justify-between gap-3 p-4">
          <div className="space-y-3">
            <div className="flex items-center justify-between rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 font-mono text-[10px] text-[var(--text-2)]">
              <span className="flex items-center gap-1.5 text-[var(--green)]">
                <ShieldCheck className="h-3.5 w-3.5" />
                <span>SUBSCRIPTION claude -p</span>
              </span>
              <span className="text-[var(--text-3)]">NO API KEY</span>
            </div>

            {/* Quick Prompt Presets */}
            <div className="flex flex-wrap gap-1.5">
              {QUICK_PROMPTS.map((qp) => (
                <button
                  key={qp.label}
                  type="button"
                  onClick={() => setPrompt(qp.prompt)}
                  className="rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-1 font-mono text-[10px] text-[var(--text-2)] hover:border-[var(--amber)] hover:text-[var(--amber)]"
                >
                  {isAr ? qp.labelAr : qp.label}
                </button>
              ))}
            </div>

            {/* Dispatched Copilot Runs */}
            <div className="max-h-[340px] space-y-2.5 overflow-y-auto pe-1">
              {dispatches.length === 0 ? (
                <div className="rounded-lg border border-dashed border-[var(--border)] bg-[var(--bg)]/40 p-4 text-center text-xs text-[var(--text-3)]">
                  {isAr
                    ? "أرسل مهمة إلى claude -p لمراجعة المراحل أو تعديل النص أو فحص البوابات."
                    : "Dispatch a production instruction to subscription claude -p for stage execution, screenplay edits, or gate review."}
                </div>
              ) : (
                dispatches.map((d) => (
                  <div
                    key={d.id}
                    className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-3 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2 font-mono text-[10px] text-[var(--text-3)] tnum">
                      <span
                        className={
                          d.status === "completed"
                            ? "text-[var(--green)]"
                            : d.status === "error"
                              ? "text-[var(--red)]"
                              : "text-[var(--amber)]"
                        }
                      >
                        {d.status.toUpperCase()}
                        {d.stage ? ` · ${d.stage}` : ""}
                      </span>
                      <span>{formatDate(d.createdAt, locale)}</span>
                    </div>
                    <p className="mt-1 font-medium text-[var(--text)]">{d.prompt}</p>
                    {d.output && (
                      <pre
                        dir="ltr"
                        className="mt-2 max-h-40 overflow-y-auto whitespace-pre-wrap rounded border border-[var(--border)] bg-[var(--bg)] p-2 font-mono text-[11px] text-[var(--text-2)]"
                      >
                        {d.output}
                      </pre>
                    )}
                    {d.command && (
                      <div
                        dir="ltr"
                        className="mt-1.5 truncate rounded bg-[var(--bg)] px-2 py-1 font-mono text-[10px] text-[var(--amber)]"
                      >
                        $ {d.command}
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Prompt Bar */}
          <form onSubmit={handleDispatchCopilot} className="space-y-2 border-t border-[var(--border)] pt-3">
            <div className="flex items-center gap-2">
              <select
                value={targetStage || selectedStage || ""}
                onChange={(e) => setTargetStage(e.target.value)}
                className="flex-1 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--text)] focus:border-[var(--amber)] focus:outline-none"
                aria-label={isAr ? "نطاق المرحلة" : "Stage scope"}
              >
                <option value="">{isAr ? "كل المراحل" : "Scope: Entire Project"}</option>
                {stageNames.map((name) => (
                  <option key={name} value={name}>
                    Stage: {name}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex gap-2">
              <textarea
                rows={2}
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder={
                  isAr
                    ? "وجّه claude -p لتنفيذ مهمة في المشروع..."
                    : "Dispatch task to subscription claude -p..."
                }
                className="min-h-[58px] flex-1 resize-none rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-xs text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--amber)] focus:outline-none"
              />
              <button
                type="submit"
                disabled={dispatching || !prompt.trim()}
                className="inline-flex shrink-0 flex-col items-center justify-center gap-1 rounded-md border border-[var(--amber)] bg-[var(--amber-dim)] px-3 font-mono text-[10px] font-semibold text-[var(--amber)] transition-colors hover:bg-[var(--amber)] hover:text-[#0a0a0c] disabled:opacity-45"
                title="POST /api/project/{id}/copilot"
              >
                <Send className="h-3.5 w-3.5" />
                <span>{isAr ? "إرسال" : "RUN"}</span>
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Tab 2: Append-Only Decisions Audit Log */}
      {activeTab === "decisions" && (
        <div className="flex flex-1 flex-col gap-3 p-4">
          <div className="flex items-center justify-between gap-2 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-1.5 font-mono text-[10px] text-[var(--text-2)]">
            <span className="flex items-center gap-1.5 text-[var(--amber)]">
              <Lock className="h-3 w-3" />
              <span>{isAr ? "سجل قرارات غير قابل للتعديل" : "APPEND-ONLY AUDIT TRAIL"}</span>
            </span>
            <span className="tnum">{formatNumber(filteredDecisions.length, locale)} entries</span>
          </div>

          <div className="flex items-center gap-2">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute start-2.5 top-2 h-3.5 w-3.5 text-[var(--text-3)]" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder={isAr ? "بحث في القرارات..." : "Filter decisions..."}
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] py-1.5 pe-2.5 ps-8 text-xs text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--amber)] focus:outline-none"
              />
            </div>
            <select
              value={stageFilter}
              onChange={(e) => setStageFilter(e.target.value)}
              className="rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2 py-1.5 font-mono text-[11px] text-[var(--text)] focus:border-[var(--amber)] focus:outline-none"
            >
              <option value="all">{isAr ? "الكل" : "All"}</option>
              {stageNames.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>

          <div className="max-h-[440px] space-y-2 overflow-y-auto pe-1">
            {filteredDecisions.length === 0 ? (
              <div className="rounded-lg border border-dashed border-[var(--border)] p-5 text-center font-mono text-xs text-[var(--text-3)]">
                {isAr ? "لا توجد قرارات مسجلة" : "No decisions logged yet"}
              </div>
            ) : (
              filteredDecisions.map((d, idx) => {
                const key = d.decision_id || `dec-${idx}`;
                const expanded = Boolean(expandedDecisions[key]);
                const options = Array.isArray(d.options_considered) ? d.options_considered : [];
                const costObj =
                  d.cost && typeof d.cost === "object" ? d.cost : undefined;

                return (
                  <div
                    key={key}
                    className="rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-1.5 font-mono text-[10px]">
                      <div className="flex items-center gap-1.5">
                        <span className="rounded bg-[var(--surface-3)] px-1.5 py-0.5 text-[var(--amber)] tnum">
                          {d.decision_id || `#${formatNumber(idx + 1, locale)}`}
                        </span>
                        {d.stage && (
                          <span className="text-[var(--text-2)]">{d.stage}</span>
                        )}
                        {d.actor && (
                          <span className="rounded border border-[var(--border)] px-1.5 py-0.5 text-[var(--text-3)]">
                            {d.actor}
                          </span>
                        )}
                      </div>

                      {d.user_approved && (
                        <span className="inline-flex items-center gap-1 text-[var(--green)]">
                          <CheckCircle2 className="h-3 w-3" />
                          <span>APPROVED</span>
                        </span>
                      )}
                    </div>

                    <div className="mt-1.5 font-medium text-[var(--text)]">
                      {d.subject || d.category || "Decision"}
                    </div>
                    {d.selected && (
                      <div className="mt-1 font-mono text-[11px] text-[var(--green)]">
                        → {d.selected}
                      </div>
                    )}
                    {d.reason && (
                      <p className="mt-1 text-[11px] text-[var(--text-2)]">{d.reason}</p>
                    )}

                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] text-[var(--text-3)] tnum">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {d.election_id && (
                          <span className="rounded border border-[var(--amber)]/40 bg-[var(--amber-dim)] px-1.5 py-0.5 text-[var(--amber)]">
                            {d.election_id}
                          </span>
                        )}
                        {costObj?.usd !== undefined && (
                          <span>{formatCurrency(costObj.usd, locale)}</span>
                        )}
                      </div>
                      <span>
                        {d.timestamp ? formatDate(d.timestamp, locale) : "—"}
                      </span>
                    </div>

                    {options.length > 0 && (
                      <div className="mt-2 border-t border-[var(--border-soft)] pt-1.5">
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedDecisions((prev) => ({ ...prev, [key]: !prev[key] }))
                          }
                          className="inline-flex items-center gap-1 font-mono text-[10px] text-[var(--text-2)] hover:text-[var(--amber)]"
                        >
                          {expanded ? (
                            <ChevronDown className="h-3 w-3" />
                          ) : (
                            <ChevronRight className="h-3 w-3" />
                          )}
                          <span>
                            {formatNumber(options.length, locale)}{" "}
                            {isAr ? "خيارات مدروسة" : "options considered"}
                          </span>
                        </button>

                        {expanded && (
                          <ul className="mt-1.5 space-y-1">
                            {options.map((opt, oIdx) => (
                              <li
                                key={opt.option_id || oIdx}
                                className="rounded border border-[var(--border)] bg-[var(--bg)] px-2 py-1 text-[11px]"
                              >
                                <div className="flex items-center justify-between font-mono text-[10px]">
                                  <span className="text-[var(--text)]">
                                    {opt.label || opt.option_id}
                                  </span>
                                  {opt.score !== undefined && (
                                    <span className="text-[var(--amber)] tnum">
                                      score {formatNumber(opt.score, locale)}
                                    </span>
                                  )}
                                </div>
                                {opt.reason && (
                                  <div className="text-[10px] text-[var(--text-3)]">
                                    {opt.reason}
                                  </div>
                                )}
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* Tab 3: Live SSE Tool Event Stream */}
      {activeTab === "events" && (
        <div className="flex flex-1 flex-col gap-3 p-4">
          <div className="relative">
            <Search className="pointer-events-none absolute start-2.5 top-2 h-3.5 w-3.5 text-[var(--text-3)]" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={isAr ? "تصفية بث الأدوات..." : "Filter live tool events..."}
              className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] py-1.5 pe-2.5 ps-8 text-xs text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--amber)] focus:outline-none"
            />
          </div>

          <div className="max-h-[460px] space-y-1.5 overflow-y-auto pe-1 font-mono text-[11px]">
            {events.length === 0 ? (
              <div className="rounded-lg border border-dashed border-[var(--border)] p-5 text-center text-xs text-[var(--text-3)]">
                {isAr ? "لا توجد أحداث أدوات بعد" : "Waiting for SSE tool events..."}
              </div>
            ) : (
              events.map((ev, idx) => {
                const evName = strOr(ev.event, "event");
                const tool = strOr(ev.tool, "tool");
                const scene = ev.scene_id !== undefined && ev.scene_id !== null ? String(ev.scene_id) : "";
                const stage = strOr(ev.stage);
                const errText = strOr(ev.error);
                const ts = ev.timestamp ?? ev.ts;

                const statusTone =
                  evName === "error"
                    ? "border-[var(--red)]/40 bg-[var(--red-dim)] text-[var(--red)]"
                    : evName === "start"
                      ? "border-[var(--amber)]/40 bg-[var(--amber-dim)] text-[var(--amber)]"
                      : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--text-2)]";

                return (
                  <div key={idx} className={`rounded-md border px-2.5 py-2 ${statusTone}`}>
                    <div className="flex items-center justify-between gap-2 text-[10px]">
                      <div className="flex items-center gap-1.5 truncate">
                        {evName === "error" ? (
                          <AlertCircle className="h-3 w-3 shrink-0" />
                        ) : (
                          <span
                            className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                              evName === "start"
                                ? "bg-[var(--amber)] tally-pulse"
                                : "bg-[var(--green)]"
                            }`}
                          />
                        )}
                        <span className="font-semibold text-[var(--text)]">{tool}</span>
                        <span>· {evName}</span>
                      </div>
                      <span className="shrink-0 text-[var(--text-3)] tnum">
                        {ts ? formatDate(ts as string | number, locale) : "—"}
                      </span>
                    </div>
                    {(stage || scene) && (
                      <div className="mt-1 flex items-center gap-2 text-[10px] text-[var(--text-3)] tnum">
                        {stage && <span>stage:{stage}</span>}
                        {scene && <span>sc:{scene}</span>}
                      </div>
                    )}
                    {errText && <div className="mt-1 text-[10px] text-[var(--red)]">{errText}</div>}
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}
    </aside>
  );
}

export default CopilotRail;
