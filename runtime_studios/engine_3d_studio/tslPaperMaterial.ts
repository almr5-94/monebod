import * as THREE from 'three/webgpu';
import {
  add,
  clamp,
  color,
  dot,
  float,
  mix,
  mul,
  normalLocal,
  positionLocal,
  sin,
  uv,
  vec3,
} from 'three/tsl';

export interface ContextWatchdogWindow extends Window {
  __contextLost?: boolean;
  __contextRestoredCount?: number;
}

/**
 * Attach fail-fast WebGL context loss listeners so headless captures never emit
 * silent black frames to FFmpeg.
 */
export function attachWebGLContextWatchdog(canvas: HTMLCanvasElement): () => void {
  const win = window as unknown as ContextWatchdogWindow;
  if (typeof win.__contextLost !== 'boolean') {
    win.__contextLost = false;
  }

  const onLost = (event: Event): void => {
    event.preventDefault();
    win.__contextLost = true;
    console.error('FATAL: WebGL context lost; aborting deterministic render.');
  };

  const onRestored = (): void => {
    win.__contextRestoredCount = (win.__contextRestoredCount ?? 0) + 1;
    console.warn('WebGL context restored; scene resources may need re-initialization.');
  };

  canvas.addEventListener('webglcontextlost', onLost, false);
  canvas.addEventListener('webglcontextrestored', onRestored, false);

  return () => {
    canvas.removeEventListener('webglcontextlost', onLost, false);
    canvas.removeEventListener('webglcontextrestored', onRestored, false);
  };
}

/**
 * Procedural corrugated paper-craft TSL material compiling identically to WGSL
 * (WebGPU) or GLSL (WebGL2 fallback).
 */
export function createPaperCraftNodeMaterial(
  baseHex: string,
  stripeHex: string,
  ridgeFrequency = 48.0,
): THREE.MeshStandardNodeMaterial {
  const mat = new THREE.MeshStandardNodeMaterial({
    roughness: 0.86,
    metalness: 0.04,
  });

  const coord = uv();
  const diag = add(mul(coord.x, float(ridgeFrequency)), mul(coord.y, float(ridgeFrequency)));
  const wave = add(mul(sin(diag), float(0.5)), float(0.5));

  const baseCol = color(baseHex);
  const ridgeCol = color(stripeHex);
  const blended = mix(baseCol, ridgeCol, mul(wave, float(0.32)));

  const upDot = clamp(dot(normalLocal, vec3(0.0, 1.0, 0.0)), float(0.0), float(1.0));
  mat.colorNode = mix(mul(blended, float(0.88)), blended, upDot);
  mat.positionNode = add(positionLocal, mul(normalLocal, mul(wave, float(0.004))));

  return mat;
}

/**
 * Initialize a WebGPU renderer (with automatic WebGL2 backend fallback)
 * configured for ACESFilmic tone mapping and soft PCF shadows.
 */
export async function initAdaptiveRenderer(
  canvas: HTMLCanvasElement,
  width: number,
  height: number,
  alpha = false,
): Promise<THREE.WebGPURenderer> {
  attachWebGLContextWatchdog(canvas);

  const renderer = new THREE.WebGPURenderer({
    canvas,
    antialias: true,
    alpha,
    powerPreference: 'high-performance',
  });
  renderer.setPixelRatio(1);
  renderer.setSize(width, height, false);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.12;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  await renderer.init();
  return renderer;
}
