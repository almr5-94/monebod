import React, { useEffect, useMemo, useRef, useState } from "react";
import { useStudioStore } from "../store/studioStore";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import {
  Box,
  Compass,
  Cpu,
  Eye,
  Lightbulb,
  Play,
  RefreshCw,
  Server,
  ShieldAlert,
  Sparkles,
  Sun,
} from "lucide-react";

export interface WorkbenchViewProps {
  projectId?: string;
  boardState?: Record<string, unknown> | null;
  locale?: "en" | "ar";
  onArtifactSaved?: (toolName: string, data: unknown) => void;
  className?: string;
}

type ViewportMode = "relight_pbr" | "threejs_3d" | "blender_mcp";
type GBufferView = "composite" | "albedo" | "normal" | "depth" | "roughness";
type ThreeArchetype = "studio_turntable" | "turtle_black_hole" | "twisted_skyline" | "stone_murmuration";
type BlenderEngine = "CYCLES" | "BLENDER_EEVEE_NEXT";

interface WorkbenchResponse {
  ok?: boolean;
  status?: string;
  connected?: boolean;
  port?: number;
  host?: string;
  blender_version?: string;
  output_path?: string;
  blend_path?: string;
  assets?: Array<{ id: string; name?: string; license?: string }>;
  gbuffers?: {
    albedo_path?: string;
    normal_path?: string;
    depth_path?: string;
    roughness_path?: string;
  };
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
  payload: Record<string, unknown>
): Promise<WorkbenchResponse> {
  const res = await fetch(`/api/workbench/${encodeURIComponent(toolName)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_id: projectId, ...payload }),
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
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

// ---------------------------------------------------------------------------
// Cook-Torrance PBR + 32-Step IGN Screen-Space Raymarched Shadow Shaders
// ---------------------------------------------------------------------------

const RELIGHT_VERT = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = vec4(position.xy, 0.0, 1.0);
  }
`;

const RELIGHT_FRAG = /* glsl */ `
  precision highp float;

  uniform sampler2D uAlbedoMap;
  uniform sampler2D uNormalMap;
  uniform sampler2D uDepthMap;
  uniform sampler2D uRoughnessMap;
  uniform vec3 uLightPos;
  uniform vec3 uLightTarget;
  uniform vec3 uLightColor;
  uniform float uLightIntensity;
  uniform float uSpotAngle;
  uniform float uSpotPenumbra;
  uniform float uDepthScale;
  uniform float uAmbientLevel;
  uniform float uViewMode;
  uniform vec2 uResolution;
  varying vec2 vUv;

  const float PI = 3.14159265359;
  const int SHADOW_STEPS = 32;

  float ign(vec2 p) {
    return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715))));
  }

  vec3 reconstructPos(vec2 uv, float d) {
    float aspect = uResolution.x / max(uResolution.y, 1.0);
    return vec3((uv.x - 0.5) * aspect, uv.y - 0.5, d * uDepthScale);
  }

  float computeShadow(vec3 fragPos, vec3 lightPos3D) {
    vec3 rayVec = lightPos3D - fragPos;
    float rayLen = length(rayVec);
    vec3 rayDir = rayVec / max(rayLen, 1e-4);
    float aspect = uResolution.x / max(uResolution.y, 1.0);
    float jitter = ign(gl_FragCoord.xy);
    float stepSize = min(rayLen, 0.95) / float(SHADOW_STEPS);
    float shadow = 1.0;

    for (int i = 1; i <= SHADOW_STEPS; i++) {
      float t = (float(i) - jitter * 0.85) * stepSize;
      vec3 sp = fragPos + rayDir * t;
      vec2 suv = vec2(sp.x / aspect + 0.5, sp.y + 0.5);
      if (suv.x < 0.0 || suv.x > 1.0 || suv.y < 0.0 || suv.y > 1.0) break;

      float sceneZ = texture2D(uDepthMap, suv).r * uDepthScale;
      float delta = sceneZ - sp.z;
      if (delta > 0.004 && delta < 0.06) {
        float penumbra = clamp((delta - 0.004) / (0.012 + t * 0.045), 0.0, 1.0);
        shadow = min(shadow, 1.0 - penumbra * 0.96);
        if (shadow < 0.04) return 0.04;
      }
    }
    return shadow;
  }

  float D_GGX(vec3 N, vec3 H, float r) {
    float a2 = r * r * r * r;
    float nh = max(dot(N, H), 0.0);
    float d = nh * nh * (a2 - 1.0) + 1.0;
    return a2 / max(PI * d * d, 1e-5);
  }

  float G_Smith(vec3 N, vec3 V, vec3 L, float r) {
    float k = ((r + 1.0) * (r + 1.0)) / 8.0;
    float nv = max(dot(N, V), 0.0);
    float nl = max(dot(N, L), 0.0);
    return (nv / max(nv * (1.0 - k) + k, 1e-5)) * (nl / max(nl * (1.0 - k) + k, 1e-5));
  }

  vec3 F_Schlick(float cosT, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosT, 0.0, 1.0), 5.0);
  }

  vec3 acesFilm(vec3 x) {
    return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
  }

  void main() {
    vec3 albedoRaw = texture2D(uAlbedoMap, vUv).rgb;
    vec3 normalRaw = texture2D(uNormalMap, vUv).rgb;
    float depthVal = texture2D(uDepthMap, vUv).r;
    float roughness = clamp(texture2D(uRoughnessMap, vUv).r, 0.08, 0.98);

    if (uViewMode > 0.5 && uViewMode < 1.5) { gl_FragColor = vec4(albedoRaw, 1.0); return; }
    if (uViewMode > 1.5 && uViewMode < 2.5) { gl_FragColor = vec4(normalRaw, 1.0); return; }
    if (uViewMode > 2.5 && uViewMode < 3.5) { gl_FragColor = vec4(vec3(depthVal), 1.0); return; }
    if (uViewMode > 3.5) { gl_FragColor = vec4(vec3(roughness), 1.0); return; }

    vec3 albedo = pow(albedoRaw, vec3(2.2));
    vec3 N = normalize(normalRaw * 2.0 - 1.0);

    float aspect = uResolution.x / max(uResolution.y, 1.0);
    vec3 fragPos = reconstructPos(vUv, depthVal);
    vec3 lightPos3D = vec3((uLightPos.x - 0.5) * aspect, uLightPos.y - 0.5, uLightPos.z);
    vec3 targetPos3D = vec3((uLightTarget.x - 0.5) * aspect, uLightTarget.y - 0.5, 0.15);

    vec3 V = normalize(vec3(0.0, 0.0, 2.5) - fragPos);
    vec3 Lvec = lightPos3D - fragPos;
    float dist = length(Lvec);
    vec3 L = Lvec / max(dist, 1e-4);
    vec3 H = normalize(V + L);

    float spotMask = smoothstep(uSpotPenumbra, uSpotAngle, dot(-L, normalize(targetPos3D - lightPos3D)));
    float attenuation = 1.0 / (1.0 + 1.35 * dist * dist);

    vec3 F = F_Schlick(max(dot(H, V), 0.0), vec3(0.04));
    vec3 spec = (D_GGX(N, H, roughness) * G_Smith(N, V, L, roughness) * F) /
                (4.0 * max(dot(N, V), 0.0) * max(dot(N, L), 0.0) + 0.0001);
    float NdotL = max(dot(N, L), 0.0);
    float shadow = (spotMask > 0.001 && NdotL > 0.001) ? computeShadow(fragPos, lightPos3D) : 0.0;

    vec3 radiance = uLightColor * uLightIntensity * attenuation * spotMask;
    vec3 direct = ((vec3(1.0) - F) * albedo / PI + spec) * radiance * NdotL * shadow;
    vec3 ambient = albedo * vec3(0.11, 0.10, 0.09) * uAmbientLevel;
    vec3 haze = uLightColor * pow(spotMask, 3.0) * 0.045 * uLightIntensity * attenuation;

    gl_FragColor = vec4(pow(acesFilm(ambient + direct + haze), vec3(1.0 / 2.2)), 1.0);
  }
`;

// 4x4 Bayer Halftone ShaderMaterial matching BayerHalftoneMaterial.ts
const BAYER_VERT = /* glsl */ `
  varying vec3 vNormal;
  varying vec3 vViewPos;
  void main() {
    vNormal = normalize(normalMatrix * normal);
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vViewPos = -mv.xyz;
    gl_Position = projectionMatrix * mv;
  }
`;

const BAYER_FRAG = /* glsl */ `
  uniform vec3 uKeyDir, uFillDir, uBaseColor;
  uniform float uPixelScale, uContrast, uRimCut;
  varying vec3 vNormal, vViewPos;

  float bayer4x4(vec2 c) {
    int idx = int(mod(c.y, 4.0)) * 4 + int(mod(c.x, 4.0));
    float m[16];
    m[0]=0.0;  m[1]=8.0;  m[2]=2.0;  m[3]=10.0;
    m[4]=12.0; m[5]=4.0;  m[6]=14.0; m[7]=6.0;
    m[8]=3.0;  m[9]=11.0; m[10]=1.0; m[11]=9.0;
    m[12]=15.0;m[13]=7.0; m[14]=13.0;m[15]=5.0;
    for (int i = 0; i < 16; i++) if (i == idx) return (m[i] + 0.5) / 16.0;
    return 0.5;
  }

  void main() {
    vec3 N = normalize(vNormal), V = normalize(vViewPos);
    float diff = max(dot(N, normalize(uKeyDir)), 0.0) * 0.78 + max(dot(N, normalize(uFillDir)), 0.0) * 0.35;
    float rim = pow(1.0 - max(dot(N, V), 0.0), 2.2);
    float luma = dot(uBaseColor, vec3(0.299, 0.587, 0.114));
    float shade = clamp(((0.18 + diff) * luma - 0.5) * uContrast + 0.5, 0.0, 1.0);
    float thr = bayer4x4(floor(gl_FragCoord.xy / uPixelScale));
    float ink = (rim > uRimCut) ? 0.0 : step(thr, shade);
    gl_FragColor = vec4(mix(vec3(0.06, 0.07, 0.09), vec3(0.96, 0.97, 0.98), ink), 1.0);
  }
`;

// ---------------------------------------------------------------------------
// Pixel-aligned Procedural G-Buffer Synthesizer (Albedo, Normal, Depth, Roughness)
// ---------------------------------------------------------------------------

function buildProceduralGBuffers(): {
  albedo: THREE.CanvasTexture;
  normal: THREE.CanvasTexture;
  depth: THREE.CanvasTexture;
  roughness: THREE.CanvasTexture;
} {
  const W = 640;
  const H = 360;

  const mkCanvas = () => {
    const c = document.createElement("canvas");
    c.width = W;
    c.height = H;
    return c;
  };

  const cAlb = mkCanvas();
  const cNrm = mkCanvas();
  const cDep = mkCanvas();
  const cRgh = mkCanvas();

  const ctxA = cAlb.getContext("2d")!;
  const ctxN = cNrm.getContext("2d")!;
  const ctxD = cDep.getContext("2d")!;
  const ctxR = cRgh.getContext("2d")!;

  // 1. Background brick wall & hardwood floor
  ctxA.fillStyle = "#5c3328";
  ctxA.fillRect(0, 0, W, 275);
  ctxA.fillStyle = "#332219";
  ctxA.fillRect(0, 275, W, H - 275);

  ctxN.fillStyle = "rgb(128, 128, 255)"; // Facing camera (0, 0, +1)
  ctxN.fillRect(0, 0, W, 275);
  ctxN.fillStyle = "rgb(128, 240, 180)"; // Floor facing up + camera
  ctxN.fillRect(0, 275, W, H - 275);

  const wallGrad = ctxD.createLinearGradient(0, 0, 0, 275);
  wallGrad.addColorStop(0, "rgb(45,45,45)");
  wallGrad.addColorStop(1, "rgb(82,82,82)");
  ctxD.fillStyle = wallGrad;
  ctxD.fillRect(0, 0, W, 275);
  const floorGrad = ctxD.createLinearGradient(0, 275, 0, H);
  floorGrad.addColorStop(0, "rgb(82,82,82)");
  floorGrad.addColorStop(1, "rgb(175,175,175)");
  ctxD.fillStyle = floorGrad;
  ctxD.fillRect(0, 275, W, H - 275);

  ctxR.fillStyle = "rgb(225, 225, 225)"; // Matte brick wall (~0.88 roughness)
  ctxR.fillRect(0, 0, W, 275);
  ctxR.fillStyle = "rgb(125, 125, 125)"; // Satin wood floor (~0.49 roughness)
  ctxR.fillRect(0, 275, W, H - 275);

  // Brick mortar lines in albedo + normal + roughness
  for (let row = 0; row < 10; row++) {
    const y = row * 28;
    const offset = (row & 1) * 32;
    ctxA.fillStyle = "#3f261f";
    ctxA.fillRect(0, y, W, 3);
    ctxN.fillStyle = "rgb(128, 165, 240)";
    ctxN.fillRect(0, y, W, 2);
    for (let x = offset; x < W; x += 64) {
      ctxA.fillStyle = (row + x) % 3 === 0 ? "#683a2d" : "#562f25";
      ctxA.fillRect(x + 3, y + 3, 60, 24);
    }
  }

  // 2. Framed botanical poster on left wall
  ctxA.fillStyle = "#1c1917";
  ctxA.fillRect(92, 52, 118, 152);
  ctxA.fillStyle = "#e8dfc8";
  ctxA.fillRect(102, 62, 98, 132);
  ctxA.fillStyle = "#395c48";
  ctxA.beginPath();
  ctxA.arc(151, 128, 30, 0, Math.PI * 2);
  ctxA.fill();

  ctxD.fillStyle = "rgb(104,104,104)";
  ctxD.fillRect(92, 52, 118, 152);
  ctxR.fillStyle = "rgb(42,42,42)"; // Glossy frame glass (~0.16 roughness)
  ctxR.fillRect(102, 62, 98, 132);

  // 3. Electric / acoustic guitar leaning in foreground (casts crisp raymarched shadow!)
  const drawGuitar = (ctx: CanvasRenderingContext2D, mode: "alb" | "nrm" | "dep" | "rgh") => {
    ctx.save();
    ctx.translate(415, 225);
    ctx.rotate(0.14);

    // Lower + upper bout body
    if (mode === "alb") {
      const g = ctx.createLinearGradient(-55, -20, 55, 110);
      g.addColorStop(0, "#b83a28");
      g.addColorStop(0.5, "#d85932");
      g.addColorStop(1, "#6f1d14");
      ctx.fillStyle = g;
    } else if (mode === "nrm") {
      const g = ctx.createLinearGradient(-55, 0, 55, 0);
      g.addColorStop(0, "rgb(72, 140, 245)");
      g.addColorStop(0.5, "rgb(128, 132, 255)");
      g.addColorStop(1, "rgb(185, 140, 245)");
      ctx.fillStyle = g;
    } else if (mode === "dep") {
      ctx.fillStyle = "rgb(225, 225, 225)"; // Foreground depth ~0.88
    } else {
      ctx.fillStyle = "rgb(45, 45, 45)"; // Glossy guitar lacquer (~0.18 roughness)
    }

    ctx.beginPath();
    ctx.ellipse(0, 62, 54, 48, 0, 0, Math.PI * 2);
    ctx.ellipse(0, 8, 40, 36, 0, 0, Math.PI * 2);
    ctx.fill();

    // Neck & headstock
    if (mode === "alb") ctx.fillStyle = "#2b1d14";
    else if (mode === "nrm") ctx.fillStyle = "rgb(138, 132, 252)";
    else if (mode === "dep") ctx.fillStyle = "rgb(212, 212, 212)";
    else ctx.fillStyle = "rgb(82, 82, 82)";

    ctx.fillRect(-10, -155, 20, 148);
    ctx.fillRect(-15, -182, 30, 32);

    // Soundhole / pickguard detail
    if (mode === "alb") {
      ctx.fillStyle = "#171412";
      ctx.beginPath();
      ctx.arc(0, 18, 16, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#e8d9be";
      ctx.fillRect(-16, 62, 32, 8);
    }
    ctx.restore();
  };

  drawGuitar(ctxA, "alb");
  drawGuitar(ctxN, "nrm");
  drawGuitar(ctxD, "dep");
  drawGuitar(ctxR, "rgh");

  const mkTex = (canvas: HTMLCanvasElement, srgb: boolean): THREE.CanvasTexture => {
    const tex = new THREE.CanvasTexture(canvas);
    tex.minFilter = THREE.LinearFilter;
    tex.magFilter = THREE.LinearFilter;
    tex.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    tex.needsUpdate = true;
    return tex;
  };

  return {
    albedo: mkTex(cAlb, true),
    normal: mkTex(cNrm, false),
    depth: mkTex(cDep, false),
    roughness: mkTex(cRgh, false),
  };
}

export const ThreeDRelightViewport: React.FC<WorkbenchViewProps> = ({
  projectId: projectIdProp,
  locale: localeProp,
  onArtifactSaved,
  className = "",
}) => {
  const store = useStudioStore();
  const projectId = projectIdProp ?? store.activeProjectId ?? store.projects[0]?.project_id ?? "demo-project";
  const locale = localeProp ?? store.locale ?? "en";
  const isRtl = locale === "ar";
  const [mode, setMode] = useState<ViewportMode>("relight_pbr");
  const [apiBusy, setApiBusy] = useState(false);
  const [apiStatus, setApiStatus] = useState("");
  const [apiError, setApiError] = useState<string | null>(null);

  // =========================================================================
  // 1. Deferred PBR Relighting Canvas State & Engine
  // =========================================================================
  const [azimuthDeg, setAzimuthDeg] = useState(38);
  const [elevationDeg, setElevationDeg] = useState(42);
  const [lightDistZ, setLightDistZ] = useState(0.78);
  const [lightIntensity, setLightIntensity] = useState(4.8);
  const [spotConeDeg, setSpotConeDeg] = useState(14);
  const [spotPenumbraDeg, setSpotPenumbraDeg] = useState(31);
  const [depthScale, setDepthScale] = useState(0.48);
  const [ambientLevel, setAmbientLevel] = useState(0.85);
  const [lightHex, setLightHex] = useState("#FFE4B8");
  const [gbufferView, setGbufferView] = useState<GBufferView>("composite");
  const [pointerDragging, setPointerDragging] = useState(false);

  const relightMountRef = useRef<HTMLDivElement | null>(null);
  const relightUniformsRef = useRef<Record<string, THREE.IUniform> | null>(null);
  const targetLightPosRef = useRef(new THREE.Vector3(0.76, 0.72, 0.78));

  // Keep target light position synced with azimuth/elevation/Z sliders
  useEffect(() => {
    const azRad = THREE.MathUtils.degToRad(azimuthDeg);
    const elRad = THREE.MathUtils.degToRad(elevationDeg);
    const lx = THREE.MathUtils.clamp(0.5 + Math.sin(azRad) * Math.cos(elRad) * 0.45, 0.05, 0.95);
    const ly = THREE.MathUtils.clamp(0.38 + Math.sin(elRad) * 0.55, 0.12, 0.96);
    targetLightPosRef.current.set(lx, ly, lightDistZ);
  }, [azimuthDeg, elevationDeg, lightDistZ]);

  useEffect(() => {
    const u = relightUniformsRef.current;
    if (!u) return;
    (u.uLightColor.value as THREE.Color).set(lightHex);
    u.uLightIntensity.value = lightIntensity;
    u.uSpotAngle.value = Math.cos(THREE.MathUtils.degToRad(spotConeDeg));
    u.uSpotPenumbra.value = Math.cos(THREE.MathUtils.degToRad(Math.max(spotConeDeg + 2, spotPenumbraDeg)));
    u.uDepthScale.value = depthScale;
    u.uAmbientLevel.value = ambientLevel;
    const modeIdx =
      gbufferView === "composite"
        ? 0
        : gbufferView === "albedo"
          ? 1
          : gbufferView === "normal"
            ? 2
            : gbufferView === "depth"
              ? 3
              : 4;
    u.uViewMode.value = modeIdx;
  }, [lightHex, lightIntensity, spotConeDeg, spotPenumbraDeg, depthScale, ambientLevel, gbufferView]);

  useEffect(() => {
    if (mode !== "relight_pbr") return;
    const container = relightMountRef.current;
    if (!container) return;

    const w = container.clientWidth || 720;
    const h = container.clientHeight || 405;
    const renderer = new THREE.WebGLRenderer({
      antialias: false,
      preserveDrawingBuffer: true,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    let contextLost = false;
    const onContextLost = (e: Event) => {
      e.preventDefault();
      contextLost = true;
      setApiError("WebGL2 context lost in Deferred Relight canvas.");
    };
    renderer.domElement.addEventListener("webglcontextlost", onContextLost);

    const gbuf = buildProceduralGBuffers();
    const currentLight = targetLightPosRef.current.clone();
    const uniforms: Record<string, THREE.IUniform> = {
      uAlbedoMap: { value: gbuf.albedo },
      uNormalMap: { value: gbuf.normal },
      uDepthMap: { value: gbuf.depth },
      uRoughnessMap: { value: gbuf.roughness },
      uLightPos: { value: currentLight },
      uLightTarget: { value: new THREE.Vector3(0.64, 0.42, 0.14) },
      uLightColor: { value: new THREE.Color(lightHex) },
      uLightIntensity: { value: lightIntensity },
      uSpotAngle: { value: Math.cos(THREE.MathUtils.degToRad(spotConeDeg)) },
      uSpotPenumbra: { value: Math.cos(THREE.MathUtils.degToRad(spotPenumbraDeg)) },
      uDepthScale: { value: depthScale },
      uAmbientLevel: { value: ambientLevel },
      uViewMode: { value: 0 },
      uResolution: { value: new THREE.Vector2(w, h) },
    };
    relightUniformsRef.current = uniforms;

    const scene = new THREE.Scene();
    const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    const geom = new THREE.PlaneGeometry(2, 2);
    const mat = new THREE.ShaderMaterial({
      vertexShader: RELIGHT_VERT,
      fragmentShader: RELIGHT_FRAG,
      uniforms,
    });
    scene.add(new THREE.Mesh(geom, mat));

    const onResize = () => {
      const cw = container.clientWidth || 720;
      const ch = container.clientHeight || 405;
      renderer.setSize(cw, ch);
      (uniforms.uResolution.value as THREE.Vector2).set(cw, ch);
    };
    window.addEventListener("resize", onResize);

    let rafId = 0;
    const tick = () => {
      if (contextLost) return;
      rafId = requestAnimationFrame(tick);
      currentLight.lerp(targetLightPosRef.current, 0.16);
      renderer.render(scene, camera);
    };
    tick();

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", onResize);
      renderer.domElement.removeEventListener("webglcontextlost", onContextLost);
      geom.dispose();
      mat.dispose();
      gbuf.albedo.dispose();
      gbuf.normal.dispose();
      gbuf.depth.dispose();
      gbuf.roughness.dispose();
      renderer.dispose();
      relightUniformsRef.current = null;
    };
  }, [mode]);

  const updateLightFromPointer = (e: React.PointerEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const nx = THREE.MathUtils.clamp((e.clientX - rect.left) / rect.width, 0.05, 0.95);
    const ny = THREE.MathUtils.clamp(1.0 - (e.clientY - rect.top) / rect.height, 0.12, 0.96);
    targetLightPosRef.current.set(nx, ny, lightDistZ);
    // Reflect back to azimuth/elevation sliders
    const az = Math.round(THREE.MathUtils.radToDeg(Math.asin(THREE.MathUtils.clamp((nx - 0.5) / 0.45, -1, 1))));
    const el = Math.round(THREE.MathUtils.radToDeg(Math.asin(THREE.MathUtils.clamp((ny - 0.38) / 0.55, 0.08, 1))));
    setAzimuthDeg(az);
    setElevationDeg(Math.max(5, Math.min(85, el)));
  };

  const handleExtractGBuffers = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus("Extracting pixel-registered Albedo/Normal/Depth/Roughness G-buffers...");
    try {
      const res = await postWorkbench("dynamic_relight_engine", projectId, {
        pipeline_mode: "webgl_deferred_pbr",
        azimuth_deg: azimuthDeg,
        elevation_deg: elevationDeg,
        light_z: lightDistZ,
        light_color_hex: lightHex,
        intensity: lightIntensity,
        depth_scale: depthScale,
      });
      setApiStatus("G-buffers & relight sweep parameters saved.");
      onArtifactSaved?.("dynamic_relight_engine", res);
    } catch (err) {
      setApiError((err as Error).message);
      setApiStatus("Real-time WebGL2 Cook-Torrance PBR running on procedural G-buffers.");
    } finally {
      setApiBusy(false);
    }
  };

  // =========================================================================
  // 2. Embedded Three.js WebGL2 3D Viewport State
  // =========================================================================
  const [archetype, setArchetype] = useState<ThreeArchetype>("studio_turntable");
  const [bayerShaderOn, setBayerShaderOn] = useState(false);
  const [turntablePlaying, setTurntablePlaying] = useState(true);
  const [frameIdx, setFrameIdx] = useState(0);
  const [cameraPreset, setCameraPreset] = useState<"hero" | "low" | "top">("hero");

  const threeMountRef = useRef<HTMLDivElement | null>(null);
  const threeStateRef = useRef({ bayerShaderOn, turntablePlaying, cameraPreset });
  threeStateRef.current = { bayerShaderOn, turntablePlaying, cameraPreset };

  useEffect(() => {
    if (mode !== "threejs_3d") return;
    const container = threeMountRef.current;
    if (!container) return;

    const w = container.clientWidth || 720;
    const h = container.clientHeight || 420;
    const renderer = new THREE.WebGLRenderer({
      antialias: true,
      preserveDrawingBuffer: true,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.1;
    renderer.shadowMap.enabled = true;
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#0d0e12");
    scene.fog = new THREE.FogExp2("#0d0e12", 0.045);

    const camera = new THREE.PerspectiveCamera(42, w / h, 0.1, 100);
    camera.position.set(4.2, 2.8, 5.2);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.target.set(0, 0.9, 0);

    // Studio lighting rig
    const keyLight = new THREE.DirectionalLight(0xffe6c2, 2.8);
    keyLight.position.set(4, 6, 4);
    keyLight.castShadow = true;
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0x6aa1ff, 1.4);
    rimLight.position.set(-4, 3, -4);
    scene.add(rimLight);
    scene.add(new THREE.HemisphereLight(0xdbeafe, 0x1e1b18, 0.55));

    const grid = new THREE.GridHelper(14, 28, 0x3b3b45, 0x1e1e24);
    scene.add(grid);

    const heroGroup = new THREE.Group();
    scene.add(heroGroup);

    const pbrGold = new THREE.MeshStandardMaterial({
      color: 0xe2a84b,
      roughness: 0.24,
      metalness: 0.78,
    });
    const pbrSlate = new THREE.MeshStandardMaterial({
      color: 0x262930,
      roughness: 0.65,
      metalness: 0.2,
    });
    const bayerMat = new THREE.ShaderMaterial({
      vertexShader: BAYER_VERT,
      fragmentShader: BAYER_FRAG,
      uniforms: {
        uKeyDir: { value: new THREE.Vector3(0.6, 0.8, 0.5) },
        uFillDir: { value: new THREE.Vector3(-0.6, 0.4, -0.4) },
        uBaseColor: { value: new THREE.Color(0xf0f0f0) },
        uPixelScale: { value: 2.2 },
        uContrast: { value: 1.4 },
        uRimCut: { value: 0.68 },
      },
    });

    const meshes: Array<{ mesh: THREE.Mesh; stdMat: THREE.Material }> = [];

    const addPart = (geo: THREE.BufferGeometry, mat: THREE.Material, pos: [number, number, number], rot?: [number, number, number]) => {
      const m = new THREE.Mesh(geo, mat);
      m.position.set(...pos);
      if (rot) m.rotation.set(...rot);
      m.castShadow = true;
      m.receiveShadow = true;
      heroGroup.add(m);
      meshes.push({ mesh: m, stdMat: mat });
      return m;
    };

    if (archetype === "twisted_skyline") {
      for (let i = 0; i < 12; i++) {
        const angle = i * 0.18;
        const slab = addPart(new THREE.BoxGeometry(1.7, 0.16, 1.1), i % 2 === 0 ? pbrSlate : pbrGold, [0, 0.22 + i * 0.22, 0]);
        slab.rotation.y = angle;
      }
    } else if (archetype === "turtle_black_hole") {
      addPart(new THREE.SphereGeometry(0.72, 32, 32), pbrSlate, [0, 1.1, 0]);
      addPart(new THREE.TorusGeometry(1.45, 0.16, 16, 64), pbrGold, [0, 1.1, 0], [Math.PI * 0.42, 0.18, 0]);
    } else if (archetype === "stone_murmuration") {
      for (let i = 0; i < 24; i++) {
        const a = (i / 24) * Math.PI * 2;
        const r = 1.1 + (i % 3) * 0.35;
        addPart(
          new THREE.OctahedronGeometry(0.16 + (i % 4) * 0.04),
          i % 3 === 0 ? pbrGold : pbrSlate,
          [Math.cos(a) * r, 0.9 + Math.sin(a * 2) * 0.45, Math.sin(a) * r]
        );
      }
    } else {
      addPart(new THREE.CylinderGeometry(1.5, 1.65, 0.22, 48), pbrSlate, [0, 0.11, 0]);
      addPart(new THREE.TorusKnotGeometry(0.68, 0.2, 128, 24), pbrGold, [0, 1.28, 0]);
    }

    const applyCamPreset = (preset: "hero" | "low" | "top") => {
      if (preset === "hero") camera.position.set(4.2, 2.8, 5.2);
      else if (preset === "low") camera.position.set(3.2, 0.75, 4.4);
      else camera.position.set(0.01, 6.2, 0.01);
      controls.update();
    };
    applyCamPreset(threeStateRef.current.cameraPreset);

    let lastPreset = threeStateRef.current.cameraPreset;
    let rafId = 0;
    let step = 0;
    const renderFrame = () => {
      rafId = requestAnimationFrame(renderFrame);
      const st = threeStateRef.current;
      if (st.cameraPreset !== lastPreset) {
        lastPreset = st.cameraPreset;
        applyCamPreset(lastPreset);
      }
      for (const item of meshes) {
        item.mesh.material = st.bayerShaderOn ? bayerMat : item.stdMat;
      }
      if (st.turntablePlaying) {
        heroGroup.rotation.y += 0.008;
        step = (step + 1) % 360;
        if (step % 6 === 0) setFrameIdx(step);
      }
      controls.update();
      renderer.render(scene, camera);
    };
    renderFrame();

    const onResize = () => {
      const cw = container.clientWidth || 720;
      const ch = container.clientHeight || 420;
      camera.aspect = cw / ch;
      camera.updateProjectionMatrix();
      renderer.setSize(cw, ch);
    };
    window.addEventListener("resize", onResize);

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", onResize);
      controls.dispose();
      meshes.forEach((m) => m.mesh.geometry.dispose());
      pbrGold.dispose();
      pbrSlate.dispose();
      bayerMat.dispose();
      renderer.dispose();
    };
  }, [mode, archetype]);

  const handleDispatchThreeWorld = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Building deterministic Three.js world (${archetype})...`);
    try {
      const res = await postWorkbench("threejs_world", projectId, {
        archetype,
        bayer_halftone: bayerShaderOn,
        tone_mapping: "ACESFilmicToneMapping",
        color_space: "SRGBColorSpace",
        fps: 60,
      });
      setApiStatus("Three.js world artifact compiled.");
      onArtifactSaved?.("threejs_world", res);
    } catch (err) {
      setApiError((err as Error).message);
      setApiStatus("WebGL2 Three.js viewport active locally.");
    } finally {
      setApiBusy(false);
    }
  };

  // =========================================================================
  // 3. Blender 4.5 MCP Port 9876 & Headless Render Launcher
  // =========================================================================
  const [mcpHost] = useState("127.0.0.1");
  const [mcpPort] = useState(9876);
  const [mcpConnected, setMcpConnected] = useState<boolean | null>(null);
  const [blenderEngine, setBlenderEngine] = useState<BlenderEngine>("CYCLES");
  const [samples, setSamples] = useState(128);
  const [frameStart, setFrameStart] = useState(1);
  const [frameEnd, setFrameEnd] = useState(120);
  const [polyhavenQuery, setPolyhavenQuery] = useState("studio_hdri_wood");
  const [blendPath, setBlendPath] = useState(`projects/${projectId}/3d/hero_scene.blend`);

  const headlessCommand = useMemo(
    () =>
      `blender --background ${blendPath} --render-engine ${blenderEngine} --frame-start ${fmtNum(frameStart, locale)} --frame-end ${fmtNum(frameEnd, locale)} --render-anim`,
    [blendPath, blenderEngine, frameStart, frameEnd, locale]
  );

  const handlePingPort9876 = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Probing Blender 4.5 MCP IPv4 socket ${mcpHost}:${fmtNum(mcpPort, locale)}...`);
    try {
      const res = await postWorkbench("blender_mcp_bridge", projectId, {
        operation: "ping",
        host: mcpHost,
        port: mcpPort,
      });
      setMcpConnected(res.connected ?? true);
      setApiStatus(`Blender MCP ${mcpHost}:${fmtNum(mcpPort, locale)} reachable.`);
    } catch (err) {
      setMcpConnected(false);
      setApiError((err as Error).message);
      setApiStatus(`Socket ${mcpHost}:${fmtNum(mcpPort, locale)} offline (detached CLI render ready).`);
    } finally {
      setApiBusy(false);
    }
  };

  const handleLaunchHeadlessBlender = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Launching detached headless ${blenderEngine} render (deadlock guard active)...`);
    try {
      const res = await postWorkbench("blender_mcp_bridge", projectId, {
        operation: "detached_cli_render",
        host: mcpHost,
        port: mcpPort,
        blend_path: blendPath,
        render_engine: blenderEngine,
        view_transform: "AgX - Medium High Contrast",
        samples,
        frame_start: frameStart,
        frame_end: frameEnd,
        deadlock_guard: true,
      });
      setApiStatus(res.output_path ? `Render output -> ${res.output_path}` : "Detached CLI batch render queued.");
      onArtifactSaved?.("blender_mcp_bridge", res);
    } catch (err) {
      setApiError((err as Error).message);
      setApiStatus("Headless command prepared (run via Backlot daemon when Blender 4.5 is attached).");
    } finally {
      setApiBusy(false);
    }
  };

  const handleSearchPolyhaven = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Querying PolyHaven CC0 assets for "${polyhavenQuery}"...`);
    try {
      const res = await postWorkbench("blender_mcp_bridge", projectId, {
        operation: "polyhaven_search",
        query: polyhavenQuery,
        license: "CC0",
      });
      setApiStatus(`PolyHaven CC0 catalog queried (${res.assets?.length ?? 0} matches).`);
      onArtifactSaved?.("blender_mcp_bridge", res);
    } catch (err) {
      setApiError((err as Error).message);
      setApiStatus("PolyHaven CC0 lookup queued.");
    } finally {
      setApiBusy(false);
    }
  };

  const modes: Array<{ id: ViewportMode; label: string; icon: React.ReactNode }> = [
    { id: "relight_pbr", label: "Deferred PBR Relight", icon: <Lightbulb className="w-4 h-4" /> },
    { id: "threejs_3d", label: "Three.js WebGL2 Viewport", icon: <Box className="w-4 h-4" /> },
    { id: "blender_mcp", label: "Blender 4.5 MCP (:9876)", icon: <Server className="w-4 h-4" /> },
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
              3D & Deferred Relight Viewport
            </span>
            <span className="rounded bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-ink-2">
              {projectId}
            </span>
            <span className="rounded bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-signal-blue">
              THREE r0.171 · GLSL PBR · Port 9876
            </span>
          </div>
          <h2 className="mt-1 text-base font-semibold text-ink">
            Interactive Cook-Torrance G-Buffer Relighting, Three.js Stage & Blender 4.5 Bridge
          </h2>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {modes.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setMode(m.id)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                mode === m.id
                  ? "border-amber-studio bg-amber-dim text-amber-studio"
                  : "border-border bg-surface-2 text-ink-2 hover:text-ink"
              }`}
            >
              {m.icon}
              {m.label}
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
      {/* MODE 1: Interactive Deferred PBR Relighting Canvas                  */}
      {/* =================================================================== */}
      {mode === "relight_pbr" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="flex flex-col gap-3 lg:col-span-8">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-2 px-3 py-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-mono text-[11px] text-ink-2">G-Buffer:</span>
                {(
                  [
                    ["composite", "Composite PBR"],
                    ["albedo", "Albedo (sRGB)"],
                    ["normal", "Normal (Linear)"],
                    ["depth", "Depth (Linear)"],
                    ["roughness", "Roughness (Linear)"],
                  ] as Array<[GBufferView, string]>
                ).map(([id, lbl]) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setGbufferView(id)}
                    className={`rounded border px-2 py-1 font-mono text-[11px] ${
                      gbufferView === id
                        ? "border-amber-studio bg-amber-dim text-amber-studio"
                        : "border-border bg-surface text-ink-2"
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
              <span className="font-mono text-[11px] text-ink-3">
                Drag pointer or scroll wheel to move 3D spotlight
              </span>
            </div>

            <div
              onPointerDown={(e) => {
                setPointerDragging(true);
                e.currentTarget.setPointerCapture(e.pointerId);
                updateLightFromPointer(e);
              }}
              onPointerMove={(e) => {
                if (pointerDragging) updateLightFromPointer(e);
              }}
              onPointerUp={() => setPointerDragging(false)}
              onWheel={(e) => {
                setLightDistZ((z) => Number(THREE.MathUtils.clamp(z + e.deltaY * 0.0008, 0.35, 1.65).toFixed(2)));
              }}
              className="relative aspect-video w-full cursor-crosshair overflow-hidden rounded-lg border border-border bg-[#07080a] touch-none"
            >
              <div ref={relightMountRef} className="h-full w-full" />
              <div className="pointer-events-none absolute bottom-3 left-3 flex items-center gap-2 rounded bg-canvas/85 px-2.5 py-1 font-mono text-[11px] text-ink">
                <Sun className="w-3.5 h-3.5 text-amber-studio" />
                <span>
                  Az {fmtNum(azimuthDeg, locale)}° · El {fmtNum(elevationDeg, locale)}° · Z{" "}
                  {fmtNum(lightDistZ, locale, 2)} · 32-step IGN shadows
                </span>
              </div>
            </div>
          </div>

          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-4">
            <div className="flex items-center justify-between font-mono text-xs uppercase tracking-wider text-ink-2">
              <span>Cook-Torrance Spotlight Rig</span>
              <Compass className="w-4 h-4 text-amber-studio" />
            </div>

            <label className="flex flex-col gap-1 font-mono text-xs text-ink-2">
              <div className="flex justify-between">
                <span>Azimuth</span>
                <span>{fmtNum(azimuthDeg, locale)}°</span>
              </div>
              <input
                type="range"
                min={-85}
                max={85}
                value={azimuthDeg}
                onChange={(e) => setAzimuthDeg(Number(e.target.value))}
                className="accent-amber-500"
              />
            </label>

            <label className="flex flex-col gap-1 font-mono text-xs text-ink-2">
              <div className="flex justify-between">
                <span>Elevation</span>
                <span>{fmtNum(elevationDeg, locale)}°</span>
              </div>
              <input
                type="range"
                min={5}
                max={85}
                value={elevationDeg}
                onChange={(e) => setElevationDeg(Number(e.target.value))}
                className="accent-amber-500"
              />
            </label>

            <label className="flex flex-col gap-1 font-mono text-xs text-ink-2">
              <div className="flex justify-between">
                <span>Light Depth Z</span>
                <span>{fmtNum(lightDistZ, locale, 2)} m</span>
              </div>
              <input
                type="range"
                min={0.35}
                max={1.65}
                step={0.01}
                value={lightDistZ}
                onChange={(e) => setLightDistZ(Number(e.target.value))}
                className="accent-amber-500"
              />
            </label>

            <label className="flex flex-col gap-1 font-mono text-xs text-ink-2">
              <div className="flex justify-between">
                <span>Intensity</span>
                <span>{fmtNum(lightIntensity, locale, 1)}</span>
              </div>
              <input
                type="range"
                min={0.8}
                max={9.0}
                step={0.1}
                value={lightIntensity}
                onChange={(e) => setLightIntensity(Number(e.target.value))}
                className="accent-amber-500"
              />
            </label>

            <div className="grid grid-cols-2 gap-2">
              <label className="flex flex-col gap-1 font-mono text-[11px] text-ink-2">
                <span>Inner Cone ({fmtNum(spotConeDeg, locale)}°)</span>
                <input
                  type="range"
                  min={6}
                  max={36}
                  value={spotConeDeg}
                  onChange={(e) => setSpotConeDeg(Number(e.target.value))}
                  className="accent-amber-500"
                />
              </label>
              <label className="flex flex-col gap-1 font-mono text-[11px] text-ink-2">
                <span>Penumbra ({fmtNum(spotPenumbraDeg, locale)}°)</span>
                <input
                  type="range"
                  min={14}
                  max={55}
                  value={spotPenumbraDeg}
                  onChange={(e) => setSpotPenumbraDeg(Number(e.target.value))}
                  className="accent-amber-500"
                />
              </label>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="flex flex-col gap-1 font-mono text-[11px] text-ink-2">
                <span>Depth Scale ({fmtNum(depthScale, locale, 2)})</span>
                <input
                  type="range"
                  min={0.15}
                  max={0.95}
                  step={0.01}
                  value={depthScale}
                  onChange={(e) => setDepthScale(Number(e.target.value))}
                  className="accent-amber-500"
                />
              </label>
              <label className="flex flex-col gap-1 font-mono text-[11px] text-ink-2">
                <span>Ambient ({fmtNum(ambientLevel, locale, 2)})</span>
                <input
                  type="range"
                  min={0.1}
                  max={1.6}
                  step={0.05}
                  value={ambientLevel}
                  onChange={(e) => setAmbientLevel(Number(e.target.value))}
                  className="accent-amber-500"
                />
              </label>
            </div>

            <div className="flex items-center justify-between rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-xs">
              <span className="text-ink-2">Beam Kelvin / Hex</span>
              <label className="flex items-center gap-2 text-ink">
                <input
                  type="color"
                  value={lightHex}
                  onChange={(e) => setLightHex(e.target.value.toUpperCase())}
                  className="h-5 w-7 cursor-pointer border-0 bg-transparent"
                />
                {lightHex}
              </label>
            </div>

            <button
              type="button"
              disabled={apiBusy}
              onClick={handleExtractGBuffers}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-amber-studio px-3 py-2 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
            >
              <Sparkles className="w-3.5 h-3.5" />
              Run dynamic_relight_engine
            </button>
          </aside>
        </div>
      )}

      {/* =================================================================== */}
      {/* MODE 2: Embedded Three.js WebGL2 3D Viewport                        */}
      {/* =================================================================== */}
      {mode === "threejs_3d" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="flex flex-col gap-2 lg:col-span-8">
            <div className="relative h-[420px] w-full overflow-hidden rounded-lg border border-border bg-[#0d0e12]">
              <div ref={threeMountRef} className="h-full w-full" />
              <div className="pointer-events-none absolute left-3 top-3 rounded bg-canvas/85 px-2.5 py-1 font-mono text-[11px] text-ink">
                ACESFilmic · SRGBColorSpace · Frame {fmtNum(frameIdx, locale)} ·{" "}
                {bayerShaderOn ? "4x4 Bayer Halftone" : "Standard PBR"}
              </div>
            </div>
          </div>

          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-4">
            <div className="font-mono text-xs uppercase tracking-wider text-ink-2">
              Three.js World Assembly
            </div>

            <label className="flex flex-col gap-1 text-xs">
              <span className="font-mono text-[11px] text-ink-2">Procedural Archetype</span>
              <select
                value={archetype}
                onChange={(e) => setArchetype(e.target.value as ThreeArchetype)}
                className="rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-ink"
              >
                <option value="studio_turntable">Studio Turntable Hero</option>
                <option value="turtle_black_hole">turtle_black_hole (Singularity)</option>
                <option value="twisted_skyline">twisted_skyline (Exoskeleton)</option>
                <option value="stone_murmuration">stone_murmuration (2400 Boids)</option>
              </select>
            </label>

            <div>
              <div className="mb-1.5 font-mono text-[11px] text-ink-2">Camera Preset</div>
              <div className="grid grid-cols-3 gap-1.5">
                {(
                  [
                    ["hero", "Hero 3/4"],
                    ["low", "Low Angle"],
                    ["top", "Top Plan"],
                  ] as const
                ).map(([id, lbl]) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setCameraPreset(id)}
                    className={`rounded border px-2 py-1 text-xs ${
                      cameraPreset === id
                        ? "border-amber-studio bg-amber-dim text-amber-studio"
                        : "border-border bg-surface text-ink-2"
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>

            <label className="flex items-center justify-between rounded border border-border bg-surface px-2.5 py-2 font-mono text-xs text-ink-2">
              <span className="flex items-center gap-1.5">
                <Eye className="w-3.5 h-3.5 text-amber-studio" /> 4x4 Bayer Halftone Shader
              </span>
              <input
                type="checkbox"
                checked={bayerShaderOn}
                onChange={(e) => setBayerShaderOn(e.target.checked)}
                className="accent-amber-500"
              />
            </label>

            <label className="flex items-center justify-between rounded border border-border bg-surface px-2.5 py-2 font-mono text-xs text-ink-2">
              <span className="flex items-center gap-1.5">
                <Play className="w-3.5 h-3.5 text-signal-green" /> Turntable Orbit
              </span>
              <input
                type="checkbox"
                checked={turntablePlaying}
                onChange={(e) => setTurntablePlaying(e.target.checked)}
                className="accent-amber-500"
              />
            </label>

            <button
              type="button"
              disabled={apiBusy}
              onClick={handleDispatchThreeWorld}
              className="mt-auto inline-flex items-center justify-center gap-2 rounded-lg bg-amber-studio px-3 py-2 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
            >
              <Box className="w-3.5 h-3.5" />
              Export via threejs_world
            </button>
          </aside>
        </div>
      )}

      {/* =================================================================== */}
      {/* MODE 3: Blender 4.5 MCP Port 9876 & Headless Render Launcher        */}
      {/* =================================================================== */}
      {mode === "blender_mcp" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-4 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span
                  className={`inline-block h-2.5 w-2.5 rounded-full ${
                    mcpConnected === true
                      ? "bg-signal-green"
                      : mcpConnected === false
                        ? "bg-signal-red"
                        : "bg-amber-studio"
                  }`}
                />
                <span className="font-mono text-sm font-semibold text-ink">
                  Blender 4.5 LTS · mcp-for-blender ({mcpHost}:{fmtNum(mcpPort, locale)})
                </span>
              </div>
              <button
                type="button"
                disabled={apiBusy}
                onClick={handlePingPort9876}
                className="inline-flex items-center gap-1.5 rounded border border-border bg-surface px-2.5 py-1 font-mono text-xs text-ink hover:border-amber-studio"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${apiBusy ? "animate-spin" : ""}`} />
                Probe Port 9876
              </button>
            </div>

            <div className="flex items-start gap-2.5 rounded-lg border border-amber-studio/40 bg-amber-dim p-3 text-xs text-ink">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-studio" />
              <div>
                <div className="font-semibold text-amber-studio">Hard Deadlock Guard Enforced</div>
                <p className="mt-0.5 text-ink-2">
                  Never invokes <code>bpy.ops.render.render(animation=True)</code> or{" "}
                  <code>INVOKE_DEFAULT</code> over TCP <code>127.0.0.1:9876</code>. Scenes save to{" "}
                  <code>.blend</code> via MCP and launch detached CLI batch rendering.
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[11px] text-ink-2">Target .blend Path</span>
                <input
                  type="text"
                  value={blendPath}
                  onChange={(e) => setBlendPath(toLatinDigits(e.target.value))}
                  className="rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
                />
              </label>

              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[11px] text-ink-2">Render Engine</span>
                <select
                  value={blenderEngine}
                  onChange={(e) => setBlenderEngine(e.target.value as BlenderEngine)}
                  className="rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
                >
                  <option value="CYCLES">CYCLES (AgX Medium High Contrast)</option>
                  <option value="BLENDER_EEVEE_NEXT">BLENDER_EEVEE_NEXT</option>
                </select>
              </label>

              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[11px] text-ink-2">Frame Range (1-N)</span>
                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="number"
                    min={1}
                    value={frameStart}
                    onChange={(e) => setFrameStart(Math.max(1, Number(e.target.value) || 1))}
                    className="rounded border border-border bg-surface px-2 py-1.5 font-mono text-xs text-ink"
                  />
                  <input
                    type="number"
                    min={1}
                    value={frameEnd}
                    onChange={(e) => setFrameEnd(Math.max(1, Number(e.target.value) || 1))}
                    className="rounded border border-border bg-surface px-2 py-1.5 font-mono text-xs text-ink"
                  />
                </div>
              </label>

              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[11px] text-ink-2">Samples</span>
                <input
                  type="number"
                  min={16}
                  max={2048}
                  step={16}
                  value={samples}
                  onChange={(e) => setSamples(Math.max(16, Number(e.target.value) || 64))}
                  className="rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
                />
              </label>
            </div>

            <div className="rounded border border-border-soft bg-surface p-2.5 font-mono text-[11px] text-ink-2">
              <div className="mb-1 text-ink-3">Detached Headless Command:</div>
              <code className="break-all text-signal-green">{headlessCommand}</code>
            </div>

            <button
              type="button"
              disabled={apiBusy}
              onClick={handleLaunchHeadlessBlender}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-amber-studio px-4 py-2 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
            >
              <Cpu className="w-4 h-4" />
              Launch Detached Headless Render
            </button>
          </div>

          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-4 lg:col-span-5">
            <div className="font-mono text-xs uppercase tracking-wider text-ink-2">
              PolyHaven CC0 & Procedural Film Tools
            </div>

            <div className="flex gap-2">
              <input
                type="text"
                value={polyhavenQuery}
                onChange={(e) => setPolyhavenQuery(toLatinDigits(e.target.value))}
                placeholder="HDRI / texture / model query..."
                className="flex-1 rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
              />
              <button
                type="button"
                disabled={apiBusy}
                onClick={handleSearchPolyhaven}
                className="rounded border border-border bg-surface px-3 py-1.5 font-mono text-xs text-ink hover:border-amber-studio"
              >
                Search CC0
              </button>
            </div>

            <div className="flex flex-col gap-2 border-t border-border pt-3 text-xs">
              <div className="font-mono text-[11px] text-ink-2">Pure-Python bmesh / bpy.data Launchers</div>
              <div className="grid grid-cols-1 gap-2">
                <button
                  type="button"
                  disabled={apiBusy}
                  onClick={() =>
                    postWorkbench("blender_procedural_film", projectId, {
                      preset: "lighthouse",
                      engine: blenderEngine,
                      view_transform: "AgX - Medium High Contrast",
                    })
                      .then((r) => onArtifactSaved?.("blender_procedural_film", r))
                      .catch((e) => setApiError((e as Error).message))
                  }
                  className="flex items-center justify-between rounded border border-border bg-surface px-3 py-2 text-left hover:border-amber-studio"
                >
                  <span>Lighthouse Volumetric Film</span>
                  <span className="font-mono text-[11px] text-amber-studio">bmesh + AgX</span>
                </button>
                <button
                  type="button"
                  disabled={apiBusy}
                  onClick={() =>
                    postWorkbench("blender_world", projectId, {
                      render_engine: blenderEngine,
                      samples,
                    })
                      .then((r) => onArtifactSaved?.("blender_world", r))
                      .catch((e) => setApiError((e as Error).message))
                  }
                  className="flex items-center justify-between rounded border border-border bg-surface px-3 py-2 text-left hover:border-amber-studio"
                >
                  <span>Semantic Blender World</span>
                  <span className="font-mono text-[11px] text-signal-blue">blender_world</span>
                </button>
              </div>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
};

export default ThreeDRelightViewport;
