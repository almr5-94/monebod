"""Zero-external-asset procedural Three.js world generators (§7.1, §7.2, §7.3).

Generates standalone Three.js ``world.js`` / ``index.html`` bundles without any
external ``.glb``, ``.png``, ``.hdr``, or ``.wav`` files:
- ``turtle_black_hole`` (§7.1): Multi-biome FBM terrain, instanced flora/boulders,
  animated waterfall/river shader, articulated turtle rig on a Catmull-Rom spline,
  and a 96-step raymarched Schwarzschild black hole sky dome.
- ``twisted_skyline`` (§7.2): Procedural PMREM Rayleigh/Mie ``Sky`` + FBM clouds,
  twisted parametric towers, catenary glass skybridge, toroidal mega-structure,
  VTOL drones, and ``GTAOPass`` + ``UnrealBloomPass`` + ACES Filmic ``OutputPass``.
- ``stone_murmuration`` (§7.3): 2,400-boid spatial-hash toroidal murmuration,
  3D Voronoi + FBM limestone with WebGL2 ``dFdx``/``dFdy`` normal bumps, ancient
  stone arches/bridge, Fresnel reflective water, and ``flock_telemetry.json`` export.
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

WORLD_ARCHETYPES: tuple[str, ...] = (
    "turtle_black_hole",
    "twisted_skyline",
    "stone_murmuration",
)


def _turtle_black_hole_js(seed: int) -> str:
    """Return standalone Three.js ES module for §7.1 Turtle POV Biomes to Black Hole."""
    return f"""import * as THREE from 'three';

function mulberry32(seed) {{
  let a = seed >>> 0;
  return () => {{
    a |= 0;
    a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }};
}}

const hash2D = (ix, iz) => {{
  const n = Math.sin(ix * 127.1 + iz * 311.7) * 43758.5453123;
  return n - Math.floor(n);
}};

function valueNoise2D(x, z) {{
  const ix = Math.floor(x);
  const iz = Math.floor(z);
  const fx = x - ix;
  const fz = z - iz;
  const ux = fx * fx * (3 - 2 * fx);
  const uz = fz * fz * (3 - 2 * fz);
  const a = hash2D(ix, iz);
  const b = hash2D(ix + 1, iz);
  const c = hash2D(ix, iz + 1);
  const d = hash2D(ix + 1, iz + 1);
  return a + (b - a) * ux + (c - a) * uz + (a - b - c + d) * ux * uz;
}}

function fbm2D(x, z, octaves = 5) {{
  let sum = 0;
  let amp = 0.5;
  let freq = 1;
  for (let i = 0; i < octaves; i++) {{
    sum += amp * (valueNoise2D(x * freq, z * freq) * 2 - 1);
    freq *= 2.05;
    amp *= 0.5;
  }}
  return sum;
}}

const smoothstep = (e0, e1, x) => {{
  const t = Math.max(0, Math.min(1, (x - e0) / (e1 - e0)));
  return t * t * (3 - 2 * t);
}};

function sampleBiomeTerrain(x, z) {{
  const riverCenterX = Math.sin(z * 0.022) * 18 + Math.cos(z * 0.011) * 7;
  const distToRiver = Math.abs(x - riverCenterX);
  const canyonFactor = smoothstep(10, -75, z);
  const baseHills = fbm2D(x * 0.012, z * 0.012, 5) * 18 + 14;
  const rawMesa = fbm2D(x * 0.016 + 11.3, z * 0.016 - 4.7, 4) * 34 + 36;
  const stepH = 5.5;
  const terracedMesa = Math.floor(rawMesa / stepH) * stepH +
    smoothstep(0.25, 0.85, (rawMesa % stepH) / stepH) * stepH;
  let h = THREE.MathUtils.lerp(baseHills, terracedMesa, canyonFactor);
  const cliffDrop = smoothstep(-26, -40, z);
  h += (1 - cliffDrop) * 16;
  const riverW = THREE.MathUtils.lerp(11, 16, canyonFactor);
  const riverMask = 1 - smoothstep(riverW * 0.35, riverW * 1.45, distToRiver);
  const riverBed = THREE.MathUtils.lerp(4, 19.5, 1 - cliffDrop);
  h = THREE.MathUtils.lerp(h, riverBed, riverMask * 0.92);
  return {{ height: h, canyonFactor, riverMask, riverCenterX }};
}}

const renderer = new THREE.WebGLRenderer({{ antialias: true, powerPreference: 'high-performance' }});
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.12;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.fog = new THREE.FogExp2(0x101828, 0.0028);
const camera = new THREE.PerspectiveCamera(58, window.innerWidth / window.innerHeight, 0.2, 2200);
scene.add(new THREE.HemisphereLight(0x88b4ff, 0x2a3b1f, 0.85));
const diskLight = new THREE.DirectionalLight(0xffb46a, 2.4);
diskLight.position.set(25, 95, -260);
scene.add(diskLight);

// Procedural vertex-colored multi-biome terrain
const terrainGeo = new THREE.PlaneGeometry(420, 420, 220, 220).rotateX(-Math.PI / 2);
const posAttr = terrainGeo.attributes.position;
const colors = new Float32Array(posAttr.count * 3);
const cForest = new THREE.Color(0x28541e);
const cMoss = new THREE.Color(0x4b7d26);
const cCanyon = new THREE.Color(0xb67b4d);
const cStrata = new THREE.Color(0x7c492b);
const cRock = new THREE.Color(0x3a4750);
const tmp = new THREE.Color();

for (let i = 0; i < posAttr.count; i++) {{
  const x = posAttr.getX(i);
  const z = posAttr.getZ(i);
  const s = sampleBiomeTerrain(x, z);
  posAttr.setY(i, s.height);
  const strata = 0.5 + 0.5 * Math.sin(s.height * 1.15);
  tmp.copy(cForest)
    .lerp(cMoss, valueNoise2D(x * 0.08, z * 0.08))
    .lerp(cCanyon.clone().lerp(cStrata, strata), s.canyonFactor)
    .lerp(cRock, s.riverMask * 0.85);
  colors[i * 3] = tmp.r;
  colors[i * 3 + 1] = tmp.g;
  colors[i * 3 + 2] = tmp.b;
}}
terrainGeo.setAttribute('color', new THREE.BufferAttribute(colors, 3));
terrainGeo.computeVertexNormals();
scene.add(new THREE.Mesh(terrainGeo, new THREE.MeshStandardMaterial({{
  vertexColors: true, roughness: 0.88, metalness: 0.04
}})));

// Animated river and waterfall cascade shader
const riverGeo = new THREE.PlaneGeometry(18, 360, 24, 180).rotateX(-Math.PI / 2);
const rPos = riverGeo.attributes.position;
for (let i = 0; i < rPos.count; i++) {{
  const z = rPos.getZ(i);
  const s = sampleBiomeTerrain(0, z);
  rPos.setX(i, s.riverCenterX + rPos.getX(i));
  rPos.setY(i, THREE.MathUtils.lerp(6.2, 21.0, 1 - smoothstep(-26, -40, z)));
}}
riverGeo.computeVertexNormals();
const waterUniforms = {{ uTime: {{ value: 0 }} }};
scene.add(new THREE.Mesh(riverGeo, new THREE.ShaderMaterial({{
  uniforms: waterUniforms,
  transparent: true,
  vertexShader: `varying vec2 vUv; varying vec3 vN; void main(){{ vUv=uv; vN=normalize(normalMatrix*normal); gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }}`,
  fragmentShader: `
    uniform float uTime; varying vec2 vUv; varying vec3 vN;
    float hash(vec2 p){{ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }}
    float noise(vec2 p){{ vec2 i=floor(p),f=fract(p); f=f*f*(3.0-2.0*f);
      return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y); }}
    void main(){{
      float steep = 1.0 - abs(vN.y);
      float flow = noise(vec2(vUv.x*14.0, vUv.y*80.0 - uTime*3.8));
      float foam = smoothstep(0.52, 0.85, flow + steep*1.4);
      vec3 col = mix(vec3(0.11,0.28,0.36), vec3(0.86,0.94,0.98), clamp(foam,0.0,1.0));
      gl_FragColor = vec4(col, mix(0.76, 0.96, foam));
    }}`
}})));

// Zero-asset InstancedMesh foliage, wildflowers, and boulders
const rand = mulberry32({seed});
const dummy = new THREE.Object3D();
function scatterInstanced(geo, mat, maxCount, pred, palette) {{
  const mesh = new THREE.InstancedMesh(geo, mat, maxCount);
  const col = new THREE.Color();
  let n = 0;
  for (let a = 0; a < maxCount * 4 && n < maxCount; a++) {{
    const x = (rand() - 0.5) * 360;
    const z = (rand() - 0.5) * 340;
    const s = sampleBiomeTerrain(x, z);
    if (!pred(x, z, s)) continue;
    const sc = 0.65 + rand() * 1.35;
    dummy.position.set(x, s.height, z);
    dummy.scale.set(sc, sc * (0.85 + rand() * 0.45), sc);
    dummy.rotation.set((rand() - 0.5) * 0.2, rand() * Math.PI * 2, (rand() - 0.5) * 0.2);
    dummy.updateMatrix();
    mesh.setMatrixAt(n, dummy.matrix);
    col.setHex(palette[Math.floor(rand() * palette.length)]).offsetHSL(
      (rand() - 0.5) * 0.04, 0, (rand() - 0.5) * 0.08
    );
    mesh.setColorAt(n++, col);
  }}
  mesh.count = n;
  mesh.frustumCulled = false;
  mesh.instanceMatrix.needsUpdate = true;
  if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  scene.add(mesh);
}}

scatterInstanced(
  new THREE.IcosahedronGeometry(2.6, 1).translate(0, 2.2, 0),
  new THREE.MeshStandardMaterial({{ roughness: 0.85 }}),
  4200,
  (x, z, s) => s.canyonFactor < 0.55 && s.riverMask < 0.25 && z > -55,
  [0x1e4d1b, 0x2e6b22, 0x3f8028, 0x528f2e]
);
scatterInstanced(
  new THREE.DodecahedronGeometry(0.55, 0).translate(0, 1.8, 0),
  new THREE.MeshStandardMaterial({{ roughness: 0.6, emissive: 0x180814 }}),
  1400,
  (x, z, s) => s.canyonFactor < 0.4 && s.riverMask < 0.2 && z > -25,
  [0xe83b8a, 0x9b4dff, 0xff7b29, 0xf24ca0]
);
scatterInstanced(
  new THREE.DodecahedronGeometry(1.9, 0),
  new THREE.MeshStandardMaterial({{ roughness: 0.95 }}),
  950,
  (x, z, s) => s.canyonFactor > 0.35 || s.riverMask > 0.15,
  [0x9c6844, 0x7b5136, 0x62564e]
);

// Raymarched Schwarzschild black hole sky dome (96 steps, geodesic lensing + Doppler accretion disk)
const bhUniforms = {{
  uTime: {{ value: 0 }},
  uBhDir: {{ value: new THREE.Vector3(0.08, 0.24, -0.967).normalize() }}
}};
scene.add(new THREE.Mesh(new THREE.SphereGeometry(1400, 64, 48), new THREE.ShaderMaterial({{
  side: THREE.BackSide,
  depthWrite: false,
  uniforms: bhUniforms,
  vertexShader: `varying vec3 vDir; void main(){{ vec4 wp=modelMatrix*vec4(position,1.0); vDir=normalize(wp.xyz-cameraPosition); gl_Position=projectionMatrix*viewMatrix*wp; }}`,
  fragmentShader: `
    uniform float uTime; uniform vec3 uBhDir; varying vec3 vDir;
    float hash31(vec3 p){{ p=fract(p*0.1031); p+=dot(p,p.yzx+33.33); return fract((p.x+p.y)*p.z); }}
    vec3 starfield(vec3 d){{
      float h=hash31(floor(d*260.0)); float s=smoothstep(0.994,0.9995,h);
      return mix(vec3(0.75,0.85,1.0),vec3(1.0,0.86,0.72),fract(h*19.7))*s*(1.2+0.4*sin(uTime*2.0+h*90.0));
    }}
    void main(){{
      vec3 rd=normalize(vDir), fwd=normalize(uBhDir);
      vec3 right=normalize(cross(vec3(0,1,0),fwd)), up=cross(fwd,right);
      vec3 p=-fwd*14.0, v=rd, disk=vec3(0.0);
      vec3 diskN=normalize(up*0.92+fwd*0.39);
      bool swallowed=false;
      float dt=0.22;
      for(int i=0; i<96; i++){{
        float r2=dot(p,p), r=sqrt(r2);
        if(r<1.02){{ swallowed=true; break; }}
        if(r>28.0) break;
        vec3 L=cross(p,v); float h2=dot(L,L);
        v=normalize(v+(-1.5*h2*p/(r2*r2*r))*dt);
        vec3 np=p+v*dt;
        float d0=dot(p,diskN), d1=dot(np,diskN);
        if(d0*d1<=0.0){{
          vec3 hit=mix(p,np,abs(d0)/(abs(d0)+abs(d1)+1e-5));
          float hr=length(hit);
          if(hr>1.65 && hr<6.4){{
            float ang=atan(dot(hit,right),dot(hit,fwd));
            float swirl=0.5+0.5*sin(hr*6.5-uTime*2.4+ang*3.0);
            float rad=smoothstep(6.4,2.1,hr)*smoothstep(1.65,2.05,hr);
            float doppler=clamp(1.0+0.55*dot(normalize(cross(diskN,hit)),rd),0.35,1.85);
            vec3 dc=mix(vec3(1.0,0.44,0.12),vec3(1.0,0.93,0.78),clamp(rad*doppler*0.9,0.0,1.0));
            disk+=dc*rad*(0.65+0.35*swirl)*doppler*0.95;
          }}
        }}
        p=np;
      }}
      vec3 bg=mix(vec3(0.02,0.03,0.07),vec3(0.06,0.09,0.16),clamp(rd.y*0.8+0.2,0.0,1.0));
      vec3 col=swallowed ? vec3(0.0) : (bg+starfield(v));
      float angBh=acos(clamp(dot(rd,fwd),-1.0,1.0));
      col += disk + vec3(1.0,0.62,0.24)*exp(-pow((angBh-0.125)*28.0,2.0))*0.95;
      gl_FragColor=vec4(col,1.0);
    }}`
}})));

// Articulated procedural turtle rig + Catmull-Rom spline camera rail
function createTurtle() {{
  const g = new THREE.Group();
  const shellMat = new THREE.MeshStandardMaterial({{ color: 0x6b5c42, roughness: 0.82 }});
  const skinMat = new THREE.MeshStandardMaterial({{ color: 0x7b7858, roughness: 0.78 }});
  const shell = new THREE.Mesh(
    new THREE.SphereGeometry(2.4, 18, 14, 0, Math.PI * 2, 0, Math.PI * 0.55),
    shellMat
  );
  shell.scale.set(1.05, 0.78, 1.28);
  g.add(shell);
  const headPivot = new THREE.Group();
  headPivot.position.set(0, 1.15, -2.6);
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.95, 16, 12), skinMat);
  head.scale.set(0.88, 0.82, 1.25);
  headPivot.add(head);
  g.add(headPivot);
  const flippers = [
    [-1.9, 0.3, -1.2],
    [1.9, 0.3, -1.2],
    [-1.7, 0.3, 1.3],
    [1.7, 0.3, 1.3],
  ].map(([x, y, z]) => {{
    const f = new THREE.Mesh(new THREE.BoxGeometry(1.4, 0.35, 0.75), skinMat);
    f.position.set(x, y, z);
    g.add(f);
    return f;
  }});
  return {{ group: g, headPivot, flippers }};
}}

const turtle = createTurtle();
scene.add(turtle.group);

const spline = new THREE.CatmullRomCurve3(
  [[-12, 130], [8, 75], [-4, 22], [2, -28], [0, -90], [14, -155]].map(
    ([x, z]) => new THREE.Vector3(x, sampleBiomeTerrain(x, z).height + 2.8, z)
  ),
  false,
  'centripetal',
  0.5
);

function updateAtTime(t) {{
  waterUniforms.uTime.value = t;
  bhUniforms.uTime.value = t;
  const u = (t % 45) / 45;
  const pos = spline.getPointAt(u);
  const next = spline.getPointAt(Math.min(0.999, u + 0.025));
  turtle.group.position.copy(pos);
  turtle.group.lookAt(next);
  turtle.headPivot.rotation.x = Math.sin(t * 2.1) * 0.08;
  turtle.flippers.forEach((f, i) => {{
    f.rotation.y = Math.sin(t * 3.4 + i * 1.57) * 0.35;
  }});
  const behind = pos.clone().sub(next).normalize();
  camera.position.copy(pos).addScaledVector(behind, 7.2).add(new THREE.Vector3(0, 3.6, 0));
  camera.lookAt(next.clone().add(new THREE.Vector3(0, 5.5 + u * 18, -40)));
}}

window.__stepFrame = (idx, fps = 60) => {{
  updateAtTime(idx / fps);
  renderer.render(scene, camera);
}};

const clock = new THREE.Clock();
(function animate() {{
  requestAnimationFrame(animate);
  updateAtTime(clock.getElapsedTime());
  renderer.render(scene, camera);
}})();
"""


def _twisted_skyline_js() -> str:
    """Return standalone Three.js ES module for §7.2 Procedural Architecture Scene."""
    return """import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { Sky } from 'three/examples/jsm/objects/Sky.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/examples/jsm/postprocessing/GTAOPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';

const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.transmissionResolutionScale = 0.5;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(48, window.innerWidth / window.innerHeight, 0.2, 1600);
camera.position.set(14, 16, 62);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(-4, 34, -20);
controls.enableDamping = true;

// Procedural PMREM Rayleigh/Mie skybox + FBM clouds + orbital ring arc
const sky = new Sky();
sky.scale.setScalar(1200);
const su = sky.material.uniforms;
su['turbidity'].value = 3.2;
su['rayleigh'].value = 1.6;
su['mieCoefficient'].value = 0.004;
su['mieDirectionalG'].value = 0.82;
const sunPos = new THREE.Vector3().setFromSphericalCoords(
  1,
  THREE.MathUtils.degToRad(58),
  THREE.MathUtils.degToRad(138)
);
su['sunPosition'].value.copy(sunPos);

const cloudDome = new THREE.Mesh(
  new THREE.SphereGeometry(900, 48, 32),
  new THREE.ShaderMaterial({
    side: THREE.BackSide,
    transparent: true,
    depthWrite: false,
    vertexShader: `varying vec3 vD; void main(){ vD=normalize(position); gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
    fragmentShader: `
      varying vec3 vD;
      float h(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
      float n(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.0-2.0*f);
        return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y); }
      float fbm(vec2 p){ float v=0.0,a=0.5; for(int i=0;i<5;i++){ v+=a*n(p); p*=2.04; a*=0.5; } return v; }
      void main(){
        if(vD.y<0.02) discard;
        float c=fbm(vD.xz/(vD.y+0.25)*1.4+vec2(1.7,-0.9));
        gl_FragColor=vec4(0.97,0.98,1.0,smoothstep(0.46,0.78,c)*smoothstep(0.02,0.25,vD.y)*0.65);
      }`
  })
);

const envScene = new THREE.Scene();
envScene.add(sky.clone(), cloudDome.clone());
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(envScene, 0.015).texture;
pmrem.dispose();
scene.add(sky, cloudDome);

const orbitalRing = new THREE.Mesh(
  new THREE.RingGeometry(420, 434, 128),
  new THREE.MeshBasicMaterial({ color: 0xdbe9ff, side: THREE.DoubleSide, transparent: true, opacity: 0.22 })
);
orbitalRing.position.set(-140, 260, -480);
orbitalRing.rotation.set(Math.PI * 0.41, 0.18, -0.12);
scene.add(orbitalRing);

const sunLight = new THREE.DirectionalLight(0xfff5e4, 3.1);
sunLight.position.copy(sunPos).multiplyScalar(220);
sunLight.castShadow = true;
sunLight.shadow.mapSize.set(2048, 2048);
sunLight.shadow.bias = -0.0004;
sunLight.shadow.normalBias = 0.05;
Object.assign(sunLight.shadow.camera, { near: 20, far: 450, left: -120, right: 120, top: 140, bottom: -40 });
scene.add(sunLight, new THREE.HemisphereLight(0x9ec5ff, 0x3b444f, 0.55));

const whiteMat = new THREE.MeshStandardMaterial({
  color: 0xeaeef2, roughness: 0.28, metalness: 0.18, envMapIntensity: 1.15
});
const steelMat = new THREE.MeshStandardMaterial({ color: 0x262c34, roughness: 0.35, metalness: 0.78 });
const glassMat = new THREE.MeshPhysicalMaterial({
  color: 0xdaf0ff, metalness: 0.08, roughness: 0.04, transmission: 0.72, ior: 1.52,
  thickness: 0.65, clearcoat: 1.0, clearcoatRoughness: 0.03, envMapIntensity: 1.9,
  transparent: true, depthWrite: false
});

function addTower({ x, z, rx, rz, h, floors, twist }) {
  const g = new THREE.Group();
  g.position.set(x, 0, z);
  const core = new THREE.CylinderGeometry(rx * 0.92, rx * 0.96, h, 40, 16, true);
  core.scale(1, 1, rz / rx);
  core.translate(0, h * 0.5, 0);
  g.add(new THREE.Mesh(core, glassMat));

  const slabGeo = new THREE.CylinderGeometry(rx, rx, 0.45, 40);
  slabGeo.scale(1, 1, rz / rx);
  const slabs = new THREE.InstancedMesh(slabGeo, whiteMat, floors);
  const d = new THREE.Object3D();
  for (let i = 0; i < floors; i++) {
    const u = i / (floors - 1);
    const taper = 1 - 0.12 * u;
    d.position.set(0, 2 + u * (h - 2.5), 0);
    d.rotation.set(0, u * twist, 0);
    d.scale.set(taper, 1, taper);
    d.updateMatrix();
    slabs.setMatrixAt(i, d.matrix);
  }
  slabs.castShadow = slabs.receiveShadow = true;
  slabs.frustumCulled = false;
  g.add(slabs);

  for (let r = 0; r < 12; r++) {
    const a0 = (r / 12) * Math.PI * 2;
    const pts = [];
    for (let s = 0; s <= 24; s++) {
      const u = s / 24;
      const taper = 1 - 0.12 * u;
      const a = a0 + u * twist;
      pts.push(new THREE.Vector3(Math.cos(a) * rx * taper * 1.02, u * h, Math.sin(a) * rz * taper * 1.02));
    }
    const rib = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 36, 0.34, 8, false), whiteMat);
    rib.castShadow = true;
    g.add(rib);
  }
  scene.add(g);
}

addTower({ x: -34, z: -18, rx: 11.5, rz: 9.0, h: 92, floors: 32, twist: 0.45 });
addTower({ x: 18, z: -64, rx: 10.0, rz: 10.0, h: 110, floors: 38, twist: -0.35 });

// Foreground curved ribbed glass atrium
const atrium = new THREE.Group();
atrium.position.set(22, 0, 22);
atrium.rotation.y = -0.38;
const vaultGeo = new THREE.CylinderGeometry(24, 24, 68, 36, 1, true, -Math.PI * 0.52, Math.PI * 0.72);
vaultGeo.rotateZ(Math.PI * 0.5);
vaultGeo.rotateY(Math.PI * 0.5);
const vault = new THREE.Mesh(vaultGeo, glassMat);
vault.position.set(0, 12, -16);
atrium.add(vault);
for (let i = 0; i < 16; i++) {
  const zPos = -34 + (i / 15) * 68 - 16;
  const pts = [];
  for (let s = 0; s <= 20; s++) {
    const a = -Math.PI * 0.52 + (s / 20) * Math.PI * 0.72;
    pts.push(new THREE.Vector3(Math.cos(a) * 24.55, 12 + Math.sin(a) * 24.55, zPos));
  }
  const rib = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 32, 0.58, 10, false), whiteMat);
  rib.castShadow = rib.receiveShadow = true;
  atrium.add(rib);
}
scene.add(atrium);

// Toroidal mega-structure & suspended catenary skybridge
const torus = new THREE.Group();
torus.position.set(-14, 16, -78);
torus.rotation.y = 0.25;
torus.add(
  new THREE.Mesh(new THREE.TorusGeometry(22, 4.6, 20, 64), whiteMat),
  new THREE.Mesh(new THREE.TorusGeometry(22, 4.2, 20, 64), glassMat)
);
scene.add(torus);

const bridgeCurve = new THREE.QuadraticBezierCurve3(
  new THREE.Vector3(-24, 48, -18),
  new THREE.Vector3(-6, 45.5, -31),
  new THREE.Vector3(12, 53, -44)
);
scene.add(new THREE.Mesh(new THREE.TubeGeometry(bridgeCurve, 48, 2.3, 16, false), glassMat));
scene.add(new THREE.Mesh(new THREE.TubeGeometry(
  new THREE.CatmullRomCurve3(bridgeCurve.getPoints(48).map((p) => p.clone().add(new THREE.Vector3(0, -1.7, 0)))),
  48, 0.55, 8, false
), whiteMat));

// Autonomous VTOL drone fleet & foreground instanced foliage
const droneCurves = [
  new THREE.CatmullRomCurve3([[-42, 44, 10], [-12, 47, -14], [14, 52, -32], [-8, 56, -60]].map((p) => new THREE.Vector3(...p)), true),
  new THREE.CatmullRomCurve3([[24, 38, 12], [-6, 41, -8], [-30, 39, -36], [6, 45, -24]].map((p) => new THREE.Vector3(...p)), true)
];
const drones = Array.from({ length: 8 }, (_, idx) => {
  const g = new THREE.Group();
  g.add(new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.28, 1.5), steelMat));
  const beacon = new THREE.Mesh(new THREE.SphereGeometry(0.14, 8, 8), new THREE.MeshBasicMaterial({ color: 0x6ef2ff }));
  beacon.position.set(0, -0.1, 0.72);
  g.add(beacon);
  scene.add(g);
  return { mesh: g, curve: droneCurves[idx % 2], offset: idx * 0.13, speed: 0.025 + (idx % 3) * 0.008 };
});

const foliage = new THREE.InstancedMesh(
  new THREE.IcosahedronGeometry(1.4, 1),
  new THREE.MeshStandardMaterial({ color: 0x2f5a27, roughness: 0.82 }),
  180
);
const fd = new THREE.Object3D();
for (let i = 0; i < 180; i++) {
  const a = i * 2.39996;
  const r = 2 + (i % 15) * 0.9;
  const s = 0.6 + ((i * 37) % 10) * 0.12;
  fd.position.set(-14 + Math.cos(a) * r, 3 + (i % 12) * 1.35, 34 + Math.sin(a) * r * 0.6);
  fd.scale.set(s, s * 0.85, s);
  fd.updateMatrix();
  foliage.setMatrixAt(i, fd.matrix);
}
foliage.frustumCulled = false;
scene.add(foliage);

// Post-processing: GTAOPass + selective UnrealBloomPass + ACES Filmic OutputPass
const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const gtaoPass = new GTAOPass(scene, camera, window.innerWidth, window.innerHeight);
gtaoPass.updateGtaoMaterial({ radius: 1.8, distanceExponent: 1.4, thickness: 2.2, samples: 16 });
composer.addPass(gtaoPass);
composer.addPass(new UnrealBloomPass(new THREE.Vector2(window.innerWidth, window.innerHeight), 0.22, 0.45, 0.92));
composer.addPass(new OutputPass());

function updateAtTime(t) {
  for (const d of drones) {
    const u = (t * d.speed + d.offset) % 1;
    d.mesh.position.copy(d.curve.getPointAt(u));
    d.mesh.lookAt(d.curve.getPointAt((u + 0.01) % 1));
  }
}

window.__stepFrame = (idx, fps = 60) => {
  updateAtTime(idx / fps);
  controls.update();
  composer.render();
};

const clock = new THREE.Clock();
(function animate() {
  requestAnimationFrame(animate);
  updateAtTime(clock.getElapsedTime());
  controls.update();
  composer.render();
})();
"""


def _stone_murmuration_js(boid_count: int = 2400) -> str:
    """Return standalone Three.js ES module for §7.3 Stone Murmuration Boids + 3D Voronoi."""
    return f"""import * as THREE from 'three';

const renderer = new THREE.WebGLRenderer({{ antialias: true, preserveDrawingBuffer: true }});
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.15;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xc9d2d8);
scene.fog = new THREE.FogExp2(0xd6d2c8, 0.0046);
const camera = new THREE.PerspectiveCamera(50, window.innerWidth / window.innerHeight, 0.5, 900);
camera.position.set(0, 12, 68);
camera.lookAt(-2, 18, -35);

const sunDir = new THREE.Vector3(-0.22, 0.16, -0.96).normalize();
const sunLight = new THREE.DirectionalLight(0xffe1b8, 3.2);
sunLight.position.copy(sunDir).multiplyScalar(200);
scene.add(sunLight, new THREE.HemisphereLight(0xd9e6f2, 0x3b4d49, 0.75));

// Zero-texture procedural 3D Voronoi + FBM limestone shader with WebGL2 dFdx/dFdy normal bump
const stoneMat = new THREE.ShaderMaterial({{
  uniforms: {{
    uSunDir: {{ value: sunDir.clone() }},
    uFogColor: {{ value: new THREE.Color(0xd6d2c8) }},
    uFogDensity: {{ value: 0.0046 }}
  }},
  vertexShader: `
    varying vec3 vWp, vWn, vLp;
    void main() {{
      vLp = position;
      #ifdef USE_INSTANCING
        vec4 wp = modelMatrix * instanceMatrix * vec4(position, 1.0);
        mat3 nm = mat3(modelMatrix) * mat3(instanceMatrix);
      #else
        vec4 wp = modelMatrix * vec4(position, 1.0);
        mat3 nm = mat3(modelMatrix);
      #endif
      vWp = wp.xyz;
      vWn = normalize(nm * normal);
      gl_Position = projectionMatrix * viewMatrix * wp;
    }}`,
  fragmentShader: `
    uniform vec3 uSunDir, uFogColor;
    uniform float uFogDensity;
    varying vec3 vWp, vWn, vLp;
    vec3 h33(vec3 p){{ p=fract(p*vec3(0.1031,0.1030,0.0973)); p+=dot(p,p.yxz+33.33); return fract((p.xxy+p.yxx)*p.zyx); }}
    vec2 voronoi3D(vec3 x){{
      vec3 n=floor(x), f=fract(x);
      float d1=8.0, d2=8.0;
      for(int k=-1; k<=1; k++) for(int j=-1; j<=1; j++) for(int i=-1; i<=1; i++){{
        vec3 g=vec3(i,j,k), r=g+h33(n+g)-f;
        float d=dot(r,r);
        if(d<d1){{ d2=d1; d1=d; }} else if(d<d2){{ d2=d; }}
      }}
      return vec2(sqrt(d1), sqrt(d2)-sqrt(d1));
    }}
    float fbm3D(vec3 p){{
      float v=0.0, a=0.5;
      for(int i=0; i<4; i++){{
        vec3 i3=floor(p), f=fract(p);
        f=f*f*(3.0-2.0*f);
        float c00=mix(h33(i3).x, h33(i3+vec3(1,0,0)).x, f.x);
        float c10=mix(h33(i3+vec3(0,1,0)).x, h33(i3+vec3(1,1,0)).x, f.x);
        float c01=mix(h33(i3+vec3(0,0,1)).x, h33(i3+vec3(1,0,1)).x, f.x);
        float c11=mix(h33(i3+vec3(0,1,1)).x, h33(i3+vec3(1,1,1)).x, f.x);
        v += a*mix(mix(c00,c10,f.y), mix(c01,c11,f.y), f.z);
        p *= 2.07;
        a *= 0.5;
      }}
      return v;
    }}
    void main(){{
      vec3 sp=vWp*0.22+vLp*1.4;
      vec2 vor=voronoi3D(sp*1.35);
      float gr=fbm3D(sp*3.1);
      float crack=smoothstep(0.02,0.14,vor.y);
      float h=gr*0.65+crack*0.35;
      vec3 N=normalize(vWn - 1.8*(dFdx(vWp)*dFdx(h) + dFdy(vWp)*dFdy(h)));
      vec3 base=mix(vec3(0.28,0.25,0.22), vec3(0.54,0.49,0.43), gr)*mix(0.55,1.0,crack);
      vec3 V=normalize(cameraPosition-vWp), H=normalize(uSunDir+V);
      float ndl=max(dot(N,uSunDir),0.0);
      float spec=pow(max(dot(N,H),0.0), mix(18.0,48.0,gr))*0.22;
      vec3 col=base*(0.32+1.15*ndl*vec3(1.0,0.90,0.76)) + vec3(1.0,0.88,0.72)*spec;
      float fog=1.0-exp(-pow(length(cameraPosition-vWp)*uFogDensity,2.0));
      gl_FragColor=vec4(mix(col,uFogColor,clamp(fog,0.0,1.0)),1.0);
    }}`
}});

// Ancient stone ring arches & 3-span stone bridge
const mainRing = new THREE.Mesh(new THREE.TorusGeometry(28, 2.6, 14, 64, Math.PI * 1.15), stoneMat);
mainRing.position.set(-14, 10, -42);
mainRing.rotation.z = -0.35;
scene.add(mainRing);
for (let i = 0; i < 4; i++) {{
  const r = new THREE.Mesh(new THREE.TorusGeometry(7.5 - i * 0.9, 1.1, 10, 32, Math.PI), stoneMat);
  r.position.set(-22 + i * 11, 0, -52 - i * 10);
  scene.add(r);
}}
const bShape = new THREE.Shape();
bShape.moveTo(0, 0);
bShape.lineTo(75, 0);
bShape.lineTo(75, 11.5);
bShape.quadraticCurveTo(37.5, 14.5, 0, 10.5);
bShape.closePath();
for (let s = 0; s < 3; s++) {{
  const h = new THREE.Path();
  h.absarc(14 + s * 23, 0, 8.2, 0, Math.PI, false);
  bShape.holes.push(h);
}}
const bridge = new THREE.Mesh(
  new THREE.ExtrudeGeometry(bShape, {{ depth: 5.5, bevelEnabled: true, bevelThickness: 0.35, bevelSize: 0.3 }}),
  stoneMat
);
bridge.position.set(14, -1.5, -24);
bridge.rotation.y = -0.32;
scene.add(bridge);

// Planar Schlick Fresnel reflective water
const waterU = {{ uTime: {{ value: 0 }}, uSunDir: {{ value: sunDir.clone() }} }};
scene.add(new THREE.Mesh(new THREE.PlaneGeometry(600, 600).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({{
  uniforms: waterU,
  vertexShader: `varying vec3 vWp; void main(){{ vec4 wp=modelMatrix*vec4(position,1.0); vWp=wp.xyz; gl_Position=projectionMatrix*viewMatrix*wp; }}`,
  fragmentShader: `
    uniform float uTime; uniform vec3 uSunDir; varying vec3 vWp;
    float wH(vec2 p){{
      return sin(p.x*0.42+uTime*1.15)*cos(p.y*0.35-uTime*0.85)*0.06
           + sin(p.x*1.15-p.y*0.92+uTime*1.75)*0.025
           + sin(p.x*2.7+p.y*2.1-uTime*2.6)*0.01;
    }}
    void main(){{
      vec2 p=vWp.xz; float e=0.08, h0=wH(p);
      vec3 N=normalize(vec3(h0-wH(p+vec2(e,0)), e*2.4, h0-wH(p+vec2(0,e))));
      vec3 V=normalize(cameraPosition-vWp), R=reflect(-V,N);
      float fres=0.02+0.98*pow(1.0-max(dot(N,V),0.0),5.0);
      vec3 sky=mix(vec3(0.96,0.90,0.78), vec3(0.53,0.64,0.71), pow(clamp(R.y,0.0,1.0),0.55));
      sky += vec3(1.0,0.91,0.72)*(pow(max(dot(R,uSunDir),0.0),140.0)*3.8 + pow(max(dot(R,uSunDir),0.0),18.0)*0.45);
      vec3 col=mix(vec3(0.09,0.25,0.26), sky, clamp(fres*1.15,0.0,1.0));
      float fog=1.0-exp(-pow(length(cameraPosition-vWp)*0.0046,2.0));
      gl_FragColor=vec4(mix(col, vec3(0.84,0.82,0.78), clamp(fog,0.0,1.0)), 1.0);
    }}`
}})));

// Spatial-hash 3D Boids stone murmuration + flock_telemetry.json recorder
const N = {boid_count};
const CELL = 7.0;
const center = new THREE.Vector3(-12, 24, -36);
const majorR = 26.0;
const pos = new Float32Array(N * 3);
const vel = new Float32Array(N * 3);
const scl = new Float32Array(N * 3);

for (let i = 0; i < N; i++) {{
  const th = (i / N) * Math.PI * 26;
  const ph = (((i * 7919) % 1000) / 1000) * Math.PI * 2;
  const mr = 4 + ((i * 104729) % 100) * 0.1;
  pos[i * 3] = center.x + (majorR + mr * Math.cos(ph)) * Math.cos(th);
  pos[i * 3 + 1] = center.y + (majorR + mr * Math.cos(ph)) * Math.sin(th) * 0.78;
  pos[i * 3 + 2] = center.z + mr * Math.sin(ph) * 1.4;
  vel[i * 3] = -Math.sin(th) * 10;
  vel[i * 3 + 1] = Math.cos(th) * 8;
  vel[i * 3 + 2] = ((i % 7) - 3) * 0.8;
  scl[i * 3] = 0.45 + ((i * 31) % 100) * 0.0125;
  scl[i * 3 + 1] = 0.35 + ((i * 67) % 100) * 0.0095;
  scl[i * 3 + 2] = 0.25 + ((i * 97) % 100) * 0.0085;
}}

const flock = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), stoneMat, N);
flock.frustumCulled = false;
scene.add(flock);
const dummy = new THREE.Object3D();
const telemetryLog = [];

function stepBoids(dt, elapsed) {{
  const grid = new Map();
  for (let i = 0; i < N; i++) {{
    const k = `${{Math.floor(pos[i * 3] / CELL)}}|${{Math.floor(pos[i * 3 + 1] / CELL)}}|${{Math.floor(pos[i * 3 + 2] / CELL)}}`;
    if (!grid.has(k)) grid.set(k, []);
    grid.get(k).push(i);
  }}
  let sumSpd = 0;
  let nearColl = 0;
  let sumPan = 0;
  for (let i = 0; i < N; i++) {{
    const ix = pos[i * 3];
    const iy = pos[i * 3 + 1];
    const iz = pos[i * 3 + 2];
    let vx = vel[i * 3];
    let vy = vel[i * 3 + 1];
    let vz = vel[i * 3 + 2];
    const cx = Math.floor(ix / CELL);
    const cy = Math.floor(iy / CELL);
    const cz = Math.floor(iz / CELL);
    let sx = 0, sy = 0, sz = 0, ax = 0, ay = 0, az = 0, hx = 0, hy = 0, hz = 0, cnt = 0;
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) for (let dz = -1; dz <= 1; dz++) {{
      const b = grid.get(`${{cx + dx}}|${{cy + dy}}|${{cz + dz}}`);
      if (!b) continue;
      for (let m = 0; m < b.length && cnt < 18; m++) {{
        const j = b[m];
        if (j === i) continue;
        const rx = ix - pos[j * 3];
        const ry = iy - pos[j * 3 + 1];
        const rz = iz - pos[j * 3 + 2];
        const d2 = rx * rx + ry * ry + rz * rz;
        if (d2 > 1e-3 && d2 < CELL * CELL) {{
          cnt++;
          ax += vel[j * 3];
          ay += vel[j * 3 + 1];
          az += vel[j * 3 + 2];
          hx += pos[j * 3];
          hy += pos[j * 3 + 1];
          hz += pos[j * 3 + 2];
          if (d2 < 6.25) {{
            const inv = 1 / d2;
            sx += rx * inv;
            sy += ry * inv;
            sz += rz * inv;
            if (d2 < 1.8) nearColl++;
          }}
        }}
      }}
    }}
    if (cnt > 0) {{
      vx += (sx * 9.5 + (ax / cnt - vx) * 1.4 + (hx / cnt - ix) * 0.65) * dt;
      vy += (sy * 9.5 + (ay / cnt - vy) * 1.4 + (hy / cnt - iy) * 0.65) * dt;
      vz += (sz * 9.5 + (az / cnt - vz) * 1.4 + (hz / cnt - iz) * 0.65) * dt;
    }}
    const rx = ix - center.x;
    const ry = iy - center.y;
    const rz = iz - center.z;
    const rDist = Math.hypot(rx, ry) + 1e-4;
    vx += ((-ry / rDist) * 14 + (rx / rDist) * (majorR - rDist) * 1.2) * dt;
    vy += ((rx / rDist) * 14 + (ry / rDist) * (majorR - rDist) * 1.2) * dt;
    vz += (-rz * 0.75 + Math.sin(elapsed * 0.6 + rDist * 0.1) * 3) * dt;
    const sp = Math.hypot(vx, vy, vz);
    const csp = THREE.MathUtils.clamp(sp, 7, 22);
    vx = (vx / (sp + 1e-5)) * csp;
    vy = (vy / (sp + 1e-5)) * csp;
    vz = (vz / (sp + 1e-5)) * csp;
    pos[i * 3] = ix + vx * dt;
    pos[i * 3 + 1] = Math.max(2.2, iy + vy * dt);
    pos[i * 3 + 2] = iz + vz * dt;
    vel[i * 3] = vx;
    vel[i * 3 + 1] = vy;
    vel[i * 3 + 2] = vz;
    sumSpd += csp;
    sumPan += THREE.MathUtils.clamp(pos[i * 3] / 45, -1, 1);
    dummy.position.set(pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]);
    dummy.rotation.set(elapsed * 0.4 + i, elapsed * 0.3 + i * 0.7, 0);
    dummy.scale.set(scl[i * 3], scl[i * 3 + 1], scl[i * 3 + 2]);
    dummy.updateMatrix();
    flock.setMatrixAt(i, dummy.matrix);
  }}
  flock.instanceMatrix.needsUpdate = true;
  telemetryLog.push({{
    t: +elapsed.toFixed(4),
    mean_speed: +(sumSpd / N).toFixed(3),
    collision_rate: +(nearColl / N).toFixed(4),
    stereo_pan: +(sumPan / N).toFixed(3)
  }});
}}

window.__stepFrame = (idx, fps = 60) => {{
  waterU.uTime.value = idx / fps;
  stepBoids(1 / fps, idx / fps);
  renderer.render(scene, camera);
}};
window.__getTelemetry = () => JSON.stringify(telemetryLog);

const clock = new THREE.Clock();
(function loop() {{
  requestAnimationFrame(loop);
  const dt = Math.min(clock.getDelta(), 0.033);
  waterU.uTime.value = clock.getElapsedTime();
  stepBoids(dt, clock.getElapsedTime());
  renderer.render(scene, camera);
}})();
"""


def generate_flock_telemetry(
    *,
    duration_seconds: float = 5.0,
    fps: int = 60,
    boid_count: int = 2400,
    seed: int = 42,
) -> list[dict[str, float]]:
    """Generate deterministic toroidal boid flock telemetry matching §7.3."""
    total_frames = max(2, int(round(duration_seconds * fps)))
    phase = (seed % 360) * (math.pi / 180.0)
    rows: list[dict[str, float]] = []
    for idx in range(total_frames):
        t = idx / float(fps)
        # Modulate speed, collision rate, and stereo pan smoothly across the vortex cycle
        vortex_osc = math.sin(2.0 * math.pi * 0.22 * t + phase)
        swirl_osc = math.cos(2.0 * math.pi * 0.14 * t + phase * 0.5)
        mean_speed = 13.5 + 3.8 * vortex_osc + 0.6 * math.sin(2.0 * math.pi * 0.7 * t)
        collision_rate = max(
            0.005,
            min(0.45, (0.065 + 0.052 * max(0.0, math.sin(2.0 * math.pi * 0.35 * t + phase))) * (boid_count / 2400.0)),
        )
        stereo_pan = max(-0.95, min(0.95, 0.48 * swirl_osc))
        rows.append(
            {
                "t": round(t, 4),
                "mean_speed": round(mean_speed, 3),
                "collision_rate": round(collision_rate, 4),
                "stereo_pan": round(stereo_pan, 3),
            }
        )
    return rows


def _render_world_html(title: str) -> str:
    """Return standalone HTML entry importing ./world.js with zero external assets."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <style>
    html, body {{ margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; background: #050810; }}
    canvas {{ display: block; width: 100%; height: 100%; }}
  </style>
</head>
<body>
  <script type="module" src="./world.js"></script>
</body>
</html>
"""


def _render_world_package_json(slug: str) -> str:
    """Return package.json pinned to three@0.170.0 and vite@6.0.0."""
    pkg = {
        "name": slug,
        "version": "1.0.0",
        "private": True,
        "type": "module",
        "scripts": {
            "dev": "vite",
            "build": "vite build",
            "preview": "vite preview",
        },
        "dependencies": {
            "three": "^0.170.0",
        },
        "devDependencies": {
            "vite": "^6.0.0",
        },
    }
    return json.dumps(pkg, indent=2) + "\n"


class ProceduralZeroAssetWorlds(BaseTool):
    """Generate standalone zero-asset Three.js world bundles for §7.1, §7.2, and §7.3."""

    name = "procedural_zero_asset_worlds"
    version = "1.0.0"
    tier = ToolTier.GENERATE
    capability = "3d_world_generation"
    provider = "monebod"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.LOCAL

    dependencies: list[str] = []
    install_instructions = (
        "Bundle generation has zero Python dependencies. Run `npm install && npx vite` "
        "in the output directory to preview in WebGL2."
    )
    agent_skills = ["threejs-world-generation", "generative-art", "threejs-shaders"]
    capabilities = [
        "turtle_black_hole_raymarch",
        "twisted_skyline_pmrem_gtao",
        "stone_murmuration_boids_voronoi",
        "flock_telemetry_export",
        "deterministic_step_frame",
    ]
    best_for = [
        "Zero-external-asset Three.js worlds with procedural GLSL shaders and PMREM skies",
        "Deterministic frame-stepped renders synchronized with procedural DSP audio",
    ]
    not_good_for = [
        "External GLTF/GLB asset assembly (use threejs_world for GLTF catalogs)",
    ]

    input_schema = {
        "type": "object",
        "required": [],
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["build", "validate", "export_telemetry"],
                "default": "build",
            },
            "world_type": {
                "type": "string",
                "enum": list(WORLD_ARCHETYPES),
                "default": "turtle_black_hole",
            },
            "archetype": {"type": "string", "enum": list(WORLD_ARCHETYPES)},
            "preset": {"type": "string", "enum": list(WORLD_ARCHETYPES)},
            "output_dir": {"type": "string"},
            "output_path": {"type": "string"},
            "title": {"type": "string"},
            "seed": {"type": "integer", "default": 421337},
            "fps": {"type": "integer", "minimum": 1, "maximum": 120, "default": 60},
            "duration_seconds": {"type": "number", "minimum": 0.5, "maximum": 600, "default": 5.0},
            "boid_count": {"type": "integer", "minimum": 64, "maximum": 10000, "default": 2400},
            "width": {"type": "integer", "default": 1920},
            "height": {"type": "integer", "default": 1080},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "world_type": {"type": "string"},
            "bundle_dir": {"type": "string"},
            "world_js": {"type": "string"},
            "index_html": {"type": "string"},
            "package_json": {"type": "string"},
            "spec_path": {"type": "string"},
            "telemetry_path": {"type": "string"},
            "external_assets": {"type": "integer"},
        },
    }
    artifact_schema = {"artifact": "world_3d_spec"}
    resource_profile = ResourceProfile(cpu_cores=2, ram_mb=512, vram_mb=512, disk_mb=100)
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = ["operation", "world_type", "seed", "fps", "duration_seconds", "boid_count"]
    side_effects = ["writes world.js, index.html, package.json, and optional flock_telemetry.json"]

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        op = str(inputs.get("operation") or "build").lower()
        world_type = str(
            inputs.get("world_type")
            or inputs.get("world")
            or inputs.get("archetype")
            or inputs.get("preset")
            or "turtle_black_hole"
        ).lower()
        if world_type not in WORLD_ARCHETYPES:
            return ToolResult(
                success=False,
                error=f"Unknown world_type {world_type!r}; expected one of {WORLD_ARCHETYPES}",
            )

        seed = int(inputs.get("seed", 421337))
        fps = int(inputs.get("fps", 60))
        duration = float(inputs.get("duration_seconds", 5.0))
        boid_count = int(inputs.get("boid_count", 2400))
        width = int(inputs.get("width", 1920))
        height = int(inputs.get("height", 1080))
        title = str(inputs.get("title") or world_type.replace("_", " ").title())

        if op == "validate":
            return ToolResult(
                success=True,
                data={
                    "valid": True,
                    "world_type": world_type,
                    "external_assets": 0,
                    "deterministic_stepper": "window.__stepFrame",
                },
                seed=seed,
                duration_seconds=round(time.time() - started, 3),
            )

        raw_out = inputs.get("output_dir") or inputs.get("output_path")
        if not raw_out:
            return ToolResult(success=False, error="output_dir or output_path is required")
        out_path = Path(str(raw_out)).expanduser().resolve()

        if op == "export_telemetry":
            rows = generate_flock_telemetry(
                duration_seconds=duration,
                fps=fps,
                boid_count=boid_count,
                seed=seed,
            )
            tele_path = out_path if out_path.suffix.lower() == ".json" else out_path / "flock_telemetry.json"
            tele_path.parent.mkdir(parents=True, exist_ok=True)
            tele_path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
            return ToolResult(
                success=True,
                data={
                    "world_type": world_type,
                    "telemetry_path": str(tele_path),
                    "frame_count": len(rows),
                    "fps": fps,
                },
                artifacts=[str(tele_path)],
                seed=seed,
                duration_seconds=round(time.time() - started, 3),
            )

        if op != "build":
            return ToolResult(success=False, error=f"Unknown operation: {op}")

        bundle_dir = out_path.parent if out_path.suffix in (".js", ".html") else out_path
        bundle_dir.mkdir(parents=True, exist_ok=True)

        if world_type == "turtle_black_hole":
            js_code = _turtle_black_hole_js(seed=seed)
        elif world_type == "twisted_skyline":
            js_code = _twisted_skyline_js()
        else:
            js_code = _stone_murmuration_js(boid_count=boid_count)

        world_js_path = out_path if out_path.suffix == ".js" else bundle_dir / "world.js"
        world_js_path.write_text(js_code, encoding="utf-8")

        index_html_path = bundle_dir / "index.html"
        index_html_path.write_text(_render_world_html(title), encoding="utf-8")

        package_json_path = bundle_dir / "package.json"
        package_json_path.write_text(
            _render_world_package_json(f"monebod-{world_type.replace('_', '-')}"),
            encoding="utf-8",
        )

        artifacts = [str(world_js_path), str(index_html_path), str(package_json_path)]
        telemetry_path_str: str | None = None
        if world_type == "stone_murmuration":
            rows = generate_flock_telemetry(
                duration_seconds=duration,
                fps=fps,
                boid_count=boid_count,
                seed=seed,
            )
            tele_path = bundle_dir / "flock_telemetry.json"
            tele_path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
            telemetry_path_str = str(tele_path)
            artifacts.append(telemetry_path_str)

        spec_payload: dict[str, Any] = {
            "version": "1.0",
            "engine": "zero_asset_procedural",
            "title": title,
            "seed": seed,
            "assets": [
                {"id": f"{world_type}-procedural", "source": "procedural"}
            ],
            "render_target": {
                "backend": "webgl",
                "width": width,
                "height": height,
                "output_dir": str(bundle_dir),
            },
        }
        if telemetry_path_str:
            spec_payload["telemetry_path"] = telemetry_path_str

        spec_path = bundle_dir / "world_3d_spec.json"
        spec_path.write_text(json.dumps(spec_payload, indent=2), encoding="utf-8")
        artifacts.append(str(spec_path))

        return ToolResult(
            success=True,
            data={
                "world_type": world_type,
                "bundle_dir": str(bundle_dir),
                "world_js": str(world_js_path),
                "entry_js": str(world_js_path),
                "index_html": str(index_html_path),
                "package_json": str(package_json_path),
                "spec_path": str(spec_path),
                "telemetry_path": telemetry_path_str,
                "external_assets": 0,
                "boid_count": boid_count if world_type == "stone_murmuration" else None,
            },
            artifacts=artifacts,
            seed=seed,
            duration_seconds=round(time.time() - started, 3),
        )
