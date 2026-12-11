import {
  AbstractEngine,
  ArcRotateCamera,
  Color3,
  Color4,
  DirectionalLight,
  DynamicTexture,
  Engine,
  GlowLayer,
  HemisphericLight,
  MeshBuilder,
  ParticleSystem,
  PBRMetallicRoughnessMaterial,
  Scene,
  ShadowGenerator,
  Texture,
  Tools,
  TransformNode,
  Vector3,
  WebGPUEngine,
} from '@babylonjs/core';
import '@babylonjs/core/Helpers/sceneHelpers';
import '@babylonjs/core/Engines/Extensions/engine.renderTarget';

export interface BabylonDioramaOptions {
  preferWebGPU?: boolean;
  alpha?: boolean;
}

export interface BabylonCaptureController {
  stepAndCapture: (frameIndex: number, fps: number) => Promise<string>;
  dispose: () => void;
  backend: 'webgpu' | 'webgl2';
}

function createPolkaDotTexture(scene: Scene): DynamicTexture {
  const tex = new DynamicTexture('polkaTex', 512, scene, true);
  const ctx = tex.getContext();
  ctx.fillStyle = '#c8921a';
  ctx.fillRect(0, 0, 512, 512);
  ctx.fillStyle = '#f5f1e6';
  for (let y = 24; y < 512; y += 48) {
    const off = ((y / 48) % 2) * 24;
    for (let x = 24; x < 512; x += 48) {
      ctx.beginPath();
      ctx.arc((x + off) % 512, y, 9, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  tex.update();
  return tex;
}

function createSoftParticleTexture(scene: Scene): DynamicTexture {
  const tex = new DynamicTexture('sparkTex', 64, scene, true);
  const ctx = tex.getContext();
  const g = ctx.createRadialGradient(32, 32, 2, 32, 32, 30);
  g.addColorStop(0, 'rgba(255,245,200,1)');
  g.addColorStop(1, 'rgba(255,210,90,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 64, 64);
  tex.update();
  return tex;
}

/**
 * Deterministic Babylon.js WebGPU/WebGL2 orbital diorama.
 * Stops the free-running render loop and drives `stepAndCapture(frameIndex, fps)`
 * with `particles.animate(false)` and `Tools.CreateScreenshotUsingRenderTarget`.
 */
export async function createBabylonDiorama(
  canvas: HTMLCanvasElement,
  width = 1920,
  height = 1080,
  options: BabylonDioramaOptions = {},
): Promise<BabylonCaptureController> {
  const preferWebGPU = options.preferWebGPU ?? true;
  const alpha = Boolean(options.alpha);

  canvas.width = width;
  canvas.height = height;

  const win = window as unknown as { __contextLost?: boolean };
  if (typeof win.__contextLost !== 'boolean') {
    win.__contextLost = false;
  }
  const onLost = (event: Event): void => {
    event.preventDefault();
    win.__contextLost = true;
    console.error('FATAL: Babylon WebGL context lost; aborting deterministic render.');
  };
  canvas.addEventListener('webglcontextlost', onLost, false);

  let engine: AbstractEngine;
  let backend: 'webgpu' | 'webgl2' = 'webgl2';
  if (preferWebGPU && (await WebGPUEngine.IsSupportedAsync)) {
    const webgpu = new WebGPUEngine(canvas, { antialias: true, adaptToDeviceRatio: false });
    await webgpu.initAsync();
    engine = webgpu;
    backend = 'webgpu';
  } else {
    engine = new Engine(canvas, true, {
      preserveDrawingBuffer: true,
      stencil: true,
      antialias: true,
      alpha,
    });
  }

  const scene = new Scene(engine);
  scene.clearColor = alpha
    ? new Color4(0, 0, 0, 0)
    : new Color4(0.06, 0.18, 0.15, 1.0);
  scene.createDefaultEnvironment({ createGround: false, createSkybox: false });

  const camera = new ArcRotateCamera(
    'cam',
    -Math.PI / 2,
    Math.PI / 2.35,
    8.4,
    new Vector3(0, 1.65, 0),
    scene,
  );
  camera.fov = 0.62;
  camera.minZ = 0.1;

  const hemi = new HemisphericLight('hemi', new Vector3(0, 1, 0), scene);
  hemi.intensity = 0.55;

  const keyLight = new DirectionalLight('key', new Vector3(-0.45, -1.0, 0.55), scene);
  keyLight.position = new Vector3(4.5, 9.0, -5.0);
  keyLight.intensity = 2.4;

  const shadowGen = new ShadowGenerator(2048, keyLight);
  shadowGen.usePercentageCloserFiltering = true;
  shadowGen.bias = 0.0005;

  const glow = new GlowLayer('glow', scene, { mainTextureFixedSize: 512, blurKernelSize: 32 });
  glow.intensity = 0.65;

  const pbrMat = (name: string, hex: string, rough = 0.84, metal = 0.05) => {
    const m = new PBRMetallicRoughnessMaterial(name, scene);
    m.baseColor = Color3.FromHexString(hex);
    m.roughness = rough;
    m.metallic = metal;
    return m;
  };

  const matFloor = pbrMat('floorMat', '#164538', 0.92, 0.02);
  const matBase = pbrMat('baseMat', '#5d8fd8', 0.86, 0.04);
  const matFrame = pbrMat('frameMat', '#205bb5', 0.8, 0.06);
  const matIndigo = pbrMat('indigoMat', '#23204a', 0.92, 0.05);
  const matLavender = pbrMat('lavenderMat', '#7d7ab8', 0.72, 0.12);
  const matGold = pbrMat('goldMat', '#eab32e', 0.35, 0.45);
  matGold.emissiveColor = Color3.FromHexString('#5c3e08');

  if (!alpha) {
    const floor = MeshBuilder.CreateGround('floor', { width: 22, height: 22 }, scene);
    floor.material = matFloor;
    floor.receiveShadows = true;
  }

  const pedestal = MeshBuilder.CreateBox('pedestal', { width: 4.2, height: 0.08, depth: 3.0 }, scene);
  pedestal.position.set(0, 0.04, 0);
  pedestal.material = matBase;
  pedestal.receiveShadows = true;
  shadowGen.addShadowCaster(pedestal);

  (
    [
      ['top', 2.8, 0.22, 0, 2.58],
      ['bot', 2.8, 0.22, 0, 0.19],
      ['left', 0.22, 2.6, -1.29, 1.38],
      ['right', 0.22, 2.6, 1.29, 1.38],
    ] as [string, number, number, number, number][]
  ).forEach(([n, w, h, x, y]) => {
    const m = MeshBuilder.CreateBox(`frame_${n}`, { width: w, height: h, depth: 0.14 }, scene);
    m.position.set(x, y, -0.32);
    m.material = matFrame;
    m.receiveShadows = true;
    shadowGen.addShadowCaster(m);
  });

  const backdrop = MeshBuilder.CreateBox('backdrop', { width: 2.3, height: 2.1, depth: 0.08 }, scene);
  backdrop.position.set(0, 1.38, 0.22);
  backdrop.material = matIndigo;
  backdrop.receiveShadows = true;

  const orbitPoints: Vector3[] = [];
  const rx = 0.88;
  const ry = 0.32;
  const segs = 48;
  for (let i = 0; i <= segs; i++) {
    const a = (i / segs) * Math.PI * 2;
    orbitPoints.push(new Vector3(Math.cos(a) * rx, 1.24 + Math.sin(a) * ry, 0.12));
  }
  const dashedOrbit = MeshBuilder.CreateDashedLines(
    'dashedOrbit',
    { points: orbitPoints, dashSize: 0.08, gapSize: 0.06, dashNb: 40 },
    scene,
  );
  dashedOrbit.color = Color3.FromHexString('#e2e8f0');

  const geoPlanet = MeshBuilder.CreatePolyhedron('geoPlanet', { type: 2, size: 0.26 }, scene);
  geoPlanet.position.set(-0.62, 1.86, 0.1);
  geoPlanet.material = matLavender;
  shadowGen.addShadowCaster(geoPlanet);

  const goldPlanet = MeshBuilder.CreatePolyhedron('goldPlanet', { type: 1, size: 0.13 }, scene);
  goldPlanet.material = matGold;
  glow.addIncludedOnlyMesh(goldPlanet);

  const heroPivot = new TransformNode('heroPivot', scene);
  heroPivot.position.set(0.08, 3.02, -0.18);

  const heroCube = MeshBuilder.CreateBox('heroCube', { size: 0.96 }, scene);
  heroCube.parent = heroPivot;
  const heroMat = new PBRMetallicRoughnessMaterial('heroPolkaMat', scene);
  heroMat.baseTexture = createPolkaDotTexture(scene);
  heroMat.roughness = 0.78;
  heroMat.metallic = 0.05;
  heroCube.material = heroMat;
  shadowGen.addShadowCaster(heroCube);

  const particles = new ParticleSystem('orbitalDust', 240, scene);
  Object.assign(particles, {
    particleTexture: createSoftParticleTexture(scene) as unknown as Texture,
    emitter: new Vector3(0, 2.85, -0.1),
    minEmitBox: new Vector3(-1.1, -0.4, -0.4),
    maxEmitBox: new Vector3(1.1, 0.5, 0.4),
    color1: new Color4(1.0, 0.85, 0.4, 0.9),
    color2: new Color4(0.65, 0.75, 1.0, 0.7),
    minSize: 0.03,
    maxSize: 0.09,
    minLifeTime: 1.2,
    maxLifeTime: 2.8,
    emitRate: 60,
    direction1: new Vector3(-0.15, 0.25, -0.1),
    direction2: new Vector3(0.15, 0.55, 0.1),
  });
  particles.start();

  engine.stopRenderLoop();
  await scene.whenReadyAsync();

  const stepAndCapture = async (frameIndex: number, fps: number): Promise<string> => {
    const t = frameIndex / Math.max(1, fps);
    const cycle = (t / 6.0) * Math.PI * 2;

    heroPivot.position.y = 3.02 + Math.sin(cycle) * 0.14;
    heroCube.rotation.set(0.45 + Math.sin(cycle) * 0.18, cycle * 0.5 + 0.65, 0.28);

    geoPlanet.rotation.y = cycle;
    geoPlanet.rotation.x = cycle * 0.5;

    const orbitAngle = -Math.PI * 0.68 + cycle;
    goldPlanet.position.set(
      Math.cos(orbitAngle) * rx,
      1.24 + Math.sin(orbitAngle) * ry,
      0.1,
    );

    camera.alpha = -Math.PI / 2 + Math.sin(cycle * 0.5) * 0.16;

    particles.animate(false);
    engine.beginFrame();
    scene.render();
    engine.endFrame();

    return new Promise<string>((resolve, reject) => {
      const rttSamples = backend === 'webgpu' ? 4 : 1;
      const afterRenderObserver = scene.onAfterRenderObservable.add(() => {
        if (engine.onEndFrameObservable.hasObservers()) {
          engine.endFrame();
        }
      });
      const cleanup = () => {
        scene.onAfterRenderObservable.remove(afterRenderObserver);
      };
      const timer = setTimeout(() => {
        cleanup();
        reject(new Error('Babylon CreateScreenshotUsingRenderTarget timed out'));
      }, 15_000);
      Tools.CreateScreenshotUsingRenderTarget(
        engine,
        camera,
        { width, height, precision: 1 },
        (dataUrl: string) => {
          clearTimeout(timer);
          cleanup();
          resolve(dataUrl);
        },
        'image/png',
        rttSamples,
        false,
      );
    });
  };

  return {
    backend,
    stepAndCapture,
    dispose: () => {
      canvas.removeEventListener('webglcontextlost', onLost, false);
      particles.dispose();
      glow.dispose();
      shadowGen.dispose();
      scene.dispose();
      engine.dispose();
    },
  };
}
