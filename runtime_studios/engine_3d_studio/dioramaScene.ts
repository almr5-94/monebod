import * as THREE from 'three';
import * as THREE_WEBGPU from 'three/webgpu';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import {
  attachWebGLContextWatchdog,
  createPaperCraftNodeMaterial,
  initAdaptiveRenderer,
} from './tslPaperMaterial';

export interface DioramaOptions {
  alpha?: boolean;
  useTSL?: boolean;
}

export interface DioramaController {
  renderFrame: (frameIndex: number, fps: number) => void | Promise<void>;
  dispose: () => void;
  backend: 'webgl2' | 'webgpu-tsl';
}

function createGridMatTexture(): THREE.CanvasTexture {
  const size = 1024;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d')!;

  ctx.fillStyle = '#1b4d3e';
  ctx.fillRect(0, 0, size, size);

  const drawGrid = (divs: number, stroke: string, lw: number) => {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = lw;
    for (let i = 0; i <= divs; i++) {
      const p = i * (size / divs);
      ctx.beginPath();
      ctx.moveTo(p, 0);
      ctx.lineTo(p, size);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(0, p);
      ctx.lineTo(size, p);
      ctx.stroke();
    }
  };
  drawGrid(32, 'rgba(180, 230, 200, 0.14)', 1);
  drawGrid(8, 'rgba(210, 245, 225, 0.30)', 2);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(3, 3);
  tex.anisotropy = 8;
  return tex;
}

function createStripedPaperTexture(c1: string, c2: string): THREE.CanvasTexture {
  const c = Object.assign(document.createElement('canvas'), { width: 512, height: 512 });
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = c1;
  ctx.fillRect(0, 0, 512, 512);
  ctx.fillStyle = c2;
  for (let y = 0; y < 512; y += 16) {
    ctx.fillRect(0, y, 512, 7);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(2, 2);
  return tex;
}

function createMountainCard(
  w: number,
  peakX: number,
  peakY: number,
  colorHex: number,
  disposables: Array<{ dispose: () => void }>,
): THREE.Group {
  const g = new THREE.Group();
  const tri = (
    x0: number,
    y0: number,
    x1: number,
    y1: number,
    x2: number,
    y2: number,
    depth: number,
    col: number,
  ) => {
    const s = new THREE.Shape();
    s.moveTo(x0, y0);
    s.lineTo(x1, y1);
    s.lineTo(x2, y2);
    s.closePath();
    const geo = new THREE.ExtrudeGeometry(s, { depth, bevelEnabled: false });
    const mat = new THREE.MeshStandardMaterial({ color: col, roughness: 0.9 });
    disposables.push(geo, mat);
    const m = new THREE.Mesh(geo, mat);
    m.castShadow = m.receiveShadow = true;
    return m;
  };
  g.add(tri(-w / 2, 0, peakX, peakY, w / 2, 0, 0.06, colorHex));
  const cap = tri(
    peakX - w * 0.17,
    peakY * 0.66,
    peakX,
    peakY + 0.005,
    peakX + w * 0.17,
    peakY * 0.66,
    0.075,
    0xf1f5f9,
  );
  cap.position.z = -0.005;
  g.add(cap);
  return g;
}

/**
 * Deterministic Three.js paper-craft diorama with WebGL2 SwiftShader safety
 * (`preserveDrawingBuffer: true`, `webglcontextlost` watchdog) and optional
 * transparent background for ProRes 4444 alpha compositing.
 */
export function mountDiorama(
  canvas: HTMLCanvasElement,
  width = 1920,
  height = 1080,
  options: DioramaOptions = {},
): DioramaController {
  const alpha = Boolean(options.alpha);
  const detachWatchdog = attachWebGLContextWatchdog(canvas);
  const disposables: Array<{ dispose: () => void }> = [];

  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha,
    preserveDrawingBuffer: true,
    powerPreference: 'high-performance',
  });
  renderer.setPixelRatio(1);
  renderer.setSize(width, height, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  if (alpha) {
    renderer.setClearColor(0x000000, 0);
  }

  const scene = new THREE.Scene();
  if (!alpha) {
    scene.background = new THREE.Color(0x0f2b24);
    scene.fog = new THREE.Fog(0x0f2b24, 10, 26);
  } else {
    scene.background = null;
  }

  const pmrem = new THREE.PMREMGenerator(renderer);
  const roomEnv = new RoomEnvironment();
  const envRT = pmrem.fromScene(roomEnv, 0.04);
  const envTex = envRT.texture;
  scene.environment = envTex;
  scene.environmentIntensity = 0.55;
  disposables.push(roomEnv, envRT, envTex, pmrem);

  const camera = new THREE.PerspectiveCamera(34, width / height, 0.1, 100);
  camera.position.set(0.35, 3.15, 7.8);
  camera.lookAt(0, 1.55, 0);

  const keyLight = new THREE.DirectionalLight(0xfff4e0, 2.6);
  keyLight.position.set(4.5, 8.5, 5.2);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(2048, 2048);
  Object.assign(keyLight.shadow.camera, {
    near: 1,
    far: 22,
    left: -5,
    right: 5,
    top: 6,
    bottom: -4,
  });
  keyLight.shadow.bias = -0.0004;
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight(0x6da8ff, 0.9);
  rimLight.position.set(-5.0, 4.0, -4.5);
  scene.add(rimLight);

  const gridTex = createGridMatTexture();
  const matFloorGeo = new THREE.PlaneGeometry(24, 24);
  const matFloorMat = new THREE.MeshStandardMaterial({
    map: gridTex,
    roughness: 0.92,
    metalness: 0.02,
  });
  disposables.push(gridTex, matFloorGeo, matFloorMat);
  const matFloor = new THREE.Mesh(matFloorGeo, matFloorMat);
  matFloor.rotation.x = -Math.PI / 2;
  matFloor.receiveShadow = true;
  if (!alpha) {
    scene.add(matFloor);
  }

  const baseGeo = new THREE.BoxGeometry(4.4, 0.08, 3.2);
  const baseMat = new THREE.MeshStandardMaterial({ color: 0x5c8fd6, roughness: 0.88 });
  disposables.push(baseGeo, baseMat);
  const basePlate = new THREE.Mesh(baseGeo, baseMat);
  basePlate.position.set(0, 0.04, 0);
  basePlate.receiveShadow = true;
  basePlate.castShadow = true;
  scene.add(basePlate);

  const frameGroup = new THREE.Group();
  const frameMat = new THREE.MeshStandardMaterial({ color: 0x225bb5, roughness: 0.82 });
  disposables.push(frameMat);
  const barThick = 0.22;
  const barDepth = 0.14;
  const frameW = 2.8;
  const frameH = 2.6;

  const bars: [number, number, number, number][] = [
    [frameW, barThick, 0, frameH],
    [frameW, barThick, 0, barThick / 2],
    [barThick, frameH, -frameW / 2 + barThick / 2, frameH / 2],
    [barThick, frameH, frameW / 2 - barThick / 2, frameH / 2],
  ];
  bars.forEach(([w, h, x, y]) => {
    const geo = new THREE.BoxGeometry(w, h, barDepth);
    disposables.push(geo);
    const b = new THREE.Mesh(geo, frameMat);
    b.position.set(x, y, 0.35);
    b.castShadow = b.receiveShadow = true;
    frameGroup.add(b);
  });
  frameGroup.position.y = 0.08;
  scene.add(frameGroup);

  const backdropGeo = new THREE.BoxGeometry(2.35, 2.2, 0.08);
  const backdropMat = new THREE.MeshStandardMaterial({ color: 0x102447, roughness: 0.94 });
  disposables.push(backdropGeo, backdropMat);
  const backdrop = new THREE.Mesh(backdropGeo, backdropMat);
  backdrop.position.set(0, 1.38, -0.25);
  backdrop.receiveShadow = true;
  backdrop.castShadow = true;
  scene.add(backdrop);

  const leftMtn = createMountainCard(1.15, 0.0, 0.72, 0x1b3a6b, disposables);
  leftMtn.position.set(-0.55, 0.32, -0.14);
  scene.add(leftMtn);

  const rightMtn = createMountainCard(1.3, 0.05, 0.95, 0x152f59, disposables);
  rightMtn.position.set(0.42, 0.32, -0.1);
  scene.add(rightMtn);

  const starGeo = new THREE.OctahedronGeometry(0.032, 0);
  const starMat = new THREE.MeshStandardMaterial({
    color: 0xfff3b0,
    emissive: 0xffe066,
    emissiveIntensity: 0.75,
    roughness: 0.4,
  });
  disposables.push(starGeo, starMat);
  (
    [
      [-0.85, 2.1],
      [-0.4, 2.25],
      [0.75, 2.05],
      [-0.72, 1.55],
      [0.85, 1.48],
      [0.15, 2.3],
    ] as [number, number][]
  ).forEach(([sx, sy]) => {
    const s = new THREE.Mesh(starGeo, starMat);
    s.position.set(sx, sy, -0.18);
    scene.add(s);
  });

  const heroGroup = new THREE.Group();
  heroGroup.position.set(0.05, 2.95, 0.2);
  scene.add(heroGroup);

  const stripedTex = createStripedPaperTexture('#5c90d2', '#17386b');
  const diamondGeo = new THREE.OctahedronGeometry(0.72, 0);
  const diamondMat = new THREE.MeshStandardMaterial({
    map: stripedTex,
    roughness: 0.78,
    metalness: 0.08,
    flatShading: true,
  });
  disposables.push(stripedTex, diamondGeo, diamondMat);
  const diamond = new THREE.Mesh(diamondGeo, diamondMat);
  diamond.scale.set(1.0, 1.25, 1.0);
  diamond.castShadow = true;
  diamond.receiveShadow = true;
  heroGroup.add(diamond);

  const ringGeo = new THREE.RingGeometry(0.95, 1.22, 64);
  const ringMat = new THREE.MeshStandardMaterial({
    color: 0x8ea9c4,
    roughness: 0.72,
    metalness: 0.12,
    side: THREE.DoubleSide,
  });
  disposables.push(ringGeo, ringMat);
  const planetRing = new THREE.Mesh(ringGeo, ringMat);
  planetRing.rotation.set(Math.PI * 0.42, 0.35, -0.45);
  planetRing.castShadow = true;
  heroGroup.add(planetRing);

  const moonPivot = new THREE.Group();
  moonPivot.rotation.copy(planetRing.rotation);
  const moonGeo = new THREE.IcosahedronGeometry(0.14, 0);
  const moonMat = new THREE.MeshStandardMaterial({
    color: 0xe8b948,
    roughness: 0.45,
    metalness: 0.35,
    flatShading: true,
  });
  disposables.push(moonGeo, moonMat);
  const moon = new THREE.Mesh(moonGeo, moonMat);
  moon.position.set(1.08, 0, 0.04);
  moon.castShadow = true;
  moonPivot.add(moon);
  heroGroup.add(moonPivot);

  const shardGeo = new THREE.ConeGeometry(0.08, 0.16, 3);
  disposables.push(shardGeo);
  const shardColors = [0xf4a261, 0xe9c46a, 0x5c90d2, 0xe76f51];
  const shards = (
    [
      [-1.15, 2.75, 0.35],
      [-0.95, 3.35, 0.15],
      [-1.25, 3.05, -0.05],
      [1.05, 3.25, 0.25],
      [1.18, 2.65, 0.4],
    ] as [number, number, number][]
  ).map((pos, idx) => {
    const mat = new THREE.MeshStandardMaterial({
      color: shardColors[idx % 4],
      roughness: 0.8,
      flatShading: true,
    });
    disposables.push(mat);
    const mesh = new THREE.Mesh(shardGeo, mat);
    mesh.position.set(...pos);
    mesh.castShadow = true;
    scene.add(mesh);
    return { mesh, basePos: new THREE.Vector3(...pos), phase: idx * 1.3 };
  });

  const renderFrame = (frameIndex: number, fps: number): void => {
    const t = frameIndex / Math.max(1, fps);
    const duration = 6.0;
    const cycle = (t / duration) * Math.PI * 2;

    heroGroup.position.y = 2.95 + Math.sin(cycle) * 0.14;
    diamond.rotation.y = cycle * 0.5;
    diamond.rotation.z = Math.sin(cycle) * 0.12;

    moonPivot.rotation.z = -0.45 + cycle;

    shards.forEach((s) => {
      s.mesh.position.y = s.basePos.y + Math.sin(cycle * 2 + s.phase) * 0.08;
      s.mesh.rotation.x = cycle + s.phase;
      s.mesh.rotation.y = cycle * 1.5 + s.phase;
    });

    camera.position.x = 0.35 + Math.sin(cycle * 0.5) * 0.45;
    camera.position.y = 3.15 + Math.cos(cycle * 0.5) * 0.12;
    camera.lookAt(0, 1.65, 0);

    renderer.render(scene, camera);
  };

  renderFrame(0, 30);

  return {
    backend: 'webgl2',
    renderFrame,
    dispose: () => {
      detachWatchdog();
      for (const item of disposables) {
        item.dispose();
      }
      renderer.dispose();
    },
  };
}

/**
 * WebGPU + TSL variant of the paper-craft diorama using `createPaperCraftNodeMaterial`
 * and `initAdaptiveRenderer` (automatically compiling TSL to WGSL or WebGL2 GLSL).
 */
export async function mountTSLDiorama(
  canvas: HTMLCanvasElement,
  width = 1920,
  height = 1080,
  alpha = false,
): Promise<DioramaController> {
  const renderer = await initAdaptiveRenderer(canvas, width, height, alpha);
  const disposables: Array<{ dispose: () => void }> = [];

  const scene = new THREE_WEBGPU.Scene();
  if (!alpha) {
    scene.background = new THREE_WEBGPU.Color(0x0f2b24);
  }

  const camera = new THREE_WEBGPU.PerspectiveCamera(34, width / height, 0.1, 100);
  camera.position.set(0.35, 3.15, 7.8);
  camera.lookAt(0, 1.55, 0);

  const hemi = new THREE_WEBGPU.HemisphereLight(0xdbeafe, 0x1b4d3e, 1.1);
  scene.add(hemi);

  const keyLight = new THREE_WEBGPU.DirectionalLight(0xfff4e0, 2.4);
  keyLight.position.set(4.5, 8.5, 5.2);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(2048, 2048);
  scene.add(keyLight);

  const baseGeo = new THREE_WEBGPU.BoxGeometry(4.4, 0.08, 3.2);
  const baseMat = createPaperCraftNodeMaterial('#5c8fd6', '#3b6db8', 24.0);
  disposables.push(baseGeo, baseMat);
  const basePlate = new THREE_WEBGPU.Mesh(baseGeo, baseMat);
  basePlate.position.set(0, 0.04, 0);
  basePlate.receiveShadow = true;
  scene.add(basePlate);

  const heroGroup = new THREE_WEBGPU.Group();
  heroGroup.position.set(0.05, 2.95, 0.2);
  scene.add(heroGroup);

  const diamondGeo = new THREE_WEBGPU.OctahedronGeometry(0.72, 0);
  const diamondMat = createPaperCraftNodeMaterial('#5c90d2', '#17386b', 48.0);
  disposables.push(diamondGeo, diamondMat);
  const diamond = new THREE_WEBGPU.Mesh(diamondGeo, diamondMat);
  diamond.scale.set(1.0, 1.25, 1.0);
  diamond.castShadow = true;
  heroGroup.add(diamond);

  const ringGeo = new THREE_WEBGPU.RingGeometry(0.95, 1.22, 64);
  const ringMat = createPaperCraftNodeMaterial('#8ea9c4', '#5b7691', 36.0);
  ringMat.side = THREE_WEBGPU.DoubleSide;
  disposables.push(ringGeo, ringMat);
  const planetRing = new THREE_WEBGPU.Mesh(ringGeo, ringMat);
  planetRing.rotation.set(Math.PI * 0.42, 0.35, -0.45);
  heroGroup.add(planetRing);

  const moonPivot = new THREE_WEBGPU.Group();
  moonPivot.rotation.copy(planetRing.rotation);
  const moonGeo = new THREE_WEBGPU.IcosahedronGeometry(0.14, 0);
  const moonMat = createPaperCraftNodeMaterial('#e8b948', '#b8861b', 32.0);
  disposables.push(moonGeo, moonMat);
  const moon = new THREE_WEBGPU.Mesh(moonGeo, moonMat);
  moon.position.set(1.08, 0, 0.04);
  moonPivot.add(moon);
  heroGroup.add(moonPivot);

  const renderFrame = async (frameIndex: number, fps: number): Promise<void> => {
    const t = frameIndex / Math.max(1, fps);
    const cycle = (t / 6.0) * Math.PI * 2;
    heroGroup.position.y = 2.95 + Math.sin(cycle) * 0.14;
    diamond.rotation.y = cycle * 0.5;
    diamond.rotation.z = Math.sin(cycle) * 0.12;
    moonPivot.rotation.z = -0.45 + cycle;
    camera.position.x = 0.35 + Math.sin(cycle * 0.5) * 0.45;
    camera.position.y = 3.15 + Math.cos(cycle * 0.5) * 0.12;
    camera.lookAt(0, 1.65, 0);
    await renderer.renderAsync(scene, camera);
  };

  await renderFrame(0, 30);

  return {
    backend: 'webgpu-tsl',
    renderFrame,
    dispose: () => {
      for (const item of disposables) {
        item.dispose();
      }
      renderer.dispose();
    },
  };
}
