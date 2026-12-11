/**
 * Real-Time WebGL2 Deferred Cook-Torrance PBR & Screen-Space Raymarched Shadow Engine.
 *
 * Implements single-image relighting from 4 pixel-registered G-buffers
 * (`albedo`, `normal`, `depth`, `roughness`) using:
 *   - Trowbridge-Reitz `D_GGX` microfacet normal distribution
 *   - Schlick-GGX `G_Smith` geometry shadowing/masking
 *   - `F_Schlick` Fresnel reflectance
 *   - 32-step Interleaved Gradient Noise (`ign`) screen-space `computeShadow()`
 *   - ACES Filmic tone mapping (`acesFilm`)
 */

export const RELIGHT_VERTEX_SHADER_GLSL300 = /* glsl */ `#version 300 es
precision highp float;
out vec2 vUv;

const vec2 TRI_POS[3] = vec2[3](
  vec2(-1.0, -1.0),
  vec2( 3.0, -1.0),
  vec2(-1.0,  3.0)
);

void main() {
  vec2 pos = TRI_POS[gl_VertexID];
  vUv = pos * 0.5 + 0.5;
  gl_Position = vec4(pos, 0.0, 1.0);
}
`;

export const RELIGHT_FRAGMENT_SHADER_GLSL300 = /* glsl */ `#version 300 es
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
uniform vec2 uResolution;

in vec2 vUv;
out vec4 fragColor;

const float PI = 3.14159265359;
const int SHADOW_STEPS = 32;

float ign(vec2 p) {
  return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715))));
}

vec3 reconstructPos(vec2 uv, float d) {
  float aspect = uResolution.x / max(uResolution.y, 1.0);
  return vec3((uv.x - 0.5) * aspect, uv.y - 0.5, d * uDepthScale);
}

// 32-step jittered screen-space raymarch for foreground -> wall cast shadows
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

    float sceneZ = texture(uDepthMap, suv).r * uDepthScale;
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
  vec3 albedo = pow(texture(uAlbedoMap, vUv).rgb, vec3(2.2));
  vec3 N = normalize(texture(uNormalMap, vUv).rgb * 2.0 - 1.0);
  float depthVal = texture(uDepthMap, vUv).r;
  float roughness = clamp(texture(uRoughnessMap, vUv).r, 0.08, 0.98);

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

  fragColor = vec4(pow(acesFilm(ambient + direct + haze), vec3(1.0 / 2.2)), 1.0);
}
`;

/** GLSL ES 1.00 fragment shader for Three.js ShaderMaterial parity. */
export const RELIGHT_FRAGMENT_SHADER_GLSL100 = RELIGHT_FRAGMENT_SHADER_GLSL300
  .replace("#version 300 es\n", "")
  .replace("in vec2 vUv;", "varying vec2 vUv;")
  .replace("out vec4 fragColor;\n", "")
  .replaceAll("texture(", "texture2D(")
  .replace("fragColor =", "gl_FragColor =");

export interface GBufferMaps {
  albedo: TexImageSource | Uint8Array;
  normal: TexImageSource | Uint8Array;
  depth: TexImageSource | Uint8Array;
  roughness: TexImageSource | Uint8Array;
  width?: number;
  height?: number;
}

export interface RelightUniformState {
  lightPos: [number, number, number];
  lightTarget: [number, number, number];
  lightColor: [number, number, number];
  lightIntensity: number;
  spotAngleDeg: number;
  spotPenumbraDeg: number;
  depthScale: number;
  ambientLevel: number;
}

export interface CompileDiagnostics {
  webgl2Supported: boolean;
  compiled: boolean;
  linked: boolean;
  vertexLog: string;
  fragmentLog: string;
  programLog: string;
}

function clamp01(v: number): number {
  return Math.max(0, Math.min(1, v));
}

function clampByte(v: number): number {
  return Math.max(0, Math.min(255, Math.round(v)));
}

/**
 * Generate non-constant procedural 4-channel RGBA G-buffers (`albedo`, `normal`, `depth`, `roughness`)
 * representing a recessed brick wall + foreground glossy sunburst guitar silhouette.
 */
export function createProceduralBedroomGBuffers(width = 256, height = 144): GBufferMaps & {
  width: number;
  height: number;
  albedo: Uint8Array;
  normal: Uint8Array;
  depth: Uint8Array;
  roughness: Uint8Array;
} {
  const count = width * height * 4;
  const albedo = new Uint8Array(count);
  const normal = new Uint8Array(count);
  const depth = new Uint8Array(count);
  const roughness = new Uint8Array(count);

  for (let y = 0; y < height; y += 1) {
    const ny = y / Math.max(1, height - 1);
    for (let x = 0; x < width; x += 1) {
      const nx = x / Math.max(1, width - 1);
      const idx = (y * width + x) * 4;

      // Foreground guitar body + neck silhouette in right-center
      const bodyDx = (nx - 0.66) / 0.11;
      const bodyDy = (ny - 0.38) / 0.18;
      const inBody = bodyDx * bodyDx + bodyDy * bodyDy < 1.0;
      const inNeck = Math.abs(nx - 0.66) < 0.022 && ny >= 0.38 && ny <= 0.82;
      const isGuitar = inBody || inNeck;

      // Recessed brick mortar grid
      const row = Math.floor(ny * 12);
      const brickU = (nx * 8 + (row % 2) * 0.5) % 1;
      const brickV = (ny * 12) % 1;
      const isMortar = brickU < 0.06 || brickV < 0.1;

      if (isGuitar) {
        const radial = Math.sqrt(bodyDx * bodyDx + bodyDy * bodyDy);
        albedo[idx] = clampByte(220 * (1 - radial * 0.55));
        albedo[idx + 1] = clampByte(115 * (1 - radial * 0.65));
        albedo[idx + 2] = clampByte(32);
        albedo[idx + 3] = 255;

        const gx = inBody ? clamp01(0.5 + bodyDx * 0.42) : 0.5;
        const gy = inBody ? clamp01(0.5 + bodyDy * 0.42) : 0.52;
        normal[idx] = clampByte(gx * 255);
        normal[idx + 1] = clampByte(gy * 255);
        normal[idx + 2] = 232;
        normal[idx + 3] = 255;

        const d = inBody ? 0.84 - radial * 0.08 : 0.78;
        depth[idx] = depth[idx + 1] = depth[idx + 2] = clampByte(d * 255);
        depth[idx + 3] = 255;

        const rough = clampByte(0.16 * 255);
        roughness[idx] = roughness[idx + 1] = roughness[idx + 2] = rough;
        roughness[idx + 3] = 255;
      } else {
        const shade = isMortar ? 78 : 138 + Math.sin(nx * 31 + ny * 17) * 18;
        albedo[idx] = clampByte(shade * 1.05);
        albedo[idx + 1] = clampByte(shade * 0.68);
        albedo[idx + 2] = clampByte(shade * 0.52);
        albedo[idx + 3] = 255;

        const nX = isMortar ? 0.42 : 0.5 + Math.cos(nx * 24) * 0.08;
        const nY = isMortar ? 0.42 : 0.5 + Math.sin(ny * 24) * 0.08;
        normal[idx] = clampByte(nX * 255);
        normal[idx + 1] = clampByte(nY * 255);
        normal[idx + 2] = 244;
        normal[idx + 3] = 255;

        const d = isMortar ? 0.14 : 0.18 + ny * 0.05;
        depth[idx] = depth[idx + 1] = depth[idx + 2] = clampByte(d * 255);
        depth[idx + 3] = 255;

        const rough = clampByte((isMortar ? 0.94 : 0.84) * 255);
        roughness[idx] = roughness[idx + 1] = roughness[idx + 2] = rough;
        roughness[idx + 3] = 255;
      }
    }
  }

  return { width, height, albedo, normal, depth, roughness };
}

/**
 * Pure WebGL2 deferred PBR relighting engine (no external runtime dependency required).
 */
export class DeferredRelightWebGL2 {
  private readonly gl: WebGL2RenderingContext;
  private readonly program: WebGLProgram;
  private readonly vao: WebGLVertexArrayObject;
  private readonly textures: Record<"albedo" | "normal" | "depth" | "roughness", WebGLTexture>;
  private readonly diagnostics: CompileDiagnostics;
  private readonly state: RelightUniformState;
  private targetLight: [number, number, number];
  private rafId = 0;
  private destroyed = false;

  constructor(private readonly canvas: HTMLCanvasElement, initialState?: Partial<RelightUniformState>) {
    const gl = canvas.getContext("webgl2", { antialias: false, preserveDrawingBuffer: true });
    if (!gl) {
      throw new Error("WebGL2 context unavailable");
    }
    this.gl = gl;

    this.state = {
      lightPos: initialState?.lightPos ?? [0.76, 0.72, 0.78],
      lightTarget: initialState?.lightTarget ?? [0.66, 0.38, 0.15],
      lightColor: initialState?.lightColor ?? [1.0, 0.894, 0.722],
      lightIntensity: initialState?.lightIntensity ?? 4.8,
      spotAngleDeg: initialState?.spotAngleDeg ?? 14,
      spotPenumbraDeg: initialState?.spotPenumbraDeg ?? 31,
      depthScale: initialState?.depthScale ?? 0.48,
      ambientLevel: initialState?.ambientLevel ?? 0.85,
    };
    this.targetLight = [...this.state.lightPos];

    const vs = this.compileShader(gl.VERTEX_SHADER, RELIGHT_VERTEX_SHADER_GLSL300);
    const fs = this.compileShader(gl.FRAGMENT_SHADER, RELIGHT_FRAGMENT_SHADER_GLSL300);

    const program = gl.createProgram();
    if (!program) throw new Error("Failed to allocate WebGLProgram");
    gl.attachShader(program, vs.shader);
    gl.attachShader(program, fs.shader);
    gl.linkProgram(program);

    const linked = Boolean(gl.getProgramParameter(program, gl.LINK_STATUS));
    const programLog = gl.getProgramInfoLog(program) ?? "";
    gl.deleteShader(vs.shader);
    gl.deleteShader(fs.shader);

    this.diagnostics = {
      webgl2Supported: true,
      compiled: vs.ok && fs.ok,
      linked,
      vertexLog: vs.log,
      fragmentLog: fs.log,
      programLog,
    };

    if (!this.diagnostics.compiled || !linked) {
      throw new Error(
        `WebGL2 relight shader failure: vs=${vs.log} fs=${fs.log} link=${programLog}`
      );
    }

    this.program = program;
    const vao = gl.createVertexArray();
    if (!vao) throw new Error("Failed to create WebGLVertexArrayObject");
    this.vao = vao;

    this.textures = {
      albedo: this.createTexture(),
      normal: this.createTexture(),
      depth: this.createTexture(),
      roughness: this.createTexture(),
    };

    this.uploadGBuffers(createProceduralBedroomGBuffers());
  }

  private compileShader(type: number, source: string): { shader: WebGLShader; ok: boolean; log: string } {
    const shader = this.gl.createShader(type);
    if (!shader) throw new Error("Failed to allocate WebGLShader");
    this.gl.shaderSource(shader, source);
    this.gl.compileShader(shader);
    const ok = Boolean(this.gl.getShaderParameter(shader, this.gl.COMPILE_STATUS));
    const log = this.gl.getShaderInfoLog(shader) ?? "";
    return { shader, ok, log };
  }

  private createTexture(): WebGLTexture {
    const tex = this.gl.createTexture();
    if (!tex) throw new Error("Failed to allocate WebGLTexture");
    this.gl.bindTexture(this.gl.TEXTURE_2D, tex);
    this.gl.texParameteri(this.gl.TEXTURE_2D, this.gl.TEXTURE_MIN_FILTER, this.gl.LINEAR);
    this.gl.texParameteri(this.gl.TEXTURE_2D, this.gl.TEXTURE_MAG_FILTER, this.gl.LINEAR);
    this.gl.texParameteri(this.gl.TEXTURE_2D, this.gl.TEXTURE_WRAP_S, this.gl.CLAMP_TO_EDGE);
    this.gl.texParameteri(this.gl.TEXTURE_2D, this.gl.TEXTURE_WRAP_T, this.gl.CLAMP_TO_EDGE);
    return tex;
  }

  /** Upload all 4 G-buffers with raw non-sRGB color conversion (`NONE`) for linear sampling. */
  public uploadGBuffers(maps: GBufferMaps): void {
    const gl = this.gl;
    const entries: Array<["albedo" | "normal" | "depth" | "roughness", TexImageSource | Uint8Array]> = [
      ["albedo", maps.albedo],
      ["normal", maps.normal],
      ["depth", maps.depth],
      ["roughness", maps.roughness],
    ];

    gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, 1);

    for (const [key, data] of entries) {
      gl.bindTexture(gl.TEXTURE_2D, this.textures[key]);
      if (data instanceof Uint8Array) {
        const w = maps.width ?? 256;
        const h = maps.height ?? 144;
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, data);
      } else {
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, data);
      }
    }
  }

  public setLightPosition(x: number, y: number, z = this.state.lightPos[2]): void {
    this.targetLight = [
      Math.max(0.05, Math.min(0.95, x)),
      Math.max(0.15, Math.min(0.95, y)),
      Math.max(0.35, Math.min(1.65, z)),
    ];
    this.state.lightPos = [...this.targetLight];
  }

  public updateUniforms(patch: Partial<RelightUniformState>): void {
    Object.assign(this.state, patch);
    if (patch.lightPos) {
      this.targetLight = [...patch.lightPos];
    }
  }

  public renderFrame(): void {
    if (this.destroyed) return;
    const gl = this.gl;
    const w = this.canvas.width || 640;
    const h = this.canvas.height || 360;

    gl.viewport(0, 0, w, h);
    gl.useProgram(this.program);
    gl.bindVertexArray(this.vao);

    const units: Array<[string, number, WebGLTexture]> = [
      ["uAlbedoMap", 0, this.textures.albedo],
      ["uNormalMap", 1, this.textures.normal],
      ["uDepthMap", 2, this.textures.depth],
      ["uRoughnessMap", 3, this.textures.roughness],
    ];
    for (const [uniformName, unit, tex] of units) {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.uniform1i(gl.getUniformLocation(this.program, uniformName), unit);
    }

    gl.uniform3fv(gl.getUniformLocation(this.program, "uLightPos"), this.state.lightPos);
    gl.uniform3fv(gl.getUniformLocation(this.program, "uLightTarget"), this.state.lightTarget);
    gl.uniform3fv(gl.getUniformLocation(this.program, "uLightColor"), this.state.lightColor);
    gl.uniform1f(gl.getUniformLocation(this.program, "uLightIntensity"), this.state.lightIntensity);
    gl.uniform1f(
      gl.getUniformLocation(this.program, "uSpotAngle"),
      Math.cos((this.state.spotAngleDeg * Math.PI) / 180)
    );
    gl.uniform1f(
      gl.getUniformLocation(this.program, "uSpotPenumbra"),
      Math.cos((this.state.spotPenumbraDeg * Math.PI) / 180)
    );
    gl.uniform1f(gl.getUniformLocation(this.program, "uDepthScale"), this.state.depthScale);
    gl.uniform1f(gl.getUniformLocation(this.program, "uAmbientLevel"), this.state.ambientLevel);
    gl.uniform2f(gl.getUniformLocation(this.program, "uResolution"), w, h);

    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  /** Read RGBA bytes `[0..255]` at pixel `(x, y)` from the WebGL2 drawing buffer. */
  public readPixelRgba(x: number, y: number): [number, number, number, number] {
    const buf = new Uint8Array(4);
    this.gl.readPixels(x, y, 1, 1, this.gl.RGBA, this.gl.UNSIGNED_BYTE, buf);
    return [buf[0], buf[1], buf[2], buf[3]];
  }

  public getCompileDiagnostics(): CompileDiagnostics {
    return { ...this.diagnostics };
  }

  public startInteractiveLoop(): void {
    const tick = () => {
      if (this.destroyed) return;
      for (let i = 0; i < 3; i += 1) {
        this.state.lightPos[i] += (this.targetLight[i] - this.state.lightPos[i]) * 0.12;
      }
      this.renderFrame();
      this.rafId = requestAnimationFrame(tick);
    };
    this.rafId = requestAnimationFrame(tick);
  }

  public dispose(): void {
    this.destroyed = true;
    if (this.rafId) {
      cancelAnimationFrame(this.rafId);
      this.rafId = 0;
    }
    Object.values(this.textures).forEach((t) => this.gl.deleteTexture(t));
    this.gl.deleteVertexArray(this.vao);
    this.gl.deleteProgram(this.program);
  }
}

export { DeferredRelightWebGL2 as DeferredRelightEngine };
