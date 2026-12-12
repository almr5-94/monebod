import React, { useEffect, useRef, useState } from "react";
import { useStudioStore } from "../store/studioStore";
import { runWorkbenchTool, uploadWorkbenchFile } from "../utils/workbenchClient";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import {
  Box,
  Compass,
  Download,
  ExternalLink,
  Eye,
  Film,
  Lightbulb,
  Loader2,
  Play,
  RefreshCw,
  Search,
  Server,
  ShieldAlert,
  Sparkles,
  Sun,
  Upload,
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

interface GBufferSetUrls {
  albedo: string;
  normal: string;
  depth: string;
  roughness: string;
}

const RELIGHT_PRESETS: Array<{
  id: string;
  label: string;
  sourcePath: string;
  gbuffers: GBufferSetUrls;
}> = [
  {
    id: "atelier_guitar",
    label: "Atelier Acoustic Guitar",
    sourcePath: "/samples/workbench/relight/atelier_guitar/source.png",
    gbuffers: {
      albedo: "/samples/workbench/relight/atelier_guitar/gbuffers/albedo.png",
      normal: "/samples/workbench/relight/atelier_guitar/gbuffers/normal.png",
      depth: "/samples/workbench/relight/atelier_guitar/gbuffers/depth.png",
      roughness: "/samples/workbench/relight/atelier_guitar/gbuffers/roughness.png",
    },
  },
  {
    id: "marble_alcove",
    label: "Carrara Marble Bust Alcove",
    sourcePath: "/samples/workbench/relight/marble_alcove/source.png",
    gbuffers: {
      albedo: "/samples/workbench/relight/marble_alcove/gbuffers/albedo.png",
      normal: "/samples/workbench/relight/marble_alcove/gbuffers/normal.png",
      depth: "/samples/workbench/relight/marble_alcove/gbuffers/depth.png",
      roughness: "/samples/workbench/relight/marble_alcove/gbuffers/roughness.png",
    },
  },
];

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
    float nv = max(dot(N, V), 0.0), nl = max(dot(N, L), 0.0);
    return (nv / max(nv * (1.0 - k) + k, 1e-5)) * (nl / max(nl * (1.0 - k) + k, 1e-5));
  }

  vec3 F_Schlick(float cosT, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosT, 0.0, 1.0), 5.0);
  }

  vec3 acesFilm(vec3 x) {
    return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
  }

  void main() {
    vec3 albedoSrgb = texture2D(uAlbedoMap, vUv).rgb;
    vec3 normalRaw = texture2D(uNormalMap, vUv).rgb;
    float depthRaw = texture2D(uDepthMap, vUv).r;
    float roughRaw = texture2D(uRoughnessMap, vUv).r;

    if (uViewMode > 0.5 && uViewMode < 1.5) { gl_FragColor = vec4(albedoSrgb, 1.0); return; }
    if (uViewMode > 1.5 && uViewMode < 2.5) { gl_FragColor = vec4(normalRaw, 1.0); return; }
    if (uViewMode > 2.5 && uViewMode < 3.5) { gl_FragColor = vec4(vec3(depthRaw), 1.0); return; }
    if (uViewMode > 3.5) { gl_FragColor = vec4(vec3(roughRaw), 1.0); return; }

    vec3 albedo = pow(albedoSrgb, vec3(2.2));
    vec3 N = normalize(normalRaw * 2.0 - 1.0);
    float roughness = clamp(roughRaw, 0.08, 0.96);

    vec3 fragPos = reconstructPos(vUv, depthRaw);
    vec3 lightPos3D = reconstructPos(uLightPos.xy, uLightPos.z);
    vec3 lightTarget3D = reconstructPos(uLightTarget.xy, uLightTarget.z);

    vec3 toLight = lightPos3D - fragPos;
    float dist = max(length(toLight), 0.05);
    vec3 L = toLight / dist;
    vec3 V = normalize(vec3(0.0, 0.0, 2.2) - fragPos);
    vec3 H = normalize(V + L);

    vec3 spotDir = normalize(lightTarget3D - lightPos3D);
    float spotCos = dot(-L, spotDir);
    float spotMask = smoothstep(uSpotPenumbra, uSpotAngle, spotCos);
    float attenuation = 1.0 / (0.38 + 0.72 * dist * dist);

    float ndotl = max(dot(N, L), 0.0);
    float ndotv = max(dot(N, V), 0.001);
    float hdotv = max(dot(H, V), 0.0);

    vec3 F = F_Schlick(hdotv, vec3(0.04));
    vec3 spec = (D_GGX(N, H, roughness) * G_Smith(N, V, L, roughness) * F) / max(4.0 * ndotv * ndotl, 0.001);
    vec3 kD = vec3(1.0) - F;

    float shadow = (spotMask > 0.001 && ndotl > 0.001) ? computeShadow(fragPos, lightPos3D) : 0.0;
    vec3 radiance = uLightColor * uLightIntensity * attenuation * spotMask;
    vec3 direct = (kD * albedo / PI + spec) * radiance * ndotl * shadow;
    vec3 ambient = albedo * vec3(0.11, 0.10, 0.09) * uAmbientLevel;
    vec3 haze = uLightColor * pow(spotMask, 3.0) * 0.045 * uLightIntensity * attenuation;

    vec3 finalRgb = pow(acesFilm(ambient + direct + haze), vec3(1.0 / 2.2));
    gl_FragColor = vec4(finalRgb, 1.0);
  }
`;

const BAYER_VERT = /* glsl */ `
  varying vec3 vNormal;
  varying vec3 vWorldPos;
  void main() {
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vWorldPos = wp.xyz;
    vNormal = normalize(mat3(modelMatrix) * normal);
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

const BAYER_FRAG = /* glsl */ `
  precision highp float;
  uniform vec3 uKeyDir;
  uniform vec3 uFillDir;
  uniform vec3 uBaseColor;
  uniform float uPixelScale;
  uniform float uContrast;
  uniform float uRimCut;
  varying vec3 vNormal;
  varying vec3 vWorldPos;

  float bayer4x4(vec2 pos) {
    int x = int(mod(pos.x, 4.0));
    int y = int(mod(pos.y, 4.0));
    int idx = x + y * 4;
    if (idx == 0) return 0.0625;
    if (idx == 1) return 0.5625;
    if (idx == 2) return 0.1875;
    if (idx == 3) return 0.6875;
    if (idx == 4) return 0.8125;
    if (idx == 5) return 0.3125;
    if (idx == 6) return 0.9375;
    if (idx == 7) return 0.4375;
    if (idx == 8) return 0.25;
    if (idx == 9) return 0.75;
    if (idx == 10) return 0.125;
    if (idx == 11) return 0.625;
    if (idx == 12) return 1.0;
    if (idx == 13) return 0.5;
    if (idx == 14) return 0.875;
    return 0.375;
  }

  void main() {
    vec3 N = normalize(vNormal);
    vec3 V = normalize(cameraPosition - vWorldPos);
    float key = max(dot(N, normalize(uKeyDir)), 0.0);
    float fill = max(dot(N, normalize(uFillDir)), 0.0) * 0.35;
    float rim = step(uRimCut, 1.0 - max(dot(N, V), 0.0)) * 0.45;
    float luma = clamp((0.12 + key * 0.82 + fill + rim) * uContrast, 0.0, 1.0);
    vec2 gridCoord = floor(gl_FragCoord.xy / max(uPixelScale, 1.0));
    float threshold = bayer4x4(gridCoord);
    float bw = step(threshold, luma);
    vec3 darkInk = vec3(0.06, 0.07, 0.09);
    vec3 warmGold = uBaseColor * vec3(0.95, 0.78, 0.45);
    gl_FragColor = vec4(mix(darkInk, warmGold, bw), 1.0);
  }
`;

export const ThreeDRelightViewport: React.FC<WorkbenchViewProps> = ({
  projectId: projectIdProp,
  locale: localeProp,
  onArtifactSaved,
  className = "",
}) => {
  const store = useStudioStore();
  const projectId = projectIdProp ?? store.activeProjectId ?? store.projects[0]?.project_id ?? "workbench-sandbox";
  const locale = localeProp ?? store.locale ?? "en";
  const isRtl = locale === "ar";
  const [mode, setMode] = useState<ViewportMode>("relight_pbr");
  const [apiBusy, setApiBusy] = useState(false);
  const [apiStatus, setApiStatus] = useState(
    "Loaded real Nano Banana 3 studio photo G-buffers — drag over the canvas to steer spotlight & cast raymarched shadows."
  );
  const [apiError, setApiError] = useState<string | null>(null);

  // =========================================================================
  // 1. Deferred PBR Relighting State (Real G-Buffer TextureLoader)
  // =========================================================================
  const [relightPresetId, setRelightPresetId] = useState<string>(RELIGHT_PRESETS[0].id);
  const [sourcePhotoPath, setSourcePhotoPath] = useState<string>(RELIGHT_PRESETS[0].sourcePath);
  const [gbufferUrls, setGbufferUrls] = useState<GBufferSetUrls>(RELIGHT_PRESETS[0].gbuffers);
  const [extractWithNb3, setExtractWithNb3] = useState<boolean>(false);
  const [sweepVideoUrl, setSweepVideoUrl] = useState<string | null>(null);
  const [azimuthDeg, setAzimuthDeg] = useState(28);
  const [elevationDeg, setElevationDeg] = useState(34);
  const [lightDistZ, setLightDistZ] = useState(0.76);
  const [lightIntensity, setLightIntensity] = useState(5.2);
  const [spotConeDeg, setSpotConeDeg] = useState(16);
  const [spotPenumbraDeg, setSpotPenumbraDeg] = useState(34);
  const [depthScale, setDepthScale] = useState(0.48);
  const [ambientLevel, setAmbientLevel] = useState(0.75);
  const [lightHex, setLightHex] = useState("#FFE4B8");
  const [gbufferView, setGbufferView] = useState<GBufferView>("composite");
  const [pointerDragging, setPointerDragging] = useState(false);

  const relightMountRef = useRef<HTMLDivElement | null>(null);
  const relightUniformsRef = useRef<Record<string, THREE.IUniform> | null>(null);
  const targetLightPosRef = useRef(new THREE.Vector3(0.74, 0.68, 0.76));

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
    u.uViewMode.value =
      gbufferView === "composite" ? 0 : gbufferView === "albedo" ? 1 : gbufferView === "normal" ? 2 : gbufferView === "depth" ? 3 : 4;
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

    const loader = new THREE.TextureLoader();
    const loadTex = (url: string, srgb: boolean): THREE.Texture => {
      const tex = loader.load(url);
      tex.minFilter = THREE.LinearFilter;
      tex.magFilter = THREE.LinearFilter;
      tex.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      return tex;
    };

    const tAlbedo = loadTex(gbufferUrls.albedo, true);
    const tNormal = loadTex(gbufferUrls.normal, false);
    const tDepth = loadTex(gbufferUrls.depth, false);
    const tRough = loadTex(gbufferUrls.roughness, false);

    const currentLight = targetLightPosRef.current.clone();
    const uniforms: Record<string, THREE.IUniform> = {
      uAlbedoMap: { value: tAlbedo },
      uNormalMap: { value: tNormal },
      uDepthMap: { value: tDepth },
      uRoughnessMap: { value: tRough },
      uLightPos: { value: currentLight },
      uLightTarget: { value: new THREE.Vector3(0.54, 0.44, 0.14) },
      uLightColor: { value: new THREE.Color(lightHex) },
      uLightIntensity: { value: lightIntensity },
      uSpotAngle: { value: Math.cos(THREE.MathUtils.degToRad(spotConeDeg)) },
      uSpotPenumbra: { value: Math.cos(THREE.MathUtils.degToRad(spotPenumbraDeg)) },
      uDepthScale: { value: depthScale },
      uAmbientLevel: { value: ambientLevel },
      uViewMode: {
        value: gbufferView === "composite" ? 0 : gbufferView === "albedo" ? 1 : gbufferView === "normal" ? 2 : gbufferView === "depth" ? 3 : 4,
      },
      uResolution: { value: new THREE.Vector2(w, h) },
    };
    relightUniformsRef.current = uniforms;

    const scene = new THREE.Scene();
    const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    const geom = new THREE.PlaneGeometry(2, 2);
    const mat = new THREE.ShaderMaterial({ vertexShader: RELIGHT_VERT, fragmentShader: RELIGHT_FRAG, uniforms });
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
      rafId = requestAnimationFrame(tick);
      currentLight.lerp(targetLightPosRef.current, 0.18);
      renderer.render(scene, camera);
    };
    tick();

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", onResize);
      geom.dispose();
      mat.dispose();
      tAlbedo.dispose();
      tNormal.dispose();
      tDepth.dispose();
      tRough.dispose();
      renderer.dispose();
      relightUniformsRef.current = null;
    };
  }, [mode, gbufferUrls]);

  const updateLightFromPointer = (e: React.PointerEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const nx = THREE.MathUtils.clamp((e.clientX - rect.left) / rect.width, 0.05, 0.95);
    const ny = THREE.MathUtils.clamp(1.0 - (e.clientY - rect.top) / rect.height, 0.12, 0.96);
    targetLightPosRef.current.set(nx, ny, lightDistZ);
    const az = Math.round(THREE.MathUtils.radToDeg(Math.asin(THREE.MathUtils.clamp((nx - 0.5) / 0.45, -1, 1))));
    const el = Math.round(THREE.MathUtils.radToDeg(Math.asin(THREE.MathUtils.clamp((ny - 0.38) / 0.55, 0.08, 1))));
    setAzimuthDeg(az);
    setElevationDeg(Math.max(5, Math.min(85, el)));
  };

  const handlePhotoUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Uploading ${file.name} and extracting pixel-registered G-buffers...`);
    try {
      const up = await uploadWorkbenchFile(projectId, file);
      setRelightPresetId("custom");
      setSourcePhotoPath(up.path);
      const res = await runWorkbenchTool<{ gbuffer_backend?: string; width?: number; height?: number }>(
        "dynamic_relight_engine",
        projectId,
        {
          input_path: up.path,
          use_nanobanana: extractWithNb3,
          offline_fallback: !extractWithNb3,
          light_color: lightHex,
          light_intensity: lightIntensity,
          depth_scale: depthScale,
          ambient_level: ambientLevel,
        },
        { humanElected: extractWithNb3 }
      );
      const u = res.url_map || {};
      if (u["gbuffers.albedo"] && u["gbuffers.normal"] && u["gbuffers.depth"] && u["gbuffers.roughness"]) {
        setGbufferUrls({
          albedo: u["gbuffers.albedo"],
          normal: u["gbuffers.normal"],
          depth: u["gbuffers.depth"],
          roughness: u["gbuffers.roughness"],
        });
      }
      setApiStatus(`Extracted G-buffers (${res.data?.gbuffer_backend}) for ${file.name}. Drag spotlight to relight.`);
      onArtifactSaved?.("dynamic_relight_engine", res);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  const handleRunRelightEngine = async (exportMp4: boolean) => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(
      exportMp4
        ? "Rendering Cook-Torrance azimuth sweep MP4 via FFmpeg..."
        : "Re-extracting G-buffers and compiling DeferredRelightEngine.ts + relight.frag.glsl..."
    );
    try {
      const res = await runWorkbenchTool<{ gbuffer_backend?: string; mp4_path?: string; html_path?: string }>(
        "dynamic_relight_engine",
        projectId,
        {
          input_path: sourcePhotoPath,
          use_nanobanana: extractWithNb3,
          offline_fallback: !extractWithNb3,
          export_mp4: exportMp4,
          duration_seconds: 2.5,
          fps: 24,
          light_color: lightHex,
          light_intensity: lightIntensity,
          spot_angle_deg: spotConeDeg,
          spot_penumbra_deg: spotPenumbraDeg,
          depth_scale: depthScale,
          ambient_level: ambientLevel,
        },
        { humanElected: extractWithNb3 }
      );
      const u = res.url_map || {};
      if (u["gbuffers.albedo"] && u["gbuffers.normal"] && u["gbuffers.depth"] && u["gbuffers.roughness"]) {
        setGbufferUrls({
          albedo: u["gbuffers.albedo"],
          normal: u["gbuffers.normal"],
          depth: u["gbuffers.depth"],
          roughness: u["gbuffers.roughness"],
        });
      }
      if (u.mp4_path) setSweepVideoUrl(u.mp4_path);
      setApiStatus(
        exportMp4 && u.mp4_path
          ? `Azimuth sweep MP4 rendered in ${res.duration_seconds ?? 0}s (${res.data?.gbuffer_backend}).`
          : `G-buffers & GLSL/TS engine compiled (${res.data?.gbuffer_backend}).`
      );
      onArtifactSaved?.("dynamic_relight_engine", res);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  // =========================================================================
  // 2. Three.js WebGL2 World Builder
  // =========================================================================
  const [archetype, setArchetype] = useState<ThreeArchetype>("studio_turntable");
  const [bayerShaderOn, setBayerShaderOn] = useState(false);
  const [turntablePlaying, setTurntablePlaying] = useState(true);
  const [frameIdx, setFrameIdx] = useState(0);
  const [cameraPreset, setCameraPreset] = useState<"hero" | "low" | "top">("hero");
  const [builtSceneUrl, setBuiltSceneUrl] = useState<string | null>(null);

  const threeMountRef = useRef<HTMLDivElement | null>(null);
  const threeStateRef = useRef({ bayerShaderOn, turntablePlaying, cameraPreset });
  threeStateRef.current = { bayerShaderOn, turntablePlaying, cameraPreset };

  useEffect(() => {
    if (mode !== "threejs_3d") return;
    const container = threeMountRef.current;
    if (!container) return;

    const w = container.clientWidth || 720;
    const h = container.clientHeight || 420;
    const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true, powerPreference: "high-performance" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.15;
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

    const keyLight = new THREE.DirectionalLight(0xffe6c2, 3.0);
    keyLight.position.set(4, 6, 4);
    keyLight.castShadow = true;
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0x6aa1ff, 1.5);
    rimLight.position.set(-4, 3, -4);
    scene.add(rimLight);
    scene.add(new THREE.HemisphereLight(0xdbeafe, 0x1e1b18, 0.55));
    scene.add(new THREE.GridHelper(14, 28, 0x3b3b45, 0x1e1e24));

    const heroGroup = new THREE.Group();
    scene.add(heroGroup);

    const pbrGold = new THREE.MeshStandardMaterial({ color: 0xe2a84b, roughness: 0.22, metalness: 0.85 });
    const pbrSlate = new THREE.MeshStandardMaterial({ color: 0x262930, roughness: 0.55, metalness: 0.25 });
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
      for (let i = 0; i < 14; i++) {
        const slab = addPart(new THREE.BoxGeometry(1.75, 0.14, 1.15), i % 3 === 0 ? pbrGold : pbrSlate, [0, 0.22 + i * 0.2, 0]);
        slab.rotation.y = i * 0.21;
      }
    } else if (archetype === "turtle_black_hole") {
      addPart(new THREE.IcosahedronGeometry(0.76, 3), pbrSlate, [0, 1.15, 0]);
      addPart(new THREE.TorusGeometry(1.5, 0.14, 24, 72), pbrGold, [0, 1.15, 0], [Math.PI * 0.42, 0.18, 0]);
      addPart(new THREE.TorusGeometry(2.05, 0.05, 16, 72), pbrGold, [0, 1.15, 0], [Math.PI * 0.56, -0.25, 0]);
    } else if (archetype === "stone_murmuration") {
      for (let i = 0; i < 28; i++) {
        const a = (i / 28) * Math.PI * 2;
        const r = 1.05 + (i % 4) * 0.32;
        addPart(
          new THREE.OctahedronGeometry(0.15 + (i % 4) * 0.04),
          i % 3 === 0 ? pbrGold : pbrSlate,
          [Math.cos(a) * r, 0.9 + Math.sin(a * 3) * 0.45, Math.sin(a) * r]
        );
      }
    } else {
      addPart(new THREE.CylinderGeometry(1.6, 1.75, 0.22, 48), pbrSlate, [0, 0.11, 0]);
      addPart(new THREE.TorusKnotGeometry(0.68, 0.2, 128, 24), pbrGold, [0, 1.3, 0]);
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
    setApiStatus(`Compiling deterministic Three.js world bundle (${archetype})...`);
    try {
      const preset = archetype === "twisted_skyline" || archetype === "studio_turntable" ? "r3f_cubes" : "paper_diorama";
      const res = await runWorkbenchTool<{ output_path?: string }>(
        "threejs_world",
        projectId,
        {
          operation: "build",
          preset,
          title: `Monebod ${archetype}`,
          render_mode: bayerShaderOn ? "semantic" : "cinematic",
          quality_tier: "production",
          interactive: true,
        }
      );
      const htmlUrl = res.primary_url || res.url_map?.output_path || res.artifact_urls?.[0];
      if (htmlUrl) setBuiltSceneUrl(htmlUrl);
      setApiStatus(`Built Three.js scene harness in ${res.duration_seconds ?? 0}s.`);
      onArtifactSaved?.("threejs_world", res);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  // =========================================================================
  // 3. Blender 4.5 LTS Procedural Film & MCP Socket Studio
  // =========================================================================
  const [mcpHost] = useState("127.0.0.1");
  const [mcpPort] = useState(9876);
  const [mcpConnected, setMcpConnected] = useState<boolean | null>(null);
  const [blenderEngine, setBlenderEngine] = useState<BlenderEngine>("CYCLES");
  const [samples, setSamples] = useState(32);
  const [frameStart, setFrameStart] = useState(1);
  const [frameEnd, setFrameEnd] = useState(24);
  const [polyhavenQuery, setPolyhavenQuery] = useState("studio_hdri_wood");
  const [polyhavenResults, setPolyhavenResults] = useState<Array<{ id: string; name?: string; categories?: string[] }>>([]);
  const [blenderMediaUrl, setBlenderMediaUrl] = useState<string>("/samples/3d-world-and-film/preview.mp4");
  const [blenderMediaKind, setBlenderMediaKind] = useState<"video" | "image">("video");

  const handlePingPort9876 = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Probing Blender 4.5 MCP IPv4 socket ${mcpHost}:${fmtNum(mcpPort, locale)}...`);
    try {
      const res = await runWorkbenchTool<{ connected?: boolean; socket_open?: boolean }>("blender_mcp_bridge", projectId, {
        operation: "health_probe",
        host: mcpHost,
        port: mcpPort,
      });
      const isUp = Boolean(res.data?.socket_open ?? res.data?.connected ?? false);
      setMcpConnected(isUp);
      setApiStatus(
        isUp
          ? `Blender MCP ${mcpHost}:${fmtNum(mcpPort, locale)} LIVE and ready.`
          : `MCP port ${mcpPort} is closed (Start Blender -> Interface: MCP for Blender), while headless CLI renders are ready immediately.`
      );
    } catch (err) {
      setMcpConnected(false);
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  const handleRenderBlenderPreset = async (preset: "lighthouse" | "badger_stationmaster") => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Launching headless Blender 4.5 batch render (${preset} · ${blenderEngine} · frames ${frameStart}..${frameEnd})...`);
    try {
      const res = await runWorkbenchTool<{ mp4_path?: string; frame_count?: number }>("blender_procedural_film", projectId, {
        preset,
        engine: blenderEngine,
        samples,
        start_frame: frameStart,
        end_frame: Math.min(frameEnd, frameStart + 23),
        fps: 24,
        width: 640,
        height: 360,
        assemble_mp4: true,
      });
      const mp4 = res.url_map?.mp4_path || res.artifact_urls?.find((u) => u.endsWith(".mp4") || u.includes(".mp4?"));
      const png = res.artifact_urls?.find((u) => u.includes(".png"));
      if (mp4) {
        setBlenderMediaUrl(mp4);
        setBlenderMediaKind("video");
      } else if (png) {
        setBlenderMediaUrl(png);
        setBlenderMediaKind("image");
      }
      setApiStatus(`Blender 4.5 rendered ${preset} cleanly in ${res.duration_seconds ?? 0}s!`);
      onArtifactSaved?.("blender_procedural_film", res);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  const handleRenderSemanticBlenderWorld = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus("Rendering Semantic Blender World still frame via Blender 4.5...");
    try {
      const res = await runWorkbenchTool<{ output_path?: string }>("blender_world", projectId, {
        operation: "render_still",
        width: 640,
        height: 360,
        samples,
        world_spec: { biome: "desert_observatory", hero_prop: "solar_monolith" },
      });
      const png = res.primary_url || res.artifact_urls?.find((u) => u.includes(".png"));
      if (png) {
        setBlenderMediaUrl(png);
        setBlenderMediaKind("image");
      }
      setApiStatus(`Semantic Blender 4.5 frame rendered in ${res.duration_seconds ?? 0}s!`);
      onArtifactSaved?.("blender_world", res);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  const handleSearchPolyhaven = async () => {
    setApiBusy(true);
    setApiError(null);
    setApiStatus(`Querying PolyHaven CC0 catalog for "${polyhavenQuery}"...`);
    try {
      const res = await runWorkbenchTool<{ assets?: Array<{ id: string; name?: string; categories?: string[] }> }>(
        "blender_mcp_bridge",
        projectId,
        {
          operation: "search_polyhaven_assets",
          asset_type: "all",
          query: polyhavenQuery,
          limit: 6,
          source: "http",
        }
      );
      const list = Array.isArray(res.data?.assets) ? res.data.assets : [];
      setPolyhavenResults(list);
      setApiStatus(`Found ${list.length} PolyHaven CC0 matches for "${polyhavenQuery}".`);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setApiBusy(false);
    }
  };

  const modes: Array<{ id: ViewportMode; label: string; icon: React.ReactNode }> = [
    { id: "relight_pbr", label: "Deferred PBR Relight", icon: <Lightbulb className="w-4 h-4" /> },
    { id: "threejs_3d", label: "Three.js WebGL2 Viewport", icon: <Box className="w-4 h-4" /> },
    { id: "blender_mcp", label: "Blender 4.5 Studio (:9876)", icon: <Server className="w-4 h-4" /> },
  ];

  return (
    <div
      dir={isRtl ? "rtl" : "ltr"}
      lang={isRtl ? "ar-KW" : "en"}
      className={`flex flex-col gap-4 rounded-xl border border-border bg-surface p-4 text-ink ${className}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs uppercase tracking-widest text-amber-studio">
              3D &amp; Deferred Relight Viewport
            </span>
            <span className="rounded bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-ink-2">
              {projectId}
            </span>
            <span className="rounded bg-surface-2 px-2 py-0.5 font-mono text-[11px] text-signal-blue">
              THREE r0.171 · Cook-Torrance · Blender 4.5 LTS
            </span>
          </div>
          <h2 className="mt-1 text-base font-semibold text-ink">
            Interactive Cook-Torrance G-Buffer Relighting, Three.js Worlds &amp; Blender 4.5 Studio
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
      {/* MODE 1: Deferred PBR Relighting on Real Studio Photos             */}
      {/* ================================================================= */}
      {mode === "relight_pbr" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="flex flex-col gap-3 lg:col-span-8">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-2 px-3 py-2">
              <div className="flex flex-wrap items-center gap-1.5">
                {RELIGHT_PRESETS.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => {
                      setRelightPresetId(p.id);
                      setSourcePhotoPath(p.sourcePath);
                      setGbufferUrls(p.gbuffers);
                    }}
                    className={`rounded border px-2 py-1 text-xs font-medium ${
                      relightPresetId === p.id
                        ? "border-amber-studio bg-amber-dim text-amber-studio"
                        : "border-border bg-surface text-ink-2"
                    }`}
                  >
                    {p.label}
                  </button>
                ))}
                <label className="inline-flex cursor-pointer items-center gap-1 rounded border border-border bg-surface px-2 py-1 text-xs text-ink hover:border-amber-studio">
                  <Upload className="w-3.5 h-3.5 text-amber-studio" /> Upload Photo
                  <input type="file" accept="image/*" hidden onChange={handlePhotoUpload} />
                </label>
              </div>
              <div className="flex flex-wrap items-center gap-1">
                {(["composite", "albedo", "normal", "depth", "roughness"] as GBufferView[]).map((id) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setGbufferView(id)}
                    className={`rounded border px-2 py-0.5 font-mono text-[10px] uppercase ${
                      gbufferView === id
                        ? "border-amber-studio bg-amber-dim text-amber-studio"
                        : "border-border bg-surface text-ink-2"
                    }`}
                  >
                    {id}
                  </button>
                ))}
              </div>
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
                  Az {fmtNum(azimuthDeg, locale)}° · El {fmtNum(elevationDeg, locale)}° · Z {fmtNum(lightDistZ, locale, 2)} · Drag to aim light
                </span>
              </div>
            </div>

            {sweepVideoUrl && (
              <div className="rounded-lg border border-border bg-surface-2 p-2">
                <div className="mb-1.5 flex items-center justify-between font-mono text-[11px] text-ink-2">
                  <span>Rendered Azimuth Sweep MP4</span>
                  <a href={sweepVideoUrl} download="relight_sweep.mp4" className="text-amber-studio hover:underline">
                    Download MP4
                  </a>
                </div>
                <video src={sweepVideoUrl} controls autoPlay loop muted playsInline className="aspect-video w-full rounded bg-black" />
              </div>
            )}
          </div>

          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-4">
            <div className="flex items-center justify-between font-mono text-xs uppercase tracking-wider text-ink-2">
              <span>Cook-Torrance Spotlight Rig</span>
              <Compass className="w-4 h-4 text-amber-studio" />
            </div>

            <label className="flex flex-col gap-1 font-mono text-xs text-ink-2">
              <div className="flex justify-between"><span>Azimuth</span><span>{fmtNum(azimuthDeg, locale)}°</span></div>
              <input type="range" min={-85} max={85} value={azimuthDeg} onChange={(e) => setAzimuthDeg(Number(e.target.value))} className="accent-amber-500" />
            </label>
            <label className="flex flex-col gap-1 font-mono text-xs text-ink-2">
              <div className="flex justify-between"><span>Elevation</span><span>{fmtNum(elevationDeg, locale)}°</span></div>
              <input type="range" min={5} max={85} value={elevationDeg} onChange={(e) => setElevationDeg(Number(e.target.value))} className="accent-amber-500" />
            </label>
            <label className="flex flex-col gap-1 font-mono text-xs text-ink-2">
              <div className="flex justify-between"><span>Intensity</span><span>{fmtNum(lightIntensity, locale, 1)}</span></div>
              <input type="range" min={0.8} max={9.0} step={0.1} value={lightIntensity} onChange={(e) => setLightIntensity(Number(e.target.value))} className="accent-amber-500" />
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="flex flex-col gap-1 font-mono text-[11px] text-ink-2">
                <span>Cone ({fmtNum(spotConeDeg, locale)}°)</span>
                <input type="range" min={6} max={36} value={spotConeDeg} onChange={(e) => setSpotConeDeg(Number(e.target.value))} className="accent-amber-500" />
              </label>
              <label className="flex flex-col gap-1 font-mono text-[11px] text-ink-2">
                <span>Penumbra ({fmtNum(spotPenumbraDeg, locale)}°)</span>
                <input type="range" min={14} max={55} value={spotPenumbraDeg} onChange={(e) => setSpotPenumbraDeg(Number(e.target.value))} className="accent-amber-500" />
              </label>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label className="flex flex-col gap-1 font-mono text-[11px] text-ink-2">
                <span>Depth Scale ({fmtNum(depthScale, locale, 2)})</span>
                <input type="range" min={0.15} max={0.95} step={0.01} value={depthScale} onChange={(e) => setDepthScale(Number(e.target.value))} className="accent-amber-500" />
              </label>
              <label className="flex flex-col gap-1 font-mono text-[11px] text-ink-2">
                <span>Ambient ({fmtNum(ambientLevel, locale, 2)})</span>
                <input type="range" min={0.05} max={1.5} step={0.05} value={ambientLevel} onChange={(e) => setAmbientLevel(Number(e.target.value))} className="accent-amber-500" />
              </label>
            </div>
            <div className="flex items-center justify-between rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-xs">
              <span className="text-ink-2">Beam Color</span>
              <input type="color" value={lightHex} onChange={(e) => setLightHex(e.target.value.toUpperCase())} className="h-5 w-8 cursor-pointer border-0 bg-transparent" />
            </div>

            <label className="flex items-center gap-2 font-mono text-[11px] text-ink-2">
              <input type="checkbox" checked={extractWithNb3} onChange={(e) => setExtractWithNb3(e.target.checked)} className="accent-amber-500" />
              Extract G-Buffers via Nano Banana 3 (vs Sobel)
            </label>

            <div className="grid grid-cols-1 gap-2">
              <button
                type="button"
                disabled={apiBusy}
                onClick={() => handleRunRelightEngine(false)}
                className="inline-flex items-center justify-center gap-2 rounded-lg border border-amber-studio/60 bg-amber-dim px-3 py-2 text-xs font-semibold text-amber-studio hover:bg-amber-studio hover:text-canvas disabled:opacity-50"
              >
                <Sparkles className="w-3.5 h-3.5" /> Extract G-Buffers &amp; Shader
              </button>
              <button
                type="button"
                disabled={apiBusy}
                onClick={() => handleRunRelightEngine(true)}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-amber-studio px-3 py-2 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
              >
                <Film className="w-3.5 h-3.5" /> Render Azimuth Sweep MP4
              </button>
            </div>
          </aside>
        </div>
      )}

      {/* ================================================================= */}
      {/* MODE 2: Three.js WebGL2 World Builder                             */}
      {/* ================================================================= */}
      {mode === "threejs_3d" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="flex flex-col gap-2 lg:col-span-8">
            <div className="relative h-[420px] w-full overflow-hidden rounded-lg border border-border bg-[#0d0e12]">
              <div ref={threeMountRef} className="h-full w-full" />
              <div className="pointer-events-none absolute left-3 top-3 rounded bg-canvas/85 px-2.5 py-1 font-mono text-[11px] text-ink">
                ACESFilmic · OrbitControls · Frame {fmtNum(frameIdx, locale)} · {bayerShaderOn ? "4x4 Bayer Halftone" : "Standard PBR"}
              </div>
            </div>
          </div>

          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-4">
            <div className="font-mono text-xs uppercase tracking-wider text-ink-2">Three.js World Assembly</div>
            <label className="flex flex-col gap-1 text-xs">
              <span className="font-mono text-[11px] text-ink-2">Procedural Archetype</span>
              <select
                value={archetype}
                onChange={(e) => setArchetype(e.target.value as ThreeArchetype)}
                className="rounded border border-border bg-surface px-2.5 py-1.5 text-xs text-ink"
              >
                <option value="studio_turntable">Studio Turntable Hero</option>
                <option value="turtle_black_hole">Orbital Singularity Rings</option>
                <option value="twisted_skyline">Twisted Brass Skyline</option>
                <option value="stone_murmuration">Suspended Octahedron Array</option>
              </select>
            </label>
            <div>
              <div className="mb-1.5 font-mono text-[11px] text-ink-2">Camera Preset</div>
              <div className="grid grid-cols-3 gap-1.5">
                {([["hero", "Hero 3/4"], ["low", "Low Angle"], ["top", "Top Plan"]] as const).map(([id, lbl]) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setCameraPreset(id)}
                    className={`rounded border px-2 py-1 text-xs ${
                      cameraPreset === id ? "border-amber-studio bg-amber-dim text-amber-studio" : "border-border bg-surface text-ink-2"
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>
            <label className="flex items-center justify-between rounded border border-border bg-surface px-2.5 py-2 font-mono text-xs text-ink-2">
              <span className="flex items-center gap-1.5"><Eye className="w-3.5 h-3.5 text-amber-studio" /> 4x4 Bayer Halftone</span>
              <input type="checkbox" checked={bayerShaderOn} onChange={(e) => setBayerShaderOn(e.target.checked)} className="accent-amber-500" />
            </label>
            <label className="flex items-center justify-between rounded border border-border bg-surface px-2.5 py-2 font-mono text-xs text-ink-2">
              <span className="flex items-center gap-1.5"><Play className="w-3.5 h-3.5 text-signal-green" /> Turntable Orbit</span>
              <input type="checkbox" checked={turntablePlaying} onChange={(e) => setTurntablePlaying(e.target.checked)} className="accent-amber-500" />
            </label>

            <button
              type="button"
              disabled={apiBusy}
              onClick={handleDispatchThreeWorld}
              className="mt-auto inline-flex items-center justify-center gap-2 rounded-lg bg-amber-studio px-3 py-2 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
            >
              <Box className="w-3.5 h-3.5" /> Build via threejs_world
            </button>

            {builtSceneUrl && (
              <a
                href={builtSceneUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-signal-green/60 bg-surface px-3 py-1.5 font-mono text-xs text-signal-green hover:bg-emerald-950/30"
              >
                <ExternalLink className="w-3.5 h-3.5" /> Open Built 3D Scene
              </a>
            )}
          </aside>
        </div>
      )}

      {/* ================================================================= */}
      {/* MODE 3: Blender 4.5 LTS Live Renderer & PolyHaven MCP             */}
      {/* ================================================================= */}
      {mode === "blender_mcp" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="flex flex-col gap-3 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-2 px-3 py-2">
              <div className="flex items-center gap-2">
                <span
                  className={`inline-block h-2.5 w-2.5 rounded-full ${
                    mcpConnected === true ? "bg-signal-green" : mcpConnected === false ? "bg-signal-red" : "bg-amber-studio"
                  }`}
                />
                <span className="font-mono text-xs font-semibold text-ink">
                  Blender 4.5 LTS · Socket {mcpHost}:{fmtNum(mcpPort, locale)}
                </span>
              </div>
              <button
                type="button"
                disabled={apiBusy}
                onClick={handlePingPort9876}
                className="inline-flex items-center gap-1.5 rounded border border-border bg-surface px-2.5 py-1 font-mono text-xs text-ink hover:border-amber-studio"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${apiBusy ? "animate-spin" : ""}`} /> Probe Port 9876
              </button>
            </div>

            <div className="relative overflow-hidden rounded-lg border border-border bg-black">
              {blenderMediaKind === "video" ? (
                <video key={blenderMediaUrl} src={blenderMediaUrl} controls autoPlay loop muted playsInline className="aspect-video w-full object-contain" />
              ) : (
                <img src={blenderMediaUrl} alt="Blender 4.5 render output" className="aspect-video w-full object-contain" />
              )}
              <a
                href={blenderMediaUrl}
                download
                className="absolute right-3 top-3 inline-flex items-center gap-1 rounded bg-canvas/85 px-2 py-1 font-mono text-[10px] text-amber-studio hover:underline"
              >
                <Download className="w-3 h-3" /> Save Render
              </a>
            </div>

            <div className="flex items-start gap-2.5 rounded-lg border border-amber-studio/40 bg-amber-dim p-2.5 text-[11px] text-ink">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-studio" />
              <span>
                Deadlock guard active: Blender animations execute through detached <code>blender --background</code> CLI batches (metal/CUDA/CPU) rather than blocking TCP MCP socket calls.
              </span>
            </div>
          </div>

          <aside className="flex flex-col gap-3 rounded-lg border border-border bg-surface-2 p-3 lg:col-span-5">
            <div className="font-mono text-xs uppercase tracking-wider text-ink-2">Headless Blender 4.5 Launchers</div>

            <div className="grid grid-cols-2 gap-2">
              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[10px] text-ink-2">Engine</span>
                <select
                  value={blenderEngine}
                  onChange={(e) => setBlenderEngine(e.target.value as BlenderEngine)}
                  className="rounded border border-border bg-surface px-2 py-1.5 font-mono text-xs text-ink"
                >
                  <option value="CYCLES">CYCLES</option>
                  <option value="BLENDER_EEVEE_NEXT">EEVEE Next</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[10px] text-ink-2">Samples</span>
                <input
                  type="number"
                  min={8}
                  max={256}
                  value={samples}
                  onChange={(e) => setSamples(Math.max(8, Number(e.target.value) || 16))}
                  className="rounded border border-border bg-surface px-2 py-1.5 font-mono text-xs text-ink"
                />
              </label>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[10px] text-ink-2">Start Frame</span>
                <input
                  type="number"
                  min={1}
                  value={frameStart}
                  onChange={(e) => setFrameStart(Math.max(1, Number(e.target.value) || 1))}
                  className="rounded border border-border bg-surface px-2 py-1 font-mono text-xs text-ink"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span className="font-mono text-[10px] text-ink-2">End Frame</span>
                <input
                  type="number"
                  min={1}
                  value={frameEnd}
                  onChange={(e) => setFrameEnd(Math.max(1, Number(e.target.value) || 24))}
                  className="rounded border border-border bg-surface px-2 py-1 font-mono text-xs text-ink"
                />
              </label>
            </div>

            <div className="flex flex-col gap-2">
              <button
                type="button"
                disabled={apiBusy}
                onClick={() => handleRenderBlenderPreset("lighthouse")}
                className="inline-flex items-center justify-between rounded-lg bg-amber-studio px-3 py-2 text-xs font-semibold text-canvas hover:opacity-90 disabled:opacity-50"
              >
                <span>Render Lighthouse Volumetric Film</span>
                <Film className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                disabled={apiBusy}
                onClick={() => handleRenderBlenderPreset("badger_stationmaster")}
                className="inline-flex items-center justify-between rounded-lg border border-border bg-surface px-3 py-2 text-xs font-medium text-ink hover:border-amber-studio disabled:opacity-50"
              >
                <span>Render Badger Stationmaster Rig</span>
                <Film className="w-3.5 h-3.5 text-amber-studio" />
              </button>
              <button
                type="button"
                disabled={apiBusy}
                onClick={handleRenderSemanticBlenderWorld}
                className="inline-flex items-center justify-between rounded-lg border border-border bg-surface px-3 py-2 text-xs font-medium text-ink hover:border-amber-studio disabled:opacity-50"
              >
                <span>Render Semantic World Still</span>
                <Sparkles className="w-3.5 h-3.5 text-signal-blue" />
              </button>
            </div>

            <div className="border-t border-border-soft pt-2">
              <div className="mb-1.5 font-mono text-[10px] uppercase text-ink-3">PolyHaven CC0 Search</div>
              <div className="flex gap-1.5">
                <input
                  type="text"
                  value={polyhavenQuery}
                  onChange={(e) => setPolyhavenQuery(e.target.value)}
                  className="flex-1 rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
                />
                <button
                  type="button"
                  disabled={apiBusy}
                  onClick={handleSearchPolyhaven}
                  className="inline-flex items-center gap-1 rounded border border-border bg-surface px-2.5 py-1.5 font-mono text-xs text-ink hover:border-amber-studio"
                >
                  <Search className="w-3 h-3" /> Search
                </button>
              </div>
              {polyhavenResults.length > 0 && (
                <div className="mt-2 flex max-h-28 flex-col gap-1 overflow-y-auto font-mono text-[11px]">
                  {polyhavenResults.map((a) => (
                    <div key={a.id} className="flex justify-between rounded bg-surface px-2 py-1 text-ink-2">
                      <span className="truncate text-ink">{a.name || a.id}</span>
                      <span className="text-[10px] text-amber-studio">{a.id}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </aside>
        </div>
      )}
    </div>
  );
};

export default ThreeDRelightViewport;
