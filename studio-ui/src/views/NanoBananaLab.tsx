import React, { useEffect, useMemo, useRef, useState } from "react";
import { useStudioStore } from "../store/studioStore";
import { runWorkbenchTool, uploadWorkbenchFile } from "../utils/workbenchClient";
import {
  CheckCircle2,
  Columns,
  Download,
  Eye,
  Film,
  Grid,
  Layers,
  Loader2,
  Play,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Square,
  Type,
  Upload,
} from "lucide-react";

export interface WorkbenchViewProps {
  projectId?: string;
  boardState?: Record<string, unknown> | null;
  locale?: "en" | "ar";
  onArtifactSaved?: (toolName: string, data: unknown) => void;
  className?: string;
}

type LabTab = "sprite_hop" | "curved_text" | "halftone" | "thumbnail";
type BackdropMode = "studio" | "checker" | "dark";
type PlaybackMode = "idle" | "walk" | "jump";
type SpriteView = "platformer" | "isometric" | "top-down";
type RevealPhase = "envisioning" | "creating" | "revealing" | "complete";

interface Pt {
  x: number;
  y: number;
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

const HALFTONE_VERT = `#version 300 es
precision highp float;
const vec2 POS[3] = vec2[3](
  vec2(-1.0, -1.0),
  vec2( 3.0, -1.0),
  vec2(-1.0,  3.0)
);
out vec2 vUv;
void main() {
  vec2 p = POS[gl_VertexID];
  vUv = p * 0.5 + 0.5;
  gl_Position = vec4(p, 0.0, 1.0);
}`;

const HALFTONE_FRAG = `#version 300 es
precision highp float;

in vec2 vUv;
out vec4 fragColor;

uniform vec2 uResolution;
uniform float uTime;
uniform float uDotPitch;
uniform float uWaveCenter;
uniform float uWaveWidth;
uniform float uReveal;
uniform float uHasTexture;
uniform sampler2D uTargetTex;

float hash21(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}

float vnoise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash21(i), hash21(i + vec2(1.0, 0.0)), u.x), mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x), u.y);
}

float fbm(vec2 p) {
  float v = 0.0, a = 0.5;
  for (int i = 0; i < 4; i++) {
    v += a * vnoise(p);
    p = p * 2.03 + vec2(17.1, 31.7);
    a *= 0.5;
  }
  return v;
}

float roundedMask(vec2 uv, vec2 sz, float r) {
  vec2 q = abs(uv - 0.5) - sz + r;
  return 1.0 - smoothstep(-0.025, 0.015, length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r);
}

void main() {
  vec2 fragPx = vUv * uResolution;
  vec2 cellIdx = floor(fragPx / uDotPitch);
  vec2 cellLocal = fract(fragPx / uDotPitch) - 0.5;
  vec2 cellUv = (cellIdx + 0.5) * uDotPitch / uResolution;

  float diag = 0.58 * cellUv.x + 0.72 * (1.0 - cellUv.y);
  float field = diag + (fbm(cellUv * 2.8 + vec2(uTime * 0.14, -uTime * 0.11)) - 0.5) * 0.34;

  float inv2s2 = 1.0 / (2.0 * uWaveWidth * uWaveWidth);
  float d = 0.036;
  float eR = exp(-pow(field - (uWaveCenter - d), 2.0) * inv2s2);
  float eG = exp(-pow(field - uWaveCenter, 2.0) * inv2s2);
  float eB = exp(-pow(field - (uWaveCenter + d), 2.0) * inv2s2);
  float energy = clamp((eR + eG + eB) / 3.0, 0.0, 1.0);

  float radius = mix(0.11, 0.43, pow(energy, 0.85));
  float aa = 1.15 / uDotPitch;
  float dotCov = 1.0 - smoothstep(radius - aa, radius + aa, length(cellLocal));

  vec3 bgDark = vec3(0.078, 0.082, 0.090);
  vec3 waveTint = vec3(0.72 * eR + 0.22 * energy, 0.84 * eG + 0.18 * energy, 0.92 * eB + 0.24 * energy);

  vec2 texUv = vec2(vUv.x, 1.0 - vUv.y);
  vec2 cellTexUv = vec2(cellUv.x, 1.0 - cellUv.y);
  vec3 targetRgb = uHasTexture > 0.5 ? texture(uTargetTex, texUv).rgb : vec3(0.0);
  vec3 cellRgb = uHasTexture > 0.5 ? texture(uTargetTex, cellTexUv).rgb : waveTint;

  vec3 dotCol = mix(waveTint, cellRgb, smoothstep(0.0, 0.55, uReveal) * uHasTexture);
  vec3 halftone = mix(bgDark, dotCol, dotCov * (0.14 + 0.86 * max(energy, uReveal)));
  halftone = mix(vec3(0.055, 0.058, 0.064), halftone, roundedMask(vUv, vec2(0.47), 0.07));

  float revealWave = smoothstep(field - 0.22, field + 0.18, uReveal * 1.45 - 0.12);
  float finalMix = clamp(revealWave * smoothstep(0.15, 0.95, uReveal), 0.0, 1.0) * uHasTexture;
  fragColor = vec4(mix(halftone, targetRgb, finalMix), 1.0);
}`;

const SPRITE_PRESETS = [
  {
    id: "crab",
    label: "Porcelain Hermit Crab",
    refUrl: "/samples/workbench/sprite_hop/ref_porcelain_crab.png",
    sheetUrl: "/samples/workbench/sprite_hop/sheet.png",
    prompt: "2D side-scroller game character sprite of a porcelain teacup hermit crab with cobalt floral glaze",
  },
  {
    id: "owl",
    label: "Clockwork Owl",
    refUrl: "/samples/workbench/sprite_hop/ref_clockwork_owl.png",
    sheetUrl: "/samples/workbench/sprite_hop/owl/sheet.png",
    prompt: "2D platformer game sprite of a brass clockwork mechanical owl wearing aviator goggles",
  },
] as const;

const SURFACE_PRESETS = [
  {
    id: "steel",
    label: "Brushed Steel Canister",
    baseUrl: "/samples/workbench/curved_text/canister_steel.png",
    demoEditedUrl: "/samples/workbench/curved_text/canister_inpainted_demo.png",
    surfaceHint: "brushed stainless steel cylindrical canister with condensation droplets and dark studio slate",
    quad: [
      { x: 0.41, y: 0.26 },
      { x: 0.59, y: 0.26 },
      { x: 0.59, y: 0.84 },
      { x: 0.41, y: 0.84 },
    ] as [Pt, Pt, Pt, Pt],
  },
  {
    id: "amber",
    label: "Amber Apothecary Bottle",
    baseUrl: "/samples/workbench/curved_text/amber_glass_bottle.png",
    demoEditedUrl: "",
    surfaceHint: "amber apothecary glass cylindrical dropper bottle with fine water mist and warm gold highlights",
    quad: [
      { x: 0.41, y: 0.34 },
      { x: 0.59, y: 0.34 },
      { x: 0.59, y: 0.76 },
      { x: 0.41, y: 0.76 },
    ] as [Pt, Pt, Pt, Pt],
  },
] as const;

const CREATIVE_PROMPTS = [
  "Architectural studio still life of a vintage anodized brass cinema anamorphic lens beside a glass optical prism casting amber & cyan caustics on basalt slate, zero text",
  "Minimalist ceramic incense burner puffing translucent silk smoke inside a fluted travertine sunlit alcove, gallery daylight, zero text",
  "Isometric diorama of an obsidian desert astronomical observatory powered by brass gears and solar mirrors, studio macro depth of field, zero text",
];

const WALK_SEQ = [1, 0, 2, 0];
const CELL_PX = 256;

export const NanoBananaLab: React.FC<WorkbenchViewProps> = ({
  projectId: projectIdProp,
  locale: localeProp,
  onArtifactSaved,
  className = "",
}) => {
  const store = useStudioStore();
  const projectId = projectIdProp ?? store.activeProjectId ?? store.projects[0]?.project_id ?? "workbench-sandbox";
  const locale = localeProp ?? store.locale ?? "en";
  const isRtl = locale === "ar";
  const [activeTab, setActiveTab] = useState<LabTab>("sprite_hop");
  const [useLiveNb3, setUseLiveNb3] = useState<boolean>(true);
  const [apiBusy, setApiBusy] = useState(false);
  const [apiStatus, setApiStatus] = useState<string>(
    "Loaded authentic Nano Banana 3 studio assets — edit prompts, upload images, or dispatch live generation."
  );
  const [apiError, setApiError] = useState<string | null>(null);
  const [lastModeBadge, setLastModeBadge] = useState<string>("nano_banana_3 · C2PA");

  // =========================================================================
  // TAB 1: Sprite Hop 4-Pose RGBA Animator & Builder
  // =========================================================================
  const [spritePresetId, setSpritePresetId] = useState<string>("crab");
  const [refImagePath, setRefImagePath] = useState<string>(SPRITE_PRESETS[0].refUrl);
  const [refImagePreviewUrl, setRefImagePreviewUrl] = useState<string>(SPRITE_PRESETS[0].refUrl);
  const [sheetUrl, setSheetUrl] = useState<string>(SPRITE_PRESETS[0].sheetUrl);
  const [charPrompt, setCharPrompt] = useState<string>(SPRITE_PRESETS[0].prompt);
  const [spriteView, setSpriteView] = useState<SpriteView>("platformer");
  const [spriteAction, setSpriteAction] = useState("Jump");
  const [backdrop, setBackdrop] = useState<BackdropMode>("studio");
  const [playback, setPlayback] = useState<PlaybackMode>("walk");
  const [fps, setFps] = useState<number>(8);
  const [pixelCrisp, setPixelCrisp] = useState<boolean>(false);
  const [selectedFrame, setSelectedFrame] = useState<number | null>(null);
  const [qaMetrics, setQaMetrics] = useState<Array<{ frameId?: string; opaquePixelRatio?: number; borderLeakPixels?: number }>>([]);
  const spriteCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const spriteImgRef = useRef<HTMLImageElement | null>(null);

  useEffect(() => {
    if (!sheetUrl) {
      spriteImgRef.current = null;
      return;
    }
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.src = sheetUrl;
    img.onload = () => {
      spriteImgRef.current = img;
    };
  }, [sheetUrl]);

  useEffect(() => {
    if (activeTab !== "sprite_hop") return;
    let rafId = 0;
    let last = performance.now();
    let accum = 0;
    let step = 0;
    let jumpT = 0;
    const JUMP_DUR = 0.52;

    const drawBackdrop = (ctx: CanvasRenderingContext2D, w: number, h: number) => {
      if (backdrop === "studio") {
        ctx.fillStyle = "#f4f2ec";
        ctx.fillRect(0, 0, w, h);
        ctx.fillStyle = "rgba(0,0,0,0.09)";
        ctx.beginPath();
        ctx.ellipse(w / 2, h * 0.79, 72, 11, 0, 0, Math.PI * 2);
        ctx.fill();
      } else if (backdrop === "dark") {
        ctx.fillStyle = "#14161a";
        ctx.fillRect(0, 0, w, h);
        ctx.strokeStyle = "rgba(255,255,255,0.08)";
        ctx.beginPath();
        ctx.moveTo(0, h * 0.79);
        ctx.lineTo(w, h * 0.79);
        ctx.stroke();
      } else {
        const tile = 16;
        for (let y = 0; y < h; y += tile) {
          for (let x = 0; x < w; x += tile) {
            ctx.fillStyle = ((x / tile + y / tile) & 1) === 0 ? "#d9dde3" : "#ffffff";
            ctx.fillRect(x, y, tile, tile);
          }
        }
      }
    };

    const tick = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      const canvas = spriteCanvasRef.current;
      const ctx = canvas?.getContext("2d");
      if (canvas && ctx) {
        const { width: w, height: h } = canvas;
        ctx.clearRect(0, 0, w, h);
        drawBackdrop(ctx, w, h);

        const img = spriteImgRef.current;
        if (img && img.complete && img.naturalWidth > 0) {
          let frameIdx = 0;
          let jumpOffsetY = 0;
          if (selectedFrame !== null) {
            frameIdx = selectedFrame;
          } else if (playback === "walk") {
            accum += dt;
            if (accum >= 1 / fps) {
              accum -= 1 / fps;
              step = (step + 1) % WALK_SEQ.length;
            }
            frameIdx = WALK_SEQ[step];
          } else if (playback === "jump") {
            jumpT += dt;
            const u = Math.min(1, jumpT / JUMP_DUR);
            jumpOffsetY = -Math.round(4 * u * (1 - u) * 76);
            frameIdx = 3;
            if (jumpT >= JUMP_DUR) {
              jumpT = 0;
              setPlayback("idle");
            }
          }

          ctx.imageSmoothingEnabled = !pixelCrisp;
          const dx = Math.round((w - CELL_PX) / 2);
          const dy = Math.round(h * 0.79 - CELL_PX + 14 + jumpOffsetY);
          const srcCellW = Math.floor(img.naturalWidth / 4) || CELL_PX;
          const srcCellH = img.naturalHeight || CELL_PX;
          ctx.drawImage(img, frameIdx * srcCellW, 0, srcCellW, srcCellH, dx, dy, CELL_PX, CELL_PX);
        }
      }
      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [activeTab, backdrop, playback, fps, pixelCrisp, selectedFrame]);

  const texturePackerAtlas = useMemo(() => {
    const names = ["idle", "walk_1", "walk_2", "action"];
    const frames: Record<string, unknown> = {};
    names.forEach((name, idx) => {
      frames[`${name}.png`] = {
        frame: { x: idx * 256, y: 0, w: 256, h: 256 },
        rotated: false,
        trimmed: false,
        spriteSourceSize: { x: 0, y: 0, w: 256, h: 256 },
        sourceSize: { w: 256, h: 256 },
        pivot: { x: 0.5, y: Number((242 / 256).toFixed(4)) },
      };
    });
    return {
      frames,
      animations: {
        idle: ["idle.png"],
        walk: ["walk_1.png", "idle.png", "walk_2.png", "idle.png"],
        [spriteAction.toLowerCase() || "jump"]: ["action.png"],
      },
      meta: {
        app: "Sprite Hop (Nano Banana 3)",
        version: "1.0",
        image: `sprite_hop_${spriteView}_${(spriteAction || "jump").toLowerCase()}.png`,
        format: "RGBA8888",
        size: { w: 1024, h: 256 },
        foot_y: 242,
        jump_lift_px: 14,
      },
    };
  }, [spriteAction, spriteView]);

  const handleSelectSpritePreset = (presetId: string) => {
    const preset = SPRITE_PRESETS.find((p) => p.id === presetId);
    if (!preset) return;
    setSpritePresetId(preset.id);
    setRefImagePath(preset.refUrl);
    setRefImagePreviewUrl(preset.refUrl);
    setSheetUrl(preset.sheetUrl);
    setCharPrompt(preset.prompt);
    setSelectedFrame(null);
    setQaMetrics([]);
  };

  const handleSpriteUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Uploading ${file.name} to project workbench...`);
    try {
      const up = await uploadWorkbenchFile(projectId, file);
      setSpritePresetId("custom");
      setRefImagePath(up.path);
      setRefImagePreviewUrl(up.preview_url);
      setApiStatus(`Uploaded ${file.name} (${Math.round(up.bytes / 1024)} KB). Click Build 4-Pose Sheet to animate it.`);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  const handleGenerateCharRef = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(useLiveNb3 ? "Generating transparent character reference via Nano Banana 3 Interactions API..." : "Generating deterministic reference sprite...");
    try {
      const res = await runWorkbenchTool<{ output_path?: string; mode?: string }>(
        "nanobanana_core",
        projectId,
        {
          prompt: toLatinDigits(charPrompt),
          api_surface: "interactions",
          background: "transparent",
          aspect_ratio: "1:1",
          image_size: "1K",
          thinking_level: "minimal",
          offline_fallback: !useLiveNb3,
        },
        { humanElected: useLiveNb3 }
      );
      const url = res.primary_url || res.artifact_urls?.[0];
      if (url) setRefImagePreviewUrl(url);
      if (res.data?.output_path) setRefImagePath(String(res.data.output_path));
      setLastModeBadge(`${res.data?.mode || "ready"}`);
      setApiStatus(`Character reference ready in ${res.duration_seconds ?? 0}s. Now click Build 4-Pose Sprite Sheet.`);
      onArtifactSaved?.("nanobanana_core", res);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  const handleGenerateSprites = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(
      useLiveNb3
        ? `Calling sprite_sheet_builder (4 parallel Nano Banana 3 poses · ${spriteView} · ${spriteAction})...`
        : "Building deterministic palette sprite sheet..."
    );
    try {
      const res = await runWorkbenchTool<{
        sheet_path?: string;
        atlas_path?: string;
        mode?: string;
        qa_report?: Array<{ frameId?: string; opaquePixelRatio?: number; borderLeakPixels?: number }>;
      }>(
        "sprite_sheet_builder",
        projectId,
        {
          reference_image: refImagePath,
          view: spriteView,
          action: spriteAction || "Jump",
          offline_fallback: !useLiveNb3,
        },
        { humanElected: useLiveNb3 }
      );
      const newSheetUrl = res.url_map?.sheet_path || res.artifact_urls?.find((u) => u.includes("sheet.png"));
      if (newSheetUrl) setSheetUrl(newSheetUrl);
      if (Array.isArray(res.data?.qa_report)) setQaMetrics(res.data.qa_report);
      setLastModeBadge(String(res.data?.mode || "sprite_sheet_builder"));
      setApiStatus(`1024x256 RGBA8888 sprite sheet generated (${res.data?.mode}) in ${res.duration_seconds ?? 0}s.`);
      onArtifactSaved?.("sprite_sheet_builder", res);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  // =========================================================================
  // TAB 2: Live Curved-Surface Specular Text (REAL Product Photos + Inpaint)
  // =========================================================================
  const [surfacePresetId, setSurfacePresetId] = useState<string>("steel");
  const [surfaceBasePath, setSurfaceBasePath] = useState<string>(SURFACE_PRESETS[0].baseUrl);
  const [surfaceBaseUrl, setSurfaceBaseUrl] = useState<string>(SURFACE_PRESETS[0].baseUrl);
  const [surfaceResultUrl, setSurfaceResultUrl] = useState<string>(SURFACE_PRESETS[0].demoEditedUrl);
  const [surfaceHint, setSurfaceHint] = useState<string>(SURFACE_PRESETS[0].surfaceHint);
  const [surfaceText, setSurfaceText] = useState("MONEBOD");
  const [surfaceFont, setSurfaceFont] = useState("Bold Condensed Helvetica Neue");
  const [surfaceHex, setSurfaceHex] = useState("#F5F7FA");
  const [quad, setQuad] = useState<[Pt, Pt, Pt, Pt]>(SURFACE_PRESETS[0].quad);
  const [dilationPx, setDilationPx] = useState(14);
  const [showQuad, setShowQuad] = useState(true);
  const [showBinaryMask, setShowBinaryMask] = useState(false);
  const [compareOriginal, setCompareOriginal] = useState(false);
  const [textLatencyMs, setTextLatencyMs] = useState<number | null>(null);
  const [surfaceOverlayRect, setSurfaceOverlayRect] = useState<DOMRect | null>(null);
  const surfaceStageRef = useRef<HTMLDivElement | null>(null);
  const dragIdxRef = useRef<number | null>(null);

  const handleSelectSurfacePreset = (pid: string) => {
    const p = SURFACE_PRESETS.find((x) => x.id === pid);
    if (!p) return;
    setSurfacePresetId(p.id);
    setSurfaceBasePath(p.baseUrl);
    setSurfaceBaseUrl(p.baseUrl);
    setSurfaceResultUrl(p.demoEditedUrl || p.baseUrl);
    setSurfaceHint(p.surfaceHint);
    setQuad(p.quad);
    setCompareOriginal(false);
  };

  const handleSurfaceUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setApiBusy(true);
    setApiError(null);
    try {
      const up = await uploadWorkbenchFile(projectId, file);
      setSurfacePresetId("custom");
      setSurfaceBasePath(up.path);
      setSurfaceBaseUrl(up.preview_url);
      setSurfaceResultUrl(up.preview_url);
      setApiStatus(`Uploaded ${file.name}. Drag the 4 quad corners over the label area and click Inpaint.`);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  const handleInpaintSurfaceText = async () => {
    setApiBusy(true);
    setApiError(null);
    const t0 = performance.now();
    setApiStatus(
      useLiveNb3
        ? `Inpainting "${surfaceText}" onto curved surface via Nano Banana 3 BASE_IMAGE_0 + MASK_0...`
        : `Rendering local cylindrical projection for "${surfaceText}"...`
    );
    try {
      const res = await runWorkbenchTool<{ output_path?: string; mode?: string }>(
        "live_surface_text",
        projectId,
        {
          operation: "inpaint_text",
          base_image_path: surfaceBasePath,
          text: toLatinDigits(surfaceText),
          font_family: surfaceFont,
          hex_color: surfaceHex,
          surface_hint: surfaceHint,
          quad: { points: quad, dilation_px: dilationPx },
          dilation_px: dilationPx,
          thinking_level: "minimal",
          image_size: "1K",
          use_api: useLiveNb3,
          offline_fallback: !useLiveNb3,
        },
        { humanElected: useLiveNb3 }
      );
      setTextLatencyMs(Math.round(performance.now() - t0));
      const outUrl = res.primary_url || res.artifact_urls?.[0];
      if (outUrl) {
        setSurfaceResultUrl(outUrl);
        setCompareOriginal(false);
      }
      setLastModeBadge(String(res.data?.mode || "live_surface_text"));
      setApiStatus(`Surface text "${surfaceText}" inpainted cleanly (${res.data?.mode}, unmasked pixels preserved).`);
      onArtifactSaved?.("live_surface_text", res);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  const onQuadMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (dragIdxRef.current === null || !surfaceStageRef.current) return;
    const r = surfaceOverlayRect || surfaceStageRef.current.getBoundingClientRect();
    const nx = Math.max(0.03, Math.min(0.97, (e.clientX - r.left) / r.width));
    const ny = Math.max(0.03, Math.min(0.97, (e.clientY - r.top) / r.height));
    const idx = dragIdxRef.current;
    setQuad((prev) => {
      const next = [...prev] as [Pt, Pt, Pt, Pt];
      next[idx] = { x: Number(nx.toFixed(3)), y: Number(ny.toFixed(3)) };
      return next;
    });
  };

  // =========================================================================
  // TAB 3: Nano Banana 3 Generator & WebGL2 Halftone Reveal
  // =========================================================================
  const [nbPrompt, setNbPrompt] = useState(CREATIVE_PROMPTS[0]);
  const [nbAspect, setNbAspect] = useState<"16:9" | "1:1" | "9:16" | "4:3">("16:9");
  const [nbTier, setNbTier] = useState<"1K" | "2K" | "4K">("1K");
  const [nbSurface, setNbSurface] = useState<"generate_content" | "interactions">("generate_content");
  const [nbBg, setNbBg] = useState<"opaque" | "transparent">("opaque");
  const [nbTask, setNbTask] = useState<"DEFAULT" | "UPSCALE" | "SVG_LAYERING">("DEFAULT");
  const [halftonePhase, setHalftonePhase] = useState<RevealPhase>("complete");
  const [dotPitch, setDotPitch] = useState(11);
  const [waveWidth] = useState(0.24);
  const [manualReveal, setManualReveal] = useState(0.85);
  const [autoSweep, setAutoSweep] = useState(false);
  const [halftoneTargetUrl, setHalftoneTargetUrl] = useState<string>("/samples/workbench/halftone/nb3_keyart.png");
  const [c2paStatus, setC2paStatus] = useState<string>("caBX Verified");
  const [webglError, setWebglError] = useState<string | null>(null);

  const glCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const glParamsRef = useRef({ halftonePhase, dotPitch, waveWidth, manualReveal, autoSweep });
  glParamsRef.current = { halftonePhase, dotPitch, waveWidth, manualReveal, autoSweep };

  useEffect(() => {
    if (activeTab !== "halftone") return;
    const canvas = glCanvasRef.current;
    if (!canvas) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(640 * dpr);
    canvas.height = Math.round(360 * dpr);

    const gl = canvas.getContext("webgl2", { antialias: false, alpha: false });
    if (!gl) {
      setWebglError("WebGL2 context unavailable in this browser.");
      return;
    }
    setWebglError(null);

    const compileShader = (type: number, src: string): WebGLShader => {
      const sh = gl.createShader(type);
      if (!sh) throw new Error("Failed to allocate shader");
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
        throw new Error(gl.getShaderInfoLog(sh) || "Shader compile error");
      }
      return sh;
    };

    let prog: WebGLProgram | null = null;
    let vao: WebGLVertexArrayObject | null = null;
    let tex: WebGLTexture | null = null;
    let rafId = 0;
    let contextLost = false;
    let hasTex = 0;

    try {
      const vs = compileShader(gl.VERTEX_SHADER, HALFTONE_VERT);
      const fs = compileShader(gl.FRAGMENT_SHADER, HALFTONE_FRAG);
      prog = gl.createProgram()!;
      gl.attachShader(prog, vs);
      gl.attachShader(prog, fs);
      gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
        throw new Error(gl.getProgramInfoLog(prog) || "Program link error");
      }
      gl.deleteShader(vs);
      gl.deleteShader(fs);
      vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      tex = gl.createTexture();

      const img = new Image();
      img.crossOrigin = "anonymous";
      img.src = halftoneTargetUrl;
      img.onload = () => {
        if (contextLost || !tex) return;
        gl.bindTexture(gl.TEXTURE_2D, tex);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
        hasTex = 1;
      };

      const loc = {
        res: gl.getUniformLocation(prog, "uResolution"),
        time: gl.getUniformLocation(prog, "uTime"),
        pitch: gl.getUniformLocation(prog, "uDotPitch"),
        center: gl.getUniformLocation(prog, "uWaveCenter"),
        width: gl.getUniformLocation(prog, "uWaveWidth"),
        reveal: gl.getUniformLocation(prog, "uReveal"),
        hasTex: gl.getUniformLocation(prog, "uHasTexture"),
        tex: gl.getUniformLocation(prog, "uTargetTex"),
      };

      const t0 = performance.now();
      const render = (now: number) => {
        if (contextLost || !prog) return;
        const elapsed = (now - t0) / 1000;
        const p = glParamsRef.current;
        const targetReveal =
          p.halftonePhase === "envisioning"
            ? 0.0
            : p.halftonePhase === "creating"
              ? 0.35
              : p.halftonePhase === "complete"
                ? 1.0
                : p.autoSweep
                  ? 0.5 + 0.48 * Math.sin(elapsed * 0.9)
                  : p.manualReveal;
        const waveCenter = p.autoSweep ? ((elapsed * 0.35) % 1.4) - 0.1 : targetReveal * 1.15;

        gl.viewport(0, 0, canvas.width, canvas.height);
        gl.useProgram(prog);
        gl.uniform2f(loc.res, canvas.width, canvas.height);
        gl.uniform1f(loc.time, elapsed);
        gl.uniform1f(loc.pitch, p.dotPitch * dpr);
        gl.uniform1f(loc.center, waveCenter);
        gl.uniform1f(loc.width, p.waveWidth);
        gl.uniform1f(loc.reveal, targetReveal);
        gl.uniform1f(loc.hasTex, hasTex);
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, tex);
        gl.uniform1i(loc.tex, 0);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        rafId = requestAnimationFrame(render);
      };
      rafId = requestAnimationFrame(render);
    } catch (err) {
      setWebglError((err as Error).message);
    }

    return () => {
      cancelAnimationFrame(rafId);
      contextLost = true;
      if (tex) gl.deleteTexture(tex);
      if (vao) gl.deleteVertexArray(vao);
      if (prog) gl.deleteProgram(prog);
    };
  }, [activeTab, halftoneTargetUrl]);

  const handleDispatchNanoCore = async () => {
    setApiBusy(true);
    setApiError(null);
    setHalftonePhase("creating");
    setAutoSweep(true);
    setApiStatus(
      useLiveNb3
        ? `Calling gemini-nano-banana-3 (${nbSurface}, ${nbTier}, ${nbAspect})...`
        : `Rendering offline deterministic asset (${nbTier}, ${nbAspect})...`
    );
    try {
      const res = await runWorkbenchTool<{ mode?: string; width?: number; height?: number; has_c2pa?: boolean }>(
        "nanobanana_core",
        projectId,
        {
          prompt: toLatinDigits(nbPrompt),
          api_surface: nbSurface,
          aspect_ratio: nbAspect,
          image_size: nbTier,
          background: nbBg,
          task: nbTask === "DEFAULT" ? null : nbTask,
          thinking_level: "minimal",
          offline_fallback: !useLiveNb3,
        },
        { humanElected: useLiveNb3 }
      );
      const url = res.primary_url || res.artifact_urls?.[0];
      if (url) {
        setHalftoneTargetUrl(url);
        setHalftonePhase("revealing");
        window.setTimeout(() => {
          setAutoSweep(false);
          setHalftonePhase("complete");
        }, 1200);
      }
      setC2paStatus(res.data?.has_c2pa ? "caBX C2PA Verified" : "PNG Written");
      setLastModeBadge(String(res.data?.mode || "nanobanana_core"));
      setApiStatus(
        `Rendered ${res.data?.width ?? ""}x${res.data?.height ?? ""} PNG in ${res.duration_seconds ?? 0}s (${res.data?.mode}).`
      );
      onArtifactSaved?.("nanobanana_core", res);
    } catch (err) {
      setApiError((err as Error).message);
      setAutoSweep(false);
      setHalftonePhase("complete");
    } finally {
      setApiBusy(false);
    }
  };

  // =========================================================================
  // TAB 4: @img1 + @img2 Multimodal YouTube Thumbnail Studio
  // =========================================================================
  const [styleRefPath, setStyleRefPath] = useState("/samples/workbench/thumbnail/style_ref.png");
  const [styleRefUrl, setStyleRefUrl] = useState("/samples/workbench/thumbnail/style_ref.png");
  const [sketchPath, setSketchPath] = useState("/samples/workbench/thumbnail/layout_sketch.png");
  const [sketchUrl, setSketchUrl] = useState("/samples/workbench/thumbnail/layout_sketch.png");
  const [thumbTitle, setThumbTitle] = useState("How Craftsmanship Built an Icon");
  const [hookText, setHookText] = useState("the masterplan");
  const [accentHex, setAccentHex] = useState("#D91E2A");
  const [variantCount, setVariantCount] = useState(2);
  const [showSafeZones, setShowSafeZones] = useState(true);
  const [thumbVariants, setThumbVariants] = useState<Array<{ url: string; bytes?: number; quality?: number }>>([
    { url: "/samples/workbench/thumbnail/thumb_v01.jpg", quality: 94 },
    { url: "/samples/workbench/thumbnail/thumb_v02.jpg", quality: 94 },
  ]);
  const [selectedThumbIdx, setSelectedThumbIdx] = useState(0);
  const activeThumb = thumbVariants[selectedThumbIdx] || thumbVariants[0];

  const handleThumbUpload = (which: "style" | "sketch") => async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setApiBusy(true);
    setApiError(null);
    try {
      const up = await uploadWorkbenchFile(projectId, file);
      if (which === "style") {
        setStyleRefPath(up.path);
        setStyleRefUrl(up.preview_url);
      } else {
        setSketchPath(up.path);
        setSketchUrl(up.preview_url);
      }
      setApiStatus(`Uploaded @img${which === "style" ? "1 style reference" : "2 sketch"} (${file.name}).`);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  const handleGenerateThumbnails = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(
      useLiveNb3
        ? `Generating ${variantCount} multimodal 1280x720 thumbnails via Nano Banana 3 (@img1 + @img2)...`
        : `Generating ${variantCount} deterministic safe-zone thumbnails...`
    );
    try {
      const res = await runWorkbenchTool<{
        mode?: string;
        variants?: Array<{ path?: string; url?: string; bytes?: number; quality?: number }>;
        thumbnails?: Array<{ path?: string; url?: string; bytes?: number; quality?: number }>;
      }>(
        "multimodal_thumbgen",
        projectId,
        {
          style_ref: styleRefPath,
          layout_sketch: sketchPath,
          title: toLatinDigits(thumbTitle),
          hook_text: toLatinDigits(hookText),
          accent_color: accentHex,
          variants: variantCount,
          debug_safe_zones: showSafeZones,
          use_nanobanana: useLiveNb3,
          offline_fallback: !useLiveNb3,
        },
        { humanElected: useLiveNb3 }
      );
      const rawItems = res.data?.variants || res.data?.thumbnails || [];
      const list = rawItems
        .map((t) => ({
          url: t.url || (t.path ? res.url_map?.[t.path] : "") || "",
          bytes: t.bytes,
          quality: t.quality,
        }))
        .filter((x) => Boolean(x.url));
      const fallbackUrls = (res.artifact_urls || [])
        .filter((u) => !u.includes("safezone_qa"))
        .map((url) => ({ url }));
      const next = list.length ? list : fallbackUrls;
      if (next.length) {
        setThumbVariants(next);
        setSelectedThumbIdx(0);
      }
      setLastModeBadge(String(res.data?.mode || "multimodal_thumbgen"));
      setApiStatus(`Generated ${next.length} 1280x720 JPEG variants (<2 MB cap) in ${res.duration_seconds ?? 0}s.`);
      onArtifactSaved?.("multimodal_thumbgen", res);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  const tabs: Array<{ id: LabTab; label: string; icon: React.ReactNode }> = [
    { id: "sprite_hop", label: "Sprite Hop", icon: <Grid className="w-4 h-4" /> },
    { id: "curved_text", label: "Curved Specular Text", icon: <Type className="w-4 h-4" /> },
    { id: "halftone", label: "NanoBanana 3 + Halftone", icon: <Sparkles className="w-4 h-4" /> },
    { id: "thumbnail", label: "@img1+@img2 Thumbnail", icon: <Layers className="w-4 h-4" /> },
  ];

  const displayedSurfaceUrl = compareOriginal ? surfaceBaseUrl : surfaceResultUrl || surfaceBaseUrl;

  return (
    <div
      dir={isRtl ? "rtl" : "ltr"}
      lang={isRtl ? "ar-KW" : "en"}
      className={`flex flex-col gap-4 rounded-xl border border-border bg-surface p-4 text-ink ${className}`}
    >
      {/* Header & Engine Toggle */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs uppercase tracking-widest text-amber-studio">
              Nano Banana 3 Workbench
            </span>
            <span className="rounded bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-ink-2">
              {projectId}
            </span>
            <span
              className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-mono text-[11px] ${
                store.hasGeminiKey ? "bg-surface-2 text-signal-green" : "bg-surface-2 text-amber-studio"
              }`}
            >
              <ShieldCheck className="w-3 h-3" />
              {store.hasGeminiKey ? "GEMINI NB3 LIVE" : "OFFLINE MODE"} · {lastModeBadge}
            </span>
            <button
              type="button"
              onClick={() => setUseLiveNb3((v) => !v)}
              className={`rounded border px-2 py-0.5 font-mono text-[11px] transition-colors ${
                useLiveNb3
                  ? "border-signal-green/50 bg-emerald-950/40 text-signal-green"
                  : "border-amber-studio/50 bg-amber-dim text-amber-studio"
              }`}
            >
              {useLiveNb3 ? "Engine: Live AI (gemini-nano-banana-3)" : "Engine: Instant Local"}
            </button>
          </div>
          <h2 className="mt-1 text-base font-semibold text-ink">
            RGBA Sprite Sheets, Specular Mask Inpainting, 1K-4K NB3 Studio &amp; Multimodal Thumbnails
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

      {/* Real Status / Error Banner */}
      {(apiStatus || apiError) && (
        <div
          className={`flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 font-mono text-xs ${
            apiError
              ? "border-red-500/50 bg-red-950/30 text-red-200"
              : "border-border-soft bg-surface-2 text-ink-2"
          }`}
        >
          <span className="flex items-center gap-2">
            {apiBusy && <Loader2 className="w-3.5 h-3.5 animate-spin text-amber-studio" />}
            {toLatinDigits(apiError ? `ERROR: ${apiError}` : apiStatus)}
          </span>
        </div>
      )}

      {/* ================================================================= */}
      {/* TAB 1: Sprite Hop 4-Pose RGBA Builder                             */}
      {/* ================================================================= */}
      {activeTab === "sprite_hop" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-4">
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs uppercase tracking-wider text-ink-2">
                Character Source
              </span>
              <span className="font-mono text-[11px] text-amber-studio">1024x256 RGBA8888</span>
            </div>

            <div className="grid grid-cols-2 gap-1.5">
              {SPRITE_PRESETS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => handleSelectSpritePreset(p.id)}
                  className={`rounded border px-2 py-1.5 text-xs font-medium ${
                    spritePresetId === p.id
                      ? "border-amber-studio bg-amber-dim text-amber-studio"
                      : "border-border bg-surface text-ink-2 hover:text-ink"
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-3 rounded-lg border border-border bg-surface p-2">
              <img
                src={refImagePreviewUrl}
                alt="Character reference"
                className="h-14 w-14 rounded bg-[#f4f2ec] object-contain p-1"
              />
              <div className="min-w-0 flex-1">
                <div className="font-mono text-[10px] text-ink-3">ACTIVE REFERENCE</div>
                <label className="mt-1 inline-flex cursor-pointer items-center gap-1.5 rounded border border-border bg-surface-2 px-2 py-1 text-xs text-ink hover:border-amber-studio">
                  <Upload className="w-3.5 h-3.5 text-amber-studio" />
                  <span>Upload Image</span>
                  <input type="file" accept="image/*" hidden onChange={handleSpriteUpload} />
                </label>
              </div>
            </div>

            <div className="flex flex-col gap-1.5 rounded-lg border border-border-soft bg-surface p-2">
              <span className="font-mono text-[10px] uppercase text-ink-3">Or Generate Reference from Prompt</span>
              <textarea
                rows={2}
                value={charPrompt}
                onChange={(e) => setCharPrompt(e.target.value)}
                className="w-full rounded border border-border bg-surface-2 p-1.5 text-xs text-ink"
              />
              <button
                type="button"
                disabled={apiBusy}
                onClick={handleGenerateCharRef}
                className="inline-flex items-center justify-center gap-1.5 rounded border border-amber-studio/60 bg-amber-dim px-2.5 py-1 text-xs font-medium text-amber-studio hover:bg-amber-studio hover:text-canvas disabled:opacity-50"
              >
                <Sparkles className="w-3.5 h-3.5" />
                Step 1: Generate New Reference
              </button>
            </div>

            <div>
              <div className="mb-1 font-mono text-[11px] text-ink-2">Perspective</div>
              <div className="grid grid-cols-3 gap-1.5">
                {(["platformer", "isometric", "top-down"] as SpriteView[]).map((v) => (
                  <button
                    key={v}
                    type="button"
                    onClick={() => setSpriteView(v)}
                    className={`rounded border px-2 py-1 text-xs capitalize ${
                      spriteView === v
                        ? "border-amber-studio bg-amber-dim text-amber-studio"
                        : "border-border bg-surface text-ink-2"
                    }`}
                  >
                    {v}
                  </button>
                ))}
              </div>
            </div>

            <label className="flex flex-col gap-1 text-xs">
              <span className="font-mono text-[11px] text-ink-2">4th Pose Action Label</span>
              <input
                type="text"
                value={spriteAction}
                onChange={(e) => setSpriteAction(toLatinDigits(e.target.value))}
                className="rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-ink"
              />
            </label>

            <button
              type="button"
              disabled={apiBusy}
              onClick={handleGenerateSprites}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-amber-studio px-3 py-2 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${apiBusy ? "animate-spin" : ""}`} />
              Step 2: Build 4-Pose Sheet ({useLiveNb3 ? "Live NB3" : "Local"})
            </button>

            <div className="grid grid-cols-2 gap-2">
              <a
                href={sheetUrl}
                download={`sprite_hop_${spriteView}_${spriteAction.toLowerCase()}.png`}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink hover:border-amber-studio"
              >
                <Download className="w-3.5 h-3.5" /> PNG Sheet
              </a>
              <button
                type="button"
                onClick={() => {
                  const blob = new Blob([JSON.stringify(texturePackerAtlas, null, 2)], { type: "application/json" });
                  const url = URL.createObjectURL(blob);
                  const a = document.createElement("a");
                  a.href = url;
                  a.download = `sprite_hop_${spriteView}.json`;
                  a.click();
                  URL.revokeObjectURL(url);
                }}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink hover:border-amber-studio"
              >
                <Download className="w-3.5 h-3.5" /> Atlas JSON
              </button>
            </div>
          </aside>

          <div className="flex flex-col gap-3 lg:col-span-8">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-2 px-3 py-2">
              <div className="flex items-center gap-1.5">
                <span className="font-mono text-[11px] text-ink-2">Backdrop:</span>
                {(["studio", "checker", "dark"] as BackdropMode[]).map((b) => (
                  <button
                    key={b}
                    type="button"
                    onClick={() => setBackdrop(b)}
                    className={`rounded border px-2 py-0.5 font-mono text-[11px] capitalize ${
                      backdrop === b ? "border-amber-studio bg-amber-dim text-amber-studio" : "border-border bg-surface text-ink-2"
                    }`}
                  >
                    {b}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setSelectedFrame(null);
                    setPlayback((p) => (p === "walk" ? "idle" : "walk"));
                  }}
                  className={`inline-flex items-center gap-1 rounded border px-2.5 py-1 text-xs ${
                    playback === "walk" && selectedFrame === null
                      ? "border-amber-studio bg-amber-dim text-amber-studio"
                      : "border-border bg-surface text-ink"
                  }`}
                >
                  {playback === "walk" && selectedFrame === null ? <Square className="w-3 h-3" /> : <Play className="w-3 h-3" />}
                  {playback === "walk" && selectedFrame === null ? "Stop Walk" : "Walk"}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedFrame(null);
                    setPlayback("jump");
                  }}
                  className="inline-flex items-center gap-1 rounded bg-amber-studio px-2.5 py-1 text-xs font-semibold text-canvas"
                >
                  <Film className="w-3 h-3" /> {spriteAction || "Jump"}
                </button>
                <label className="flex items-center gap-1.5 font-mono text-[11px] text-ink-2">
                  <span>FPS: {fmtNum(fps, locale)}</span>
                  <input type="range" min={2} max={24} value={fps} onChange={(e) => setFps(Number(e.target.value))} className="w-16 accent-amber-500" />
                </label>
                <label className="inline-flex cursor-pointer items-center gap-1 font-mono text-[11px] text-ink-2">
                  <input type="checkbox" checked={pixelCrisp} onChange={(e) => setPixelCrisp(e.target.checked)} className="accent-amber-500" />
                  Crisp
                </label>
              </div>
            </div>

            <div className="relative overflow-hidden rounded-lg border border-border bg-[#f4f2ec]">
              <canvas ref={spriteCanvasRef} width={720} height={360} className="block w-full h-auto" />
            </div>

            {/* 4-cell strip inspection */}
            <div className="grid grid-cols-4 gap-2">
              {["Idle", "Walk 1", "Walk 2", spriteAction || "Action"].map((lbl, idx) => {
                const metric = qaMetrics[idx];
                return (
                  <button
                    key={lbl}
                    type="button"
                    onClick={() => setSelectedFrame((cur) => (cur === idx ? null : idx))}
                    className={`flex flex-col gap-1 rounded-lg border p-2 text-left transition-colors ${
                      selectedFrame === idx
                        ? "border-amber-studio bg-amber-dim text-amber-studio"
                        : "border-border bg-surface-2 text-ink-2 hover:text-ink"
                    }`}
                  >
                    <div className="flex items-center justify-between font-mono text-[11px]">
                      <span>{lbl}</span>
                      <span>#{fmtNum(idx, locale)}</span>
                    </div>
                    <div
                      style={{
                        backgroundImage: `url(${sheetUrl})`,
                        backgroundSize: "400% 100%",
                        backgroundPosition: `${(idx / 3) * 100}% 0%`,
                      }}
                      className="h-16 w-full rounded bg-[#14161a] bg-no-repeat"
                    />
                    {metric && (
                      <div className="font-mono text-[10px] text-signal-green">
                        opaque {(metric.opaquePixelRatio ? metric.opaquePixelRatio * 100 : 0).toFixed(0)}% · leak {metric.borderLeakPixels ?? 0}px
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* ================================================================= */}
      {/* TAB 2: Live Curved-Surface Specular Text (REAL Photos)            */}
      {/* ================================================================= */}
      {activeTab === "curved_text" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="flex flex-col gap-3 lg:col-span-8">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-2 px-3 py-2">
              <div className="flex items-center gap-1.5">
                {SURFACE_PRESETS.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => handleSelectSurfacePreset(p.id)}
                    className={`rounded border px-2.5 py-1 text-xs font-medium ${
                      surfacePresetId === p.id
                        ? "border-amber-studio bg-amber-dim text-amber-studio"
                        : "border-border bg-surface text-ink-2 hover:text-ink"
                    }`}
                  >
                    {p.label}
                  </button>
                ))}
                <label className="inline-flex cursor-pointer items-center gap-1 rounded border border-border bg-surface px-2.5 py-1 text-xs text-ink hover:border-amber-studio">
                  <Upload className="w-3.5 h-3.5 text-amber-studio" /> Upload Photo
                  <input type="file" accept="image/*" hidden onChange={handleSurfaceUpload} />
                </label>
              </div>
              <button
                type="button"
                onMouseDown={() => setCompareOriginal(true)}
                onMouseUp={() => setCompareOriginal(false)}
                onMouseLeave={() => setCompareOriginal(false)}
                onClick={() => setCompareOriginal((v) => !v)}
                className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1 font-mono text-xs ${
                  compareOriginal
                    ? "border-amber-studio bg-amber-dim text-amber-studio"
                    : "border-border bg-surface text-ink-2 hover:text-ink"
                }`}
              >
                <Columns className="w-3.5 h-3.5" />
                {compareOriginal ? "Showing Original BASE_IMAGE_0" : "Hold / Click: Compare Original"}
              </button>
            </div>

            <div
              ref={surfaceStageRef}
              onPointerMove={onQuadMove}
              onPointerUp={() => {
                dragIdxRef.current = null;
              }}
              className="relative aspect-video w-full overflow-hidden rounded-lg border border-border bg-[#0b0d12] select-none touch-none"
            >
              <img
                src={displayedSurfaceUrl}
                alt="Curved surface product"
                className="h-full w-full object-fill"
              />

              {showBinaryMask && (
                <svg viewBox="0 0 1000 562.5" className="pointer-events-none absolute inset-0 h-full w-full">
                  <rect width="1000" height="562.5" fill="#000000" fillOpacity="0.92" />
                  <polygon
                    points={quad.map((p) => `${(p.x * 1000).toFixed(1)},${(p.y * 562.5).toFixed(1)}`).join(" ")}
                    fill="#ffffff"
                    shapeRendering="crispEdges"
                  />
                </svg>
              )}

              {showQuad && (
                <svg viewBox="0 0 1000 562.5" className="absolute inset-0 h-full w-full">
                  <polygon
                    points={quad.map((p) => `${(p.x * 1000).toFixed(1)},${(p.y * 562.5).toFixed(1)}`).join(" ")}
                    fill="rgba(240, 168, 60, 0.08)"
                    stroke="#f0a83c"
                    strokeWidth="2.5"
                    strokeDasharray="6 4"
                    className="pointer-events-none"
                  />
                  {quad.map((p, idx) => (
                    <g
                      key={idx}
                      style={{ cursor: "grab" }}
                      onPointerDown={(e) => {
                        e.stopPropagation();
                        dragIdxRef.current = idx;
                        if (surfaceStageRef.current) {
                          setSurfaceOverlayRect(surfaceStageRef.current.getBoundingClientRect());
                        }
                        (e.currentTarget as Element).setPointerCapture(e.pointerId);
                      }}
                    >
                      <circle cx={p.x * 1000} cy={p.y * 562.5} r="14" fill="#0b0c10" stroke="#f0a83c" strokeWidth="2.5" />
                      <text
                        x={p.x * 1000}
                        y={p.y * 562.5 + 4}
                        textAnchor="middle"
                        fill="#f3efe6"
                        fontSize="13"
                        fontWeight="700"
                        fontFamily="monospace"
                      >
                        {idx + 1}
                      </text>
                    </g>
                  ))}
                </svg>
              )}

              <div className="pointer-events-none absolute left-3 top-3 rounded bg-canvas/85 px-2.5 py-1 font-mono text-[11px] text-ink">
                {compareOriginal ? "BASE_IMAGE_0 (Immutable)" : "Inpainted Output"} · MASK &#123;0,255&#125;
                {textLatencyMs !== null ? ` · ${fmtNum(textLatencyMs, locale)} ms` : ""}
              </div>
            </div>
          </div>

          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-4">
            <div className="font-mono text-xs uppercase tracking-wider text-ink-2">
              Curved Surface Controls
            </div>
            <label className="flex flex-col gap-1 text-xs">
              <span className="font-mono text-[11px] text-ink-2">Literal Surface Text</span>
              <input
                type="text"
                value={surfaceText}
                onChange={(e) => setSurfaceText(toLatinDigits(e.target.value))}
                className="rounded-lg border border-border bg-surface px-2.5 py-1.5 text-sm font-semibold text-ink"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs">
              <span className="font-mono text-[11px] text-ink-2">Typography Style</span>
              <select
                value={surfaceFont}
                onChange={(e) => setSurfaceFont(e.target.value)}
                className="rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-ink"
              >
                <option value="Bold Condensed Helvetica Neue">Bold Condensed Helvetica Neue</option>
                <option value="Screenprinted Minimalist Sans">Screenprinted Minimalist Sans</option>
                <option value="Engraved Copperplate Serif">Engraved Copperplate Serif</option>
                <option value="Foil Stamped Bodoni Display">Foil Stamped Bodoni Display</option>
              </select>
            </label>
            <label className="flex items-center justify-between text-xs">
              <span className="font-mono text-[11px] text-ink-2">Ink Color</span>
              <div className="flex items-center gap-2">
                <input
                  type="color"
                  value={surfaceHex}
                  onChange={(e) => setSurfaceHex(e.target.value.toUpperCase())}
                  className="h-7 w-10 cursor-pointer rounded border border-border bg-surface"
                />
                <span className="font-mono text-xs">{surfaceHex}</span>
              </div>
            </label>
            <label className="flex flex-col gap-1 text-xs">
              <div className="flex justify-between font-mono text-[11px] text-ink-2">
                <span>Quad Dilation (12-18 px)</span>
                <span>{fmtNum(dilationPx, locale)} px</span>
              </div>
              <input
                type="range"
                min={8}
                max={24}
                value={dilationPx}
                onChange={(e) => setDilationPx(Number(e.target.value))}
                className="accent-amber-500"
              />
            </label>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setShowQuad((v) => !v)}
                className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium ${
                  showQuad ? "border-amber-studio bg-amber-dim text-amber-studio" : "border-border bg-surface text-ink-2"
                }`}
              >
                {showQuad ? "Hide Quad" : "Show Quad"}
              </button>
              <button
                type="button"
                onClick={() => setShowBinaryMask((v) => !v)}
                className={`inline-flex items-center justify-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs font-medium ${
                  showBinaryMask ? "border-amber-studio bg-amber-dim text-amber-studio" : "border-border bg-surface text-ink-2"
                }`}
              >
                <Eye className="w-3.5 h-3.5" /> {`{0,255} Mask`}
              </button>
            </div>
            <button
              type="button"
              disabled={apiBusy}
              onClick={handleInpaintSurfaceText}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-amber-studio px-3 py-2.5 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
            >
              <Sparkles className="w-3.5 h-3.5" />
              Inpaint Text ({useLiveNb3 ? "Live NB3" : "Local"})
            </button>
            <a
              href={displayedSurfaceUrl}
              download={`surface_${surfaceText || "edit"}.png`}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink hover:border-amber-studio"
            >
              <Download className="w-3.5 h-3.5" /> Download Inpainted PNG
            </a>
          </aside>
        </div>
      )}

      {/* ================================================================= */}
      {/* TAB 3: Nano Banana 3 Studio Generator + WebGL2 Halftone Reveal    */}
      {/* ================================================================= */}
      {activeTab === "halftone" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="flex flex-col gap-3 lg:col-span-7">
            <div className="relative overflow-hidden rounded-lg border border-border bg-[#0d0e10]">
              <canvas ref={glCanvasRef} className="block aspect-video w-full" />
              <div className="pointer-events-none absolute bottom-3 left-3 flex items-center gap-2 rounded bg-canvas/85 px-2.5 py-1 font-mono text-[11px] text-ink">
                <CheckCircle2 className="w-3.5 h-3.5 text-signal-green" />
                <span>{c2paStatus} · GLSL ES 3.00 Halftone Reveal ({halftonePhase})</span>
              </div>
              {webglError && (
                <div className="absolute inset-0 flex items-center justify-center bg-canvas/90 p-4 text-xs text-signal-red">
                  {webglError}
                </div>
              )}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-2 px-3 py-2 font-mono text-xs">
              <div className="flex flex-wrap gap-1.5">
                {(["envisioning", "creating", "revealing", "complete"] as RevealPhase[]).map((ph) => (
                  <button
                    key={ph}
                    type="button"
                    onClick={() => {
                      setAutoSweep(false);
                      setHalftonePhase(ph);
                    }}
                    className={`rounded border px-2 py-1 text-[11px] capitalize ${
                      halftonePhase === ph
                        ? "border-amber-studio bg-amber-dim text-amber-studio"
                        : "border-border bg-surface text-ink-2"
                    }`}
                  >
                    {ph}
                  </button>
                ))}
              </div>
              <a
                href={halftoneTargetUrl}
                download="nanobanana_render.png"
                className="inline-flex items-center gap-1 rounded border border-border bg-surface px-2.5 py-1 text-[11px] text-ink hover:border-amber-studio"
              >
                <Download className="w-3 h-3" /> Save PNG
              </a>
            </div>
          </div>

          <aside className="flex flex-col gap-2.5 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-5">
            <div className="font-mono text-xs uppercase tracking-wider text-ink-2">
              Nano Banana 3 Generation Studio
            </div>

            <div className="flex flex-wrap gap-1">
              {CREATIVE_PROMPTS.map((p, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => setNbPrompt(p)}
                  className="rounded border border-border bg-surface px-2 py-0.5 font-mono text-[10px] text-ink-2 hover:border-amber-studio hover:text-amber-studio"
                >
                  Preset {idx + 1}
                </button>
              ))}
            </div>

            <textarea
              rows={3}
              value={nbPrompt}
              onChange={(e) => setNbPrompt(e.target.value)}
              placeholder="Describe the scene, material, lighting, and camera lens..."
              className="w-full rounded-lg border border-border bg-surface p-2 text-xs text-ink"
            />

            <div className="grid grid-cols-3 gap-2">
              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[10px] text-ink-2">Aspect</span>
                <select
                  value={nbAspect}
                  onChange={(e) => setNbAspect(e.target.value as typeof nbAspect)}
                  className="rounded border border-border bg-surface px-2 py-1 text-xs text-ink"
                >
                  <option value="16:9">16:9</option>
                  <option value="1:1">1:1</option>
                  <option value="9:16">9:16</option>
                  <option value="4:3">4:3</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[10px] text-ink-2">Tier</span>
                <select
                  value={nbTier}
                  onChange={(e) => setNbTier(e.target.value as typeof nbTier)}
                  className="rounded border border-border bg-surface px-2 py-1 text-xs text-ink"
                >
                  <option value="1K">1K Fast</option>
                  <option value="2K">2K Sharp</option>
                  <option value="4K">4K Print</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[10px] text-ink-2">Alpha</span>
                <select
                  value={nbBg}
                  onChange={(e) => setNbBg(e.target.value as typeof nbBg)}
                  className="rounded border border-border bg-surface px-2 py-1 text-xs text-ink"
                >
                  <option value="opaque">Opaque Scene</option>
                  <option value="transparent">Transparent RGBA</option>
                </select>
              </label>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[10px] text-ink-2">API Surface</span>
                <select
                  value={nbSurface}
                  onChange={(e) => setNbSurface(e.target.value as typeof nbSurface)}
                  className="rounded border border-border bg-surface px-2 py-1 text-xs text-ink"
                >
                  <option value="generate_content">generateContent</option>
                  <option value="interactions">Interactions (RGBA/C2PA)</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[10px] text-ink-2">Task Mode</span>
                <select
                  value={nbTask}
                  onChange={(e) => setNbTask(e.target.value as typeof nbTask)}
                  className="rounded border border-border bg-surface px-2 py-1 text-xs text-ink"
                >
                  <option value="DEFAULT">Standard Render</option>
                  <option value="UPSCALE">Upscale Sharpness</option>
                  <option value="SVG_LAYERING">SVG Layering</option>
                </select>
              </label>
            </div>

            <div className="grid grid-cols-2 gap-2 border-t border-border-soft pt-2">
              <label className="flex flex-col gap-1 font-mono text-[10px] text-ink-2">
                <span>Dot Pitch: {fmtNum(dotPitch, locale)} px</span>
                <input type="range" min={6} max={24} value={dotPitch} onChange={(e) => setDotPitch(Number(e.target.value))} className="accent-amber-500" />
              </label>
              <label className="flex flex-col gap-1 font-mono text-[10px] text-ink-2">
                <span>Reveal: {fmtNum(manualReveal * 100, locale)}%</span>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.01}
                  value={manualReveal}
                  onChange={(e) => {
                    setAutoSweep(false);
                    setHalftonePhase("revealing");
                    setManualReveal(Number(e.target.value));
                  }}
                  className="accent-amber-500"
                />
              </label>
            </div>

            <button
              type="button"
              disabled={apiBusy}
              onClick={handleDispatchNanoCore}
              className="mt-1 inline-flex items-center justify-center gap-2 rounded-lg bg-amber-studio px-3 py-2.5 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
            >
              <Sparkles className="w-3.5 h-3.5" />
              Generate via Nano Banana 3
            </button>
          </aside>
        </div>
      )}

      {/* ================================================================= */}
      {/* TAB 4: @img1 + @img2 Multimodal YouTube Thumbnail Studio           */}
      {/* ================================================================= */}
      {activeTab === "thumbnail" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-4">
            <div className="grid grid-cols-2 gap-2">
              <label className="flex cursor-pointer flex-col gap-1 rounded-lg border border-border bg-surface p-2 hover:border-amber-studio">
                <span className="font-mono text-[10px] text-amber-studio">@img1 Style Ref</span>
                <img src={styleRefUrl} alt="@img1 style" className="h-16 w-full rounded object-cover" />
                <input type="file" accept="image/*" hidden onChange={handleThumbUpload("style")} />
              </label>
              <label className="flex cursor-pointer flex-col gap-1 rounded-lg border border-border bg-surface p-2 hover:border-amber-studio">
                <span className="font-mono text-[10px] text-amber-studio">@img2 Sketch</span>
                <img src={sketchUrl} alt="@img2 sketch" className="h-16 w-full rounded object-cover" />
                <input type="file" accept="image/*" hidden onChange={handleThumbUpload("sketch")} />
              </label>
            </div>

            <label className="flex flex-col gap-1 text-xs">
              <span className="font-mono text-[11px] text-ink-2">Video Title</span>
              <input
                type="text"
                value={thumbTitle}
                onChange={(e) => setThumbTitle(toLatinDigits(e.target.value))}
                className="rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-ink"
              />
            </label>

            <label className="flex flex-col gap-1 text-xs">
              <span className="font-mono text-[11px] text-ink-2">Lower-Third Hook Text</span>
              <input
                type="text"
                value={hookText}
                onChange={(e) => setHookText(toLatinDigits(e.target.value))}
                className="rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs font-semibold text-ink"
              />
            </label>

            <div className="grid grid-cols-2 gap-2">
              <label className="flex items-center justify-between rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs">
                <span className="font-mono text-[11px] text-ink-2">Underline</span>
                <input type="color" value={accentHex} onChange={(e) => setAccentHex(e.target.value)} className="h-5 w-7 bg-transparent" />
              </label>
              <label className="flex items-center justify-between rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs">
                <span className="font-mono text-[11px] text-ink-2">Variants</span>
                <input
                  type="number"
                  min={1}
                  max={4}
                  value={variantCount}
                  onChange={(e) => setVariantCount(Math.max(1, Math.min(4, Number(e.target.value) || 1)))}
                  className="w-10 bg-transparent text-right font-mono text-xs text-ink"
                />
              </label>
            </div>

            <label className="flex cursor-pointer items-center gap-2 text-xs text-ink-2">
              <input type="checkbox" checked={showSafeZones} onChange={(e) => setShowSafeZones(e.target.checked)} className="accent-amber-500" />
              <span>YouTube 1280x720 Safe-Zone + Timestamp Guard</span>
            </label>

            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                disabled={apiBusy}
                onClick={handleGenerateThumbnails}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-amber-studio px-3 py-2 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
              >
                <Sparkles className="w-3.5 h-3.5" /> Generate
              </button>
              <a
                href={activeThumb?.url || "#"}
                download={`thumbnail_1280x720_${projectId}.jpg`}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-2 font-mono text-xs text-ink hover:border-amber-studio"
              >
                <Download className="w-3.5 h-3.5" /> JPEG &lt;2MB
              </a>
            </div>
          </aside>

          <div className="flex flex-col gap-3 lg:col-span-8">
            <div className="relative aspect-video w-full overflow-hidden rounded-lg border border-border bg-[#0a0a0c]">
              <img src={activeThumb?.url} alt="Generated YouTube thumbnail" className="h-full w-full object-cover" />
              {showSafeZones && (
                <svg viewBox="0 0 1280 720" className="pointer-events-none absolute inset-0 h-full w-full">
                  <rect x="64" y="36" width="1152" height="648" fill="none" stroke="#00FF88" strokeWidth="3" strokeDasharray="12 8" />
                  <text x="76" y="60" fill="#00FF88" fontSize="16" fontWeight="700" fontFamily="monospace">
                    SAFE TITLE ZONE (5% MARGIN · 1152x648)
                  </text>
                  <rect x="1075" y="605" width="195" height="105" fill="rgba(255,45,45,0.35)" stroke="#FF3333" strokeWidth="3" />
                  <text x="1172" y="662" textAnchor="middle" fill="#ffffff" fontSize="17" fontWeight="700" fontFamily="monospace">
                    YT 14:28 BADGE
                  </text>
                </svg>
              )}
            </div>

            {thumbVariants.length > 0 && (
              <div className="grid grid-cols-4 gap-2">
                {thumbVariants.map((v, idx) => (
                  <button
                    key={`${v.url}-${idx}`}
                    type="button"
                    onClick={() => setSelectedThumbIdx(idx)}
                    className={`flex flex-col gap-1 rounded-lg border p-1.5 text-left ${
                      selectedThumbIdx === idx
                        ? "border-amber-studio bg-amber-dim"
                        : "border-border bg-surface-2 hover:border-border-soft"
                    }`}
                  >
                    <img src={v.url} alt={`Variant ${idx + 1}`} className="aspect-video w-full rounded object-cover" />
                    <div className="flex justify-between font-mono text-[10px] text-ink-2">
                      <span>Variant #{idx + 1}</span>
                      <span>{v.bytes ? `${Math.round(v.bytes / 1024)} KB` : `Q${v.quality ?? 94}`}</span>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

export default NanoBananaLab;
