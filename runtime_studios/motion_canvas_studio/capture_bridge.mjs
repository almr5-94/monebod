// capture_bridge.mjs — Deterministic browser-to-FFmpeg pipe (drain-safe image2pipe)
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { chromium } from 'playwright';

const DEFAULT_URL = process.env.STUDIO_URL ?? 'http://localhost:9000/scene.html';
const DEFAULT_WIDTH = Number(process.env.STUDIO_WIDTH ?? 1920);
const DEFAULT_HEIGHT = Number(process.env.STUDIO_HEIGHT ?? 1080);
const DEFAULT_FPS = Number(process.env.STUDIO_FPS ?? 60);
const DEFAULT_TOTAL_FRAMES = Number(process.env.STUDIO_TOTAL_FRAMES ?? 360);
const DEFAULT_OUTPUT = process.env.STUDIO_OUTPUT ?? 'out/deterministic_capture.mp4';

/**
 * Step a headless Chromium page frame-by-frame via `window.__STUDIO_SEEK__(frame, fps)`
 * and stream PNG frames into FFmpeg `image2pipe` with Node.js `drain` backpressure handling.
 */
export async function captureToMp4({
  url = DEFAULT_URL,
  width = DEFAULT_WIDTH,
  height = DEFAULT_HEIGHT,
  fps = DEFAULT_FPS,
  totalFrames = DEFAULT_TOTAL_FRAMES,
  outputPath = DEFAULT_OUTPUT,
} = {}) {
  mkdirSync(dirname(resolve(outputPath)), { recursive: true });

  const browser = await chromium.launch({
    headless: true,
    args: ['--use-gl=angle', '--enable-webgl', '--disable-dev-shm-usage'],
  });

  const ffmpeg = spawn(
    'ffmpeg',
    [
      '-y',
      '-f', 'image2pipe',
      '-vcodec', 'png',
      '-r', String(fps),
      '-i', 'pipe:0',
      '-c:v', 'libx264',
      '-crf', '16',
      '-pix_fmt', 'yuv420p',
      '-movflags', '+faststart',
      outputPath,
    ],
    { stdio: ['pipe', 'inherit', 'inherit'] },
  );

  const ffmpegClosed = new Promise((resolveExit, rejectExit) => {
    ffmpeg.on('error', rejectExit);
    ffmpeg.on('close', (code) => {
      if (code === 0) {
        resolveExit();
      } else {
        rejectExit(new Error(`FFmpeg exited with code ${code}`));
      }
    });
  });

  try {
    const page = await browser.newPage({ viewport: { width, height } });
    await page.goto(url, { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);

    for (let frame = 0; frame < totalFrames; frame += 1) {
      await page.evaluate(
        ({ f, rate }) => {
          if (typeof window.__STUDIO_SEEK__ !== 'function') {
            throw new Error('window.__STUDIO_SEEK__(frame, fps) is not registered on the page');
          }
          return window.__STUDIO_SEEK__(f, rate);
        },
        { f: frame, rate: fps },
      );

      const pngBuffer = await page.screenshot({ type: 'png', animations: 'allow' });
      if (!ffmpeg.stdin.write(pngBuffer)) {
        await new Promise((resolveDrain) => ffmpeg.stdin.once('drain', resolveDrain));
      }
    }

    ffmpeg.stdin.end();
    await ffmpegClosed;
  } finally {
    if (!ffmpeg.stdin.destroyed && !ffmpeg.stdin.writableEnded) {
      ffmpeg.stdin.end();
    }
    await browser.close();
  }

  return outputPath;
}

const isCliEntry =
  process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href;

if (isCliEntry) {
  await captureToMp4();
}
