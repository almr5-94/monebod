import * as THREE from "three";

export const VERTEX_SHADER = /* glsl */ `
varying vec2 vUv;
void main() {
  vUv = uv;
  gl_Position = vec4(position.xy, 0.0, 1.0);
}
`;

export const FRAGMENT_SHADER = /* glsl */ `
precision highp float;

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
`;

export class DeferredRelightEngine {
  private readonly renderer: THREE.WebGLRenderer;
  private readonly scene = new THREE.Scene();
  private readonly camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  private readonly uniforms: Record<string, THREE.IUniform>;
  private targetLight = new THREE.Vector3(0.76, 0.72, 0.78);
  private currentLight = new THREE.Vector3(0.76, 0.72, 0.78);
  private rafId = 0;

  constructor(private readonly container: HTMLElement, basePath = "./gbuffers") {
    this.renderer = new THREE.WebGLRenderer({ antialias: false, powerPreference: "high-performance" });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.setSize(container.clientWidth || 1280, container.clientHeight || 720);
    container.appendChild(this.renderer.domElement);

    const loader = new THREE.TextureLoader();
    const loadTex = (file: string, srgb = false) => {
      const t = loader.load(`${basePath}/${file}`);
      t.minFilter = t.magFilter = THREE.LinearFilter;
      t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      return t;
    };

    this.uniforms = {
      uAlbedoMap: { value: loadTex("albedo.png", true) },
      uNormalMap: { value: loadTex("normal.png") },
      uDepthMap: { value: loadTex("depth.png") },
      uRoughnessMap: { value: loadTex("roughness.png") },
      uLightPos: { value: this.currentLight.clone() },
      uLightTarget: { value: new THREE.Vector3(0.67, 0.36, 0.12) },
      uLightColor: { value: new THREE.Color("#FFE4B8") },
      uLightIntensity: { value: 4.8 },
      uSpotAngle: { value: Math.cos(THREE.MathUtils.degToRad(14)) },
      uSpotPenumbra: { value: Math.cos(THREE.MathUtils.degToRad(31)) },
      uDepthScale: { value: 0.48 },
      uAmbientLevel: { value: 0.85 },
      uResolution: { value: new THREE.Vector2(container.clientWidth || 1280, container.clientHeight || 720) },
    };

    this.scene.add(
      new THREE.Mesh(
        new THREE.PlaneGeometry(2, 2),
        new THREE.ShaderMaterial({
          vertexShader: VERTEX_SHADER,
          fragmentShader: FRAGMENT_SHADER,
          uniforms: this.uniforms,
        })
      )
    );

    container.addEventListener("pointermove", this.onPointerMove, { passive: true });
    container.addEventListener("wheel", this.onWheel, { passive: true });
    window.addEventListener("resize", this.onResize, { passive: true });
    this.tick();
  }

  public setLightPosition(x: number, y: number, z: number): void {
    this.targetLight.set(
      THREE.MathUtils.clamp(x, 0.05, 0.95),
      THREE.MathUtils.clamp(y, 0.15, 0.95),
      THREE.MathUtils.clamp(z, 0.35, 1.65)
    );
  }

  public setLightTarget(x: number, y: number, z = 0.12): void {
    (this.uniforms.uLightTarget.value as THREE.Vector3).set(x, y, z);
  }

  public setSpotParams(params: {
    intensity?: number;
    angleDeg?: number;
    penumbraDeg?: number;
    ambientLevel?: number;
    depthScale?: number;
    colorHex?: string;
  }): void {
    if (params.intensity !== undefined) this.uniforms.uLightIntensity.value = params.intensity;
    if (params.angleDeg !== undefined) this.uniforms.uSpotAngle.value = Math.cos(THREE.MathUtils.degToRad(params.angleDeg));
    if (params.penumbraDeg !== undefined) this.uniforms.uSpotPenumbra.value = Math.cos(THREE.MathUtils.degToRad(params.penumbraDeg));
    if (params.ambientLevel !== undefined) this.uniforms.uAmbientLevel.value = params.ambientLevel;
    if (params.depthScale !== undefined) this.uniforms.uDepthScale.value = params.depthScale;
    if (params.colorHex !== undefined) (this.uniforms.uLightColor.value as THREE.Color).set(params.colorHex);
  }

  private onPointerMove = (e: PointerEvent) => {
    const r = this.container.getBoundingClientRect();
    if (!r.width || !r.height) return;
    this.targetLight.set(
      THREE.MathUtils.clamp((e.clientX - r.left) / r.width, 0.05, 0.95),
      THREE.MathUtils.clamp(1.0 - (e.clientY - r.top) / r.height, 0.15, 0.95),
      this.targetLight.z
    );
  };

  private onWheel = (e: WheelEvent) => {
    this.targetLight.z = THREE.MathUtils.clamp(this.targetLight.z + e.deltaY * 0.0008, 0.35, 1.65);
  };

  private onResize = () => {
    const { clientWidth: w, clientHeight: h } = this.container;
    if (!w || !h) return;
    this.renderer.setSize(w, h);
    (this.uniforms.uResolution.value as THREE.Vector2).set(w, h);
  };

  private tick = () => {
    this.rafId = requestAnimationFrame(this.tick);
    this.currentLight.lerp(this.targetLight, 0.12);
    (this.uniforms.uLightPos.value as THREE.Vector3).copy(this.currentLight);
    this.renderer.render(this.scene, this.camera);
  };

  public dispose(): void {
    cancelAnimationFrame(this.rafId);
    this.container.removeEventListener("pointermove", this.onPointerMove);
    this.container.removeEventListener("wheel", this.onWheel);
    window.removeEventListener("resize", this.onResize);
    this.renderer.dispose();
  }
}
