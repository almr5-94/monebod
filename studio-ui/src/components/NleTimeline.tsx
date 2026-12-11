import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Box,
  Captions,
  ChevronLeft,
  ChevronRight,
  Clock,
  Film,
  History,
  Lock,
  Mic,
  Music,
  Pause,
  Play,
  RotateCcw,
  Sparkles,
  Volume2,
  VolumeX,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type { BoardStage, BoardState } from "../store/studioStore";
import {
  formatDate,
  formatNumber,
  formatTimecode,
  type StudioLocale,
} from "../utils/formatters";

export type NleTrackId =
  | "video"
  | "three_d"
  | "motion"
  | "voiceover"
  | "bgm"
  | "captions";

export interface NleClip {
  id: string;
  track: NleTrackId;
  label: string;
  sublabel?: string;
  sceneId?: string;
  startSeconds: number;
  endSeconds: number;
  sourcePath?: string;
  sourceTool?: string;
  status?: "ready" | "generating" | "missing";
}

export interface ReplaySnapshot {
  index: number;
  timestamp: string;
  epochMs: number;
  label: string;
  stage?: string;
  status?: string;
  tool?: string;
  kind: "checkpoint" | "event";
  stageStatuses: Record<string, string>;
}

export interface NleTimelineProps {
  boardState: BoardState;
  locale?: StudioLocale;
  selectedSceneId?: string | null;
  onSelectScene?: (sceneId: string) => void;
  playheadSeconds?: number;
  onPlayheadChange?: (seconds: number) => void;
  onReplaySnapshotChange?: (snapshot: ReplaySnapshot | null) => void;
  className?: string;
}

interface TrackMeta {
  id: NleTrackId;
  code: string;
  label: string;
  labelAr: string;
  accent: string;
  bgTint: string;
  icon: React.ReactNode;
}

const TRACK_DEFS: TrackMeta[] = [
  {
    id: "video",
    code: "V1",
    label: "Video / Picture",
    labelAr: "الفيديو / الصورة",
    accent: "var(--amber)",
    bgTint: "rgba(240, 168, 60, 0.16)",
    icon: <Film className="h-3.5 w-3.5" />,
  },
  {
    id: "three_d",
    code: "3D",
    label: "3D / GLB Worlds",
    labelAr: "عناصر ثلاثية الأبعاد / GLB",
    accent: "var(--blue)",
    bgTint: "rgba(106, 161, 255, 0.16)",
    icon: <Box className="h-3.5 w-3.5" />,
  },
  {
    id: "motion",
    code: "FX",
    label: "Motion / Graphics",
    labelAr: "الرسوم المتحركة / الجرافيكس",
    accent: "#c084fc",
    bgTint: "rgba(192, 132, 252, 0.16)",
    icon: <Sparkles className="h-3.5 w-3.5" />,
  },
  {
    id: "voiceover",
    code: "A1",
    label: "Voiceover / Narration",
    labelAr: "التعليق الصوتي",
    accent: "var(--green)",
    bgTint: "rgba(79, 194, 131, 0.16)",
    icon: <Mic className="h-3.5 w-3.5" />,
  },
  {
    id: "bgm",
    code: "A2",
    label: "BGM / DSP Mix",
    labelAr: "الموسيقى / المعالجة الصوتية",
    accent: "#38bdf8",
    bgTint: "rgba(56, 189, 248, 0.16)",
    icon: <Music className="h-3.5 w-3.5" />,
  },
  {
    id: "captions",
    code: "SUB",
    label: "ASS / SRT Captions",
    labelAr: "الترجمة ASS / SRT",
    accent: "#f472b6",
    bgTint: "rgba(244, 114, 182, 0.16)",
    icon: <Captions className="h-3.5 w-3.5" />,
  },
];

function numOr(val: unknown, fallback: number): number {
  return typeof val === "number" && Number.isFinite(val) ? val : fallback;
}

function strOr(val: unknown, fallback = ""): string {
  return typeof val === "string" ? val : fallback;
}

function parseTimestampMs(raw: unknown): number {
  if (typeof raw === "number" && Number.isFinite(raw)) {
    return raw < 1e12 ? raw * 1000 : raw;
  }
  if (typeof raw === "string" && raw.trim()) {
    const parsed = Date.parse(raw);
    if (!Number.isNaN(parsed)) return parsed;
  }
  return 0;
}

function extractClips(boardState: BoardState): { clips: NleClip[]; duration: number } {
  const clips: NleClip[] = [];
  const scenes = (boardState.storyboard?.scenes || []) as Array<Record<string, unknown>>;
  const sceneTimes = new Map<string, { start: number; end: number }>();

  let runningStart = 0;
  for (let i = 0; i < scenes.length; i += 1) {
    const sc = scenes[i];
    const sid = String(sc.id ?? i);
    const start = numOr(sc.start_seconds, runningStart);
    const explicitEnd = numOr(sc.end_seconds, NaN);
    const dur = numOr(sc.duration_seconds, 4);
    const end = Number.isFinite(explicitEnd) && explicitEnd > start ? explicitEnd : start + Math.max(1, dur);
    runningStart = Math.max(runningStart, end);
    sceneTimes.set(sid, { start, end });

    const scType = strOr(sc.type, "scene");
    const visual = (sc.visual && typeof sc.visual === "object"
      ? (sc.visual as Record<string, unknown>)
      : null);
    const generating = Boolean(sc.generating);
    const status: NleClip["status"] = generating
      ? "generating"
      : visual && visual.exists === false
        ? "missing"
        : "ready";

    // Route primary scene visual to Video vs Motion/Graphics
    const isMotionType =
      scType === "animation" ||
      scType === "diagram" ||
      scType === "text_card" ||
      scType === "transition";

    clips.push({
      id: `sc-${sid}`,
      track: isMotionType ? "motion" : "video",
      label: strOr(sc.section_label) || `SC ${sid}`,
      sublabel: strOr(sc.description) || scType,
      sceneId: sid,
      startSeconds: start,
      endSeconds: end,
      sourcePath: visual ? strOr(visual.path) : undefined,
      sourceTool: strOr(sc.generating_tool) || (visual ? strOr(visual.source_tool) : scType),
      status,
    });

    // If scene carries narration text, populate Voiceover + Captions preview if not already explicitly provided
    const narration = strOr(sc.narration);
    if (narration) {
      clips.push({
        id: `vo-sc-${sid}`,
        track: "voiceover",
        label: `VO ${sid}`,
        sublabel: narration.slice(0, 64),
        sceneId: sid,
        startSeconds: start,
        endSeconds: end,
        sourceTool: "script",
        status: "ready",
      });
      clips.push({
        id: `sub-sc-${sid}`,
        track: "captions",
        label: `SUB ${sid}`,
        sublabel: narration.slice(0, 64),
        sceneId: sid,
        startSeconds: start,
        endSeconds: end,
        sourceTool: "ass/srt",
        status: "ready",
      });
    }

    // Scene-attached audio tracks
    const audioList = Array.isArray(sc.audio) ? (sc.audio as Array<Record<string, unknown>>) : [];
    for (let aIdx = 0; aIdx < audioList.length; aIdx += 1) {
      const au = audioList[aIdx];
      const auType = strOr(au.type, "audio");
      const targetTrack: NleTrackId =
        auType === "music" || auType === "sfx" ? "bgm" : "voiceover";
      const auDur = numOr(au.duration_seconds, end - start);
      clips.push({
        id: `sc-au-${sid}-${aIdx}-${strOr(au.id, String(aIdx))}`,
        track: targetTrack,
        label: strOr(au.id, auType.toUpperCase()),
        sublabel: strOr(au.path) || strOr(au.source_tool),
        sceneId: sid,
        startSeconds: start,
        endSeconds: Math.min(end, start + Math.max(0.5, auDur)),
        sourcePath: strOr(au.path),
        sourceTool: strOr(au.source_tool),
        status: au.exists === false ? "missing" : "ready",
      });
    }
  }

  // Merge asset_manifest entries (especially 3D/GLB, Motion, BGM, Captions)
  const assetManifest = boardState.artifacts?.asset_manifest as
    | { assets?: Array<Record<string, unknown>> }
    | undefined;
  const assets = Array.isArray(assetManifest?.assets) ? assetManifest.assets : [];

  for (let i = 0; i < assets.length; i += 1) {
    const asset = assets[i];
    const kind = strOr(asset.type).toLowerCase();
    const path = strOr(asset.path);
    const sid = asset.scene_id !== undefined && asset.scene_id !== null ? String(asset.scene_id) : "";
    const timing = sid ? sceneTimes.get(sid) : undefined;
    const start = numOr(asset.start_seconds, timing ? timing.start : 0);
    const dur = numOr(asset.duration_seconds, timing ? timing.end - timing.start : 4);
    const end = numOr(asset.end_seconds, start + Math.max(0.5, dur));

    let track: NleTrackId | null = null;
    if (kind === "3d_asset" || kind === "3d_world" || /\.(glb|gltf|usdz|fbx)$/i.test(path)) {
      track = "three_d";
    } else if (kind === "animation" || kind === "diagram" || /\.tsx$/i.test(path)) {
      track = "motion";
    } else if (kind === "subtitle" || /\.(ass|srt|vtt)$/i.test(path)) {
      track = "captions";
    } else if (kind === "music" || kind === "sfx") {
      track = "bgm";
    } else if (kind === "narration") {
      track = "voiceover";
    }

    if (!track) continue;

    // Avoid duplicating auto-generated voiceover/caption placeholder if real asset exists for scene
    if ((track === "captions" || track === "voiceover") && sid) {
      const prefix = track === "captions" ? `sub-sc-${sid}` : `vo-sc-${sid}`;
      const existingIdx = clips.findIndex((c) => c.id === prefix);
      if (existingIdx !== -1) clips.splice(existingIdx, 1);
    }

    clips.push({
      id: `asset-${strOr(asset.id, String(i))}-${i}`,
      track,
      label: strOr(asset.id) || path.split("/").pop() || track.toUpperCase(),
      sublabel: path || strOr(asset.source_tool),
      sceneId: sid || undefined,
      startSeconds: start,
      endSeconds: Math.max(start + 0.5, end),
      sourcePath: path || undefined,
      sourceTool: strOr(asset.source_tool) || strOr(asset.model),
      status: "ready",
    });
  }

  // Merge edit_decisions cuts on Video/Motion if storyboard scenes were empty
  const editDecisions = boardState.artifacts?.edit_decisions as
    | { cuts?: Array<Record<string, unknown>> }
    | undefined;
  const cuts = Array.isArray(editDecisions?.cuts) ? editDecisions.cuts : [];
  if (scenes.length === 0 && cuts.length > 0) {
    for (let i = 0; i < cuts.length; i += 1) {
      const cut = cuts[i];
      const inSec = numOr(cut.in_seconds, i * 3);
      const outSec = numOr(cut.out_seconds, inSec + 3);
      const layer = strOr(cut.layer, "primary");
      clips.push({
        id: `cut-${strOr(cut.id, String(i))}`,
        track: layer === "overlay" ? "motion" : "video",
        label: strOr(cut.id, `Cut ${i + 1}`),
        sublabel: strOr(cut.source),
        startSeconds: inSec,
        endSeconds: Math.max(inSec + 0.5, outSec),
        sourcePath: strOr(cut.source),
        sourceTool: "edit_decisions",
        status: "ready",
      });
    }
  }

  // Merge discovered music files into BGM track when no BGM clips exist yet
  const mediaMusic = Array.isArray((boardState.media as { music?: unknown[] } | undefined)?.music)
    ? ((boardState.media as { music: Array<Record<string, unknown>> }).music)
    : [];
  const totalStoryboard = numOr(boardState.storyboard?.total_duration_seconds, runningStart);
  const maxClipEnd = clips.reduce((acc, c) => Math.max(acc, c.endSeconds), 0);
  const totalDuration = Math.max(12, totalStoryboard, maxClipEnd);

  if (!clips.some((c) => c.track === "bgm") && mediaMusic.length > 0) {
    mediaMusic.forEach((m, idx) => {
      const p = strOr(m.path, `bgm-${idx + 1}.mp3`);
      clips.push({
        id: `media-bgm-${idx}`,
        track: "bgm",
        label: p.split("/").pop() || "BGM",
        sublabel: p,
        startSeconds: 0,
        endSeconds: totalDuration,
        sourcePath: p,
        sourceTool: "ffmpeg-dsp",
        status: "ready",
      });
    });
  }

  return { clips, duration: totalDuration };
}

function buildReplaySnapshots(
  stages: BoardStage[],
  events: Array<Record<string, unknown>>
): ReplaySnapshot[] {
  const entries: Array<{
    epochMs: number;
    timestamp: string;
    label: string;
    stage?: string;
    status?: string;
    tool?: string;
    kind: "checkpoint" | "event";
  }> = [];

  for (const st of stages) {
    const history = Array.isArray(st.history_entries)
      ? (st.history_entries as Array<Record<string, unknown>>)
      : [];
    for (const h of history) {
      const tsRaw = h.timestamp;
      const ms = parseTimestampMs(tsRaw);
      const status = strOr(h.status, "unknown");
      if (ms > 0 || status !== "pending") {
        entries.push({
          epochMs: ms,
          timestamp: typeof tsRaw === "string" ? tsRaw : "",
          label: `${st.name} → ${status}`,
          stage: st.name,
          status,
          kind: "checkpoint",
        });
      }
    }
  }

  for (const ev of events) {
    const ms = parseTimestampMs(ev.timestamp ?? ev.ts);
    const tool = strOr(ev.tool);
    const eventName = strOr(ev.event, "event");
    const stage = strOr(ev.stage);
    entries.push({
      epochMs: ms,
      timestamp: strOr(ev.timestamp),
      label: [tool || stage || "pipeline", eventName].filter(Boolean).join(" · "),
      stage: stage || undefined,
      status: eventName,
      tool: tool || undefined,
      kind: "event",
    });
  }

  entries.sort((a, b) => a.epochMs - b.epochMs);

  const stageStatuses: Record<string, string> = {};
  for (const st of stages) stageStatuses[st.name] = "pending";

  return entries.map((entry, idx) => {
    if (entry.kind === "checkpoint" && entry.stage && entry.status) {
      stageStatuses[entry.stage] = entry.status;
    }
    return {
      index: idx,
      timestamp: entry.timestamp,
      epochMs: entry.epochMs,
      label: entry.label,
      stage: entry.stage,
      status: entry.status,
      tool: entry.tool,
      kind: entry.kind,
      stageStatuses: { ...stageStatuses },
    };
  });
}

export function NleTimeline({
  boardState,
  locale = "en",
  selectedSceneId,
  onSelectScene,
  playheadSeconds,
  onPlayheadChange,
  onReplaySnapshotChange,
  className = "",
}: NleTimelineProps) {
  const isAr = locale === "ar";
  const [fps, setFps] = useState<24 | 30>(24);
  const [zoom, setZoom] = useState<number>(1);
  const [internalPlayhead, setInternalPlayhead] = useState<number>(0);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [mutedTracks, setMutedTracks] = useState<Record<string, boolean>>({});
  const [lockedTracks, setLockedTracks] = useState<Record<string, boolean>>({});
  const [soloTrack, setSoloTrack] = useState<NleTrackId | null>(null);
  const [selectedClipId, setSelectedClipId] = useState<string | null>(null);

  // Run-Replay historical scrubber state
  const [replayMode, setReplayMode] = useState<boolean>(false);
  const [replayIndex, setReplayIndex] = useState<number>(0);
  const [replayPlaying, setReplayPlaying] = useState<boolean>(false);

  const rulerRef = useRef<HTMLDivElement | null>(null);
  const isDraggingRef = useRef<boolean>(false);

  const currentSeconds = playheadSeconds ?? internalPlayhead;
  const setPlayhead = useCallback(
    (next: number) => {
      const clamped = Math.max(0, next);
      setInternalPlayhead(clamped);
      onPlayheadChange?.(clamped);
    },
    [onPlayheadChange]
  );

  const { clips, duration } = useMemo(() => extractClips(boardState), [boardState]);

  const replaySnapshots = useMemo(
    () => buildReplaySnapshots(boardState.stages || [], boardState.events || []),
    [boardState.stages, boardState.events]
  );

  useEffect(() => {
    if (replaySnapshots.length > 0 && replayIndex >= replaySnapshots.length) {
      setReplayIndex(replaySnapshots.length - 1);
    }
  }, [replaySnapshots.length, replayIndex]);

  useEffect(() => {
    if (!replayMode) {
      onReplaySnapshotChange?.(null);
      return;
    }
    const snap = replaySnapshots[replayIndex] ?? null;
    onReplaySnapshotChange?.(snap);
  }, [replayMode, replayIndex, replaySnapshots, onReplaySnapshotChange]);

  // NLE playback loop
  useEffect(() => {
    if (!isPlaying) return;
    let rafId = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const dt = (now - last) / 1000;
      last = now;
      const next = currentSeconds + dt;
      if (next >= duration) {
        setPlayhead(0);
        setIsPlaying(false);
        return;
      }
      setPlayhead(next);
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [isPlaying, currentSeconds, duration, setPlayhead]);

  // Run-Replay playback loop
  useEffect(() => {
    if (!replayMode || !replayPlaying || replaySnapshots.length === 0) return;
    const timer = window.setInterval(() => {
      setReplayIndex((prev) => {
        if (prev + 1 >= replaySnapshots.length) {
          setReplayPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, 650);
    return () => window.clearInterval(timer);
  }, [replayMode, replayPlaying, replaySnapshots.length]);

  const scrubFromClientX = useCallback(
    (clientX: number) => {
      const el = rulerRef.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      if (rect.width <= 0) return;
      const ratio = Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
      setPlayhead(ratio * duration);
    },
    [duration, setPlayhead]
  );

  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      if (isDraggingRef.current) scrubFromClientX(e.clientX);
    };
    const onUp = () => {
      isDraggingRef.current = false;
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
  }, [scrubFromClientX]);

  const rulerTicks = useMemo(() => {
    const count = Math.max(6, Math.min(24, Math.round(8 * zoom)));
    const step = duration / count;
    return Array.from({ length: count + 1 }, (_, i) => i * step);
  }, [duration, zoom]);

  const selectedClip = useMemo(
    () => clips.find((c) => c.id === selectedClipId) || null,
    [clips, selectedClipId]
  );

  const activeReplaySnap = replayMode ? replaySnapshots[replayIndex] ?? null : null;
  const playheadPct = duration > 0 ? Math.min(100, Math.max(0, (currentSeconds / duration) * 100)) : 0;

  return (
    <section
      aria-label={isAr ? "الخط الزمني متعدد المسارات" : "Multi-Track NLE Timeline"}
      className={`studio-panel overflow-hidden rounded-xl ${className}`}
    >
      {/* Top NLE Transport & Timecode Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] bg-[var(--surface-2)] px-4 py-2.5">
        <div className="flex items-center gap-2.5">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setPlayhead(0)}
              className="inline-flex h-7 w-7 items-center justify-center rounded border border-[var(--border)] bg-[var(--surface)] text-[var(--text-2)] hover:border-[var(--amber)] hover:text-[var(--text)]"
              title={isAr ? "العودة للبداية" : "Return to 00:00:00:00"}
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setIsPlaying((p) => !p)}
              className={`inline-flex h-7 items-center gap-1.5 rounded border px-2.5 font-mono text-[11px] font-medium transition-colors ${
                isPlaying
                  ? "border-[var(--amber)] bg-[var(--amber)] text-[#0a0a0c]"
                  : "border-[var(--border)] bg-[var(--surface)] text-[var(--text)] hover:border-[var(--amber)]"
              }`}
            >
              {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
              <span>{isPlaying ? (isAr ? "إيقاف" : "PAUSE") : (isAr ? "تشغيل" : "PLAY")}</span>
            </button>
          </div>

          {/* Monospace SMPTE Timecode Display (always LTR + ASCII 0-9) */}
          <div
            dir="ltr"
            className="flex items-center gap-2 rounded-md border border-[var(--border)] bg-[var(--bg)] px-3 py-1 font-mono tnum"
          >
            <Clock className="h-3.5 w-3.5 text-[var(--amber)]" />
            <span className="text-sm font-semibold tracking-wider text-[var(--amber)]">
              {formatTimecode(currentSeconds, fps, locale, true)}
            </span>
            <span className="text-[11px] text-[var(--text-3)]">/</span>
            <span className="text-xs text-[var(--text-2)]">
              {formatTimecode(duration, fps, locale, true)}
            </span>
          </div>

          <button
            type="button"
            onClick={() => setFps((f) => (f === 24 ? 30 : 24))}
            className="rounded border border-[var(--border)] bg-[var(--surface)] px-2 py-1 font-mono text-[10px] text-[var(--text-2)] hover:border-[var(--amber)] tnum"
            title="Toggle Timebase FPS"
          >
            {formatNumber(fps, locale)} FPS
          </button>
        </div>

        {/* Right Controls: Zoom + Run-Replay Mode Switch */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 rounded border border-[var(--border)] bg-[var(--surface)] px-1.5 py-0.5 font-mono text-[10px] tnum">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(1, Number((z - 0.5).toFixed(1))))}
              className="p-1 text-[var(--text-2)] hover:text-[var(--amber)]"
              aria-label="Zoom out timeline"
            >
              <ZoomOut className="h-3 w-3" />
            </button>
            <span className="px-1 text-[var(--text-2)]">{formatNumber(zoom, locale)}x</span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(4, Number((z + 0.5).toFixed(1))))}
              className="p-1 text-[var(--text-2)] hover:text-[var(--amber)]"
              aria-label="Zoom in timeline"
            >
              <ZoomIn className="h-3 w-3" />
            </button>
          </div>

          <button
            type="button"
            onClick={() => {
              setReplayMode((m) => !m);
              setReplayPlaying(false);
            }}
            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 font-mono text-[11px] transition-colors ${
              replayMode
                ? "border-[var(--amber)] bg-[var(--amber-dim)] text-[var(--amber)]"
                : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-2)] hover:border-[var(--amber)] hover:text-[var(--text)]"
            }`}
          >
            <History className="h-3.5 w-3.5" />
            <span>{isAr ? "إعادة عرض التشغيل" : "Run-Replay"}</span>
            <span className="rounded bg-[var(--surface-3)] px-1 text-[10px] tnum">
              {formatNumber(replaySnapshots.length, locale)}
            </span>
          </button>
        </div>
      </div>

      {/* Run-Replay Historical Scrubber Bar (collapsible) */}
      {replayMode && (
        <div className="border-b border-[var(--border)] bg-[var(--surface)] px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-[var(--amber)]">
                {isAr ? "الخط الزمني للتاريخ" : "HISTORICAL RUN-REPLAY"}
              </span>
              {activeReplaySnap ? (
                <span className="rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-0.5 font-mono text-[11px] text-[var(--text)] tnum">
                  #{formatNumber(activeReplaySnap.index + 1, locale)}/{formatNumber(replaySnapshots.length, locale)} · {activeReplaySnap.label}
                </span>
              ) : (
                <span className="font-mono text-[11px] text-[var(--text-3)]">
                  {isAr ? "لا توجد لقطات تاريخية مسجلة بعد" : "No historical checkpoints or tool events recorded yet"}
                </span>
              )}
            </div>

            {replaySnapshots.length > 0 && (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setReplayIndex((i) => Math.max(0, i - 1))}
                  className="rounded border border-[var(--border)] bg-[var(--surface-2)] p-1 text-[var(--text-2)] hover:border-[var(--amber)]"
                  aria-label="Previous replay step"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (replayIndex >= replaySnapshots.length - 1) setReplayIndex(0);
                    setReplayPlaying((p) => !p);
                  }}
                  className="inline-flex items-center gap-1 rounded border border-[var(--border)] bg-[var(--surface-2)] px-2 py-1 font-mono text-[10px] text-[var(--text)] hover:border-[var(--amber)]"
                >
                  {replayPlaying ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                  <span>{replayPlaying ? (isAr ? "إيقاف" : "Pause") : (isAr ? "تشغيل السجل" : "Replay")}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setReplayIndex((i) => Math.min(replaySnapshots.length - 1, i + 1))}
                  className="rounded border border-[var(--border)] bg-[var(--surface-2)] p-1 text-[var(--text-2)] hover:border-[var(--amber)]"
                  aria-label="Next replay step"
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
          </div>

          {replaySnapshots.length > 0 && (
            <div className="mt-2.5 space-y-2">
              <input
                type="range"
                min={0}
                max={Math.max(0, replaySnapshots.length - 1)}
                value={replayIndex}
                onChange={(e) => {
                  setReplayPlaying(false);
                  setReplayIndex(Number(e.target.value));
                }}
                className="w-full accent-[var(--amber)]"
                aria-label={isAr ? "منزلق إعادة التشغيل" : "Run replay scrubber"}
              />
              {activeReplaySnap && (
                <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] text-[var(--text-2)] tnum">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {Object.entries(activeReplaySnap.stageStatuses).map(([stName, stStatus]) => (
                      <span
                        key={stName}
                        className={`rounded border px-1.5 py-0.5 ${
                          stStatus === "completed"
                            ? "border-[var(--green)]/40 bg-[var(--green-dim)] text-[var(--green)]"
                            : stStatus === "awaiting_human"
                              ? "border-[var(--amber)]/50 bg-[var(--amber-dim)] text-[var(--amber)]"
                              : stStatus === "in_progress"
                                ? "border-[var(--blue)]/50 text-[var(--blue)]"
                                : "border-[var(--border)] text-[var(--text-3)]"
                        }`}
                      >
                        {stName}: {stStatus}
                      </span>
                    ))}
                  </div>
                  <span className="text-[var(--text-3)]">
                    {activeReplaySnap.epochMs > 0
                      ? formatDate(activeReplaySnap.epochMs, locale)
                      : activeReplaySnap.timestamp || "—"}
                  </span>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Multi-track Grid (always LTR inside track lanes so timecodes/rulers align) */}
      <div className="overflow-x-auto">
        <div style={{ minWidth: `${Math.round(760 * zoom)}px` }}>
          {/* Ruler Row */}
          <div className="grid grid-cols-[190px_1fr] border-b border-[var(--border)] bg-[var(--surface-2)]/60">
            <div className="flex items-center justify-between border-e border-[var(--border)] px-3 py-1.5 font-mono text-[10px] uppercase tracking-wider text-[var(--text-3)]">
              <span>{isAr ? "المسارات (6)" : "TRACKS (6)"}</span>
              <span className="tnum">{formatNumber(clips.length, locale)} clips</span>
            </div>
            <div
              ref={rulerRef}
              dir="ltr"
              onPointerDown={(e) => {
                isDraggingRef.current = true;
                scrubFromClientX(e.clientX);
              }}
              className="relative h-8 cursor-ew-resize select-none"
            >
              {rulerTicks.map((t, idx) => {
                const pct = duration > 0 ? (t / duration) * 100 : 0;
                return (
                  <div
                    key={idx}
                    style={{ left: `${pct}%` }}
                    className="absolute top-0 flex h-full -translate-x-1/2 flex-col items-center justify-end pb-1"
                  >
                    <span className="font-mono text-[9px] text-[var(--text-3)] tnum">
                      {formatTimecode(t, fps, locale, false)}
                    </span>
                    <span className="mt-0.5 h-1.5 w-px bg-[var(--border)]" />
                  </div>
                );
              })}

              {/* Playhead Needle Cap */}
              <div
                style={{ left: `${playheadPct}%` }}
                className="pointer-events-none absolute top-0 bottom-0 z-20 -translate-x-1/2"
              >
                <div className="h-3 w-2.5 rounded-b-sm bg-[var(--amber)] shadow" />
                <div className="mx-auto h-full w-px bg-[var(--amber)]" />
              </div>
            </div>
          </div>

          {/* 6 NLE Track Lanes */}
          <div className="divide-y divide-[var(--border-soft)]">
            {TRACK_DEFS.map((track) => {
              const trackClips = clips.filter((c) => c.track === track.id);
              const isMuted = Boolean(mutedTracks[track.id]) || (soloTrack !== null && soloTrack !== track.id);
              const isLocked = Boolean(lockedTracks[track.id]);
              const isSolo = soloTrack === track.id;

              return (
                <div
                  key={track.id}
                  className={`grid grid-cols-[190px_1fr] transition-opacity ${
                    isMuted ? "opacity-45" : "opacity-100"
                  }`}
                >
                  {/* Track Header */}
                  <div className="flex items-center justify-between gap-2 border-e border-[var(--border)] bg-[var(--surface)] px-3 py-2">
                    <div className="flex min-w-0 items-center gap-2">
                      <span
                        className="flex h-5 w-7 shrink-0 items-center justify-center rounded font-mono text-[10px] font-semibold"
                        style={{ color: track.accent, backgroundColor: track.bgTint }}
                      >
                        {track.code}
                      </span>
                      <div className="min-w-0">
                        <div className="flex items-center gap-1 truncate text-[11px] font-medium text-[var(--text)]">
                          <span style={{ color: track.accent }}>{track.icon}</span>
                          <span className="truncate">{isAr ? track.labelAr : track.label}</span>
                        </div>
                      </div>
                    </div>

                    <div className="flex shrink-0 items-center gap-0.5 font-mono text-[9px]">
                      <button
                        type="button"
                        onClick={() =>
                          setMutedTracks((prev) => ({ ...prev, [track.id]: !prev[track.id] }))
                        }
                        className={`rounded p-1 ${
                          mutedTracks[track.id]
                            ? "bg-[var(--red-dim)] text-[var(--red)]"
                            : "text-[var(--text-3)] hover:text-[var(--text)]"
                        }`}
                        title="Mute track"
                      >
                        {mutedTracks[track.id] ? <VolumeX className="h-3 w-3" /> : <Volume2 className="h-3 w-3" />}
                      </button>
                      <button
                        type="button"
                        onClick={() => setSoloTrack((prev) => (prev === track.id ? null : track.id))}
                        className={`rounded px-1 py-0.5 font-bold ${
                          isSolo
                            ? "bg-[var(--amber-dim)] text-[var(--amber)]"
                            : "text-[var(--text-3)] hover:text-[var(--text)]"
                        }`}
                        title="Solo track"
                      >
                        S
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          setLockedTracks((prev) => ({ ...prev, [track.id]: !prev[track.id] }))
                        }
                        className={`rounded p-1 ${
                          isLocked
                            ? "bg-[var(--surface-3)] text-[var(--amber)]"
                            : "text-[var(--text-3)] hover:text-[var(--text)]"
                        }`}
                        title="Lock track"
                      >
                        <Lock className="h-2.5 w-2.5" />
                      </button>
                    </div>
                  </div>

                  {/* Track Lane */}
                  <div
                    dir="ltr"
                    onPointerDown={(e) => {
                      if (e.target === e.currentTarget) {
                        scrubFromClientX(e.clientX);
                      }
                    }}
                    className="relative h-11 bg-[var(--bg)]/40"
                  >
                    {trackClips.length === 0 ? (
                      <div className="flex h-full items-center px-3 font-mono text-[10px] text-[var(--text-3)]/60">
                        —
                      </div>
                    ) : (
                      trackClips.map((clip) => {
                        const leftPct = duration > 0 ? (clip.startSeconds / duration) * 100 : 0;
                        const widthPct =
                          duration > 0
                            ? Math.max(1.8, ((clip.endSeconds - clip.startSeconds) / duration) * 100)
                            : 5;
                        const isSelected =
                          selectedClipId === clip.id ||
                          (selectedSceneId != null && clip.sceneId === selectedSceneId);

                        return (
                          <button
                            key={clip.id}
                            type="button"
                            disabled={isLocked}
                            onClick={() => {
                              setSelectedClipId(clip.id);
                              setPlayhead(clip.startSeconds);
                              if (clip.sceneId) onSelectScene?.(clip.sceneId);
                            }}
                            style={{
                              left: `${leftPct}%`,
                              width: `${Math.min(100 - leftPct, widthPct)}%`,
                              borderColor: isSelected ? "var(--amber)" : track.accent,
                              backgroundColor: track.bgTint,
                            }}
                            title={`${clip.label} (${formatTimecode(clip.startSeconds, fps, locale)} → ${formatTimecode(clip.endSeconds, fps, locale)})`}
                            className={`absolute top-1.5 bottom-1.5 flex flex-col justify-center overflow-hidden rounded border px-2 text-left transition-all ${
                              isSelected
                                ? "ring-1 ring-[var(--amber)] shadow-sm"
                                : "hover:brightness-110"
                            } ${clip.status === "generating" ? "animate-pulse" : ""}`}
                          >
                            <div className="flex items-center justify-between gap-1 font-mono text-[10px] font-medium text-[var(--text)]">
                              <span className="truncate">{clip.label}</span>
                              {clip.status === "generating" && (
                                <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--amber)] tally-pulse" />
                              )}
                            </div>
                            {clip.sublabel && (
                              <span className="truncate text-[9px] text-[var(--text-2)]">
                                {clip.sublabel}
                              </span>
                            )}
                          </button>
                        );
                      })
                    )}

                    {/* Playhead Vertical Line */}
                    <div
                      style={{ left: `${playheadPct}%` }}
                      className="pointer-events-none absolute top-0 bottom-0 z-10 w-px bg-[var(--amber)]/75"
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Selected Clip Inspector Strip */}
      {selectedClip && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] bg-[var(--surface-2)] px-4 py-2 font-mono text-[11px] text-[var(--text-2)] tnum">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded bg-[var(--surface-3)] px-2 py-0.5 text-[var(--amber)]">
              {selectedClip.track.toUpperCase()}
            </span>
            <span className="font-medium text-[var(--text)]">{selectedClip.label}</span>
            {selectedClip.sourceTool && (
              <span className="text-[var(--text-3)]">· {selectedClip.sourceTool}</span>
            )}
            {selectedClip.sourcePath && (
              <span className="max-w-[280px] truncate text-[var(--text-3)]">
                · {selectedClip.sourcePath}
              </span>
            )}
          </div>
          <div dir="ltr" className="text-[10px] text-[var(--text)]">
            IN {formatTimecode(selectedClip.startSeconds, fps, locale)} · OUT{" "}
            {formatTimecode(selectedClip.endSeconds, fps, locale)}
          </div>
        </div>
      )}
    </section>
  );
}

export default NleTimeline;
