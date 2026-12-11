import { mountDiorama, mountTSLDiorama } from './dioramaScene';

declare global {
  interface Window {
    __renderFrame: (frameIndex: number, fps: number) => void | Promise<void>;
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
  const useTSL = params.get('tsl') === '1' || params.get('tsl') === 'true';

  window.__contextLost = false;
  window.__ready = false;

  const controller = useTSL
    ? await mountTSLDiorama(canvas, width, height, alpha)
    : mountDiorama(canvas, width, height, { alpha });

  window.__backend = controller.backend;
  window.__renderFrame = (frameIndex: number, fps: number) =>
    controller.renderFrame(frameIndex, fps);
  window.__disposeDiorama = () => controller.dispose();
  window.__ready = true;
}

boot().catch((err) => {
  console.error('Failed to mount Three.js diorama:', err);
  window.__ready = false;
});
