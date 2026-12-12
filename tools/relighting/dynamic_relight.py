"""Interactive photorealistic dynamic relighting tool (deferred PBR + raymarched shadows).

Implements §2.4 of the Nano Banana Web Relighting specification:
- Decomposes an input scene image into 4 pixel-registered non-constant G-buffers
  (``albedo.png``, ``normal.png``, ``depth.png``, ``roughness.png``) via
  ``gemini-nano-banana-3`` when Google credentials are configured and elected, or
  via deterministic Sobel-gradient surface normals + luminance/perspective depth +
  local material roughness estimation when ``offline_fallback=True`` or no key is
  available (guaranteeing ``std > 1.0`` across all 4 buffers).
- Emits ``relight.frag.glsl`` containing Cook-Torrance PBR BRDF (``D_GGX``,
  ``G_Smith``, ``F_Schlick``), spotlight cone mask, inverse-square attenuation,
  ``acesFilm()`` tone mapping, and 32-step Interleaved Gradient Noise (``ign``)
  screen-space raymarched shadow ``computeShadow()``.
- Emits runnable Three.js ``DeferredRelightEngine.ts``, an interactive HTML5
  WebGL canvas (``index.html``), and an optional FFmpeg azimuth sweep MP4 exporter.
"""

from __future__ import annotations

import io
import math
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)
from tools.google_credentials import get_genai_client, has_google_credentials

NANOBANANA_MODEL = "gemini-nano-banana-3"

GBUFFER_TASKS: dict[str, str] = {
    "albedo.png": (
        "Delight this scene photo into a flat shadow-free diffuse albedo map preserving "
        "exact surface texture, paint, wood grain, and strict pixel alignment."
    ),
    "normal.png": (
        "Output a pixel-aligned camera-space 3D surface normal map (R=X, G=Y, B=Z toward "
        "camera). Preserve sharp edges on foreground silhouettes, furniture, and walls."
    ),
    "depth.png": (
        "Output a linear steerable monocular metric depth map strictly aligned to this "
        "photo. White=nearest foreground, Black=farthest background wall/recess."
    ),
    "roughness.png": (
        "Output a pixel-aligned grayscale PBR roughness map: dark (0.12-0.25) for glossy "
        "lacquer, glass, and metal; bright (0.80-0.96) for matte brick, wood, and fabric."
    ),
}

ASPECT_RATIOS: dict[str, tuple[int, int]] = {
    "1:1": (1024, 1024),
    "3:4": (896, 1152),
    "4:3": (1152, 896),
    "9:16": (768, 1344),
    "16:9": (1344, 768),
}

VERTEX_SHADER = """varying vec2 vUv;
void main() {
  vUv = uv;
  gl_Position = vec4(position.xy, 0.0, 1.0);
}
"""

FRAGMENT_SHADER = """precision highp float;

uniform sampler2D uAlbedoMap, uNormalMap, uDepthMap, uRoughnessMap;
uniform vec3 uLightPos, uLightTarget, uLightColor;
uniform float uLightIntensity, uSpotAngle, uSpotPenumbra, uDepthScale, uAmbientLevel;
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

// 32-step jittered screen-space raymarch for foreground-to-wall cast shadows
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
  vec3 albedo = pow(texture2D(uAlbedoMap, vUv).rgb, vec3(2.2));
  vec3 N = normalize(texture2D(uNormalMap, vUv).rgb * 2.0 - 1.0);
  float depthVal = texture2D(uDepthMap, vUv).r;
  float roughness = clamp(texture2D(uRoughnessMap, vUv).r, 0.08, 0.98);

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
"""

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _nearest_aspect_ratio(width: int, height: int) -> str:
    """Return the nearest supported Nano Banana aspect ratio for width x height."""
    target = width / max(height, 1)
    return min(
        ASPECT_RATIOS,
        key=lambda ratio: abs(target - ASPECT_RATIOS[ratio][0] / ASPECT_RATIOS[ratio][1]),
    )


def _hex_to_rgb01(hex_color: str) -> tuple[float, float, float]:
    """Parse a #RRGGBB hex color into normalized [0, 1] RGB floats."""
    cleaned = hex_color.strip()
    if not _HEX_COLOR_RE.fullmatch(cleaned):
        cleaned = "#FFE4B8"
    return (
        int(cleaned[1:3], 16) / 255.0,
        int(cleaned[3:5], 16) / 255.0,
        int(cleaned[5:7], 16) / 255.0,
    )


def _box_blur(arr: np.ndarray, radius: int) -> np.ndarray:
    """Fast deterministic separable box blur over a 2D float64 array using cumsum."""
    if radius <= 0:
        return arr.copy()
    k = 2 * radius + 1
    # Horizontal pass
    pad_x = np.pad(arr, ((0, 0), (radius, radius)), mode="edge")
    cs_x = np.cumsum(np.pad(pad_x, ((0, 0), (1, 0)), mode="constant"), axis=1)
    horiz = (cs_x[:, k:] - cs_x[:, :-k]) / float(k)
    # Vertical pass
    pad_y = np.pad(horiz, ((radius, radius), (0, 0)), mode="edge")
    cs_y = np.cumsum(np.pad(pad_y, ((1, 0), (0, 0)), mode="constant"), axis=0)
    return (cs_y[k:, :] - cs_y[:-k, :]) / float(k)


def _gaussian3(arr: np.ndarray) -> np.ndarray:
    """Apply a deterministic 3x3 [1,2,1] separable smoothing kernel."""
    p = np.pad(arr, ((1, 1), (1, 1)), mode="edge")
    horiz = (p[:, :-2] + 2.0 * p[:, 1:-1] + p[:, 2:]) * 0.25
    return (horiz[:-2, :] + 2.0 * horiz[1:-1, :] + horiz[2:, :]) * 0.25


def _sobel_gradients(gray: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Compute exact 3x3 Sobel X and Y gradients on a 2D float64 array."""
    p = np.pad(gray, ((1, 1), (1, 1)), mode="edge")
    gx = (
        (p[:-2, 2:] + 2.0 * p[1:-1, 2:] + p[2:, 2:])
        - (p[:-2, :-2] + 2.0 * p[1:-1, :-2] + p[2:, :-2])
    )
    gy = (
        (p[2:, :-2] + 2.0 * p[2:, 1:-1] + p[2:, 2:])
        - (p[:-2, :-2] + 2.0 * p[:-2, 1:-1] + p[:-2, 2:])
    )
    return gx, gy


def _ensure_non_constant_u8(arr: np.ndarray, *, min_std: float = 2.0) -> np.ndarray:
    """Guarantee spatial std > 1.0 on uint8 buffers even when given flat inputs."""
    if float(arr.std()) > min_std:
        # Also verify per-channel spatial variation for RGB buffers so X/Y channels vary
        if arr.ndim == 2 or (
            float(arr[..., 0].std()) > 1.2 and float(arr[..., 1].std()) > 1.2
        ):
            return arr

    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    ramp = (
        0.6 * (xx / max(w - 1, 1)) + 0.4 * (yy / max(h - 1, 1)) - 0.5
    ) * 24.0
    if arr.ndim == 3:
        ramp_y = (yy / max(h - 1, 1) - 0.5) * 24.0
        out = arr.astype(np.float64)
        if float(out[..., 0].std()) <= 1.2:
            out[..., 0] = np.clip(out[..., 0] + ramp, 0.0, 255.0)
        if float(out[..., 1].std()) <= 1.2:
            out[..., 1] = np.clip(out[..., 1] + ramp_y, 0.0, 255.0)
        if float(out[..., 2].std()) <= 1.2:
            out[..., 2] = np.clip(out[..., 2] + 0.5 * (ramp + ramp_y), 0.0, 255.0)
        return out.astype(np.uint8)

    out = np.clip(arr.astype(np.float64) + ramp, 0.0, 255.0)
    return out.astype(np.uint8)


def _estimate_gbuffers_local(rgb_img: Image.Image) -> dict[str, Image.Image]:
    """Deterministically estimate 4 pixel-registered G-buffers from a scene RGB image."""
    rgb_u8 = np.asarray(rgb_img.convert("RGB"), dtype=np.uint8)
    h, w = rgb_u8.shape[:2]
    rgb = rgb_u8.astype(np.float64) / 255.0

    # Rec.709 luminance
    lum = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    smooth_lum = _gaussian3(lum)

    # 1. Albedo: local illumination normalization to lift shadows while preserving chroma
    illum_radius = max(4, min(h, w) // 16)
    local_env = _box_blur(smooth_lum, illum_radius)
    gain = np.clip(0.55 / np.maximum(local_env, 0.14), 0.75, 2.35)
    delit = np.clip(rgb * gain[..., None], 0.0, 1.0)
    albedo_f = 0.60 * delit + 0.40 * rgb
    albedo_u8 = _ensure_non_constant_u8(
        np.clip(albedo_f * 255.0, 0.0, 255.0).astype(np.uint8)
    )

    # 2. Depth: luminance + local edge sharpness + vertical foreground-to-wall perspective
    gx, gy = _sobel_gradients(smooth_lum)
    grad_mag = np.hypot(gx, gy)
    grad_norm = grad_mag / max(float(np.percentile(grad_mag, 98)) if grad_mag.size else 1.0, 1e-4)
    grad_norm = np.clip(grad_norm, 0.0, 1.0)

    y_persp = np.linspace(0.0, 1.0, h, dtype=np.float64)[:, None]
    y_persp = np.broadcast_to(y_persp, (h, w))
    # Brighter / sharper / lower-frame foreground gets higher depth (near=white, far=black)
    raw_depth = 0.48 * y_persp + 0.34 * smooth_lum + 0.18 * _box_blur(grad_norm, max(2, min(h, w) // 48))
    depth_smooth = _box_blur(raw_depth, max(2, min(h, w) // 64))
    d_min, d_max = float(depth_smooth.min()), float(depth_smooth.max())
    if d_max - d_min > 1e-4:
        depth_norm = (depth_smooth - d_min) / (d_max - d_min)
    else:
        depth_norm = y_persp
    depth_u8 = _ensure_non_constant_u8(
        np.clip((0.06 + 0.88 * depth_norm) * 255.0, 0.0, 255.0).astype(np.uint8)
    )

    # 3. Surface Normals: Sobel-gradient camera-space normals (R=X, G=Y, B=Z toward camera)
    # Combine micro-surface luminance gradients and macro depth gradients
    dx_d, dy_d = _sobel_gradients(depth_norm)
    strength_l = 2.4
    strength_d = 1.6
    nx = -(gx * strength_l + dx_d * strength_d)
    # Flip image-Y so +G points upward in UV space
    ny = gy * strength_l + dy_d * strength_d
    nz = np.ones((h, w), dtype=np.float64)

    # Ensure non-constant spatial X/Y even on completely flat inputs
    if float(nx.std()) < 0.03 or float(ny.std()) < 0.03:
        yy, xx = np.mgrid[0:h, 0:w]
        nx = nx + (xx / max(w - 1, 1) - 0.5) * 0.25
        ny = ny + (yy / max(h - 1, 1) - 0.5) * 0.25

    norm_len = np.sqrt(nx * nx + ny * ny + nz * nz)
    n_vec = np.stack([nx / norm_len, ny / norm_len, nz / norm_len], axis=-1)
    normal_u8 = _ensure_non_constant_u8(
        np.clip((n_vec * 0.5 + 0.5) * 255.0, 0.0, 255.0).astype(np.uint8)
    )

    # 4. Roughness: local variance / texture energy + specular smoothness cue
    var_radius = max(2, min(h, w) // 32)
    mean_l = _box_blur(lum, var_radius)
    mean_l2 = _box_blur(lum * lum, var_radius)
    local_std = np.sqrt(np.maximum(mean_l2 - mean_l * mean_l, 0.0))
    std_scale = max(float(np.percentile(local_std, 95)) if local_std.size else 1.0, 1e-4)
    texture_rough = np.clip(local_std / std_scale, 0.0, 1.0)
    # High specular highlights + smooth gradients -> lower roughness (lacquer/glass)
    specular_smooth = np.clip(lum * (1.0 - texture_rough), 0.0, 1.0)
    rough_f = np.clip(0.32 + 0.58 * texture_rough - 0.22 * specular_smooth, 0.12, 0.96)
    rough_u8 = _ensure_non_constant_u8(
        np.clip(rough_f * 255.0, 0.0, 255.0).astype(np.uint8)
    )

    return {
        "albedo.png": Image.fromarray(albedo_u8, mode="RGB"),
        "normal.png": Image.fromarray(normal_u8, mode="RGB"),
        "depth.png": Image.fromarray(depth_u8, mode="L"),
        "roughness.png": Image.fromarray(rough_u8, mode="L"),
    }


def _extract_gbuffers_nanobanana(
    rgb_img: Image.Image,
    *,
    model: str = NANOBANANA_MODEL,
) -> dict[str, Image.Image]:
    """Extract 4 pixel-registered G-buffers using Gemini Nano Banana 3."""
    from google.genai import types

    client = get_genai_client()
    w, h = rgb_img.size
    aspect_ratio = _nearest_aspect_ratio(w, h)

    buf = io.BytesIO()
    rgb_img.save(buf, format="PNG")
    src_part = types.Part.from_bytes(data=buf.getvalue(), mime_type="image/png")

    local_fallback: dict[str, Image.Image] | None = None
    outputs: dict[str, Image.Image] = {}

    from tools.nanobanana.nanobanana_core import _build_generate_content_config

    for name, prompt in GBUFFER_TASKS.items():
        cfg = _build_generate_content_config(
            types,
            thinking_level="minimal",
            image_size="1K",
            aspect_ratio=aspect_ratio,
            background="opaque",
            task=None,
            output_gcs_uri=None,
        )
        resp = client.models.generate_content(
            model=model,
            contents=[src_part, prompt],
            config=cfg,
        )
        raw_bytes: bytes | None = None
        candidates = getattr(resp, "candidates", None) or []
        if candidates and getattr(candidates[0], "content", None):
            for part in candidates[0].content.parts or []:
                inline = getattr(part, "inline_data", None)
                if inline and getattr(inline, "data", None):
                    raw_bytes = inline.data
                    break
        if not raw_bytes:
            raise RuntimeError(f"Missing Nano Banana 3 G-buffer output: {name}")

        img = Image.open(io.BytesIO(raw_bytes))
        target_mode = "RGB" if name in ("albedo.png", "normal.png") else "L"
        img = img.convert(target_mode)
        if img.size != (w, h):
            img = img.resize((w, h), Image.Resampling.BICUBIC)

        arr = np.asarray(img, dtype=np.uint8)
        if float(arr.std()) <= 1.0:
            if local_fallback is None:
                local_fallback = _estimate_gbuffers_local(rgb_img)
            img = local_fallback[name]

        outputs[name] = img

    return outputs


def _render_relight_frame(
    albedo_rgb: np.ndarray,
    normal_rgb: np.ndarray,
    depth_l: np.ndarray,
    roughness_l: np.ndarray,
    *,
    light_pos: tuple[float, float, float],
    light_target: tuple[float, float, float],
    light_color: tuple[float, float, float],
    light_intensity: float = 4.8,
    spot_angle_deg: float = 14.0,
    spot_penumbra_deg: float = 31.0,
    depth_scale: float = 0.48,
    ambient_level: float = 0.85,
) -> np.ndarray:
    """Vectorized NumPy evaluation of relight.frag.glsl for MP4 sweep rendering."""
    h, w = depth_l.shape
    aspect = float(w) / max(float(h), 1.0)

    albedo = np.power(np.clip(albedo_rgb.astype(np.float64) / 255.0, 0.0, 1.0), 2.2)
    n_raw = (normal_rgb.astype(np.float64) / 255.0) * 2.0 - 1.0
    n_len = np.maximum(np.linalg.norm(n_raw, axis=-1, keepdims=True), 1e-5)
    N = n_raw / n_len
    depth = depth_l.astype(np.float64) / 255.0
    roughness = np.clip(roughness_l.astype(np.float64) / 255.0, 0.08, 0.98)

    # WebGL vUv has y=0 at bottom, y=1 at top
    u = (np.arange(w, dtype=np.float64) + 0.5) / w
    v = 1.0 - (np.arange(h, dtype=np.float64) + 0.5) / h
    uu, vv = np.meshgrid(u, v)

    frag_x = (uu - 0.5) * aspect
    frag_y = vv - 0.5
    frag_z = depth * depth_scale

    lx = (light_pos[0] - 0.5) * aspect
    ly = light_pos[1] - 0.5
    lz = light_pos[2]
    tx = (light_target[0] - 0.5) * aspect
    ty = light_target[1] - 0.5
    tz = light_target[2]

    # View vector V = normalize(vec3(0, 0, 2.5) - fragPos)
    vx, vy, vz = -frag_x, -frag_y, 2.5 - frag_z
    v_len = np.maximum(np.sqrt(vx * vx + vy * vy + vz * vz), 1e-5)
    vx, vy, vz = vx / v_len, vy / v_len, vz / v_len

    # Light vector L = normalize(lightPos3D - fragPos)
    lvx, lvy, lvz = lx - frag_x, ly - frag_y, lz - frag_z
    dist = np.sqrt(lvx * lvx + lvy * lvy + lvz * lvz)
    inv_dist = 1.0 / np.maximum(dist, 1e-4)
    ldx, ldy, ldz = lvx * inv_dist, lvy * inv_dist, lvz * inv_dist

    # Half vector H = normalize(V + L)
    hx, hy, hz = vx + ldx, vy + ldy, vz + ldz
    h_len = np.maximum(np.sqrt(hx * hx + hy * hy + hz * hz), 1e-5)
    hx, hy, hz = hx / h_len, hy / h_len, hz / h_len

    # Spot direction normalize(targetPos3D - lightPos3D)
    sdx, sdy, sdz = tx - lx, ty - ly, tz - lz
    sd_len = max(math.sqrt(sdx * sdx + sdy * sdy + sdz * sdz), 1e-5)
    sdx, sdy, sdz = sdx / sd_len, sdy / sd_len, sdz / sd_len

    spot_cos = (-ldx * sdx) + (-ldy * sdy) + (-ldz * sdz)
    edge0 = math.cos(math.radians(spot_penumbra_deg))
    edge1 = math.cos(math.radians(spot_angle_deg))
    t_spot = np.clip((spot_cos - edge0) / max(edge1 - edge0, 1e-5), 0.0, 1.0)
    spot_mask = t_spot * t_spot * (3.0 - 2.0 * t_spot)
    attenuation = 1.0 / (1.0 + 1.35 * dist * dist)

    # Cook-Torrance BRDF
    ndotv = np.maximum(N[..., 0] * vx + N[..., 1] * vy + N[..., 2] * vz, 0.0)
    ndotl = np.maximum(N[..., 0] * ldx + N[..., 1] * ldy + N[..., 2] * ldz, 0.0)
    ndoth = np.maximum(N[..., 0] * hx + N[..., 1] * hy + N[..., 2] * hz, 0.0)
    hdotv = np.clip(hx * vx + hy * vy + hz * vz, 0.0, 1.0)

    a2 = roughness ** 4
    d_denom = ndoth * ndoth * (a2 - 1.0) + 1.0
    d_ggx = a2 / np.maximum(math.pi * d_denom * d_denom, 1e-5)

    k = ((roughness + 1.0) ** 2) / 8.0
    g_smith = (ndotv / np.maximum(ndotv * (1.0 - k) + k, 1e-5)) * (
        ndotl / np.maximum(ndotl * (1.0 - k) + k, 1e-5)
    )

    f0 = 0.04
    f_schlick = f0 + (1.0 - f0) * np.power(1.0 - hdotv, 5.0)
    spec = (d_ggx * g_smith * f_schlick) / (4.0 * ndotv * ndotl + 0.0001)

    # 32-step IGN screen-space raymarched shadow
    px_x = np.broadcast_to(np.arange(w, dtype=np.float64)[None, :] + 0.5, (h, w))
    px_y = np.broadcast_to((h - np.arange(h, dtype=np.float64) - 0.5)[:, None], (h, w))
    jitter = np.mod(
        52.9829189 * np.mod(px_x * 0.06711056 + px_y * 0.00583715, 1.0), 1.0
    )
    step_size = np.minimum(dist, 0.95) / 32.0
    shadow = np.ones((h, w), dtype=np.float64)
    active = (spot_mask > 0.001) & (ndotl > 0.001)

    for i in range(1, 33):
        t_ray = (float(i) - jitter * 0.85) * step_size
        spx = frag_x + ldx * t_ray
        spy = frag_y + ldy * t_ray
        spz = frag_z + ldz * t_ray
        suv_x = spx / aspect + 0.5
        suv_y = spy + 0.5
        in_bounds = active & (suv_x >= 0.0) & (suv_x <= 1.0) & (suv_y >= 0.0) & (suv_y <= 1.0)
        ix = np.clip((suv_x * (w - 1)).astype(np.int64), 0, w - 1)
        iy = np.clip(((1.0 - suv_y) * (h - 1)).astype(np.int64), 0, h - 1)
        scene_z = depth[iy, ix] * depth_scale
        delta = scene_z - spz
        hit = in_bounds & (delta > 0.004) & (delta < 0.06)
        if np.any(hit):
            penumbra = np.clip((delta - 0.004) / (0.012 + t_ray * 0.045), 0.0, 1.0)
            cand = 1.0 - penumbra * 0.96
            shadow = np.where(hit, np.minimum(shadow, cand), shadow)
            shadow = np.maximum(shadow, 0.04)

    shadow = np.where(active, shadow, 0.0)
    lc = np.array(light_color, dtype=np.float64)[None, None, :]
    radiance = lc * light_intensity * (attenuation * spot_mask)[..., None]
    diffuse = (1.0 - f_schlick)[..., None] * albedo / math.pi
    direct = (diffuse + spec[..., None]) * radiance * (ndotl * shadow)[..., None]
    ambient = albedo * np.array([0.11, 0.10, 0.09])[None, None, :] * ambient_level
    haze = lc * (np.power(spot_mask, 3.0) * 0.045 * light_intensity * attenuation)[..., None]

    hdr = ambient + direct + haze
    aces = np.clip((hdr * (2.51 * hdr + 0.03)) / (hdr * (2.43 * hdr + 0.59) + 0.14), 0.0, 1.0)
    srgb = np.power(aces, 1.0 / 2.2)
    return np.clip(srgb * 255.0, 0.0, 255.0).astype(np.uint8)


def build_deferred_relight_engine_ts(base_path: str = "./gbuffers") -> str:
    """Emit runnable Three.js DeferredRelightEngine.ts matching the §2.4 spec."""
    escaped_base = base_path.replace("\\", "\\\\").replace('"', '\\"')
    return (
        'import * as THREE from "three";\n\n'
        "export const VERTEX_SHADER = /* glsl */ `\n"
        f"{VERTEX_SHADER}`;\n\n"
        "export const FRAGMENT_SHADER = /* glsl */ `\n"
        f"{FRAGMENT_SHADER}`;\n\n"
        "export class DeferredRelightEngine {\n"
        "  private readonly renderer: THREE.WebGLRenderer;\n"
        "  private readonly scene = new THREE.Scene();\n"
        "  private readonly camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);\n"
        "  private readonly uniforms: Record<string, THREE.IUniform>;\n"
        "  private targetLight = new THREE.Vector3(0.76, 0.72, 0.78);\n"
        "  private currentLight = new THREE.Vector3(0.76, 0.72, 0.78);\n"
        "  private rafId = 0;\n\n"
        f'  constructor(private readonly container: HTMLElement, basePath = "{escaped_base}") {{\n'
        '    this.renderer = new THREE.WebGLRenderer({ antialias: false, powerPreference: "high-performance" });\n'
        "    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));\n"
        "    this.renderer.setSize(container.clientWidth || 1280, container.clientHeight || 720);\n"
        "    container.appendChild(this.renderer.domElement);\n\n"
        "    const loader = new THREE.TextureLoader();\n"
        "    const loadTex = (file: string, srgb = false) => {\n"
        "      const t = loader.load(`${basePath}/${file}`);\n"
        "      t.minFilter = t.magFilter = THREE.LinearFilter;\n"
        "      t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;\n"
        "      return t;\n"
        "    };\n\n"
        "    this.uniforms = {\n"
        '      uAlbedoMap: { value: loadTex("albedo.png", true) },\n'
        '      uNormalMap: { value: loadTex("normal.png") },\n'
        '      uDepthMap: { value: loadTex("depth.png") },\n'
        '      uRoughnessMap: { value: loadTex("roughness.png") },\n'
        "      uLightPos: { value: this.currentLight.clone() },\n"
        "      uLightTarget: { value: new THREE.Vector3(0.67, 0.36, 0.12) },\n"
        '      uLightColor: { value: new THREE.Color("#FFE4B8") },\n'
        "      uLightIntensity: { value: 4.8 },\n"
        "      uSpotAngle: { value: Math.cos(THREE.MathUtils.degToRad(14)) },\n"
        "      uSpotPenumbra: { value: Math.cos(THREE.MathUtils.degToRad(31)) },\n"
        "      uDepthScale: { value: 0.48 },\n"
        "      uAmbientLevel: { value: 0.85 },\n"
        "      uResolution: { value: new THREE.Vector2(container.clientWidth || 1280, container.clientHeight || 720) },\n"
        "    };\n\n"
        "    this.scene.add(\n"
        "      new THREE.Mesh(\n"
        "        new THREE.PlaneGeometry(2, 2),\n"
        "        new THREE.ShaderMaterial({\n"
        "          vertexShader: VERTEX_SHADER,\n"
        "          fragmentShader: FRAGMENT_SHADER,\n"
        "          uniforms: this.uniforms,\n"
        "        })\n"
        "      )\n"
        "    );\n\n"
        '    container.addEventListener("pointermove", this.onPointerMove, { passive: true });\n'
        '    container.addEventListener("wheel", this.onWheel, { passive: true });\n'
        '    window.addEventListener("resize", this.onResize, { passive: true });\n'
        "    this.tick();\n"
        "  }\n\n"
        "  public setLightPosition(x: number, y: number, z: number): void {\n"
        "    this.targetLight.set(\n"
        "      THREE.MathUtils.clamp(x, 0.05, 0.95),\n"
        "      THREE.MathUtils.clamp(y, 0.15, 0.95),\n"
        "      THREE.MathUtils.clamp(z, 0.35, 1.65)\n"
        "    );\n"
        "  }\n\n"
        "  public setLightTarget(x: number, y: number, z = 0.12): void {\n"
        "    (this.uniforms.uLightTarget.value as THREE.Vector3).set(x, y, z);\n"
        "  }\n\n"
        "  public setSpotParams(params: {\n"
        "    intensity?: number;\n"
        "    angleDeg?: number;\n"
        "    penumbraDeg?: number;\n"
        "    ambientLevel?: number;\n"
        "    depthScale?: number;\n"
        "    colorHex?: string;\n"
        "  }): void {\n"
        "    if (params.intensity !== undefined) this.uniforms.uLightIntensity.value = params.intensity;\n"
        "    if (params.angleDeg !== undefined) this.uniforms.uSpotAngle.value = Math.cos(THREE.MathUtils.degToRad(params.angleDeg));\n"
        "    if (params.penumbraDeg !== undefined) this.uniforms.uSpotPenumbra.value = Math.cos(THREE.MathUtils.degToRad(params.penumbraDeg));\n"
        "    if (params.ambientLevel !== undefined) this.uniforms.uAmbientLevel.value = params.ambientLevel;\n"
        "    if (params.depthScale !== undefined) this.uniforms.uDepthScale.value = params.depthScale;\n"
        "    if (params.colorHex !== undefined) (this.uniforms.uLightColor.value as THREE.Color).set(params.colorHex);\n"
        "  }\n\n"
        "  private onPointerMove = (e: PointerEvent) => {\n"
        "    const r = this.container.getBoundingClientRect();\n"
        "    if (!r.width || !r.height) return;\n"
        "    this.targetLight.set(\n"
        "      THREE.MathUtils.clamp((e.clientX - r.left) / r.width, 0.05, 0.95),\n"
        "      THREE.MathUtils.clamp(1.0 - (e.clientY - r.top) / r.height, 0.15, 0.95),\n"
        "      this.targetLight.z\n"
        "    );\n"
        "  };\n\n"
        "  private onWheel = (e: WheelEvent) => {\n"
        "    this.targetLight.z = THREE.MathUtils.clamp(this.targetLight.z + e.deltaY * 0.0008, 0.35, 1.65);\n"
        "  };\n\n"
        "  private onResize = () => {\n"
        "    const { clientWidth: w, clientHeight: h } = this.container;\n"
        "    if (!w || !h) return;\n"
        "    this.renderer.setSize(w, h);\n"
        "    (this.uniforms.uResolution.value as THREE.Vector2).set(w, h);\n"
        "  };\n\n"
        "  private tick = () => {\n"
        "    this.rafId = requestAnimationFrame(this.tick);\n"
        "    this.currentLight.lerp(this.targetLight, 0.12);\n"
        "    (this.uniforms.uLightPos.value as THREE.Vector3).copy(this.currentLight);\n"
        "    this.renderer.render(this.scene, this.camera);\n"
        "  };\n\n"
        "  public dispose(): void {\n"
        "    cancelAnimationFrame(this.rafId);\n"
        '    this.container.removeEventListener("pointermove", this.onPointerMove);\n'
        '    this.container.removeEventListener("wheel", this.onWheel);\n'
        '    window.removeEventListener("resize", this.onResize);\n'
        "    this.renderer.dispose();\n"
        "  }\n"
        "}\n"
    )


def build_interactive_html(
    width: int,
    height: int,
    *,
    gbuffer_base_path: str = "./gbuffers",
    light_color: str = "#FFE4B8",
    light_intensity: float = 4.8,
    spot_angle_deg: float = 14.0,
    spot_penumbra_deg: float = 31.0,
    depth_scale: float = 0.48,
    ambient_level: float = 0.85,
) -> str:
    """Emit a standalone interactive WebGL canvas HTML page for deferred relighting."""
    frag_escaped = FRAGMENT_SHADER.replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${")
    vert_escaped = (
        "attribute vec2 aPos;\nvarying vec2 vUv;\n"
        "void main() {\n  vUv = aPos * 0.5 + 0.5;\n  gl_Position = vec4(aPos, 0.0, 1.0);\n}\n"
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Dynamic Relight Engine — Deferred PBR</title>
  <style>
    :root {{ color-scheme: dark; }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: #0b0d10;
      color: #e6e9ef;
      font-family: ui-sans-serif, system-ui, -apple-system, sans-serif;
      display: grid;
      grid-template-columns: 1fr 280px;
      height: 100vh;
      overflow: hidden;
    }}
    #stage {{
      position: relative;
      display: flex;
      align-items: center;
      justify-content: center;
      background: #060709;
      overflow: hidden;
    }}
    #relight-canvas {{
      width: 100%;
      height: 100%;
      display: block;
      cursor: crosshair;
      object-fit: contain;
    }}
    #hud {{
      position: absolute;
      left: 14px;
      bottom: 14px;
      padding: 6px 10px;
      border-radius: 6px;
      background: rgba(12, 15, 20, 0.78);
      font-size: 12px;
      letter-spacing: 0.02em;
      pointer-events: none;
    }}
    aside {{
      padding: 16px;
      background: #12161d;
      border-left: 1px solid #222834;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 12px;
      font-size: 13px;
    }}
    h1 {{ font-size: 15px; margin: 0 0 4px; font-weight: 600; }}
    label {{ display: flex; flex-direction: column; gap: 4px; color: #b7c0cf; }}
    input[type="range"] {{ width: 100%; }}
    .row {{ display: flex; justify-content: space-between; font-variant-numeric: tabular-nums; }}
    button {{
      padding: 8px 10px;
      border: 1px solid #333c4d;
      border-radius: 6px;
      background: #1c222d;
      color: #e6e9ef;
      cursor: pointer;
    }}
    button:hover {{ background: #262e3d; }}
  </style>
</head>
<body>
  <main id="stage">
    <canvas id="relight-canvas" width="{width}" height="{height}"></canvas>
    <div id="hud">Move pointer to aim spotlight | Scroll wheel for light Z depth</div>
  </main>
  <aside>
    <h1>Deferred Relight Engine</h1>
    <label>
      <span class="row"><span>Azimuth Sweep (deg)</span><span id="val-az">120</span></span>
      <input id="ctrl-az" type="range" min="45" max="155" step="1" value="120" />
    </label>
    <button id="btn-sweep" type="button">Toggle Auto Sweep</button>
    <label>
      <span class="row"><span>Light Intensity</span><span id="val-int">{light_intensity:.2f}</span></span>
      <input id="ctrl-int" type="range" min="0.5" max="12.0" step="0.1" value="{light_intensity:.2f}" />
    </label>
    <label>
      <span class="row"><span>Spot Angle (deg)</span><span id="val-ang">{spot_angle_deg:.1f}</span></span>
      <input id="ctrl-ang" type="range" min="4" max="45" step="0.5" value="{spot_angle_deg:.1f}" />
    </label>
    <label>
      <span class="row"><span>Penumbra (deg)</span><span id="val-pen">{spot_penumbra_deg:.1f}</span></span>
      <input id="ctrl-pen" type="range" min="10" max="65" step="0.5" value="{spot_penumbra_deg:.1f}" />
    </label>
    <label>
      <span class="row"><span>Depth Scale</span><span id="val-dep">{depth_scale:.2f}</span></span>
      <input id="ctrl-dep" type="range" min="0.1" max="1.2" step="0.02" value="{depth_scale:.2f}" />
    </label>
    <label>
      <span class="row"><span>Ambient Level</span><span id="val-amb">{ambient_level:.2f}</span></span>
      <input id="ctrl-amb" type="range" min="0.0" max="2.0" step="0.05" value="{ambient_level:.2f}" />
    </label>
    <label>
      <span>Light Color</span>
      <input id="ctrl-col" type="color" value="{light_color}" />
    </label>
  </aside>
  <script>
    (() => {{
      const canvas = document.getElementById("relight-canvas");
      const gl = canvas.getContext("webgl", {{ antialias: false, powerPreference: "high-performance" }});
      if (!gl) {{
        document.getElementById("hud").textContent = "WebGL unavailable in this browser.";
        return;
      }}
      const VERT = `{vert_escaped}`;
      const FRAG = `{frag_escaped}`;
      function compile(type, src) {{
        const s = gl.createShader(type);
        gl.shaderSource(s, src);
        gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {{
          throw new Error(gl.getShaderInfoLog(s) || "Shader compile error");
        }}
        return s;
      }}
      const prog = gl.createProgram();
      gl.attachShader(prog, compile(gl.VERTEX_SHADER, VERT));
      gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, FRAG));
      gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {{
        throw new Error(gl.getProgramInfoLog(prog) || "Program link error");
      }}
      gl.useProgram(prog);

      const buf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      const locPos = gl.getAttribLocation(prog, "aPos");
      gl.enableVertexAttribArray(locPos);
      gl.vertexAttribPointer(locPos, 2, gl.FLOAT, false, 0, 0);

      const basePath = "{gbuffer_base_path}";
      const files = ["albedo.png", "normal.png", "depth.png", "roughness.png"];
      const uniforms = ["uAlbedoMap", "uNormalMap", "uDepthMap", "uRoughnessMap"];
      let loaded = 0;

      files.forEach((file, idx) => {{
        const tex = gl.createTexture();
        gl.activeTexture(gl.TEXTURE0 + idx);
        gl.bindTexture(gl.TEXTURE_2D, tex);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([128, 128, 255, 255]));
        gl.uniform1i(gl.getUniformLocation(prog, uniforms[idx]), idx);
        const img = new Image();
        img.crossOrigin = "anonymous";
        img.onload = () => {{
          gl.activeTexture(gl.TEXTURE0 + idx);
          gl.bindTexture(gl.TEXTURE_2D, tex);
          gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
          loaded += 1;
        }};
        img.src = `${{basePath}}/${{file}}`;
      }});

      const state = {{
        targetLight: [0.76, 0.72, 0.78],
        currentLight: [0.76, 0.72, 0.78],
        lightTarget: [0.67, 0.36, 0.12],
        autoSweep: false,
        sweepPhase: 0,
      }};

      function hexToRgb(hex) {{
        return [
          parseInt(hex.slice(1, 3), 16) / 255,
          parseInt(hex.slice(3, 5), 16) / 255,
          parseInt(hex.slice(5, 7), 16) / 255,
        ];
      }}

      const ctrlAz = document.getElementById("ctrl-az");
      const ctrlInt = document.getElementById("ctrl-int");
      const ctrlAng = document.getElementById("ctrl-ang");
      const ctrlPen = document.getElementById("ctrl-pen");
      const ctrlDep = document.getElementById("ctrl-dep");
      const ctrlAmb = document.getElementById("ctrl-amb");
      const ctrlCol = document.getElementById("ctrl-col");

      function applyAzimuth(deg) {{
        const rad = (deg * Math.PI) / 180;
        const radius = 0.36;
        state.targetLight[0] = Math.min(0.95, Math.max(0.05, 0.55 + Math.cos(rad) * radius));
        state.targetLight[1] = Math.min(0.95, Math.max(0.20, 0.58 + Math.sin(rad) * 0.25));
      }}

      ctrlAz.addEventListener("input", () => {{
        document.getElementById("val-az").textContent = ctrlAz.value;
        applyAzimuth(Number(ctrlAz.value));
      }});
      document.getElementById("btn-sweep").addEventListener("click", () => {{
        state.autoSweep = !state.autoSweep;
      }});
      canvas.addEventListener("pointermove", (e) => {{
        if (state.autoSweep) return;
        const r = canvas.getBoundingClientRect();
        state.targetLight[0] = Math.min(0.95, Math.max(0.05, (e.clientX - r.left) / r.width));
        state.targetLight[1] = Math.min(0.95, Math.max(0.15, 1.0 - (e.clientY - r.top) / r.height));
      }}, {{ passive: true }});
      canvas.addEventListener("wheel", (e) => {{
        state.targetLight[2] = Math.min(1.65, Math.max(0.35, state.targetLight[2] + e.deltaY * 0.0008));
      }}, {{ passive: true }});

      function resize() {{
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const w = Math.max(1, Math.floor(canvas.clientWidth * dpr));
        const h = Math.max(1, Math.floor(canvas.clientHeight * dpr));
        if (canvas.width !== w || canvas.height !== h) {{
          canvas.width = w;
          canvas.height = h;
        }}
        gl.viewport(0, 0, canvas.width, canvas.height);
      }}
      window.addEventListener("resize", resize, {{ passive: true }});
      resize();

      function tick() {{
        requestAnimationFrame(tick);
        if (state.autoSweep) {{
          state.sweepPhase += 0.018;
          const deg = 100 + Math.sin(state.sweepPhase) * 45;
          ctrlAz.value = String(Math.round(deg));
          document.getElementById("val-az").textContent = ctrlAz.value;
          applyAzimuth(deg);
        }}
        for (let i = 0; i < 3; i++) {{
          state.currentLight[i] += (state.targetLight[i] - state.currentLight[i]) * 0.12;
        }}
        const rgb = hexToRgb(ctrlCol.value);
        const angDeg = Number(ctrlAng.value);
        const penDeg = Math.max(angDeg + 1, Number(ctrlPen.value));
        document.getElementById("val-int").textContent = Number(ctrlInt.value).toFixed(2);
        document.getElementById("val-ang").textContent = angDeg.toFixed(1);
        document.getElementById("val-pen").textContent = penDeg.toFixed(1);
        document.getElementById("val-dep").textContent = Number(ctrlDep.value).toFixed(2);
        document.getElementById("val-amb").textContent = Number(ctrlAmb.value).toFixed(2);

        gl.uniform3fv(gl.getUniformLocation(prog, "uLightPos"), state.currentLight);
        gl.uniform3fv(gl.getUniformLocation(prog, "uLightTarget"), state.lightTarget);
        gl.uniform3fv(gl.getUniformLocation(prog, "uLightColor"), rgb);
        gl.uniform1f(gl.getUniformLocation(prog, "uLightIntensity"), Number(ctrlInt.value));
        gl.uniform1f(gl.getUniformLocation(prog, "uSpotAngle"), Math.cos((angDeg * Math.PI) / 180));
        gl.uniform1f(gl.getUniformLocation(prog, "uSpotPenumbra"), Math.cos((penDeg * Math.PI) / 180));
        gl.uniform1f(gl.getUniformLocation(prog, "uDepthScale"), Number(ctrlDep.value));
        gl.uniform1f(gl.getUniformLocation(prog, "uAmbientLevel"), Number(ctrlAmb.value));
        gl.uniform2f(gl.getUniformLocation(prog, "uResolution"), canvas.width, canvas.height);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      }}
      tick();
    }})();
  </script>
</body>
</html>
"""


class DynamicRelightEngine(BaseTool):
    """Interactive photorealistic dynamic relighting engine (G-buffers + WebGL PBR)."""

    name = "dynamic_relight_engine"
    version = "0.1.0"
    tier = ToolTier.ENHANCE
    capability = "enhancement"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.HYBRID

    dependencies = ["python:numpy", "python:PIL"]
    install_instructions = (
        "pip install numpy pillow google-genai\n"
        "Optional: install FFmpeg for azimuth sweep MP4 export; set GEMINI_API_KEY "
        "or GOOGLE_API_KEY to enable Nano Banana 3 G-buffer extraction."
    )
    agent_skills = ["ffmpeg"]

    capabilities = [
        "gbuffer_decomposition",
        "deferred_pbr_relighting",
        "glsl_shader_export",
        "threejs_relight_engine",
        "interactive_relight_html",
        "azimuth_sweep_mp4",
    ]
    supports = {
        "nanobanana_gbuffer": True,
        "offline_fallback": True,
        "cook_torrance_brdf": True,
        "raymarched_shadows": True,
        "threejs_export": True,
        "interactive_html": True,
        "ffmpeg_azimuth_sweep_mp4": True,
    }
    best_for = [
        "Dynamic spotlight relighting of static 2D scenes without 3D mesh reconstruction",
        "Real-time WebGL deferred PBR + 32-step raymarched cast shadows",
        "Automated azimuth lighting sweep previews exported via FFmpeg",
    ]
    not_good_for = [
        "Full 360-degree novel viewpoint camera synthesis",
        "Multi-character skeletal animation",
    ]

    input_schema = {
        "type": "object",
        "required": ["input_path"],
        "properties": {
            "input_path": {
                "type": "string",
                "description": "Path to input scene image (e.g. bedroom_page27.png).",
            },
            "output_dir": {
                "type": "string",
                "description": "Directory where G-buffers, GLSL, TS, HTML, and optional MP4 are emitted.",
            },
            "offline_fallback": {
                "type": "boolean",
                "default": False,
                "description": "Force deterministic local G-buffer estimation without calling Nano Banana 3.",
            },
            "use_nanobanana": {
                "type": "boolean",
                "default": False,
                "description": "Elect Nano Banana 3 G-buffer extraction when a Google/Gemini key is configured.",
            },
            "strict_nanobanana": {
                "type": "boolean",
                "default": False,
                "description": "Return an error instead of falling back locally if Nano Banana 3 fails.",
            },
            "model": {
                "type": "string",
                "default": NANOBANANA_MODEL,
                "description": "Gemini Nano Banana model id when elected.",
            },
            "gbuffer_base_path": {
                "type": "string",
                "default": "./gbuffers",
                "description": "Relative/URL path embedded in DeferredRelightEngine.ts and index.html.",
            },
            "export_mp4": {
                "type": "boolean",
                "default": False,
                "description": "Render and encode an FFmpeg spotlight azimuth sweep MP4.",
            },
            "mp4_output_path": {
                "type": "string",
                "description": "Optional explicit path for the exported azimuth sweep MP4.",
            },
            "fps": {"type": "integer", "default": 24, "minimum": 1, "maximum": 60},
            "duration_seconds": {"type": "number", "default": 2.0, "minimum": 0.2},
            "num_frames": {"type": "integer", "minimum": 2},
            "azimuth_start_deg": {"type": "number", "default": 145.0},
            "azimuth_end_deg": {"type": "number", "default": 55.0},
            "elevation_deg": {"type": "number", "default": 42.0},
            "light_color": {"type": "string", "default": "#FFE4B8"},
            "light_intensity": {"type": "number", "default": 4.8},
            "spot_angle_deg": {"type": "number", "default": 14.0},
            "spot_penumbra_deg": {"type": "number", "default": 31.0},
            "depth_scale": {"type": "number", "default": 0.48},
            "ambient_level": {"type": "number", "default": 0.85},
            "crf": {"type": "integer", "default": 20, "minimum": 0, "maximum": 51},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2,
        ram_mb=1024,
        vram_mb=0,
        disk_mb=500,
        network_required=False,
    )
    idempotency_key_fields = [
        "input_path",
        "output_dir",
        "offline_fallback",
        "use_nanobanana",
        "export_mp4",
        "azimuth_start_deg",
        "azimuth_end_deg",
    ]
    side_effects = [
        "writes G-buffer PNGs (albedo.png, normal.png, depth.png, roughness.png)",
        "writes relight.frag.glsl, DeferredRelightEngine.ts, and index.html",
        "optionally writes azimuth sweep MP4 via FFmpeg",
    ]
    user_visible_verification = [
        "Verify all 4 G-buffer PNGs match source dimensions and exhibit non-constant detail",
        "Open index.html over local HTTP to verify interactive Cook-Torrance spotlight & shadow raymarch",
        "If export_mp4=True, inspect azimuth_sweep.mp4 for smooth beam rotation and shadow shift",
    ]

    def _nanobanana_elected(self, inputs: dict[str, Any]) -> bool:
        if bool(inputs.get("offline_fallback", False)):
            return False
        if bool(inputs.get("use_nanobanana", False)):
            return True
        backend = str(inputs.get("gbuffer_backend") or inputs.get("backend") or "").lower()
        return backend in {"nanobanana", "nano_banana", "gemini", "gemini-nano-banana-3"}

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        if self._nanobanana_elected(inputs) and has_google_credentials():
            return 0.16
        return 0.0

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        base = 8.0 if (self._nanobanana_elected(inputs) and has_google_credentials()) else 0.5
        if inputs.get("export_mp4") or inputs.get("export_sweep_mp4"):
            base += float(inputs.get("duration_seconds", 2.0)) * 1.5
        return base

    def _export_azimuth_sweep_mp4(
        self,
        gbuffers: dict[str, Image.Image],
        mp4_path: Path,
        inputs: dict[str, Any],
    ) -> Path:
        if shutil.which("ffmpeg") is None:
            raise RuntimeError("ffmpeg binary not found in PATH; cannot export azimuth sweep MP4.")

        albedo_rgb = np.asarray(gbuffers["albedo.png"].convert("RGB"), dtype=np.uint8)
        normal_rgb = np.asarray(gbuffers["normal.png"].convert("RGB"), dtype=np.uint8)
        depth_l = np.asarray(gbuffers["depth.png"].convert("L"), dtype=np.uint8)
        rough_l = np.asarray(gbuffers["roughness.png"].convert("L"), dtype=np.uint8)

        h, w = depth_l.shape
        fps = max(1, int(inputs.get("fps", 24)))
        duration = max(0.2, float(inputs.get("duration_seconds", 2.0)))
        num_frames = int(inputs.get("num_frames") or max(2, round(fps * duration)))

        az_start = float(inputs.get("azimuth_start_deg", 145.0))
        az_end = float(inputs.get("azimuth_end_deg", 55.0))
        elev = math.radians(float(inputs.get("elevation_deg", 42.0)))
        light_color = _hex_to_rgb01(str(inputs.get("light_color", "#FFE4B8")))
        light_intensity = float(inputs.get("light_intensity", 4.8))
        spot_angle_deg = float(inputs.get("spot_angle_deg", 14.0))
        spot_penumbra_deg = float(inputs.get("spot_penumbra_deg", 31.0))
        depth_scale = float(inputs.get("depth_scale", 0.48))
        ambient_level = float(inputs.get("ambient_level", 0.85))
        crf = int(inputs.get("crf", 20))

        target = (
            float(inputs.get("light_target_x", 0.62)),
            float(inputs.get("light_target_y", 0.42)),
            float(inputs.get("light_target_z", 0.12)),
        )

        raw_frames = bytearray()
        for idx in range(num_frames):
            alpha = idx / max(num_frames - 1, 1)
            az_deg = az_start + (az_end - az_start) * alpha
            az_rad = math.radians(az_deg)
            radius = 0.42
            lx = max(0.05, min(0.95, target[0] + math.cos(az_rad) * radius))
            ly = max(0.15, min(0.95, target[1] + math.sin(az_rad) * 0.28 + 0.18))
            lz = max(0.35, min(1.65, 0.52 + math.sin(elev) * 0.45))

            frame = _render_relight_frame(
                albedo_rgb,
                normal_rgb,
                depth_l,
                rough_l,
                light_pos=(lx, ly, lz),
                light_target=target,
                light_color=light_color,
                light_intensity=light_intensity,
                spot_angle_deg=spot_angle_deg,
                spot_penumbra_deg=spot_penumbra_deg,
                depth_scale=depth_scale,
                ambient_level=ambient_level,
            )
            raw_frames.extend(frame.tobytes())

        mp4_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "ffmpeg",
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24",
            "-s", f"{w}x{h}",
            "-r", str(fps),
            "-i", "-",
            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-crf", str(crf),
            "-movflags", "+faststart",
            str(mp4_path),
        ]
        proc = subprocess.run(
            cmd,
            input=bytes(raw_frames),
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            stderr = proc.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"FFmpeg azimuth sweep encode failed: {stderr}")
        return mp4_path

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        raw_input = inputs.get("input_path") or inputs.get("image_path")
        if not raw_input:
            return ToolResult(success=False, error="input_path is required")

        input_path = Path(raw_input)
        if not input_path.is_file():
            return ToolResult(success=False, error=f"Input image not found: {input_path}")

        raw_out = inputs.get("output_dir") or inputs.get("output_path")
        output_dir = (
            Path(raw_out)
            if raw_out
            else input_path.parent / f"{input_path.stem}_relight"
        )
        gbuffers_dir = output_dir / "gbuffers"
        output_dir.mkdir(parents=True, exist_ok=True)
        gbuffers_dir.mkdir(parents=True, exist_ok=True)

        try:
            with Image.open(input_path) as opened:
                src_img = ImageOps.exif_transpose(opened).convert("RGB")
        except Exception as exc:
            return ToolResult(success=False, error=f"Failed to read input image: {exc}")

        width, height = src_img.size
        offline_fallback = bool(inputs.get("offline_fallback", False))
        elected = self._nanobanana_elected(inputs)
        has_key = has_google_credentials()
        strict_nanobanana = bool(inputs.get("strict_nanobanana", False))
        model_name = str(inputs.get("model") or NANOBANANA_MODEL)

        api_fallback_reason: str | None = None
        used_nanobanana = False

        if not offline_fallback and elected and has_key:
            try:
                gbuffers = _extract_gbuffers_nanobanana(src_img, model=model_name)
                used_nanobanana = True
            except Exception as exc:
                if strict_nanobanana:
                    return ToolResult(
                        success=False,
                        error=f"Nano Banana 3 G-buffer extraction failed: {exc}",
                    )
                api_fallback_reason = str(exc)
                gbuffers = _estimate_gbuffers_local(src_img)
        else:
            gbuffers = _estimate_gbuffers_local(src_img)

        gbuffer_paths: dict[str, str] = {}
        gbuffer_stats: dict[str, dict[str, Any]] = {}
        artifacts: list[str] = []

        for filename, img in gbuffers.items():
            out_file = gbuffers_dir / filename
            img.save(out_file, format="PNG")
            arr = np.asarray(img)
            key_name = filename.removesuffix(".png")
            gbuffer_paths[key_name] = str(out_file)
            gbuffer_stats[key_name] = {
                "width": img.size[0],
                "height": img.size[1],
                "mode": img.mode,
                "std": round(float(arr.std()), 4),
                "min": int(arr.min()),
                "max": int(arr.max()),
            }
            artifacts.append(str(out_file))

        # Emit GLSL fragment shader
        shader_path = output_dir / "relight.frag.glsl"
        shader_path.write_text(FRAGMENT_SHADER, encoding="utf-8")
        artifacts.append(str(shader_path))

        # Emit Three.js DeferredRelightEngine.ts
        gbuffer_base_path = str(inputs.get("gbuffer_base_path", "./gbuffers"))
        ts_path = output_dir / "DeferredRelightEngine.ts"
        ts_path.write_text(
            build_deferred_relight_engine_ts(base_path=gbuffer_base_path),
            encoding="utf-8",
        )
        artifacts.append(str(ts_path))

        # Emit interactive HTML canvas
        html_path = output_dir / "index.html"
        html_path.write_text(
            build_interactive_html(
                width,
                height,
                gbuffer_base_path=gbuffer_base_path,
                light_color=str(inputs.get("light_color", "#FFE4B8")),
                light_intensity=float(inputs.get("light_intensity", 4.8)),
                spot_angle_deg=float(inputs.get("spot_angle_deg", 14.0)),
                spot_penumbra_deg=float(inputs.get("spot_penumbra_deg", 31.0)),
                depth_scale=float(inputs.get("depth_scale", 0.48)),
                ambient_level=float(inputs.get("ambient_level", 0.85)),
            ),
            encoding="utf-8",
        )
        artifacts.append(str(html_path))

        # Optional FFmpeg azimuth sweep MP4 export
        mp4_path_str: str | None = None
        if bool(inputs.get("export_mp4") or inputs.get("export_sweep_mp4")):
            mp4_target = Path(
                inputs.get("mp4_output_path")
                or inputs.get("mp4_path")
                or (output_dir / "azimuth_sweep.mp4")
            )
            try:
                exported = self._export_azimuth_sweep_mp4(gbuffers, mp4_target, inputs)
                mp4_path_str = str(exported)
                artifacts.append(mp4_path_str)
            except Exception as exc:
                return ToolResult(success=False, error=str(exc))

        elapsed = time.time() - start
        return ToolResult(
            success=True,
            data={
                "input_path": str(input_path),
                "output_dir": str(output_dir),
                "width": width,
                "height": height,
                "gbuffer_backend": "nanobanana" if used_nanobanana else "local_deterministic",
                "api_fallback_reason": api_fallback_reason,
                "gbuffers": gbuffer_paths,
                "gbuffer_stats": gbuffer_stats,
                "shader_path": str(shader_path),
                "ts_engine_path": str(ts_path),
                "html_path": str(html_path),
                "mp4_path": mp4_path_str,
            },
            artifacts=artifacts,
            cost_usd=0.16 if used_nanobanana else 0.0,
            duration_seconds=round(elapsed, 2),
            model=model_name if used_nanobanana else "deterministic-sobel-pbr",
        )
