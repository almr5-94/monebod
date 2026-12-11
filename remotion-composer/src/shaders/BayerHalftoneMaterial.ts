import * as THREE from 'three';

const VERT = /* glsl */ `
  varying vec3 vNormal;
  varying vec3 vViewPos;
  void main() {
    vNormal = normalize(normalMatrix * normal);
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vViewPos = -mv.xyz;
    gl_Position = projectionMatrix * mv;
  }
`;

const FRAG = /* glsl */ `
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

/**
 * Creates a Three.js ShaderMaterial implementing 4x4 ordered Bayer-matrix
 * halftone dithering with two-light Lambertian diffuse and Fresnel rim ink cut.
 */
export function createBayerHalftoneMaterial(hex: number, pixelScale = 2.2): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    vertexShader: VERT,
    fragmentShader: FRAG,
    uniforms: {
      uKeyDir: { value: new THREE.Vector3(-0.6, 0.85, 0.75) },
      uFillDir: { value: new THREE.Vector3(0.7, -0.2, 0.5) },
      uBaseColor: { value: new THREE.Color(hex) },
      uPixelScale: { value: pixelScale },
      uContrast: { value: 1.25 },
      uRimCut: { value: 0.78 },
    },
  });
}
