#version 300 es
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
  return mix(
    mix(hash21(i), hash21(i + vec2(1, 0)), u.x),
    mix(hash21(i + vec2(0, 1)), hash21(i + vec2(1, 1)), u.x),
    u.y
  );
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
}
