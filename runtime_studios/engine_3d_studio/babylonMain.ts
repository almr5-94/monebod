import { createBabylonDiorama } from './orbitalDiorama';

declare global {
  interface Window {
    __captureFrame: (frameIndex: number, fps: number) => Promise<string>;
    __babylonReady: boolean;
    __ready: boolean;
    __contextLost?: boolean;
    __backend?: string;
    __disposeDiorama?: () => void;
  }
}

async function boot(): Promise<void> {
  const canvas = document.querySelector<HTMLCanvasElement>('#stage');
  if (!canvas) {
    throw new Error('Missing #stage canvas element');
  }

  const params = new URLSearchParams(window.location.search);
  const width = Number(params.get('width') ?? 1920);
  const height = Number(params.get('height') ?? 1080);
  const alpha = params.get('alpha') === '1' || params.get('alpha') === 'true';
  const preferWebGPU = params.get('webgpu') !== '0';

  window.__contextLost = false;
  window.__babylonReady = false;
  window.__ready = false;

  const controller = await createBabylonDiorama(canvas, width, height, {
    preferWebGPU,
    alpha,
  });

  window.__backend = controller.backend;
  window.__captureFrame = (frameIndex: number, fps: number) =>
    controller.stepAndCapture(frameIndex, fps);
  window.__disposeDiorama = () => controller.dispose();
  window.__babylonReady = true;
  window.__ready = true;
}

boot().catch((err) => {
  console.error('Failed to mount Babylon.js orbital diorama:', err);
  window.__babylonReady = false;
  window.__ready = false;
});
