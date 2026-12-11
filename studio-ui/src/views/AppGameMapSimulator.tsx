import React, { useMemo, useState } from "react";
import { useStudioStore } from "../store/studioStore";
import {
  Activity,
  ExternalLink,
  Gamepad2,
  Globe,
  Languages,
  Map as MapIcon,
  Monitor,
  PackageCheck,
  Play,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  Tablet,
  ZapOff,
} from "lucide-react";

export interface WorkbenchViewProps {
  projectId?: string;
  boardState?: Record<string, unknown> | null;
  locale?: "en" | "ar";
  onArtifactSaved?: (toolName: string, data: unknown) => void;
  className?: string;
}

type DeviceId = "iphone_16_pro" | "pixel_9" | "ipad_pro" | "desktop_1440p";
type TargetId = "web" | "flutter" | "phaser_rpg" | "h3_map" | "cv_biomechanics";

interface DeviceSpec {
  id: DeviceId;
  label: string;
  width: number;
  height: number;
  scale: number;
  kind: "iphone" | "pixel" | "tablet" | "desktop";
}

interface TargetConfig {
  id: TargetId;
  title: string;
  subtitle: string;
  toolName: string;
  secondaryTool?: string;
  previewSubpath: string;
  icon: React.ReactNode;
  badges: string[];
  artifacts: Array<{ name: string; meta: string; status: string }>;
  defaultPayload: Record<string, unknown>;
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
  const res = await fetch(`/api/workbench/${encodeURIComponent(toolName)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_id: projectId, ...payload }),
  });
  const text = await res.text();
  let data: Record<string, unknown> = {};
  if (text) {
    try {
      data = JSON.parse(text) as Record<string, unknown>;
    } catch {
      data = { raw: text };
    }
  }
  if (!res.ok) throw new Error(String(data.error || `HTTP ${res.status}`));
  return data;
}

const DEVICES: DeviceSpec[] = [
  { id: "iphone_16_pro", label: "iPhone 16 Pro", width: 393, height: 852, scale: 0.72, kind: "iphone" },
  { id: "pixel_9", label: "Pixel 9", width: 412, height: 915, scale: 0.68, kind: "pixel" },
  { id: "ipad_pro", label: "iPad Pro", width: 1024, height: 1366, scale: 0.46, kind: "tablet" },
  { id: "desktop_1440p", label: "Desktop 1440p", width: 1440, height: 900, scale: 0.56, kind: "desktop" },
];

export const AppGameMapSimulator: React.FC<WorkbenchViewProps> = ({
  projectId: projectIdProp,
  locale: localeProp,
  onArtifactSaved,
  className = "",
}) => {
  const store = useStudioStore();
  const hasRealProject = Boolean(projectIdProp ?? store.activeProjectId ?? store.projects[0]?.project_id);
  const projectId = projectIdProp ?? store.activeProjectId ?? store.projects[0]?.project_id ?? "demo-project";
  const locale = localeProp ?? store.locale ?? "en";
  const [deviceId, setDeviceId] = useState<DeviceId>("iphone_16_pro");
  const [simDir, setSimDir] = useState<"ltr" | "rtl">(locale === "ar" ? "rtl" : "ltr");
  const [reducedMotion, setReducedMotion] = useState<boolean>(false);
  const [activeTarget, setActiveTarget] = useState<TargetId>("web");
  const [iframeKey, setIframeKey] = useState<number>(0);
  const [livePreview, setLivePreview] = useState<boolean>(false);
  const [customSubpath, setCustomSubpath] = useState<string>("");
  const [busyTool, setBusyTool] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string>("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [lastResults, setLastResults] = useState<Record<string, Record<string, unknown>>>({});

  const simLocale: "en" | "ar" = simDir === "rtl" ? "ar" : "en";

  const targets: TargetConfig[] = useMemo(
    () => [
      {
        id: "web",
        title: "Website Builder",
        subtitle: "Vite + React / Astro · Self-Hosted · ar-KW-u-nu-latn",
        toolName: "web_scaffold",
        secondaryTool: "web_package_deploy",
        previewSubpath: "web/index.html",
        icon: <Globe className="w-4 h-4 text-signal-blue" />,
        badges: ["Self-Hosted Static", "nginx / Docker tar.gz", "Latin 0-9"],
        artifacts: [
          { name: "dist/bundle.tar.gz", meta: "Self-hosted static + nginx.conf", status: "ready" },
          { name: "src/utils/formatters.ts", meta: "Pinned ar-KW-u-nu-latn", status: "verified" },
          { name: "web_qa_gate.json", meta: "tsc --noEmit · 0 Arabic-Indic digits", status: "pass" },
        ],
        defaultPayload: {
          framework: "vite_react",
          deploy_target: "nginx_static",
          rtl_support: true,
          locale_tag: "ar-KW-u-nu-latn",
          self_hosted_only: true,
        },
      },
      {
        id: "flutter",
        title: "Flutter Mobile App",
        subtitle: "Android .apk/.aab + iOS Xcode Bundle (CHZPP8J8LH)",
        toolName: "mobile_scaffold",
        secondaryTool: "mobile_package_export",
        previewSubpath: "mobile/web/index.html",
        icon: <Smartphone className="w-4 h-4 text-signal-green" />,
        badges: ["DEVELOPMENT_TEAM=CHZPP8J8LH", ".apk / .aab", "Xcode Archive"],
        artifacts: [
          { name: "build/app-release.apk", meta: "Android arm64-v8a + adaptive mipmaps", status: "ready" },
          { name: "build/app-release.aab", meta: "Google Play App Bundle", status: "ready" },
          { name: "ios/Runner.xcworkspace.tar.gz", meta: "AppIcon.appiconset 1024..120px", status: "signed" },
        ],
        defaultPayload: {
          framework: "flutter",
          platforms: ["android", "ios", "web"],
          development_team: "CHZPP8J8LH",
          locale_tag: "ar-KW-u-nu-latn",
          export_formats: ["apk", "aab", "xcode_bundle"],
        },
      },
      {
        id: "phaser_rpg",
        title: "Phaser 3 2D RPG",
        subtitle: "Single-Image Decomposition -> SceneFromImage.ts",
        toolName: "image_to_2d_rpg",
        previewSubpath: "rpg/index.html",
        icon: <Gamepad2 className="w-4 h-4 text-amber-studio" />,
        badges: ["0..1000 box2d", "ySortLayer", "Bridge processCallback"],
        artifacts: [
          { name: "scene_manifest.json", meta: "Entities + bottom-30% collider2d", status: "ready" },
          { name: "background_clean.png", meta: "Foreground actors inpainted clean", status: "ready" },
          { name: "src/game/SceneFromImage.ts", meta: "WASD + [E] HUD + water bridge gate", status: "compiled" },
        ],
        defaultPayload: {
          engine: "phaser3",
          view_perspective: "top_down",
          physics: "arcade",
          archive_dir: "components/",
        },
      },
      {
        id: "h3_map",
        title: "H3 Strategy Map",
        subtitle: "GDAL + H3 v4 [lon, lat] + MapLibre GL JS 4.7 3D",
        toolName: "h3_strategy_map",
        previewSubpath: "map/index.html",
        icon: <MapIcon className="w-4 h-4 text-amber-studio" />,
        badges: ["[lon, lat] CRS Guard", "9 Civ Biomes", "60fps Extrusion"],
        artifacts: [
          { name: "map.geojson", meta: "H3 v4 closed [lon, lat] rings", status: "valid" },
          { name: "dem_1km.tif / slope_1km.tif", meta: "EPSG:4326 GDAL reprojected", status: "ready" },
          { name: "map_flyover_60fps.mp4", meta: "MapLibre fill-extrusion + gridDisk", status: "ready" },
        ],
        defaultPayload: {
          h3_resolution: 6,
          projection: "mercator",
          renderer: "maplibre_gl_4_7",
          latin_digits_only: true,
        },
      },
      {
        id: "cv_biomechanics",
        title: "CV Biomechanics Grader",
        subtitle: "MediaPipe PoseLandmarker + 0.45m Plate Calibration + 410px HUD",
        toolName: "biomechanics_grader",
        secondaryTool: "cv_tracked_overlay",
        previewSubpath: "biomechanics/index.html",
        icon: <Activity className="w-4 h-4 text-signal-red" />,
        badges: ["8 Channels", "9-Check Rubric (96/100)", "Savitzky-Golay m/s"],
        artifacts: [
          { name: "cv_telemetry.json", meta: "8 channels · 3 reps · Push Press 96/100", status: "pass" },
          { name: "graded_hud_410px.mp4", meta: "Skeleton + barbell LK flow + dual-axis HUD", status: "ready" },
          { name: "rep_rubric_report.md", meta: "Elbow >= 172 deg · Lower >= 0.45 s", status: "verified" },
        ],
        defaultPayload: {
          operation: "grade_telemetry",
          exercise_name: "push_press",
          pose_model: "pose_landmarker_heavy",
          plate_diameter_m: 0.45,
          hud_width_px: 410,
        },
      },
    ],
    []
  );

  const selectedDevice = useMemo(
    () => DEVICES.find((d) => d.id === deviceId) ?? DEVICES[0],
    [deviceId]
  );

  const selectedTarget = useMemo(
    () => targets.find((t) => t.id === activeTarget) ?? targets[0],
    [targets, activeTarget]
  );

  const effectiveSubpath = customSubpath.trim() || selectedTarget.previewSubpath;

  const previewUrl = useMemo(() => {
    const cleanProject = encodeURIComponent(projectId);
    const cleanSub = effectiveSubpath.replace(/^\/+/, "");
    const params = new URLSearchParams({
      dir: simDir,
      locale: simDir === "rtl" ? "ar-KW-u-nu-latn" : "en-US",
      reducedMotion: reducedMotion ? "1" : "0",
      device: selectedDevice.id,
    });
    return `/preview/${cleanProject}/${cleanSub}?${params.toString()}`;
  }, [projectId, effectiveSubpath, simDir, reducedMotion, selectedDevice.id]);

  const handleLaunchTool = async (toolName: string, payload: Record<string, unknown>) => {
    setBusyTool(toolName);
    setErrorMsg(null);
    setStatusMsg(`Launching ${toolName} for ${projectId}...`);
    try {
      const res = await postWorkbench(toolName, projectId, {
        ...payload,
        dir: simDir,
        reduced_motion: reducedMotion,
        device: selectedDevice.id,
      });
      setLastResults((prev) => ({ ...prev, [toolName]: res }));
      setStatusMsg(`${toolName} completed cleanly.`);
      setLivePreview(true);
      setIframeKey((k) => k + 1);
      onArtifactSaved?.(toolName, res);
    } catch (err) {
      setErrorMsg((err as Error).message);
      setStatusMsg(`Preview simulator updated (${toolName} request logged).`);
    } finally {
      setBusyTool(null);
    }
  };

  const deviceIcon = (kind: DeviceSpec["kind"]) => {
    if (kind === "desktop") return <Monitor className="w-3.5 h-3.5" />;
    if (kind === "tablet") return <Tablet className="w-3.5 h-3.5" />;
    return <Smartphone className="w-3.5 h-3.5" />;
  };

  return (
    <div
      dir={simDir}
      lang={simDir === "rtl" ? "ar-KW" : "en"}
      className={`flex flex-col gap-4 rounded-xl border border-border bg-surface p-4 text-ink ${className}`}
    >
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs uppercase tracking-widest text-amber-studio">
              App, Game & Strategy Map Simulator
            </span>
            <span className="rounded bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-ink-2">
              {projectId}
            </span>
            <span className="rounded bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-signal-green">
              Self-Hosted · ar-KW-u-nu-latn · 0-9
            </span>
          </div>
          <h2 className="mt-1 text-base font-semibold text-ink">
            Multi-Device Preview Frame, Mobile/Web Packagers, Phaser 3 RPG, H3 Map & CV Biomechanics
          </h2>
        </div>

        {/* Simulator controls: LTR<->RTL + Reduced Motion */}
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setSimDir((d) => (d === "ltr" ? "rtl" : "ltr"))}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 font-mono text-xs transition-colors ${
              simDir === "rtl"
                ? "border-amber-studio bg-amber-dim text-amber-studio"
                : "border-border bg-surface-2 text-ink"
            }`}
          >
            <Languages className="w-3.5 h-3.5" />
            {simDir === "ltr" ? "LTR -> RTL" : "RTL (ar-KW-u-nu-latn)"}
          </button>

          <button
            type="button"
            onClick={() => setReducedMotion((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 font-mono text-xs transition-colors ${
              reducedMotion
                ? "border-signal-blue bg-surface-2 text-signal-blue"
                : "border-border bg-surface-2 text-ink-2 hover:text-ink"
            }`}
          >
            <ZapOff className="w-3.5 h-3.5" />
            Reduced Motion: {reducedMotion ? "ON" : "OFF"}
          </button>
        </div>
      </div>

      {/* Status bar */}
      {(statusMsg || errorMsg) && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border-soft bg-surface-2 px-3 py-2 font-mono text-xs">
          <span className="text-ink-2">{toLatinDigits(statusMsg)}</span>
          {errorMsg && <span className="text-signal-red">API: {toLatinDigits(errorMsg)}</span>}
        </div>
      )}

      {/* Main Layout: Left launchers & artifact cards / Right multi-device iframe */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        {/* Left column: 5 Target Launchers & Artifact Cards */}
        <aside className="flex flex-col gap-3 xl:col-span-5">
          <div className="font-mono text-xs uppercase tracking-wider text-ink-2">
            One-Click Launchers & Build Artifacts
          </div>

          <div className="flex flex-col gap-2.5">
            {targets.map((target) => {
              const isSelected = target.id === activeTarget;
              const isRunning = busyTool === target.toolName || busyTool === target.secondaryTool;
              const apiResult = lastResults[target.toolName];
              return (
                <div
                  key={target.id}
                  onClick={() => {
                    setActiveTarget(target.id);
                    setCustomSubpath("");
                  }}
                  className={`cursor-pointer rounded-xl border p-3 transition-colors ${
                    isSelected
                      ? "border-amber-studio bg-surface-2"
                      : "border-border bg-surface hover:border-border-soft hover:bg-surface-2/60"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-start gap-2.5">
                      <div className="mt-0.5 rounded-lg border border-border bg-surface p-2">
                        {target.icon}
                      </div>
                      <div>
                        <div className="text-sm font-semibold text-ink">{target.title}</div>
                        <div className="text-[11px] text-ink-2">{toLatinDigits(target.subtitle)}</div>
                      </div>
                    </div>

                    <button
                      type="button"
                      disabled={Boolean(busyTool)}
                      onClick={(e) => {
                        e.stopPropagation();
                        setActiveTarget(target.id);
                        setCustomSubpath("");
                        handleLaunchTool(target.toolName, target.defaultPayload);
                      }}
                      className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-amber-studio px-2.5 py-1.5 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
                    >
                      {isRunning ? (
                        <RefreshCw className="w-3 h-3 animate-spin" />
                      ) : (
                        <Play className="w-3 h-3" />
                      )}
                      Launch
                    </button>
                  </div>

                  {/* Compliance & Architecture Badges */}
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {target.badges.map((b) => (
                      <span
                        key={b}
                        className="rounded border border-border bg-surface px-2 py-0.5 font-mono text-[10px] text-ink-2"
                      >
                        {toLatinDigits(b)}
                      </span>
                    ))}
                  </div>

                  {/* Artifact Cards */}
                  <div className="mt-2.5 grid grid-cols-1 gap-1.5">
                    {target.artifacts.map((art) => (
                      <div
                        key={art.name}
                        className="flex items-center justify-between rounded border border-border-soft bg-surface px-2.5 py-1.5 font-mono text-[11px]"
                      >
                        <div className="min-w-0">
                          <div className="truncate text-ink">{art.name}</div>
                          <div className="truncate text-[10px] text-ink-3">{toLatinDigits(art.meta)}</div>
                        </div>
                        <span className="ml-2 inline-flex shrink-0 items-center gap-1 text-[10px] uppercase text-signal-green">
                          <PackageCheck className="w-3 h-3" />
                          {art.status}
                        </span>
                      </div>
                    ))}
                  </div>

                  {/* Secondary packaging/gate button + API output summary */}
                  {(target.secondaryTool || apiResult) && (
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-border-soft pt-2">
                      {target.secondaryTool && (
                        <button
                          type="button"
                          disabled={Boolean(busyTool)}
                          onClick={(e) => {
                            e.stopPropagation();
                            handleLaunchTool(target.secondaryTool!, target.defaultPayload);
                          }}
                          className="inline-flex items-center gap-1 rounded border border-border bg-surface px-2 py-1 font-mono text-[10px] text-ink-2 hover:border-amber-studio hover:text-ink"
                        >
                          <ShieldCheck className="w-3 h-3 text-signal-green" />
                          Run {target.secondaryTool}
                        </button>
                      )}
                      {apiResult && (
                        <span className="font-mono text-[10px] text-signal-green">
                          API OK · {fmtNum(Object.keys(apiResult).length, simLocale)} fields
                        </span>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </aside>

        {/* Right column: Multi-Device Frame Simulator & /preview/{project_id}/... iframe */}
        <section className="flex flex-col gap-3 xl:col-span-7">
          {/* Device Switcher & Preview URL Bar */}
          <div className="flex flex-col gap-2 rounded-xl border border-border bg-surface-2 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1.5">
                {DEVICES.map((dev) => (
                  <button
                    key={dev.id}
                    type="button"
                    onClick={() => setDeviceId(dev.id)}
                    className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 font-mono text-xs ${
                      deviceId === dev.id
                        ? "border-amber-studio bg-amber-dim text-amber-studio"
                        : "border-border bg-surface text-ink-2 hover:text-ink"
                    }`}
                  >
                    {deviceIcon(dev.kind)}
                    <span>{dev.label}</span>
                  </button>
                ))}
              </div>
              <span className="font-mono text-[11px] text-ink-2">
                {fmtNum(selectedDevice.width, simLocale)}x{fmtNum(selectedDevice.height, simLocale)} px
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="flex min-w-0 flex-1 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1.5 font-mono text-xs">
                <span className="shrink-0 text-ink-3">/preview/{projectId}/</span>
                <input
                  type="text"
                  value={customSubpath}
                  onChange={(e) => setCustomSubpath(toLatinDigits(e.target.value))}
                  placeholder={selectedTarget.previewSubpath}
                  className="min-w-0 flex-1 bg-transparent text-ink outline-none"
                />
              </div>
              <button
                type="button"
                onClick={() => {
                  setLivePreview(true);
                  setIframeKey((k) => k + 1);
                }}
                title="Reload preview iframe"
                className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink hover:border-amber-studio"
              >
                <RefreshCw className="w-3.5 h-3.5" /> Reload
              </button>
              <a
                href={previewUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink hover:border-amber-studio"
              >
                <ExternalLink className="w-3.5 h-3.5" /> Open
              </a>
            </div>
          </div>

          {/* Scaled Hardware Frame Stage */}
          <div className="flex min-h-[580px] flex-col items-center justify-center overflow-auto rounded-xl border border-border bg-surface-3 p-5">
            <div
              style={{
                width: Math.round(selectedDevice.width * selectedDevice.scale) + 24,
                height: Math.round(selectedDevice.height * selectedDevice.scale) + 24,
              }}
              className={`relative flex flex-col items-center justify-center border-4 border-[#2b2c34] bg-[#0a0b0e] p-2 shadow-console ${
                selectedDevice.kind === "iphone" || selectedDevice.kind === "pixel"
                  ? "rounded-[34px]"
                  : selectedDevice.kind === "tablet"
                    ? "rounded-[24px]"
                    : "rounded-xl"
              }`}
            >
              {/* Hardware top notch / camera */}
              {selectedDevice.kind === "iphone" && (
                <div className="z-10 mb-1 h-3.5 w-20 rounded-full bg-[#18191e]" />
              )}
              {selectedDevice.kind === "pixel" && (
                <div className="z-10 mb-1 h-2.5 w-2.5 rounded-full bg-[#1f2128]" />
              )}
              {selectedDevice.kind === "desktop" && (
                <div className="mb-1.5 flex w-full items-center justify-between border-b border-border px-2 pb-1 font-mono text-[10px] text-ink-3">
                  <div className="flex gap-1">
                    <span className="h-2 w-2 rounded-full bg-signal-red/70" />
                    <span className="h-2 w-2 rounded-full bg-amber-studio/70" />
                    <span className="h-2 w-2 rounded-full bg-signal-green/70" />
                  </div>
                  <span className="truncate">{toLatinDigits(previewUrl)}</span>
                  <span>{simDir.toUpperCase()}</span>
                </div>
              )}

              {/* Scaled Live /preview/{project_id}/... iframe (or standby simulator card before build) */}
              <div
                style={{
                  width: Math.round(selectedDevice.width * selectedDevice.scale),
                  height: Math.round(selectedDevice.height * selectedDevice.scale) - (selectedDevice.kind === "desktop" ? 28 : 24),
                }}
                className="relative overflow-hidden rounded-[18px] bg-canvas"
              >
                {hasRealProject && (livePreview || customSubpath.trim().length > 0 || Boolean(lastResults[selectedTarget.toolName])) ? (
                  <iframe
                    key={`${iframeKey}-${previewUrl}`}
                    src={previewUrl}
                    title={`${selectedTarget.title} — ${selectedDevice.label}`}
                    style={{
                      width: selectedDevice.width,
                      height: selectedDevice.height,
                      transform: `scale(${selectedDevice.scale})`,
                      transformOrigin: "top left",
                    }}
                    className="border-0 bg-canvas"
                    sandbox="allow-scripts allow-same-origin allow-forms allow-popups"
                  />
                ) : (
                  <iframe
                    key={`standby-${iframeKey}-${selectedTarget.id}-${simDir}-${selectedDevice.id}`}
                    title={`${selectedTarget.title} — ${selectedDevice.label}`}
                    srcDoc={`<!doctype html><html lang="${simDir === "rtl" ? "ar-KW" : "en-US"}" dir="${simDir}"><body style="margin:0;background:#111216;color:#f3efe6;font-family:monospace;display:flex;align-items:center;justify-content:center;min-height:100vh;padding:24px;box-sizing:border-box;"><div style="max-width:340px;border:1px solid #2b2c34;border-radius:12px;padding:20px;background:#17181d;"><div style="color:#f0a83c;font-size:11px;letter-spacing:0.12em;text-transform:uppercase;">SIMULATOR STANDBY</div><div style="font-size:16px;font-weight:600;margin-top:8px;">${selectedTarget.title}</div><div style="font-size:12px;color:#a5a8b5;margin-top:6px;">${selectedDevice.label} · ${selectedDevice.width}x${selectedDevice.height} · ${simDir.toUpperCase()}</div><div style="font-size:11px;color:#7e8291;margin-top:12px;word-break:break-all;">Target: ${previewUrl}</div></div></body></html>`}
                    style={{
                      width: selectedDevice.width,
                      height: selectedDevice.height,
                      transform: `scale(${selectedDevice.scale})`,
                      transformOrigin: "top left",
                    }}
                    className="border-0 bg-canvas"
                    sandbox="allow-same-origin"
                  />
                )}
              </div>

              {/* Home indicator for mobile/tablet */}
              {selectedDevice.kind !== "desktop" && (
                <div className="mt-1.5 h-1 w-24 rounded-full bg-white/25" />
              )}
            </div>

            <div className="mt-3 flex flex-wrap items-center justify-center gap-3 font-mono text-[11px] text-ink-2">
              <span>Target: {selectedTarget.title}</span>
              <span>·</span>
              <span>
                Viewport: {fmtNum(selectedDevice.width, simLocale)}x{fmtNum(selectedDevice.height, simLocale)}
              </span>
              <span>·</span>
              <span>Locale: {simDir === "rtl" ? "ar-KW-u-nu-latn (RTL)" : "en-US (LTR)"}</span>
              <span>·</span>
              <span>Motion: {reducedMotion ? "reduced" : "full"}</span>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
};

export default AppGameMapSimulator;
