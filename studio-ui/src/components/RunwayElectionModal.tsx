import React, { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Coins,
  Film,
  Image as ImageIcon,
  Loader2,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { fetchProjectState } from "../store/studioStore";
import {
  formatCurrency,
  formatNumber,
  type StudioLocale,
} from "../utils/formatters";

export type RunwayModelId =
  | "gen4_turbo"
  | "gen4_aleph"
  | "gen4_image"
  | "gen4_image_turbo";

export interface RunwayQuoteResponse {
  status?: string;
  quote: {
    provider?: string;
    model: string;
    count: number;
    resolution: string;
    seconds?: number;
    credits_each?: number;
    credits: number;
    usd: number;
    source?: string;
  };
  connector_call?: {
    server?: string;
    model?: string;
    prompt?: string;
    ratio?: string;
    count?: number;
    seconds?: number;
    reference_images?: string[];
  };
  after_generation?: string[];
  ask_human?: string;
  localEstimate?: boolean;
}

export interface RunwayElectionResult {
  election_id: string;
  decision_id?: string;
  stage?: string;
  model?: string;
  credits?: number;
  usd?: number;
  connector_call?: RunwayQuoteResponse["connector_call"];
  raw?: Record<string, unknown>;
}

export interface RunwayElectionModalProps {
  open: boolean;
  projectId: string;
  locale?: StudioLocale;
  defaultStage?: string;
  stages?: string[];
  scenes?: Array<{ id: string; description?: string }>;
  defaultSceneId?: string;
  defaultPrompt?: string;
  onClose: () => void;
  onElected?: (result: RunwayElectionResult) => void;
}

interface ModelSpec {
  id: RunwayModelId;
  kind: "video" | "image";
  label: string;
  labelAr: string;
  rateLabel: string;
  resolutions: string[];
  creditsPerUnit: Record<string, number>;
}

const RUNWAY_MODELS: ModelSpec[] = [
  {
    id: "gen4_turbo",
    kind: "video",
    label: "Runway Gen-4 Turbo (Video)",
    labelAr: "Runway Gen-4 Turbo (فيديو)",
    rateLabel: "5 cr / sec ($0.05/s)",
    resolutions: ["720p", "1080p"],
    creditsPerUnit: { "720p": 5, "1080p": 5 },
  },
  {
    id: "gen4_aleph",
    kind: "video",
    label: "Runway Gen-4 Aleph (Video Edit / Cinema)",
    labelAr: "Runway Gen-4 Aleph (فيديو سينمائي)",
    rateLabel: "15 cr / sec ($0.15/s)",
    resolutions: ["1080p", "720p"],
    creditsPerUnit: { "720p": 15, "1080p": 15 },
  },
  {
    id: "gen4_image",
    kind: "image",
    label: "Runway Gen-4 Image",
    labelAr: "Runway Gen-4 Image (صورة)",
    rateLabel: "5 cr @ 720p · 8 cr @ 1080p",
    resolutions: ["1080p", "720p"],
    creditsPerUnit: { "720p": 5, "1080p": 8 },
  },
  {
    id: "gen4_image_turbo",
    kind: "image",
    label: "Runway Gen-4 Image Turbo",
    labelAr: "Runway Gen-4 Image Turbo (سريع)",
    rateLabel: "2 cr / image ($0.02)",
    resolutions: ["any"],
    creditsPerUnit: { any: 2 },
  },
];

const ASPECT_RATIOS = ["16:9", "9:16", "1080:1350", "1:1", "21:9"];

export function RunwayElectionModal({
  open,
  projectId,
  locale = "en",
  defaultStage = "assets",
  stages = ["assets", "scene_plan", "compose"],
  scenes = [],
  defaultSceneId = "",
  defaultPrompt = "",
  onClose,
  onElected,
}: RunwayElectionModalProps) {
  const isAr = locale === "ar";

  const [stage, setStage] = useState<string>(defaultStage);
  const [sceneId, setSceneId] = useState<string>(defaultSceneId);
  const [model, setModel] = useState<RunwayModelId>("gen4_turbo");
  const [resolution, setResolution] = useState<string>("1080p");
  const [ratio, setRatio] = useState<string>("16:9");
  const [count, setCount] = useState<number>(1);
  const [seconds, setSeconds] = useState<number>(5);
  const [prompt, setPrompt] = useState<string>(defaultPrompt);
  const [reason, setReason] = useState<string>("Human-approved Runway MCP generation");

  const [quoting, setQuoting] = useState<boolean>(false);
  const [electing, setElecting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [quoteData, setQuoteData] = useState<RunwayQuoteResponse | null>(null);
  const [humanAuthorized, setHumanAuthorized] = useState<boolean>(false);
  const [electionResult, setElectionResult] = useState<RunwayElectionResult | null>(null);
  const [copiedId, setCopiedId] = useState<boolean>(false);

  const selectedSpec = useMemo(
    () => RUNWAY_MODELS.find((m) => m.id === model) || RUNWAY_MODELS[0],
    [model]
  );

  // Sync defaults when modal opens
  useEffect(() => {
    if (!open) return;
    setStage(defaultStage || "assets");
    setSceneId(defaultSceneId || "");
    if (defaultPrompt) setPrompt(defaultPrompt);
    setError(null);
    setQuoteData(null);
    setHumanAuthorized(false);
    setElectionResult(null);
  }, [open, defaultStage, defaultSceneId, defaultPrompt]);

  // Keep resolution valid for selected model
  useEffect(() => {
    if (!selectedSpec.resolutions.includes(resolution)) {
      setResolution(selectedSpec.resolutions[0]);
    }
  }, [selectedSpec, resolution]);

  // Close on Escape
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const isVideo = selectedSpec.kind === "video";

  async function handleRequestQuote(e: React.FormEvent) {
    e.preventDefault();
    if (!prompt.trim()) {
      setError(isAr ? "يرجى إدخال وصف التوليد (Prompt) أولاً." : "Prompt is required before quoting.");
      return;
    }

    setQuoting(true);
    setError(null);
    setHumanAuthorized(false);
    setElectionResult(null);

    const payload = {
      stage,
      scene_id: sceneId || undefined,
      prompt: prompt.trim(),
      model,
      count: Math.max(1, count),
      seconds: isVideo ? Math.max(1, seconds) : 0,
      ratio,
      resolution,
    };

    try {
      const res = await fetch(`/api/project/${encodeURIComponent(projectId)}/runway/quote`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        let detail = `HTTP ${res.status}`;
        try {
          const body = (await res.json()) as { detail?: string; error?: string };
          detail = body.detail || body.error || detail;
        } catch {
          // ignore
        }
        throw new Error(detail);
      }

      const data = (await res.json()) as RunwayQuoteResponse;
      setQuoteData(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to quote Runway MCP call");
    } finally {
      setQuoting(false);
    }
  }

  async function handleConfirmElection() {
    if (!quoteData || !humanAuthorized) return;
    setElecting(true);
    setError(null);

    const payload = {
      stage,
      scene_id: sceneId || undefined,
      subject: `Runway ${model} x${count}${isVideo ? ` (${seconds}s)` : ""}`,
      model,
      count: Math.max(1, count),
      resolution,
      seconds: isVideo ? Math.max(1, seconds) : 0,
      ratio,
      prompt: prompt.trim(),
      reason: reason.trim() || "Elected by human director in Backlot Studio",
      credits: quoteData.quote.credits,
      usd: quoteData.quote.usd,
    };

    try {
      const res = await fetch(`/api/project/${encodeURIComponent(projectId)}/runway/elect`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        let detail = `HTTP ${res.status}`;
        try {
          const body = (await res.json()) as { detail?: string; error?: string };
          detail = body.detail || body.error || detail;
        } catch {
          // ignore
        }
        throw new Error(detail);
      }

      const raw = (await res.json()) as Record<string, unknown>;
      const electionId =
        typeof raw.election_id === "string"
          ? raw.election_id
          : typeof raw.id === "string"
            ? raw.id
            : "";

      if (!electionId) {
        throw new Error("Server did not return an election_id");
      }

      const result: RunwayElectionResult = {
        election_id: electionId,
        decision_id: typeof raw.decision_id === "string" ? raw.decision_id : undefined,
        stage,
        model,
        credits: quoteData.quote.credits,
        usd: quoteData.quote.usd,
        connector_call: quoteData.connector_call,
        raw,
      };
      setElectionResult(result);
      void fetchProjectState(projectId);
      onElected?.(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record Runway election");
    } finally {
      setElecting(false);
    }
  }

  function handleCopyElectionId(id: string) {
    void navigator.clipboard?.writeText(id);
    setCopiedId(true);
    window.setTimeout(() => setCopiedId(false), 1800);
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={isAr ? "انتخاب واعتماد Runway MCP" : "Runway MCP Quote & Human Election"}
      style={{ backgroundColor: "var(--modal-backdrop)" }}
      className="fixed inset-0 z-50 flex items-center justify-center p-4 backdrop-blur-sm"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="studio-panel max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-xl shadow-console">
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-[var(--border)] bg-[var(--surface-2)] px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-md border border-[var(--amber)]/40 bg-[var(--amber-dim)] text-[var(--amber)]">
              <Sparkles className="h-4 w-4" />
            </span>
            <div>
              <h2 className="font-display text-lg font-medium text-[var(--text)]">
                {isAr ? "اعتماد توليد الفيديو — Runway MCP فقط" : "Runway MCP Cost Quote & Human Election"}
              </h2>
              <p className="font-mono text-[10px] tracking-wider text-[var(--text-3)]">
                RUNWAY-MCP-ONLY · {projectId} · ZERO SPEND BEFORE HUMAN ELECTION
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-1.5 text-[var(--text-2)] hover:border-[var(--amber)] hover:text-[var(--text)]"
            aria-label="Close Runway Election Modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-5 p-5">
          {/* Governance Banner */}
          <div className="flex items-start gap-2.5 rounded-lg border border-[var(--amber)]/35 bg-[var(--amber-dim)] px-3.5 py-2.5 text-xs text-[var(--text)]">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[var(--amber)]" />
            <div>
              <span className="font-medium">
                {isAr
                  ? "سياسة الإنتاج المدفوع: Runway MCP حصراً"
                  : "Paid AI Video Governance: Runway MCP Only"}
              </span>
              <p className="mt-0.5 text-[11px] text-[var(--text-2)]">
                {isAr
                  ? "طلب التسعير لا يستهلك أي رصيد. لا يُنفذ أي نداء مدفوع إلا بعد مراجعة الرصيد/الدولار وإصدار معرّف انتخاب (election_id) بموافقتك الصريحة."
                  : "Quoting spends zero credits and records nothing. Paid Runway MCP calls require reviewing exact credits & USD below and recording a signed human election_id."}
              </p>
            </div>
          </div>

          {/* Step 1: Configuration & Quote Form */}
          <form onSubmit={handleRequestQuote} className="space-y-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-[var(--text-2)]">
                  {isAr ? "نموذج Runway MCP" : "Runway MCP Model"}
                </label>
                <select
                  value={model}
                  onChange={(e) => {
                    setModel(e.target.value as RunwayModelId);
                    setQuoteData(null);
                    setElectionResult(null);
                  }}
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 font-mono text-xs text-[var(--text)] focus:border-[var(--amber)] focus:outline-none"
                >
                  {RUNWAY_MODELS.map((m) => (
                    <option key={m.id} value={m.id}>
                      {isAr ? m.labelAr : m.label} — {m.rateLabel}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-[var(--text-2)]">
                  {isAr ? "المرحلة" : "Pipeline Stage"}
                </label>
                <select
                  value={stage}
                  onChange={(e) => setStage(e.target.value)}
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 font-mono text-xs text-[var(--text)] focus:border-[var(--amber)] focus:outline-none"
                >
                  {Array.from(new Set([...stages, "assets", "scene_plan", "compose"])).map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div>
                <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-[var(--text-2)]">
                  {isAr ? "الدقة" : "Resolution"}
                </label>
                <select
                  value={resolution}
                  onChange={(e) => {
                    setResolution(e.target.value);
                    setQuoteData(null);
                  }}
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2 font-mono text-xs text-[var(--text)] focus:border-[var(--amber)] focus:outline-none"
                >
                  {selectedSpec.resolutions.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-[var(--text-2)]">
                  {isAr ? "الأبعاد" : "Aspect Ratio"}
                </label>
                <select
                  value={ratio}
                  onChange={(e) => {
                    setRatio(e.target.value);
                    setQuoteData(null);
                  }}
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2 font-mono text-xs text-[var(--text)] focus:border-[var(--amber)] focus:outline-none"
                >
                  {ASPECT_RATIOS.map((ar) => (
                    <option key={ar} value={ar}>
                      {ar}
                    </option>
                  ))}
                </select>
              </div>

              {isVideo ? (
                <div>
                  <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-[var(--text-2)]">
                    {isAr ? "المدة (ث)" : "Duration (sec)"}
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={60}
                    value={seconds}
                    onChange={(e) => {
                      setSeconds(Math.max(1, Number(e.target.value) || 1));
                      setQuoteData(null);
                    }}
                    className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2 font-mono text-xs text-[var(--text)] tnum focus:border-[var(--amber)] focus:outline-none"
                  />
                </div>
              ) : (
                <div>
                  <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-[var(--text-2)]">
                    {isAr ? "العدد" : "Count"}
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={8}
                    value={count}
                    onChange={(e) => {
                      setCount(Math.max(1, Number(e.target.value) || 1));
                      setQuoteData(null);
                    }}
                    className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2 font-mono text-xs text-[var(--text)] tnum focus:border-[var(--amber)] focus:outline-none"
                  />
                </div>
              )}

              <div>
                <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-[var(--text-2)]">
                  {isAr ? "المشهد" : "Scene"}
                </label>
                <select
                  value={sceneId}
                  onChange={(e) => setSceneId(e.target.value)}
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-2 font-mono text-xs text-[var(--text)] focus:border-[var(--amber)] focus:outline-none"
                >
                  <option value="">{isAr ? "عام" : "— Project-wide —"}</option>
                  {scenes.map((sc) => (
                    <option key={sc.id} value={sc.id}>
                      SC {sc.id}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-[var(--text-2)]">
                {isAr ? "نص التوليد (Prompt)" : "Generation Prompt"}
              </label>
              <textarea
                rows={3}
                value={prompt}
                onChange={(e) => {
                  setPrompt(e.target.value);
                  setQuoteData(null);
                }}
                placeholder={
                  isAr
                    ? "وصف المشهد والإضاءة وحركة الكاميرا..."
                    : "Describe shot framing, lighting, camera motion, and subject..."
                }
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-xs text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--amber)] focus:outline-none"
              />
            </div>

            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-1.5 font-mono text-[11px] text-[var(--text-3)]">
                {isVideo ? <Film className="h-3.5 w-3.5" /> : <ImageIcon className="h-3.5 w-3.5" />}
                <span>{selectedSpec.rateLabel}</span>
              </div>

              <button
                type="submit"
                disabled={quoting}
                className="inline-flex items-center gap-2 rounded-md border border-[var(--amber)] bg-[var(--amber-dim)] px-4 py-2 font-mono text-xs font-medium text-[var(--amber)] transition-colors hover:bg-[var(--amber)] hover:text-[#0a0a0c] disabled:opacity-50"
              >
                {quoting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Coins className="h-3.5 w-3.5" />}
                <span>{isAr ? "طلب تسعير Runway MCP" : "1. Request Runway MCP Quote"}</span>
              </button>
            </div>
          </form>

          {error && (
            <div className="flex items-start gap-2 rounded-lg border border-[var(--red)]/50 bg-[var(--red-dim)] px-3.5 py-2.5 text-xs text-[var(--red)]">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Step 2: Explicit Credit & USD Review -> Human Election */}
          {quoteData && (
            <div className="space-y-4 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] p-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] pb-3">
                <div>
                  <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-[var(--amber)]">
                    {isAr ? "مراجعة التكلفة الصريحة" : "2. EXPLICIT CREDIT & USD REVIEW"}
                  </span>
                  <p className="mt-1 text-xs text-[var(--text)]">
                    {quoteData.ask_human ||
                      `Runway ${quoteData.quote.model} · ${quoteData.quote.resolution}`}
                  </p>
                </div>

                <div className="flex items-center gap-3 font-mono tnum">
                  <div className="rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-end">
                    <div className="text-[10px] text-[var(--text-3)]">CREDITS</div>
                    <div className="text-base font-semibold text-[var(--amber)]">
                      {formatNumber(quoteData.quote.credits, locale)}
                    </div>
                  </div>
                  <div className="rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-end">
                    <div className="text-[10px] text-[var(--text-3)]">EST. USD</div>
                    <div className="text-base font-semibold text-[var(--text)]">
                      {formatCurrency(quoteData.quote.usd, locale)}
                    </div>
                  </div>
                </div>
              </div>

              {quoteData.after_generation && quoteData.after_generation.length > 0 && (
                <ul className="space-y-1 font-mono text-[11px] text-[var(--text-2)]">
                  {quoteData.after_generation.map((item, idx) => (
                    <li key={idx} className="flex items-center gap-1.5">
                      <span className="h-1 w-1 rounded-full bg-[var(--amber)]" />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              )}

              <div>
                <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-[var(--text-2)]">
                  {isAr ? "سبب الانتخاب (يُسجل في سجل القرارات)" : "Election Rationale (Audit Log)"}
                </label>
                <input
                  type="text"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs text-[var(--text)] focus:border-[var(--amber)] focus:outline-none"
                />
              </div>

              <label className="flex cursor-pointer items-start gap-2.5 rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-2.5 text-xs text-[var(--text)]">
                <input
                  type="checkbox"
                  checked={humanAuthorized}
                  onChange={(e) => setHumanAuthorized(e.target.checked)}
                  className="mt-0.5 accent-[var(--amber)]"
                />
                <span>
                  {isAr
                    ? `أوافق بصفتي المخرج البشري على صرف ${formatNumber(quoteData.quote.credits, locale)} رصيد (${formatCurrency(quoteData.quote.usd, locale)}) عبر موصل Runway MCP فقط.`
                    : `I explicitly authorize spending ${formatNumber(quoteData.quote.credits, locale)} Runway credits (${formatCurrency(quoteData.quote.usd, locale)}) via Runway MCP.`}
                </span>
              </label>

              <div className="flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-md border border-[var(--border)] bg-[var(--surface)] px-3.5 py-2 font-mono text-xs text-[var(--text-2)] hover:text-[var(--text)]"
                >
                  {isAr ? "إلغاء" : "Cancel"}
                </button>
                <button
                  type="button"
                  disabled={!humanAuthorized || electing || Boolean(electionResult)}
                  onClick={handleConfirmElection}
                  className="inline-flex items-center gap-2 rounded-md border border-[var(--green)] bg-[var(--green-dim)] px-4 py-2 font-mono text-xs font-semibold text-[var(--green)] transition-colors hover:bg-[var(--green)] hover:text-[#0a0a0c] disabled:cursor-not-allowed disabled:opacity-45"
                >
                  {electing ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  )}
                  <span>{isAr ? "2. اعتماد وإصدار election_id" : "2. Elect Paid Runway Call"}</span>
                </button>
              </div>
            </div>
          )}

          {/* Step 3: Recorded Election Receipt */}
          {electionResult && (
            <div className="space-y-3 rounded-xl border border-[var(--green)]/50 bg-[var(--green-dim)] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-[var(--green)]">
                  <CheckCircle2 className="h-4 w-4" />
                  <span className="font-mono text-xs font-semibold">
                    {isAr ? "تم تسجيل الانتخاب البشري بنجاح" : "HUMAN ELECTION RECORDED"}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => handleCopyElectionId(electionResult.election_id)}
                  className="inline-flex items-center gap-1.5 rounded border border-[var(--green)]/40 bg-[var(--surface)] px-2.5 py-1 font-mono text-xs font-semibold text-[var(--text)] hover:border-[var(--amber)]"
                >
                  <span>{electionResult.election_id}</span>
                  {copiedId ? (
                    <Check className="h-3.5 w-3.5 text-[var(--green)]" />
                  ) : (
                    <Copy className="h-3.5 w-3.5 text-[var(--text-2)]" />
                  )}
                </button>
              </div>

              {electionResult.connector_call && (
                <pre
                  dir="ltr"
                  className="overflow-x-auto rounded-md border border-[var(--border)] bg-[var(--bg)] p-3 font-mono text-[11px] text-[var(--text-2)]"
                >
                  {JSON.stringify(
                    {
                      election_id: electionResult.election_id,
                      ...electionResult.connector_call,
                    },
                    null,
                    2
                  )}
                </pre>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default RunwayElectionModal;
