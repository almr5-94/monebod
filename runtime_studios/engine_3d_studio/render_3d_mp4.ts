import { chromium, type Page } from 'playwright';
import { spawn, type ChildProcess } from 'node:child_process';
import { once } from 'node:events';
import { mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export type EngineKind = 'three' | 'babylon';
export type GpuMode = 'swiftshader' | 'vulkan' | 'metal' | 'd3d11';
export type CodecMode = 'mp4' | 'prores4444';

export interface GpuProbeResult {
  webgl2: boolean;
  webgpu: boolean;
  renderer: string;
}

export interface RenderOptions {
  engine: EngineKind;
  url?: string;
  outPath: string;
  width: number;
  height: number;
  fps: number;
  totalFrames: number;
  codec: CodecMode;
  alpha: boolean;
  gpuMode: GpuMode;
  serve: boolean;
  port: number;
  tsl: boolean;
}

export function getChromiumGpuArgs(gpuMode: GpuMode, width: number, height: number): string[] {
  const base = [`--window-size=${width},${height}`, '--ignore-gpu-blocklist'];
  switch (gpuMode) {
    case 'vulkan':
      return ['--use-gl=angle', '--use-angle=vulkan', '--enable-features=Vulkan', '--no-sandbox', ...base];
    case 'metal':
      return ['--use-gl=angle', '--use-angle=metal', '--enable-unsafe-webgpu', ...base];
    case 'd3d11':
      return ['--use-gl=angle', '--use-angle=d3d11', '--enable-unsafe-webgpu', ...base];
    case 'swiftshader':
    default:
      return [
        '--use-gl=angle',
        '--use-angle=swiftshader-webgl',
        '--enable-unsafe-swiftshader',
        '--disable-gpu-sandbox',
        ...base,
      ];
  }
}

export async function probeHeadlessGpu(page: Page): Promise<GpuProbeResult> {
  const gpuInfo = await page.evaluate((): GpuProbeResult => {
    const c = document.createElement('canvas');
    const gl = c.getContext('webgl2');
    if (!gl) {
      return { webgl2: false, webgpu: 'gpu' in navigator, renderer: 'NONE' };
    }
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    return {
      webgl2: true,
      webgpu: 'gpu' in navigator,
      renderer: ext ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : 'MASKED',
    };
  });
  console.log('Headless GPU Probe:', gpuInfo);
  if (!gpuInfo.webgl2) {
    throw new Error(`Headless GPU probe failed: WebGL2 unavailable (renderer=${gpuInfo.renderer})`);
  }
  return gpuInfo;
}

export function buildFfmpegArgs(
  outPath: string,
  fps: number,
  codec: CodecMode,
): string[] {
  const inputArgs = ['-y', '-f', 'image2pipe', '-vcodec', 'png', '-r', String(fps), '-i', '-'];
  if (codec === 'prores4444') {
    return [
      ...inputArgs,
      '-c:v',
      'prores_ks',
      '-profile:v',
      '4444',
      '-pix_fmt',
      'yuva444p10le',
      outPath,
    ];
  }
  return [
    ...inputArgs,
    '-c:v',
    'libx264',
    '-pix_fmt',
    'yuv420p',
    '-crf',
    '16',
    '-preset',
    'slow',
    '-movflags',
    '+faststart',
    outPath,
  ];
}

async function waitForHttpServer(url: string, timeoutMs = 20_000): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const resp = await fetch(url);
      if (resp.ok) return;
    } catch {
      // Server still starting
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`Timed out waiting for dev server at ${url}`);
}

function startViteServer(studioDir: string, port: number): ChildProcess {
  const proc = spawn('npx', ['vite', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], {
    cwd: studioDir,
    stdio: 'ignore',
    detached: true,
  });
  proc.unref();
  return proc;
}

function stopViteServer(proc: ChildProcess | null): void {
  if (!proc || proc.killed || !proc.pid) return;
  try {
    process.kill(-proc.pid, 'SIGTERM');
  } catch {
    try {
      proc.kill('SIGTERM');
    } catch {
      // Already exited
    }
  }
}

async function assertNoContextLoss(page: Page, frame: number): Promise<void> {
  const lost = await page.evaluate(
    () => Boolean((window as unknown as { __contextLost?: boolean }).__contextLost),
  );
  if (lost) {
    throw new Error(`FATAL: WebGL context lost detected by watchdog at frame ${frame}; aborting capture.`);
  }
}

export async function render3dVideo(options: RenderOptions): Promise<string> {
  const studioDir = dirname(fileURLToPath(import.meta.url));
  const resolvedOut = resolve(options.outPath);
  mkdirSync(dirname(resolvedOut), { recursive: true });

  const pagePath = options.engine === 'babylon' ? 'babylon.html' : 'index.html';
  const query = new URLSearchParams({
    width: String(options.width),
    height: String(options.height),
    alpha: options.alpha ? '1' : '0',
    tsl: options.tsl ? '1' : '0',
    webgpu: options.gpuMode === 'swiftshader' ? '0' : '1',
  });
  const targetUrl =
    options.url ?? `http://127.0.0.1:${options.port}/${pagePath}?${query.toString()}`;

  let viteProc: ChildProcess | null = null;
  if (!options.url && options.serve) {
    viteProc = startViteServer(studioDir, options.port);
    await waitForHttpServer(`http://127.0.0.1:${options.port}/${pagePath}`);
  }

  const browser = await chromium.launch({
    headless: true,
    args: getChromiumGpuArgs(options.gpuMode, options.width, options.height),
  });

  let ffmpeg: ChildProcess | null = null;
  try {
    const page = await browser.newPage({
      viewport: { width: options.width, height: options.height },
    });

    let fatalConsoleError: string | null = null;
    page.on('crash', () => {
      fatalConsoleError = 'Chromium page crashed during 3D render';
    });
    page.on('console', (msg) => {
      const text = msg.text();
      if (msg.type() === 'error' && /WebGL context lost|FATAL:.*context lost/i.test(text)) {
        fatalConsoleError = text;
      }
    });

    // Ensure watchdog flag and capture-phase webglcontextlost listener exist before page modules execute
    await page.addInitScript(() => {
      const win = window as unknown as { __contextLost?: boolean };
      win.__contextLost = false;
      window.addEventListener(
        'webglcontextlost',
        (event) => {
          event.preventDefault();
          win.__contextLost = true;
          console.error('FATAL: WebGL context lost intercepted by Playwright watchdog.');
        },
        true,
      );
    });

    await page.goto(targetUrl, { waitUntil: 'networkidle' });
    await probeHeadlessGpu(page);

    if (options.engine === 'babylon') {
      await page.waitForFunction(
        () => Boolean((window as unknown as { __babylonReady?: boolean }).__babylonReady),
        { timeout: 30_000 },
      );
    } else {
      await page.waitForFunction(
        () => Boolean((window as unknown as { __ready?: boolean }).__ready),
        { timeout: 30_000 },
      );
    }

    const ffmpegArgs = buildFfmpegArgs(resolvedOut, options.fps, options.codec);
    ffmpeg = spawn('ffmpeg', ffmpegArgs, { stdio: ['pipe', 'inherit', 'inherit'] });
    const ffmpegExitPromise = new Promise<void>((resolveExit, rejectExit) => {
      ffmpeg!.on('error', rejectExit);
      ffmpeg!.on('close', (code) =>
        code === 0 ? resolveExit() : rejectExit(new Error(`ffmpeg exited with code ${code}`)),
      );
    });
    // Prevent unhandledRejection if we kill ffmpeg during an abort before awaiting ffmpegExitPromise
    ffmpegExitPromise.catch(() => {});
    ffmpeg.stdin!.on('error', (err) => {
      console.error('FFmpeg stdin pipe error:', err);
    });

    const canvasLocator = page.locator('#stage');

    for (let frame = 0; frame < options.totalFrames; frame++) {
      if (fatalConsoleError) {
        throw new Error(fatalConsoleError);
      }
      await assertNoContextLoss(page, frame);

      let pngBuffer: Buffer;
      if (options.engine === 'babylon') {
        const dataUrl = await page.evaluate(
          async ([f, fps]) =>
            (
              window as unknown as {
                __captureFrame: (a: number, b: number) => Promise<string>;
              }
            ).__captureFrame(f, fps),
          [frame, options.fps] as [number, number],
        );
        const base64 = dataUrl.replace(/^data:image\/png;base64,/, '');
        pngBuffer = Buffer.from(base64, 'base64');
      } else {
        await page.evaluate(
          async ([f, fps]) =>
            (
              window as unknown as {
                __renderFrame: (a: number, b: number) => void | Promise<void>;
              }
            ).__renderFrame(f, fps),
          [frame, options.fps] as [number, number],
        );
        pngBuffer = await canvasLocator.screenshot({
          type: 'png',
          omitBackground: options.alpha,
        });
      }

      if (fatalConsoleError) {
        throw new Error(fatalConsoleError);
      }
      await assertNoContextLoss(page, frame);

      if (!ffmpeg.stdin!.write(pngBuffer)) {
        await once(ffmpeg.stdin!, 'drain');
      }

      if ((frame + 1) % 30 === 0 || frame === options.totalFrames - 1) {
        process.stdout.write(`Rendered ${frame + 1}/${options.totalFrames} frames\n`);
      }
    }

    ffmpeg.stdin!.end();
    await ffmpegExitPromise;
    return resolvedOut;
  } catch (err) {
    if (ffmpeg && !ffmpeg.killed) {
      ffmpeg.stdin?.destroy();
      ffmpeg.kill('SIGKILL');
    }
    throw err;
  } finally {
    await browser.close();
    stopViteServer(viteProc);
  }
}

function parseCliArgs(argv: string[]): RenderOptions {
  const getFlag = (name: string): string | undefined => {
    const idx = argv.indexOf(`--${name}`);
    return idx >= 0 && idx + 1 < argv.length ? argv[idx + 1] : undefined;
  };
  const hasFlag = (name: string): boolean => argv.includes(`--${name}`);

  const engine = (getFlag('engine') ?? 'three') as EngineKind;
  const prores = hasFlag('prores');
  const alpha = hasFlag('alpha') || prores;
  const codec: CodecMode = prores || (getFlag('codec') === 'prores4444') ? 'prores4444' : 'mp4';
  const defaultOut =
    codec === 'prores4444'
      ? `out/${engine}_diorama_alpha.mov`
      : `out/${engine}_diorama.mp4`;

  return {
    engine,
    url: getFlag('url'),
    outPath: getFlag('out') ?? defaultOut,
    width: Number(getFlag('width') ?? 1920),
    height: Number(getFlag('height') ?? 1080),
    fps: Number(getFlag('fps') ?? 30),
    totalFrames: Number(getFlag('frames') ?? 180),
    codec,
    alpha,
    gpuMode: (getFlag('gpu') ?? 'swiftshader') as GpuMode,
    serve: !hasFlag('no-serve'),
    port: Number(getFlag('port') ?? (engine === 'babylon' ? 5174 : 5173)),
    tsl: hasFlag('tsl'),
  };
}

const isMain = process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const opts = parseCliArgs(process.argv.slice(2));
  render3dVideo(opts)
    .then((out) => {
      console.log(`Capture complete: ${out}`);
    })
    .catch((err) => {
      console.error(err);
      process.exit(1);
    });
}
