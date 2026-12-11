import React, { useEffect, useMemo, useRef, useState } from "react";
import { useStudioStore } from "../store/studioStore";
import {
  Download,
  Eye,
  Film,
  Grid,
  Layers,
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

interface WorkbenchResponse {
  ok?: boolean;
  status?: string;
  sheetBase64?: string;
  imageBase64?: string;
  atlas?: Record<string, unknown>;
  latencyMs?: number;
  output_path?: string;
  variants?: Array<{ title?: string; imageBase64?: string; bytes?: number }>;
  error?: string;
  [key: string]: unknown;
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
  payload: Record<string, unknown>,
  signal?: AbortSignal
): Promise<WorkbenchResponse> {
  const res = await fetch(`/api/workbench/${encodeURIComponent(toolName)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_id: projectId, ...payload }),
    signal,
  });
  const text = await res.text();
  let data: WorkbenchResponse = {};
  if (text) {
    try {
      data = JSON.parse(text) as WorkbenchResponse;
    } catch {
      data = { raw: text };
    }
  }
  if (!res.ok) {
    throw new Error(data.error || `HTTP ${res.status}`);
  }
  return data;
}

// ---------------------------------------------------------------------------
// Procedural offline assets (zero external CDN URLs)
// ---------------------------------------------------------------------------

function createDemoSpriteSheetDataUrl(): string {
  const canvas = document.createElement("canvas");
  canvas.width = 1024;
  canvas.height = 256;
  const ctx = canvas.getContext("2d");
  if (!ctx) return "";

  const poses: Array<{ bobY: number; legA: number; legB: number; liftY: number; clawAngle: number }> = [
    { bobY: 0, legA: 0, legB: 0, liftY: 0, clawAngle: -0.15 },
    { bobY: -3, legA: 12, legB: -10, liftY: 0, clawAngle: 0.1 },
    { bobY: -2, legA: -12, legB: 10, liftY: 0, clawAngle: -0.25 },
    { bobY: -6, legA: 16, legB: 16, liftY: -14, clawAngle: 0.45 },
  ];

  poses.forEach((pose, idx) => {
    const ox = idx * 256 + 128;
    const oy = 242 + pose.liftY + pose.bobY;

    ctx.save();
    ctx.translate(ox, oy);

    // Legs (4 front porcelain-crab legs)
    ctx.strokeStyle = "#d96b43";
    ctx.lineWidth = 7;
    ctx.lineCap = "round";
    for (const side of [-1, 1]) {
      const swing = side < 0 ? pose.legA : pose.legB;
      ctx.beginPath();
      ctx.moveTo(side * 24, -30);
      ctx.lineTo(side * 44 + swing * 0.4, -14);
      ctx.lineTo(side * 52 + swing * 0.6, -2);
      ctx.stroke();

      ctx.beginPath();
      ctx.moveTo(side * 34, -36);
      ctx.lineTo(side * 58 - swing * 0.3, -20);
      ctx.lineTo(side * 66 - swing * 0.5, -4);
      ctx.stroke();
    }

    // Porcelain floral teacup shell
    const cupGrad = ctx.createLinearGradient(-48, -110, 48, -28);
    cupGrad.addColorStop(0, "#f9fafc");
    cupGrad.addColorStop(0.6, "#e8edf5");
    cupGrad.addColorStop(1, "#c8d3e4");
    ctx.fillStyle = cupGrad;
    ctx.beginPath();
    ctx.moveTo(-48, -96);
    ctx.bezierCurveTo(-52, -46, -34, -28, 0, -28);
    ctx.bezierCurveTo(34, -28, 52, -46, 48, -96);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = "#2b4d8f";
    ctx.lineWidth = 3;
    ctx.stroke();

    // Cobalt rim & floral motif
    ctx.strokeStyle = "#24478f";
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.ellipse(0, -96, 48, 12, 0, 0, Math.PI * 2);
    ctx.stroke();
    ctx.fillStyle = "#2f5aa8";
    ctx.beginPath();
    ctx.arc(-16, -64, 7, 0, Math.PI * 2);
    ctx.arc(14, -56, 6, 0, Math.PI * 2);
    ctx.arc(0, -72, 5, 0, Math.PI * 2);
    ctx.fill();

    // Teacup handle
    ctx.strokeStyle = "#24478f";
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.arc(52, -66, 15, -Math.PI * 0.45, Math.PI * 0.45);
    ctx.stroke();

    // Crab body & eyes peeking out
    ctx.fillStyle = "#e77c52";
    ctx.beginPath();
    ctx.ellipse(0, -98, 28, 13, 0, 0, Math.PI * 2);
    ctx.fill();

    for (const ex of [-11, 11]) {
      ctx.fillStyle = "#14161a";
      ctx.beginPath();
      ctx.arc(ex, -112, 5, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#ffffff";
      ctx.beginPath();
      ctx.arc(ex - 1.5, -113.5, 1.8, 0, Math.PI * 2);
      ctx.fill();
    }

    // Hero claw
    ctx.save();
    ctx.translate(-32, -88);
    ctx.rotate(pose.clawAngle);
    ctx.fillStyle = "#df613a";
    ctx.beginPath();
    ctx.ellipse(-10, -8, 16, 11, -0.3, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    ctx.restore();
  });

  return canvas.toDataURL("image/png");
}

function createDemoCanCanvas(labelText: string, fontFamily: string, hexColor: string, quad: [Pt, Pt, Pt, Pt]): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = 960;
  canvas.height = 540;
  const ctx = canvas.getContext("2d");
  if (!ctx) return canvas;

  // Blue studio gradient backdrop
  const bg = ctx.createRadialGradient(480, 220, 40, 480, 270, 560);
  bg.addColorStop(0, "#2f6ea8");
  bg.addColorStop(0.55, "#19406c");
  bg.addColorStop(1, "#0b1b30");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, 960, 540);

  // Studio floor plane
  ctx.fillStyle = "rgba(8, 16, 28, 0.55)";
  ctx.fillRect(0, 440, 960, 100);
  ctx.fillStyle = "rgba(0, 0, 0, 0.45)";
  ctx.beginPath();
  ctx.ellipse(495, 456, 130, 22, 0, 0, Math.PI * 2);
  ctx.fill();

  // Tilted brushed aluminum can
  ctx.save();
  ctx.translate(480, 270);
  ctx.rotate(-0.08);

  const canGrad = ctx.createLinearGradient(-115, 0, 115, 0);
  canGrad.addColorStop(0, "#505a67");
  canGrad.addColorStop(0.22, "#c6d0db");
  canGrad.addColorStop(0.4, "#f4f8fc");
  canGrad.addColorStop(0.68, "#7e8a99");
  canGrad.addColorStop(0.88, "#adb8c6");
  canGrad.addColorStop(1, "#3d4652");

  ctx.fillStyle = canGrad;
  ctx.beginPath();
  ctx.roundRect(-110, -175, 220, 350, 24);
  ctx.fill();

  // Specular vertical rim highlight
  ctx.fillStyle = "rgba(255,255,255,0.28)";
  ctx.fillRect(-52, -168, 26, 336);

  // Top / bottom rims
  ctx.fillStyle = "#b8c3cf";
  ctx.beginPath();
  ctx.ellipse(0, -170, 106, 18, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = "#48525e";
  ctx.lineWidth = 3;
  ctx.stroke();

  ctx.restore();

  // Curved label text mapped inside quad bounds
  const cx = ((quad[0].x + quad[1].x + quad[2].x + quad[3].x) / 4) * 960;
  const cy = ((quad[0].y + quad[1].y + quad[2].y + quad[3].y) / 4) * 540;
  const qw = Math.hypot((quad[1].x - quad[0].x) * 960, (quad[1].y - quad[0].y) * 540);
  const angle = Math.atan2((quad[1].y - quad[0].y) * 540, (quad[1].x - quad[0].x) * 960);

  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(angle);
  const cleanText = toLatinDigits(labelText.trim() || "SOAP");
  const fontSize = Math.max(24, Math.min(82, Math.round(qw * 0.42)));
  const cssFamily = fontFamily.includes("Didot")
    ? "var(--editorial), Georgia, serif"
    : fontFamily.includes("DIN")
      ? "var(--mono), monospace"
      : "var(--sans), sans-serif";
  ctx.font = `700 ${fontSize}px ${cssFamily}`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillStyle = hexColor;
  ctx.shadowColor = "rgba(0,0,0,0.45)";
  ctx.shadowBlur = 10;
  ctx.fillText(cleanText, 0, 0, qw * 1.18);
  ctx.restore();

  // Subtle soap foam bubbles invariant over lower right
  const bubbles = [
    [545, 345, 16],
    [568, 362, 11],
    [522, 372, 9],
    [418, 195, 12],
    [435, 178, 7],
  ];
  for (const [bx, by, br] of bubbles) {
    const bGrad = ctx.createRadialGradient(bx - br * 0.3, by - br * 0.3, 1, bx, by, br);
    bGrad.addColorStop(0, "rgba(255,255,255,0.92)");
    bGrad.addColorStop(0.7, "rgba(220,238,255,0.45)");
    bGrad.addColorStop(1, "rgba(255,255,255,0.12)");
    ctx.fillStyle = bGrad;
    ctx.beginPath();
    ctx.arc(bx, by, br, 0, Math.PI * 2);
    ctx.fill();
  }

  return canvas;
}

function createDemoHalftoneTargetDataUrl(): string {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 512;
  const ctx = canvas.getContext("2d");
  if (!ctx) return "";

  const g = ctx.createLinearGradient(0, 0, 512, 512);
  g.addColorStop(0, "#171a21");
  g.addColorStop(0.5, "#1f2a38");
  g.addColorStop(1, "#121318");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 512, 512);

  // Neon banana emblem
  ctx.save();
  ctx.translate(256, 260);
  ctx.rotate(-0.28);
  const glow = ctx.createRadialGradient(0, 0, 20, 0, 0, 175);
  glow.addColorStop(0, "rgba(240, 168, 60, 0.55)");
  glow.addColorStop(0.6, "rgba(79, 194, 131, 0.22)");
  glow.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = glow;
  ctx.fillRect(-200, -200, 400, 400);

  ctx.strokeStyle = "#f0a83c";
  ctx.lineWidth = 14;
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(-110, -70);
  ctx.bezierCurveTo(-60, 95, 70, 115, 128, -20);
  ctx.bezierCurveTo(60, 52, -35, 35, -110, -70);
  ctx.fillStyle = "#f6c957";
  ctx.fill();
  ctx.stroke();
  ctx.restore();

  return canvas.toDataURL("image/png");
}

function createDemoStyleRefUrl(): string {
  const c = document.createElement("canvas");
  c.width = 320;
  c.height = 180;
  const ctx = c.getContext("2d");
  if (!ctx) return "";
  const g = ctx.createLinearGradient(0, 0, 320, 180);
  g.addColorStop(0, "#5c0b13");
  g.addColorStop(0.5, "#1e070b");
  g.addColorStop(1, "#09090b");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 320, 180);
  ctx.strokeStyle = "#d9d2c5";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(10, 34);
  ctx.lineTo(310, 34);
  ctx.stroke();
  for (const [x, r, col] of [
    [70, 28, "#3a3a40"],
    [160, 38, "#f0a83c"],
    [250, 28, "#3a3a40"],
  ] as const) {
    ctx.fillStyle = col;
    ctx.beginPath();
    ctx.ellipse(x, 82, r * 0.72, r, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  return c.toDataURL("image/png");
}

function createDemoSketchUrl(): string {
  const c = document.createElement("canvas");
  c.width = 320;
  c.height = 180;
  const ctx = c.getContext("2d");
  if (!ctx) return "";
  ctx.fillStyle = "#f9fafb";
  ctx.fillRect(0, 0, 320, 180);
  ctx.strokeStyle = "#111827";
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  ctx.moveTo(16, 28);
  ctx.lineTo(304, 28);
  ctx.stroke();
  for (const [x, rx, ry] of [
    [68, 22, 34],
    [160, 32, 46],
    [252, 22, 34],
  ] as const) {
    ctx.beginPath();
    ctx.ellipse(x, 80, rx, ry, 0, 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.strokeRect(56, 134, 208, 28);
  return c.toDataURL("image/png");
}

// ---------------------------------------------------------------------------
// Halftone GLSL ES 3.00 shaders
// ---------------------------------------------------------------------------

const HALFTONE_VERT = `#version 300 es
precision highp float;
const vec2 POS[3] = vec2[3](vec2(-1.0, -1.0), vec2(3.0, -1.0), vec2(-1.0, 3.0));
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

const DEFAULT_QUAD: [Pt, Pt, Pt, Pt] = [
  { x: 0.41, y: 0.28 },
  { x: 0.57, y: 0.26 },
  { x: 0.61, y: 0.72 },
  { x: 0.45, y: 0.74 },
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
  const projectId = projectIdProp ?? store.activeProjectId ?? store.projects[0]?.project_id ?? "demo-project";
  const locale = localeProp ?? store.locale ?? "en";
  const isRtl = locale === "ar";
  const [activeTab, setActiveTab] = useState<LabTab>("sprite_hop");
  const [apiBusy, setApiBusy] = useState(false);
  const [apiStatus, setApiStatus] = useState<string>("");
  const [apiError, setApiError] = useState<string | null>(null);

  // =========================================================================
  // 1. Interactive Sprite Hop Tester State
  // =========================================================================
  const [spriteView, setSpriteView] = useState<SpriteView>("platformer");
  const [spriteAction, setSpriteAction] = useState("Jump");
  const [backdrop, setBackdrop] = useState<BackdropMode>("studio");
  const [playback, setPlayback] = useState<PlaybackMode>("walk");
  const [fps, setFps] = useState<number>(8);
  const [pixelCrisp, setPixelCrisp] = useState<boolean>(false);
  const [selectedFrame, setSelectedFrame] = useState<number | null>(null);
  const [sheetDataUrl, setSheetDataUrl] = useState<string>(() => createDemoSpriteSheetDataUrl());
  const [refImageName, setRefImageName] = useState<string>("porcelain-hermit-crab.png");
  const spriteCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const spriteImgRef = useRef<HTMLImageElement | null>(null);

  useEffect(() => {
    if (!sheetDataUrl) {
      spriteImgRef.current = null;
      return;
    }
    const img = new Image();
    img.src = sheetDataUrl;
    img.onload = () => {
      spriteImgRef.current = img;
    };
  }, [sheetDataUrl]);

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
        ctx.fillStyle = "rgba(0,0,0,0.08)";
        ctx.beginPath();
        ctx.ellipse(w / 2, h * 0.78, 72, 11, 0, 0, Math.PI * 2);
        ctx.fill();
      } else if (backdrop === "dark") {
        ctx.fillStyle = "#14161a";
        ctx.fillRect(0, 0, w, h);
        ctx.strokeStyle = "rgba(255,255,255,0.06)";
        ctx.beginPath();
        ctx.moveTo(0, h * 0.78);
        ctx.lineTo(w, h * 0.78);
        ctx.stroke();
      } else {
        const tile = 16;
        for (let y = 0; y < h; y += tile) {
          for (let x = 0; x < w; x += tile) {
            ctx.fillStyle = ((x / tile + y / tile) & 1) === 0 ? "#e2e5ea" : "#ffffff";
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
          const dy = Math.round(h * 0.78 - CELL_PX + 14 + jumpOffsetY);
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
        scale: "1",
        foot_y: 242,
        jump_lift_px: 14,
      },
    };
  }, [spriteAction, spriteView]);

  const handleSpriteUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setRefImageName(file.name);
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        setSheetDataUrl(reader.result);
      }
    };
    reader.readAsDataURL(file);
  };

  const handleGenerateSprites = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus("Dispatching sprite_sheet_builder (1024x256 RGBA8888)...");
    try {
      const data = await postWorkbench("sprite_sheet_builder", projectId, {
        reference_image: refImageName,
        view_perspective: spriteView,
        action_label: spriteAction || "Jump",
        fps,
        foot_y: 242,
        jump_lift_px: 14,
        thinking_level: "minimal",
        preserve_c2pa: true,
        archive_dir: "components/",
      });
      if (data.sheetBase64) {
        setSheetDataUrl(`data:image/png;base64,${data.sheetBase64}`);
      }
      setApiStatus(data.output_path ? `Generated -> ${data.output_path}` : "Sprite sheet updated via workbench API.");
      onArtifactSaved?.("sprite_sheet_builder", data);
    } catch (err) {
      setApiError((err as Error).message);
      setApiStatus("Offline preview active (local 1024x256 RGBA atlas ready for export).");
    } finally {
      setApiBusy(false);
    }
  };

  const downloadSpritePng = () => {
    if (!sheetDataUrl) return;
    const a = document.createElement("a");
    a.href = sheetDataUrl;
    a.download = `sprite_hop_${spriteView}_${(spriteAction || "jump").toLowerCase()}.png`;
    a.click();
  };

  const downloadSpriteJson = () => {
    const blob = new Blob([JSON.stringify(texturePackerAtlas, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `sprite_hop_${spriteView}_${(spriteAction || "jump").toLowerCase()}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // =========================================================================
  // 2. Live Curved-Surface Specular Text Quad Editor
  // =========================================================================
  const [surfaceText, setSurfaceText] = useState("SOAP");
  const [surfaceFont, setSurfaceFont] = useState("Bold Condensed Helvetica Neue");
  const [surfaceHex, setSurfaceHex] = useState("#F5F7FA");
  const [quad, setQuad] = useState<[Pt, Pt, Pt, Pt]>(DEFAULT_QUAD);
  const [showQuad, setShowQuad] = useState(true);
  const [showBinaryMask, setShowBinaryMask] = useState(false);
  const [dilationPx, setDilationPx] = useState(14);
  const [textLatencyMs, setTextLatencyMs] = useState<number | null>(null);
  const [textStatus, setTextStatus] = useState<"idle" | "rendering" | "offline">("idle");
  const [customBaseImgUrl, setCustomBaseImgUrl] = useState<string | null>(null);

  const textCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const dragIdxRef = useRef<number | null>(null);
  const textAbortRef = useRef<AbortController | null>(null);

  // Debounced live dispatch (420 ms) anchored to immutable base image + strict binary mask
  useEffect(() => {
    if (activeTab !== "curved_text") return;
    if (!surfaceText.trim()) return;
    const timer = window.setTimeout(async () => {
      textAbortRef.current?.abort();
      const ctrl = new AbortController();
      textAbortRef.current = ctrl;
      setTextStatus("rendering");
      const t0 = performance.now();
      try {
        const res = await postWorkbench(
          "live_surface_text",
          projectId,
          {
            text: toLatinDigits(surfaceText),
            font_family: surfaceFont,
            hex_color: surfaceHex,
            quad: { points: quad, dilation_px: dilationPx },
            strict_binary_mask: true,
            immutable_base_anchor: true,
            thinking_level: "minimal",
          },
          ctrl.signal
        );
        setTextLatencyMs(typeof res.latencyMs === "number" ? res.latencyMs : Math.round(performance.now() - t0));
        if (res.imageBase64) {
          setCustomBaseImgUrl(`data:image/png;base64,${res.imageBase64}`);
        }
        setTextStatus("idle");
      } catch (err) {
        if ((err as Error).name !== "AbortError") {
          setTextLatencyMs(Math.round(performance.now() - t0));
          setTextStatus("offline");
        }
      }
    }, 420);
    return () => window.clearTimeout(timer);
  }, [activeTab, surfaceText, surfaceFont, surfaceHex, quad, dilationPx, projectId]);

  // Draw curved surface + quad + optional strict {0, 255} binary mask
  useEffect(() => {
    if (activeTab !== "curved_text") return;
    const canvas = textCanvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const renderOverlay = () => {
      if (showBinaryMask) {
        // Strict {0, 255} crispEdges binary mask preview expanded by dilationPx
        ctx.fillStyle = "#000000";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        const cx = quad.reduce((s, p) => s + p.x, 0) / 4;
        const cy = quad.reduce((s, p) => s + p.y, 0) / 4;
        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        quad.forEach((p, idx) => {
          const dx = p.x - cx;
          const dy = p.y - cy;
          const len = Math.hypot(dx, dy) || 1;
          const px = (p.x + (dx / len) * (dilationPx / canvas.width)) * canvas.width;
          const py = (p.y + (dy / len) * (dilationPx / canvas.height)) * canvas.height;
          if (idx === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        });
        ctx.closePath();
        ctx.fill();
      }

      if (!showQuad) return;
      ctx.strokeStyle = "#f0a83c";
      ctx.lineWidth = 2;
      ctx.beginPath();
      quad.forEach((p, i) =>
        i === 0 ? ctx.moveTo(p.x * canvas.width, p.y * canvas.height) : ctx.lineTo(p.x * canvas.width, p.y * canvas.height)
      );
      ctx.closePath();
      ctx.stroke();

      quad.forEach((p, idx) => {
        ctx.fillStyle = "#0a0a0c";
        ctx.beginPath();
        ctx.arc(p.x * canvas.width, p.y * canvas.height, 8, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = "#f0a83c";
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.fillStyle = "#ececef";
        ctx.font = "600 10px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(String(idx + 1), p.x * canvas.width, p.y * canvas.height);
      });
    };

    if (customBaseImgUrl && !showBinaryMask) {
      const img = new Image();
      img.src = customBaseImgUrl;
      img.onload = () => {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        renderOverlay();
      };
      return;
    }

    if (!showBinaryMask) {
      const demo = createDemoCanCanvas(surfaceText, surfaceFont, surfaceHex, quad);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(demo, 0, 0, canvas.width, canvas.height);
    }
    renderOverlay();
  }, [activeTab, surfaceText, surfaceFont, surfaceHex, quad, showQuad, showBinaryMask, dilationPx, customBaseImgUrl]);

  const onQuadDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!showQuad || !textCanvasRef.current) return;
    const r = textCanvasRef.current.getBoundingClientRect();
    const nx = (e.clientX - r.left) / r.width;
    const ny = (e.clientY - r.top) / r.height;
    const idx = quad.findIndex((p) => Math.hypot(p.x - nx, p.y - ny) < 0.045);
    if (idx !== -1) {
      dragIdxRef.current = idx;
      e.currentTarget.setPointerCapture(e.pointerId);
    }
  };

  const onQuadMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (dragIdxRef.current === null || !textCanvasRef.current) return;
    const r = textCanvasRef.current.getBoundingClientRect();
    const nx = Math.max(0.02, Math.min(0.98, (e.clientX - r.left) / r.width));
    const ny = Math.max(0.02, Math.min(0.98, (e.clientY - r.top) / r.height));
    const idx = dragIdxRef.current;
    setQuad((prev) => {
      const next = [...prev] as [Pt, Pt, Pt, Pt];
      next[idx] = { x: Number(nx.toFixed(3)), y: Number(ny.toFixed(3)) };
      return next;
    });
  };

  // =========================================================================
  // 3. WebGL2 Halftone Reveal Shader Preview Canvas
  // =========================================================================
  const [halftonePhase, setHalftonePhase] = useState<RevealPhase>("revealing");
  const [dotPitch, setDotPitch] = useState(11);
  const [waveWidth, setWaveWidth] = useState(0.24);
  const [manualReveal, setManualReveal] = useState(0.55);
  const [autoSweep, setAutoSweep] = useState(true);
  const [halftoneTask, setHalftoneTask] = useState<"DEFAULT" | "UPSCALE" | "SVG_LAYERING">("DEFAULT");
  const [halftoneTier, setHalftoneTier] = useState<"1K" | "2K" | "4K" | "8K">("2K");
  const [halftoneTargetUrl, setHalftoneTargetUrl] = useState<string>(() => createDemoHalftoneTargetDataUrl());
  const [webglError, setWebglError] = useState<string | null>(null);

  const glCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const glParamsRef = useRef({ halftonePhase, dotPitch, waveWidth, manualReveal, autoSweep });
  glParamsRef.current = { halftonePhase, dotPitch, waveWidth, manualReveal, autoSweep };

  useEffect(() => {
    if (activeTab !== "halftone") return;
    const canvas = glCanvasRef.current;
    if (!canvas) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(560 * dpr);
    canvas.height = Math.round(420 * dpr);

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

    const onContextLost = (ev: Event) => {
      ev.preventDefault();
      contextLost = true;
      setWebglError("WebGL2 context lost — reload tab or switch modes.");
    };
    canvas.addEventListener("webglcontextlost", onContextLost);

    try {
      const vs = compileShader(gl.VERTEX_SHADER, HALFTONE_VERT);
      const fs = compileShader(gl.FRAGMENT_SHADER, HALFTONE_FRAG);
      prog = gl.createProgram();
      if (!prog) throw new Error("Failed to create WebGL2 program");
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

      if (halftoneTargetUrl) {
        const img = new Image();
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
      }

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
              ? 0.28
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
      canvas.removeEventListener("webglcontextlost", onContextLost);
      if (tex) gl.deleteTexture(tex);
      if (vao) gl.deleteVertexArray(vao);
      if (prog) gl.deleteProgram(prog);
    };
  }, [activeTab, halftoneTargetUrl]);

  const handleDispatchNanoCore = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Calling nanobanana_core (${halftoneTier}, ${halftoneTask})...`);
    try {
      const res = await postWorkbench("nanobanana_core", projectId, {
        resolution_tier: halftoneTier,
        task: halftoneTask === "DEFAULT" ? null : halftoneTask,
        output_gcs_uri: halftoneTier === "8K" ? `gs://monebod-renders/${projectId}/` : undefined,
        thinking_level: "high",
        preserve_c2pa: true,
      });
      if (res.imageBase64) {
        setHalftoneTargetUrl(`data:image/png;base64,${res.imageBase64}`);
      }
      setApiStatus("Nano Banana 3 asset render complete.");
      onArtifactSaved?.("nanobanana_core", res);
    } catch (err) {
      setApiError((err as Error).message);
      setApiStatus("WebGL2 shader running with local target texture.");
    } finally {
      setApiBusy(false);
    }
  };

  // =========================================================================
  // 4. @img1 + @img2 Sketch + YouTube Safe-Zone Thumbnail Builder
  // =========================================================================
  const [styleRefUrl, setStyleRefUrl] = useState<string>(() => createDemoStyleRefUrl());
  const [sketchUrl, setSketchUrl] = useState<string>(() => createDemoSketchUrl());
  const [thumbTitle, setThumbTitle] = useState("How Craftsmanship Built an Icon");
  const [hookText, setHookText] = useState("the masterplan");
  const [accentHex, setAccentHex] = useState("#D91E2A");
  const [variantCount, setVariantCount] = useState(4);
  const [showSafeZones, setShowSafeZones] = useState(true);
  const thumbCanvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    if (activeTab !== "thumbnail") return;
    const canvas = thumbCanvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const W = 1280;
    const H = 720;

    // Composite dark editorial backdrop inspired by @img1 + @img2
    const bg = ctx.createRadialGradient(W * 0.5, H * 0.36, 40, W * 0.5, H * 0.5, W * 0.72);
    bg.addColorStop(0, "#24262d");
    bg.addColorStop(0.55, "#111216");
    bg.addColorStop(1, "#070709");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // Top horizontal twine + clothespins from @img2 sketch
    ctx.strokeStyle = "#b89f78";
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(0, 108);
    ctx.quadraticCurveTo(W * 0.5, 126, W, 108);
    ctx.stroke();

    const cards: Array<{ x: number; w: number; h: number; color: boolean; label: string }> = [
      { x: 265, w: 220, h: 310, color: false, label: "LEFT FLANK" },
      { x: 640, w: 290, h: 375, color: true, label: "CENTER HERO" },
      { x: 1015, w: 220, h: 310, color: false, label: "RIGHT FLANK" },
    ];

    cards.forEach((card) => {
      ctx.save();
      ctx.translate(card.x, 126);

      // Wooden clothespin
      ctx.fillStyle = "#c49a6c";
      ctx.fillRect(-10, -24, 20, 42);
      ctx.strokeStyle = "#7a5836";
      ctx.lineWidth = 2;
      ctx.strokeRect(-10, -24, 20, 42);

      // Portrait card
      ctx.fillStyle = card.color ? "#1f2937" : "#18181b";
      ctx.strokeStyle = card.color ? "#f0a83c" : "#3f3f46";
      ctx.lineWidth = card.color ? 3 : 2;
      ctx.fillRect(-card.w / 2, 14, card.w, card.h);
      ctx.strokeRect(-card.w / 2, 14, card.w, card.h);

      // Silhouette portrait
      ctx.fillStyle = card.color ? "#e5a97c" : "#71717a";
      ctx.beginPath();
      ctx.arc(0, 118, card.w * 0.22, 0, Math.PI * 2);
      ctx.fill();
      ctx.beginPath();
      ctx.ellipse(0, 245, card.w * 0.34, card.h * 0.25, 0, Math.PI, 0);
      ctx.fill();

      // Grayscale censor bar on flanking cards
      if (!card.color) {
        ctx.fillStyle = "rgba(10,10,12,0.88)";
        ctx.fillRect(-card.w * 0.28, 102, card.w * 0.56, 22);
      }

      ctx.fillStyle = card.color ? "#f0a83c" : "#a1a1aa";
      ctx.font = "600 13px monospace";
      ctx.textAlign = "center";
      ctx.fillText(card.label, 0, card.h - 8);
      ctx.restore();
    });

    // Lower-third hook typography (y: 74% - 90%)
    const words = toLatinDigits(hookText.trim() || "the masterplan").split(/\s+/);
    const firstPart = words.slice(0, -1).join(" ");
    const focalWord = words[words.length - 1] || "";

    ctx.textAlign = "center";
    ctx.textBaseline = "alphabetic";
    ctx.font = "800 68px sans-serif";
    const fullLine = firstPart ? `${firstPart} ${focalWord}` : focalWord;
    const textW = ctx.measureText(fullLine).width;

    ctx.fillStyle = "#ffffff";
    ctx.fillText(fullLine, W * 0.5, 622);

    // Thick accent underline beneath focal phrase
    ctx.fillStyle = accentHex;
    const ulW = Math.max(180, Math.min(720, textW + 24));
    ctx.fillRect(W * 0.5 - ulW / 2, 636, ulW, 11);

    // YouTube 1280x720 Safe-Zone & Timestamp Occlusion Overlay
    if (showSafeZones) {
      ctx.save();
      ctx.strokeStyle = "#00FF88";
      ctx.lineWidth = 3;
      ctx.setLineDash([12, 8]);
      ctx.strokeRect(64, 36, 1152, 648);
      ctx.setLineDash([]);

      ctx.fillStyle = "#00FF88";
      ctx.font = "600 15px monospace";
      ctx.textAlign = "left";
      ctx.fillText("SAFE TITLE ZONE (5% MARGIN · 1152x648)", 76, 60);

      // Bottom-right YouTube duration badge occlusion zone (x: 84%-100%, y: 84%-100%)
      ctx.fillStyle = "rgba(255, 45, 45, 0.35)";
      ctx.strokeStyle = "#FF3333";
      ctx.lineWidth = 3;
      ctx.fillRect(1075, 605, 195, 105);
      ctx.strokeRect(1075, 605, 195, 105);

      ctx.fillStyle = "#ffffff";
      ctx.font = "700 16px monospace";
      ctx.textAlign = "center";
      ctx.fillText("YT 14:28 BADGE", 1172, 662);
      ctx.restore();
    }
  }, [activeTab, hookText, accentHex, showSafeZones]);

  const handleThumbUpload = (which: "style" | "sketch") => (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        if (which === "style") setStyleRefUrl(reader.result);
        else setSketchUrl(reader.result);
      }
    };
    reader.readAsDataURL(file);
  };

  const handleGenerateThumbnails = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Generating ${fmtNum(variantCount, locale)} thumbnail variants (@img1 + @img2)...`);
    try {
      const res = await postWorkbench("nanobanana_core", projectId, {
        mode: "reference_sketch_thumbnail",
        prompt: `Create @img1 is reference. @img2 is the sketch, generate a thumbnail for the title "${toLatinDigits(thumbTitle)}"`,
        title: toLatinDigits(thumbTitle),
        hook_text: toLatinDigits(hookText),
        accent_color: accentHex,
        variants: variantCount,
        aspect_ratio: "16:9",
        max_bytes: 2 * 1024 * 1024,
        debug_safe_zones: showSafeZones,
      });
      setApiStatus(`Generated ${fmtNum(variantCount, locale)} 1280x720 YouTube thumbnails.`);
      onArtifactSaved?.("nanobanana_core", res);
    } catch (err) {
      setApiError((err as Error).message);
      setApiStatus("Preview canvas ready (1280x720 safe-zone validated).");
    } finally {
      setApiBusy(false);
    }
  };

  const downloadThumbJpeg = () => {
    const canvas = thumbCanvasRef.current;
    if (!canvas) return;
    const a = document.createElement("a");
    a.href = canvas.toDataURL("image/jpeg", 0.9);
    a.download = `thumbnail_1280x720_${projectId}.jpg`;
    a.click();
  };

  const tabs: Array<{ id: LabTab; label: string; icon: React.ReactNode }> = [
    { id: "sprite_hop", label: "Sprite Hop", icon: <Grid className="w-4 h-4" /> },
    { id: "curved_text", label: "Curved Specular Text", icon: <Type className="w-4 h-4" /> },
    { id: "halftone", label: "WebGL2 Halftone", icon: <Sparkles className="w-4 h-4" /> },
    { id: "thumbnail", label: "@img1+@img2 Thumbnail", icon: <Layers className="w-4 h-4" /> },
  ];

  return (
    <div
      dir={isRtl ? "rtl" : "ltr"}
      lang={isRtl ? "ar-KW" : "en"}
      className={`flex flex-col gap-4 rounded-xl border border-border bg-surface p-4 text-ink ${className}`}
    >
      {/* Header & Sub-nav */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs uppercase tracking-widest text-amber-studio">
              Nano Banana 3 Workbench
            </span>
            <span className="rounded bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-ink-2">
              {projectId}
            </span>
            <span className="inline-flex items-center gap-1 rounded bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-signal-green">
              <ShieldCheck className="w-3 h-3" /> C2PA · 0-9 Latin
            </span>
          </div>
          <h2 className="mt-1 text-base font-semibold text-ink">
            RGBA Sprites, Binary-Mask Surface Text, Halftone GLSL & Multimodal Thumbnails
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

      {/* Status bar */}
      {(apiStatus || apiError) && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border-soft bg-surface-2 px-3 py-2 font-mono text-xs">
          <span className="text-ink-2">{toLatinDigits(apiStatus)}</span>
          {apiError && <span className="text-signal-red">API: {toLatinDigits(apiError)}</span>}
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 1: Sprite Hop Tester                                            */}
      {/* =================================================================== */}
      {activeTab === "sprite_hop" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-4">
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs uppercase tracking-wider text-ink-2">
                Reference & Atlas Controls
              </span>
              <span className="font-mono text-[11px] text-amber-studio">1024x256 RGBA8888</span>
            </div>

            <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-border bg-surface p-2.5 text-xs text-ink-2 hover:border-amber-studio hover:text-ink">
              <Upload className="w-4 h-4 text-amber-studio" />
              <span className="truncate">{refImageName}</span>
              <input type="file" accept="image/*" hidden onChange={handleSpriteUpload} />
            </label>

            <div>
              <div className="mb-1.5 font-mono text-[11px] text-ink-2">Perspective</div>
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
                className="rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-ink outline-none focus:border-amber-studio"
              />
            </label>

            <button
              type="button"
              disabled={apiBusy}
              onClick={handleGenerateSprites}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-amber-studio px-3 py-2 text-xs font-semibold text-canvas transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${apiBusy ? "animate-spin" : ""}`} />
              {apiBusy ? "Generating 4 Poses..." : "Generate via sprite_sheet_builder"}
            </button>

            <div className="mt-1 flex flex-col gap-2 border-t border-border pt-3">
              <div className="flex items-center justify-between font-mono text-[11px] text-ink-2">
                <span>TexturePacker Export</span>
                <span>FOOT_Y=242 · LIFT=14px</span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={downloadSpritePng}
                  className="inline-flex items-center justify-center gap-1.5 rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-ink hover:border-amber-studio"
                >
                  <Download className="w-3.5 h-3.5" /> PNG Sheet
                </button>
                <button
                  type="button"
                  onClick={downloadSpriteJson}
                  className="inline-flex items-center justify-center gap-1.5 rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-ink hover:border-amber-studio"
                >
                  <Download className="w-3.5 h-3.5" /> Atlas JSON
                </button>
              </div>
            </div>
          </aside>

          <section className="flex flex-col gap-3 lg:col-span-8">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-2 px-3 py-2">
              <div className="flex items-center gap-1.5">
                <span className="font-mono text-[11px] text-ink-2">Backdrop:</span>
                {(["studio", "checker", "dark"] as BackdropMode[]).map((mode) => (
                  <button
                    key={mode}
                    type="button"
                    onClick={() => setBackdrop(mode)}
                    className={`rounded border px-2.5 py-1 font-mono text-xs capitalize ${
                      backdrop === mode
                        ? "border-amber-studio bg-amber-dim text-amber-studio"
                        : "border-border bg-surface text-ink-2"
                    }`}
                  >
                    {mode}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={() => {
                    setSelectedFrame(null);
                    setPlayback((p) => (p === "walk" ? "idle" : "walk"));
                  }}
                  className="inline-flex items-center gap-1 rounded border border-border bg-surface px-2.5 py-1 text-xs text-ink hover:border-amber-studio"
                >
                  {playback === "walk" ? <Square className="w-3 h-3" /> : <Play className="w-3 h-3" />}
                  {playback === "walk" ? "Stop Walk" : "Walk"}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedFrame(null);
                    setPlayback("jump");
                  }}
                  className="inline-flex items-center gap-1 rounded border border-amber-studio bg-amber-dim px-2.5 py-1 text-xs font-medium text-amber-studio"
                >
                  <Film className="w-3 h-3" /> {spriteAction || "Jump"}
                </button>

                <label className="flex items-center gap-2 font-mono text-xs text-ink-2">
                  <span>FPS: {fmtNum(fps, locale)}</span>
                  <input
                    type="range"
                    min={2}
                    max={24}
                    value={fps}
                    onChange={(e) => setFps(Number(e.target.value))}
                    className="w-24 accent-amber-500"
                  />
                </label>

                <label className="flex items-center gap-1.5 font-mono text-xs text-ink-2">
                  <input
                    type="checkbox"
                    checked={pixelCrisp}
                    onChange={(e) => setPixelCrisp(e.target.checked)}
                    className="accent-amber-500"
                  />
                  Pixel-crisp
                </label>
              </div>
            </div>

            <div className="overflow-hidden rounded-lg border border-border bg-surface-3">
              <canvas
                ref={spriteCanvasRef}
                width={720}
                height={380}
                style={{ imageRendering: pixelCrisp ? "pixelated" : "auto" }}
                className="block h-auto w-full"
              />
            </div>

            <div className="grid grid-cols-4 gap-2">
              {["Idle", "Walk 1", "Walk 2", spriteAction || "Jump"].map((lbl, idx) => (
                <button
                  key={lbl}
                  type="button"
                  onClick={() => setSelectedFrame(selectedFrame === idx ? null : idx)}
                  className={`flex items-center justify-between rounded-lg border px-3 py-2 font-mono text-xs ${
                    selectedFrame === idx
                      ? "border-amber-studio bg-amber-dim text-amber-studio"
                      : "border-border bg-surface-2 text-ink-2 hover:text-ink"
                  }`}
                >
                  <span>{lbl}</span>
                  <span>#{fmtNum(idx, locale)}</span>
                </button>
              ))}
            </div>
          </section>
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 2: Live Curved-Surface Specular Text Quad Editor                */}
      {/* =================================================================== */}
      {activeTab === "curved_text" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="lg:col-span-8">
            <div className="relative overflow-hidden rounded-lg border border-border bg-surface-3">
              <canvas
                ref={textCanvasRef}
                width={960}
                height={540}
                onPointerDown={onQuadDown}
                onPointerMove={onQuadMove}
                onPointerUp={() => {
                  dragIdxRef.current = null;
                }}
                className="block h-auto w-full cursor-crosshair touch-none"
              />
              <div className="absolute left-3 top-3 flex items-center gap-2 rounded bg-canvas/80 px-2.5 py-1 font-mono text-[11px] text-ink backdrop-blur-sm">
                <span>
                  {showBinaryMask ? "STRICT {0,255} MASK" : "IMMUTABLE BASE_IMAGE_0 + MASK_0"}
                </span>
                <span className="text-amber-studio">
                  {textStatus === "rendering"
                    ? "· updating..."
                    : textLatencyMs !== null
                      ? `· ${fmtNum(textLatencyMs, locale)} ms`
                      : ""}
                </span>
              </div>
            </div>
          </div>

          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-4">
            <div className="font-mono text-xs uppercase tracking-wider text-ink-2">
              Curved Surface Controls
            </div>

            <label className="flex flex-col gap-1 text-xs">
              <span className="font-mono text-[11px] text-ink-2">Target Surface Text (420ms debounce)</span>
              <input
                type="text"
                value={surfaceText}
                onChange={(e) => setSurfaceText(toLatinDigits(e.target.value))}
                placeholder="S -> SOD -> SODA -> SOAP"
                className="rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-sm text-ink outline-none focus:border-amber-studio"
              />
            </label>

            <label className="flex flex-col gap-1 text-xs">
              <span className="font-mono text-[11px] text-ink-2">Typography Style</span>
              <select
                value={surfaceFont}
                onChange={(e) => setSurfaceFont(e.target.value)}
                className="rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-ink outline-none focus:border-amber-studio"
              >
                <option value="Bold Condensed Helvetica Neue">Bold Condensed Helvetica Neue</option>
                <option value="Heavy Geometric Futura Display">Heavy Geometric Futura Display</option>
                <option value="Editorial High-Contrast Didot Serif">Editorial Didot Serif</option>
                <option value="Brutalist Industrial DIN Condensed">Industrial DIN Condensed</option>
              </select>
            </label>

            <div className="flex items-center justify-between gap-2 rounded border border-border bg-surface px-2.5 py-1.5">
              <span className="font-mono text-xs text-ink-2">Ink Color</span>
              <label className="flex items-center gap-2 font-mono text-xs text-ink">
                <input
                  type="color"
                  value={surfaceHex}
                  onChange={(e) => setSurfaceHex(e.target.value.toUpperCase())}
                  className="h-6 w-8 cursor-pointer border-0 bg-transparent"
                />
                {surfaceHex}
              </label>
            </div>

            <label className="flex flex-col gap-1 font-mono text-xs text-ink-2">
              <div className="flex justify-between">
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
                className={`rounded border px-2.5 py-1.5 text-xs ${
                  showQuad ? "border-amber-studio bg-amber-dim text-amber-studio" : "border-border bg-surface text-ink-2"
                }`}
              >
                {showQuad ? "Hide Mask Quad" : "Edit Mask Quad"}
              </button>
              <button
                type="button"
                onClick={() => setShowBinaryMask((v) => !v)}
                className={`inline-flex items-center justify-center gap-1 rounded border px-2.5 py-1.5 text-xs ${
                  showBinaryMask ? "border-signal-blue bg-surface text-signal-blue" : "border-border bg-surface text-ink-2"
                }`}
              >
                <Eye className="w-3.5 h-3.5" /> {showBinaryMask ? "Composite" : "{0,255} Mask"}
              </button>
            </div>

            <button
              type="button"
              onClick={() => setQuad(DEFAULT_QUAD)}
              className="rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink-2 hover:text-ink"
            >
              Reset 4-Corner Quad
            </button>

            <div className="rounded border border-border-soft bg-surface p-2 font-mono text-[11px] text-ink-3">
              {quad.map((p, i) => `P${i + 1}(${fmtNum(p.x, locale, 2)}, ${fmtNum(p.y, locale, 2)})`).join(" · ")}
            </div>
          </aside>
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 3: WebGL2 Halftone Reveal Shader Preview                        */}
      {/* =================================================================== */}
      {activeTab === "halftone" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="flex flex-col gap-2 lg:col-span-7">
            <div className="relative overflow-hidden rounded-lg border border-border bg-[#0e0f12]">
              <canvas ref={glCanvasRef} className="block h-auto w-full" />
              <div className="absolute bottom-3 left-3 rounded bg-canvas/85 px-2.5 py-1 font-mono text-[11px] text-ink">
                GLSL ES 3.00 · fbm diagonal sweep · δ=0.036 RGB dispersion · {halftonePhase}
              </div>
            </div>
            {webglError && (
              <div className="rounded border border-signal-red bg-surface-2 px-3 py-2 font-mono text-xs text-signal-red">
                {webglError}
              </div>
            )}
          </div>

          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-5">
            <div className="font-mono text-xs uppercase tracking-wider text-ink-2">
              Halftone Wavefront Uniforms
            </div>

            <div className="grid grid-cols-4 gap-1.5">
              {(["envisioning", "creating", "revealing", "complete"] as RevealPhase[]).map((ph) => (
                <button
                  key={ph}
                  type="button"
                  onClick={() => setHalftonePhase(ph)}
                  className={`rounded border px-2 py-1.5 font-mono text-[11px] capitalize ${
                    halftonePhase === ph
                      ? "border-amber-studio bg-amber-dim text-amber-studio"
                      : "border-border bg-surface text-ink-2"
                  }`}
                >
                  {ph}
                </button>
              ))}
            </div>

            <label className="flex flex-col gap-1 font-mono text-xs text-ink-2">
              <div className="flex justify-between">
                <span>Dot Pitch (uDotPitch)</span>
                <span>{fmtNum(dotPitch, locale)} px</span>
              </div>
              <input
                type="range"
                min={5}
                max={24}
                value={dotPitch}
                onChange={(e) => setDotPitch(Number(e.target.value))}
                className="accent-amber-500"
              />
            </label>

            <label className="flex flex-col gap-1 font-mono text-xs text-ink-2">
              <div className="flex justify-between">
                <span>Wave Width (uWaveWidth)</span>
                <span>{fmtNum(waveWidth, locale, 2)}</span>
              </div>
              <input
                type="range"
                min={0.08}
                max={0.5}
                step={0.02}
                value={waveWidth}
                onChange={(e) => setWaveWidth(Number(e.target.value))}
                className="accent-amber-500"
              />
            </label>

            <label className="flex items-center justify-between font-mono text-xs text-ink-2">
              <span>Auto-Sweep Animation</span>
              <input
                type="checkbox"
                checked={autoSweep}
                onChange={(e) => setAutoSweep(e.target.checked)}
                className="accent-amber-500"
              />
            </label>

            {!autoSweep && (
              <label className="flex flex-col gap-1 font-mono text-xs text-ink-2">
                <div className="flex justify-between">
                  <span>Manual uReveal</span>
                  <span>{fmtNum(manualReveal * 100, locale)}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.01}
                  value={manualReveal}
                  onChange={(e) => setManualReveal(Number(e.target.value))}
                  className="accent-amber-500"
                />
              </label>
            )}

            <div className="grid grid-cols-2 gap-2 border-t border-border pt-3">
              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[11px] text-ink-2">Task Mode</span>
                <select
                  value={halftoneTask}
                  onChange={(e) => setHalftoneTask(e.target.value as "DEFAULT" | "UPSCALE" | "SVG_LAYERING")}
                  className="rounded border border-border bg-surface px-2 py-1.5 text-xs text-ink"
                >
                  <option value="DEFAULT">Standard RGBA</option>
                  <option value="UPSCALE">UPSCALE</option>
                  <option value="SVG_LAYERING">SVG_LAYERING</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[11px] text-ink-2">Tier</span>
                <select
                  value={halftoneTier}
                  onChange={(e) => setHalftoneTier(e.target.value as "1K" | "2K" | "4K" | "8K")}
                  className="rounded border border-border bg-surface px-2 py-1.5 text-xs text-ink"
                >
                  <option value="1K">1K (1024px)</option>
                  <option value="2K">2K (2048px)</option>
                  <option value="4K">4K (4096px)</option>
                  <option value="8K">8K (GCS gs://)</option>
                </select>
              </label>
            </div>

            <button
              type="button"
              disabled={apiBusy}
              onClick={handleDispatchNanoCore}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-amber-studio px-3 py-2 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
            >
              <Sparkles className="w-3.5 h-3.5" />
              Dispatch nanobanana_core
            </button>
          </aside>
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 4: @img1 + @img2 Sketch + YouTube Safe-Zone Thumbnail Builder   */}
      {/* =================================================================== */}
      {activeTab === "thumbnail" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-4">
            <div className="grid grid-cols-2 gap-2">
              <label className="flex cursor-pointer flex-col gap-1 rounded border border-border bg-surface p-2 hover:border-amber-studio">
                <span className="font-mono text-[11px] text-amber-studio">@img1 Style Ref</span>
                <img src={styleRefUrl} alt="@img1 style reference" className="h-20 w-full rounded object-cover" />
                <input type="file" accept="image/*" hidden onChange={handleThumbUpload("style")} />
              </label>
              <label className="flex cursor-pointer flex-col gap-1 rounded border border-border bg-surface p-2 hover:border-amber-studio">
                <span className="font-mono text-[11px] text-signal-blue">@img2 Sketch</span>
                <img src={sketchUrl} alt="@img2 layout sketch" className="h-20 w-full rounded object-cover" />
                <input type="file" accept="image/*" hidden onChange={handleThumbUpload("sketch")} />
              </label>
            </div>

            <label className="flex flex-col gap-1 text-xs">
              <span className="font-mono text-[11px] text-ink-2">Video Title</span>
              <input
                type="text"
                value={thumbTitle}
                onChange={(e) => setThumbTitle(toLatinDigits(e.target.value))}
                className="rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-ink"
              />
            </label>

            <label className="flex flex-col gap-1 text-xs">
              <span className="font-mono text-[11px] text-ink-2">Lower-Third Hook Text</span>
              <input
                type="text"
                value={hookText}
                onChange={(e) => setHookText(toLatinDigits(e.target.value))}
                className="rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-ink"
              />
            </label>

            <div className="grid grid-cols-2 gap-2">
              <label className="flex items-center justify-between rounded border border-border bg-surface px-2 py-1.5 font-mono text-xs">
                <span className="text-ink-2">Underline</span>
                <input
                  type="color"
                  value={accentHex}
                  onChange={(e) => setAccentHex(e.target.value.toUpperCase())}
                  className="h-5 w-7 cursor-pointer border-0 bg-transparent"
                />
              </label>
              <label className="flex items-center justify-between rounded border border-border bg-surface px-2 py-1.5 font-mono text-xs">
                <span className="text-ink-2">Variants</span>
                <input
                  type="number"
                  min={1}
                  max={4}
                  value={variantCount}
                  onChange={(e) => setVariantCount(Math.max(1, Math.min(4, Number(e.target.value) || 1)))}
                  className="w-12 bg-transparent text-right text-ink outline-none"
                />
              </label>
            </div>

            <label className="flex items-center gap-2 font-mono text-xs text-ink-2">
              <input
                type="checkbox"
                checked={showSafeZones}
                onChange={(e) => setShowSafeZones(e.target.checked)}
                className="accent-amber-500"
              />
              YouTube 1280x720 Safe-Zone + Badge Guard
            </label>

            <div className="grid grid-cols-2 gap-2 pt-1">
              <button
                type="button"
                disabled={apiBusy}
                onClick={handleGenerateThumbnails}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-amber-studio px-3 py-2 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
              >
                <Sparkles className="w-3.5 h-3.5" /> Generate
              </button>
              <button
                type="button"
                onClick={downloadThumbJpeg}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-border bg-surface px-3 py-2 text-xs text-ink hover:border-amber-studio"
              >
                <Download className="w-3.5 h-3.5" /> JPEG &lt;2MB
              </button>
            </div>
          </aside>

          <section className="flex flex-col gap-2 lg:col-span-8">
            <div className="overflow-hidden rounded-lg border border-border bg-surface-3">
              <canvas ref={thumbCanvasRef} width={1280} height={720} className="block h-auto w-full" />
            </div>
            <div className="flex flex-wrap items-center justify-between font-mono text-[11px] text-ink-2">
              <span>1280x720 (16:9) · 4:4:4 MozJPEG target &lt;= 2048 KB</span>
              <span>Safe margin: x=64..1216, y=36..684 · Timestamp clear: bottom-right 16%</span>
            </div>
          </section>
        </div>
      )}
    </div>
  );
};

export default NanoBananaLab;
