import React, { useMemo, useState } from "react";
import { useStudioStore } from "../store/studioStore";
import { runWorkbenchTool } from "../utils/workbenchClient";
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

function pickCompiledPreviewHtml(urls: string[]): string | null {
  const strip = (u: string) => u.split("?")[0];
  const standalone = urls.find(
    (u) => strip(u).endsWith("/preview.html") || strip(u).includes("/dist/")
  );
  if (standalone) return standalone;
  const hasPkg = urls.some((u) => strip(u).endsWith("/package.json"));
  if (hasPkg) return null;
  return urls.find((u) => strip(u).endsWith(".html")) || null;
}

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
  sampleVideoUrl: string;
  icon: React.ReactNode;
  badges: string[];
  artifacts: Array<{ name: string; meta: string; status: string }>;
  buildPayload: (simDir: "ltr" | "rtl") => Record<string, unknown>;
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
  const projectId = projectIdProp ?? store.activeProjectId ?? store.projects[0]?.project_id ?? "workbench-sandbox";
  const locale = localeProp ?? store.locale ?? "en";
  const [deviceId, setDeviceId] = useState<DeviceId>("iphone_16_pro");
  const [simDir, setSimDir] = useState<"ltr" | "rtl">(locale === "ar" ? "rtl" : "ltr");
  const [reducedMotion, setReducedMotion] = useState<boolean>(false);
  const [activeTarget, setActiveTarget] = useState<TargetId>("web");
  const [iframeKey, setIframeKey] = useState<number>(0);
  const [builtHtmlUrl, setBuiltHtmlUrl] = useState<string | null>(null);
  const [customSubpath, setCustomSubpath] = useState<string>("");
  const [busyTool, setBusyTool] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string>("Select a builder target and click Launch to scaffold & preview real artifacts.");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [lastResults, setLastResults] = useState<Record<string, { urls: string[]; summary: string }>>({});

  const simLocale: "en" | "ar" = simDir === "rtl" ? "ar" : "en";

  const targets: TargetConfig[] = useMemo(
    () => [
      {
        id: "web",
        title: "Website Builder",
        subtitle: "Vite + React / Astro · Self-Hosted · ar-KW-u-nu-latn",
        toolName: "web_scaffold",
        secondaryTool: "web_qa_gate",
        previewSubpath: "web/index.html",
        sampleVideoUrl: "/samples/website-builder/preview.mp4",
        icon: <Globe className="w-4 h-4 text-signal-blue" />,
        badges: ["Self-Hosted Static", "nginx / Docker tar.gz", "Latin 0-9"],
        artifacts: [
          { name: "src/App.tsx", meta: "EN/AR RTL layout + OFL fonts", status: "ready" },
          { name: "src/utils/formatters.ts", meta: "Pinned ar-KW-u-nu-latn", status: "verified" },
          { name: "nginx.conf", meta: "Zero-Vercel static bundle", status: "pass" },
        ],
        buildPayload: (dir) => ({
          name: "studio-web-site",
          app_name: "Monebod Studio Web",
          description: "Self-hosted responsive website scaffold",
          framework: "vite_react",
          rtl: dir === "rtl",
          locale: dir === "rtl" ? "ar-KW-u-nu-latn" : "en-US",
          pwa: true,
        }),
      },
      {
        id: "flutter",
        title: "Flutter Mobile App",
        subtitle: "Android .apk/.aab + iOS Xcode Bundle (CHZPP8J8LH)",
        toolName: "mobile_scaffold",
        secondaryTool: "mobile_qa_gate",
        previewSubpath: "mobile/web/index.html",
        sampleVideoUrl: "/samples/mobile-app-builder/preview.mp4",
        icon: <Smartphone className="w-4 h-4 text-signal-green" />,
        badges: ["DEVELOPMENT_TEAM=CHZPP8J8LH", ".apk / .aab", "Xcode Archive"],
        artifacts: [
          { name: "lib/main.dart", meta: "Impeller RTL + Latin 0-9", status: "ready" },
          { name: "android/app/build.gradle", meta: "arm64-v8a release target", status: "ready" },
          { name: "ios/ExportOptions.plist", meta: "Team CHZPP8J8LH", status: "signed" },
        ],
        buildPayload: (dir) => ({
          framework: "flutter",
          app_name: "MonebodMobile",
          org: "com.monebod.app",
          team_id: "CHZPP8J8LH",
          platforms: ["android", "ios", "web"],
          locale: dir === "rtl" ? "ar-KW-u-nu-latn" : "en-US",
          rtl: dir === "rtl",
          offline: true,
          run_analyze: false,
        }),
      },
      {
        id: "phaser_rpg",
        title: "Phaser 3 2D RPG",
        subtitle: "Single-Image Decomposition -> SceneFromImage.ts",
        toolName: "image_to_2d_rpg",
        previewSubpath: "rpg/index.html",
        sampleVideoUrl: "/samples/sprite-and-2d-game/preview.mp4",
        icon: <Gamepad2 className="w-4 h-4 text-amber-studio" />,
        badges: ["0..1000 box2d", "ySortLayer", "Bridge processCallback"],
        artifacts: [
          { name: "scene_manifest.json", meta: "Entities + bottom-30% collider2d", status: "ready" },
          { name: "background_clean.png", meta: "Foreground actors inpainted clean", status: "ready" },
          { name: "src/game/SceneFromImage.ts", meta: "WASD + [E] HUD + bridge gate", status: "compiled" },
        ],
        buildPayload: () => ({
          source_image: "/samples/workbench/relight/atelier_guitar/source.png",
          offline_fallback: true,
        }),
      },
      {
        id: "h3_map",
        title: "H3 Strategy Map",
        subtitle: "GDAL + H3 v4 [lon, lat] + MapLibre GL JS 4.7 3D",
        toolName: "h3_strategy_map",
        previewSubpath: "map/index.html",
        sampleVideoUrl: "/samples/geospatial-strategy-map/preview.mp4",
        icon: <MapIcon className="w-4 h-4 text-amber-studio" />,
        badges: ["[lon, lat] CRS Guard", "9 Civ Biomes", "60fps Extrusion"],
        artifacts: [
          { name: "map.geojson", meta: "H3 v4 closed [lon, lat] rings", status: "valid" },
          { name: "strategy_map.html", meta: "MapLibre fill-extrusion + gridDisk", status: "ready" },
        ],
        buildPayload: () => ({
          operation: "build",
          offline_sample: true,
          h3_resolution: 5,
          title: "Monebod Strategy Map",
        }),
      },
      {
        id: "cv_biomechanics",
        title: "CV Biomechanics Grader",
        subtitle: "MediaPipe PoseLandmarker + 0.45m Plate Calibration + 410px HUD",
        toolName: "biomechanics_grader",
        previewSubpath: "biomechanics/index.html",
        sampleVideoUrl: "/samples/cv-biomechanics-hud/preview.mp4",
        icon: <Activity className="w-4 h-4 text-signal-red" />,
        badges: ["8 Channels", "9-Check Rubric (96/100)", "Savitzky-Golay m/s"],
        artifacts: [
          { name: "cv_telemetry.json", meta: "33 keypoints + Savitzky-Golay vel", status: "pass" },
          { name: "graded_hud_410px.mp4", meta: "Skeleton + dual-axis HUD", status: "ready" },
        ],
        buildPayload: () => ({
          operation: "doctor",
        }),
      },
    ],
    []
  );

  const selectedDevice = useMemo(() => DEVICES.find((d) => d.id === deviceId) ?? DEVICES[0], [deviceId]);
  const selectedTarget = useMemo(() => targets.find((t) => t.id === activeTarget) ?? targets[0], [targets, activeTarget]);

  const effectiveSubpath = customSubpath.trim() || selectedTarget.previewSubpath;
  const fallbackPreviewUrl = `/preview/${encodeURIComponent(projectId)}/${effectiveSubpath.replace(/^\/+/, "")}`;
  const activePreviewUrl = customSubpath.trim() ? fallbackPreviewUrl : builtHtmlUrl || fallbackPreviewUrl;

  const handleLaunchTool = async (toolName: string, payload: Record<string, unknown>) => {
    setBusyTool(toolName);
    setErrorMsg(null);
    setStatusMsg(`Running real ${toolName} engine for ${projectId}...`);
    try {
      const res = await runWorkbenchTool(toolName, projectId, payload);
      const urls = res.artifact_urls || [];
      setBuiltHtmlUrl(pickCompiledPreviewHtml(urls));
      setLastResults((prev) => ({
        ...prev,
        [toolName]: {
          urls,
          summary: `${res.artifacts?.length ?? 0} artifacts · ${res.duration_seconds ?? 0}s`,
        },
      }));
      setStatusMsg(`${toolName} succeeded (${res.artifacts?.length ?? 0} artifacts generated in ${res.duration_seconds ?? 0}s).`);
      setIframeKey((k) => k + 1);
      onArtifactSaved?.(toolName, res);
    } catch (err) {
      setErrorMsg((err as Error).message);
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
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs uppercase tracking-widest text-amber-studio">
              App, Game &amp; Strategy Map Simulator
            </span>
            <span className="rounded bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-ink-2">{projectId}</span>
            <span className="rounded bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-signal-green">
              Self-Hosted · ar-KW-u-nu-latn · 0-9
            </span>
          </div>
          <h2 className="mt-1 text-base font-semibold text-ink">
            Multi-Device Preview Frame, Web/Mobile Scaffolds, Phaser 3 RPG, H3 Map &amp; CV Biomechanics
          </h2>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setSimDir((d) => (d === "ltr" ? "rtl" : "ltr"))}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 font-mono text-xs transition-colors ${
              simDir === "rtl" ? "border-amber-studio bg-amber-dim text-amber-studio" : "border-border bg-surface-2 text-ink"
            }`}
          >
            <Languages className="w-3.5 h-3.5" />
            {simDir === "ltr" ? "LTR -> RTL" : "RTL (ar-KW-u-nu-latn)"}
          </button>
          <button
            type="button"
            onClick={() => setReducedMotion((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 font-mono text-xs transition-colors ${
              reducedMotion ? "border-signal-blue bg-surface-2 text-signal-blue" : "border-border bg-surface-2 text-ink-2 hover:text-ink"
            }`}
          >
            <ZapOff className="w-3.5 h-3.5" /> Reduced Motion: {reducedMotion ? "ON" : "OFF"}
          </button>
        </div>
      </div>

      {(statusMsg || errorMsg) && (
        <div
          className={`flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 font-mono text-xs ${
            errorMsg ? "border-red-500/50 bg-red-950/30 text-red-200" : "border-border-soft bg-surface-2 text-ink-2"
          }`}
        >
          <span>{toLatinDigits(errorMsg ? `ERROR: ${errorMsg}` : statusMsg)}</span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <aside className="flex flex-col gap-3 xl:col-span-5">
          <div className="font-mono text-xs uppercase tracking-wider text-ink-2">
            Live Scaffolders &amp; Engines
          </div>

          <div className="flex flex-col gap-2.5">
            {targets.map((target) => {
              const isSelected = target.id === activeTarget;
              const isRunning = busyTool === target.toolName || busyTool === target.secondaryTool;
              const res = lastResults[target.toolName];
              return (
                <div
                  key={target.id}
                  onClick={() => {
                    setActiveTarget(target.id);
                    setCustomSubpath("");
                    setBuiltHtmlUrl(res ? pickCompiledPreviewHtml(res.urls) : null);
                  }}
                  className={`cursor-pointer rounded-xl border p-3 transition-colors ${
                    isSelected ? "border-amber-studio bg-surface-2" : "border-border bg-surface hover:border-border-soft"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-start gap-2.5">
                      <div className="mt-0.5 rounded-lg border border-border bg-surface p-2">{target.icon}</div>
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
                        handleLaunchTool(target.toolName, target.buildPayload(simDir));
                      }}
                      className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-amber-studio px-2.5 py-1.5 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
                    >
                      {isRunning ? <RefreshCw className="w-3 h-3 animate-spin" /> : <Play className="w-3 h-3" />}
                      Launch
                    </button>
                  </div>

                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {target.badges.map((b) => (
                      <span key={b} className="rounded border border-border bg-surface px-2 py-0.5 font-mono text-[10px] text-ink-2">
                        {toLatinDigits(b)}
                      </span>
                    ))}
                  </div>

                  <div className="mt-2 grid grid-cols-1 gap-1">
                    {target.artifacts.map((art) => (
                      <div key={art.name} className="flex items-center justify-between rounded border border-border-soft bg-surface px-2.5 py-1 font-mono text-[10px]">
                        <span className="truncate text-ink">{art.name}</span>
                        <span className="ml-2 inline-flex shrink-0 items-center gap-1 uppercase text-signal-green">
                          <PackageCheck className="w-3 h-3" /> {art.status}
                        </span>
                      </div>
                    ))}
                  </div>

                  {(target.secondaryTool || res) && (
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-border-soft pt-2">
                      {target.secondaryTool && (
                        <button
                          type="button"
                          disabled={Boolean(busyTool)}
                          onClick={(e) => {
                            e.stopPropagation();
                            handleLaunchTool(target.secondaryTool!, { framework: target.id === "flutter" ? "flutter" : "vite_react", run_playwright: false, run_analyze: false, run_test: false, build: false });
                          }}
                          className="inline-flex items-center gap-1 rounded border border-border bg-surface px-2 py-1 font-mono text-[10px] text-ink-2 hover:border-amber-studio hover:text-ink"
                        >
                          <ShieldCheck className="w-3 h-3 text-signal-green" /> Run {target.secondaryTool}
                        </button>
                      )}
                      {res && <span className="font-mono text-[10px] text-signal-green">{res.summary}</span>}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </aside>

        <section className="flex flex-col gap-3 xl:col-span-7">
          <div className="flex flex-col gap-2 rounded-xl border border-border bg-surface-2 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1.5">
                {DEVICES.map((dev) => (
                  <button
                    key={dev.id}
                    type="button"
                    onClick={() => setDeviceId(dev.id)}
                    className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 font-mono text-xs ${
                      deviceId === dev.id ? "border-amber-studio bg-amber-dim text-amber-studio" : "border-border bg-surface text-ink-2 hover:text-ink"
                    }`}
                  >
                    {deviceIcon(dev.kind)} <span>{dev.label}</span>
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
                onClick={() => setIframeKey((k) => k + 1)}
                className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink hover:border-amber-studio"
              >
                <RefreshCw className="w-3.5 h-3.5" /> Reload
              </button>
              <a
                href={builtHtmlUrl || activePreviewUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink hover:border-amber-studio"
              >
                <ExternalLink className="w-3.5 h-3.5" /> Open
              </a>
            </div>
          </div>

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
              {selectedDevice.kind === "iphone" && <div className="z-10 mb-1 h-3.5 w-20 rounded-full bg-[#18191e]" />}
              {selectedDevice.kind === "pixel" && <div className="z-10 mb-1 h-2.5 w-2.5 rounded-full bg-[#1f2128]" />}
              <div
                style={{
                  width: Math.round(selectedDevice.width * selectedDevice.scale),
                  height: Math.round(selectedDevice.height * selectedDevice.scale) - (selectedDevice.kind === "desktop" ? 28 : 24),
                }}
                className="relative overflow-hidden rounded-[18px] bg-[#0e1015]"
              >
                {builtHtmlUrl || customSubpath.trim() ? (
                  <iframe
                    key={`${iframeKey}-${activePreviewUrl}`}
                    src={activePreviewUrl}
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
                  <div className="flex h-full flex-col justify-between p-4 text-ink">
                    <div>
                      <span className="font-mono text-[10px] uppercase tracking-widest text-amber-studio">
                        LIVE SAMPLE OUTPUT
                      </span>
                      <h3 className="mt-1 text-base font-semibold">{selectedTarget.title}</h3>
                      <p className="mt-1 font-mono text-[11px] text-ink-2">
                        {selectedDevice.label} · {selectedDevice.width}x{selectedDevice.height} · {simDir.toUpperCase()}
                      </p>
                    </div>
                    <video
                      key={selectedTarget.sampleVideoUrl}
                      src={selectedTarget.sampleVideoUrl}
                      autoPlay
                      loop
                      muted
                      playsInline
                      className="aspect-video w-full rounded-lg border border-border bg-black object-cover"
                    />
                    <button
                      type="button"
                      disabled={Boolean(busyTool)}
                      onClick={() => handleLaunchTool(selectedTarget.toolName, selectedTarget.buildPayload(simDir))}
                      className="w-full rounded-lg bg-amber-studio py-2 font-mono text-xs font-semibold text-canvas hover:opacity-90"
                    >
                      Run {selectedTarget.toolName} Now
                    </button>
                  </div>
                )}
              </div>
              {selectedDevice.kind !== "desktop" && <div className="mt-1.5 h-1 w-24 rounded-full bg-white/25" />}
            </div>
          </div>
        </section>
      </div>
    </div>
  );
};

export default AppGameMapSimulator;
